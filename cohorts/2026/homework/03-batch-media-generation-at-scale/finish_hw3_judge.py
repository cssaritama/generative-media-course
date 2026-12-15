"""Finish Homework 3: compute GPU cost from completed run hw3-20261215-221307, judge all 200 PNGs, write summary.json."""

from __future__ import annotations

import asyncio
import base64
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from openai import AsyncOpenAI

CODE_DIR = Path(__file__).resolve().parent / "code"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE_DIR))

import nebius_cli_shim

nebius_cli_shim.install_shim()

from batch_costs import picture_brief, split_kids, validate_png
from batch_jobs import SpotBatch, read_object, read_rows
from module2 import INSTRUCTIONS, LLMPrice, Review, VISION_MODEL
from spot_resume import drawn_order_ids, fingerprints, finished_time, first_snapshot, job_info, save_json

BUCKET = "hw2-mediagen-eu-north1"
RUN_ID = "hw3-20261215-221307"
SPOT_RATE_USD_PER_HOUR = 2.07
JUDGE_PRICE = LLMPrice(input_per_m=0.10, output_per_m=0.30)
MIN_PASS_RATE = 0.70

JOBS = {
    "g1": "aijob-e00qrdgsqyrq2cg5g6",
    "g2": "aijob-e00c4rst5z9vj55zhd",
    "g3": "aijob-e00ye7ehxw0d63y97x",
    "g4": "aijob-e00k8gn5dfatcjxt9d",
    "g5": "aijob-e00atyhe62zh5w50bw",
    "g6": "aijob-e00w52s4779052s1ex",
    "g7": "aijob-e00p0wa2smgzykpycb",
    "g8": "aijob-e00e2hzb88wcr5pdvd",
    "g1-resume": "aijob-e00wqtkn5qf1j3fme4",
}


async def judge_one(
    client: AsyncOpenAI,
    sem: asyncio.Semaphore,
    batch: SpotBatch,
    label: str,
    job_id: str,
    order: dict[str, str],
) -> dict:
    cid = order["id"]
    key = f"{batch.prefix}/{label}/cards/{cid}/illustration.png"
    data = read_object(batch.s3, batch.bucket, key)
    if data is None:
        return {"id": cid, "name": order["name"], "job_id": job_id, "key": key, "verdict": "MISSING"}
    try:
        validate_png(data)
    except Exception as exc:
        return {"id": cid, "name": order["name"], "job_id": job_id, "key": key, "verdict": "INVALID", "reasons": [str(exc)]}

    brief = picture_brief(order)
    prompt_text = (
        f"{INSTRUCTIONS}\n\n{brief}\n\n"
        'Reply ONLY with a JSON object matching {"verdict": "PASS" | "RETRY", "problems": [...], "fix": "..."}.'
    )
    b64 = base64.b64encode(data).decode("ascii")

    async with sem:
        for attempt in range(3):
            try:
                resp = await client.chat.completions.create(
                    model=VISION_MODEL,
                    messages=[{
                        "role": "user",
                        "content": [
                            {"type": "text", "text": prompt_text},
                            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                        ],
                    }],
                    temperature=0,
                    max_tokens=400,
                    response_format={
                        "type": "json_schema",
                        "json_schema": {"name": "review", "schema": Review.model_json_schema()},
                    },
                )
                raw = resp.choices[0].message.content.strip().strip("`").removeprefix("json").strip()
                rev = Review.model_validate_json(raw)
                return {
                    "id": cid,
                    "name": order["name"],
                    "job_id": job_id,
                    "key": key,
                    "verdict": rev.verdict,
                    "reasons": rev.problems,
                    "fix": rev.fix,
                    "tokens_in": resp.usage.prompt_tokens if resp.usage else 0,
                    "tokens_out": resp.usage.completion_tokens if resp.usage else 0,
                }
            except Exception as exc:
                if attempt == 2:
                    return {
                        "id": cid,
                        "name": order["name"],
                        "job_id": job_id,
                        "key": key,
                        "verdict": "UNPARSEABLE",
                        "reasons": [str(exc)[:150]],
                        "tokens_in": 0,
                        "tokens_out": 0,
                    }
                await asyncio.sleep(1.5 * (attempt + 1))


def main() -> None:
    batch = SpotBatch(BUCKET, run_id=RUN_ID)
    orders = read_rows(Path(__file__).resolve().parent / "orders_200.csv")
    shards = split_kids(orders, 25)
    groups = {f"g{i+1}": shard for i, shard in enumerate(shards)}

    before = first_snapshot(batch, "g1")
    completed_before_ids = sorted(before.keys())
    drawn_on_resume = sorted(drawn_order_ids(batch, "g1-resume"))
    redrawn = sorted(set(drawn_on_resume).intersection(before.keys()))

    # Compute exact GPU wall & billable times from Nebius Job metadata
    created_times = []
    finished_times = []
    total_gpu_s = 0.0
    for label, jid in JOBS.items():
        j = job_info(jid)
        c = datetime.fromisoformat(j["metadata"]["created_at"])
        fallback = "before-resume.json" if label == "g1" else None
        f = finished_time(batch, label, j, fallback_key=fallback)
        created_times.append(c)
        finished_times.append(f)
        total_gpu_s += (f - c).total_seconds()

    gpu_wall_min = (max(finished_times) - min(created_times)).total_seconds() / 60.0
    gpu_hours = total_gpu_s / 3600.0
    gpu_cost_usd = gpu_hours * SPOT_RATE_USD_PER_HOUR
    print(f"GPU phase: {gpu_wall_min:.2f} wall min, {gpu_hours:.4f} GPU-hours, ${gpu_cost_usd:.4f} USD", flush=True)

    # Judge all 200 PNGs
    t_judge = time.monotonic()
    client = AsyncOpenAI(
        base_url="https://api.tokenfactory.nebius.com/v1/",
        api_key=os.environ["NEBIUS_API_KEY"],
    )

    async def _run():
        sem = asyncio.Semaphore(12)
        tasks = []
        for label, shard in groups.items():
            for order in shard:
                use_label = "g1-resume" if (label == "g1" and order["id"] not in before) else label
                tasks.append(judge_one(client, sem, batch, use_label, JOBS[use_label], order))
        return await asyncio.gather(*tasks)

    reviews = asyncio.run(_run())
    judge_min = (time.monotonic() - t_judge) / 60.0
    actual_wall_min = round(gpu_wall_min + judge_min, 2)

    reviewed_count = sum(1 for r in reviews if r.get("verdict") in ("PASS", "RETRY"))
    accepted_count = sum(1 for r in reviews if r.get("verdict") == "PASS")
    tokens_in = sum(r.get("tokens_in", 0) for r in reviews)
    tokens_out = sum(r.get("tokens_out", 0) for r in reviews)
    judge_cost_usd = JUDGE_PRICE.cost(tokens_in, tokens_out)
    total_cost_usd = round(gpu_cost_usd + judge_cost_usd, 4)

    completed_records = sum(1 for r in reviews if r.get("verdict") not in ("MISSING", "INVALID"))
    pass_rate = accepted_count / max(reviewed_count, 1)
    outcome = "completed" if pass_rate >= MIN_PASS_RATE else f"below_min_pass_rate ({pass_rate:.1%})"

    summary = {
        "records": 200,
        "completed_records": completed_records,
        "outcome": outcome,
        "job_ids": list(JOBS.values()),
        "peak_parallel_jobs": 8,
        "actual_wall_min": actual_wall_min,
        "gpu_wall_min": round(gpu_wall_min, 2),
        "judge_wall_min": round(judge_min, 2),
        "total_cost_usd": total_cost_usd,
        "gpu_cost_usd": round(gpu_cost_usd, 4),
        "judge_cost_usd": round(judge_cost_usd, 4),
        "accepted_illustrations": accepted_count,
        "reviewed_illustrations": reviewed_count,
        "pass_rate": round(pass_rate, 4),
        "completed_before_interruption": completed_before_ids,
        "generated_on_resume": drawn_on_resume,
        "regenerated_count": len(redrawn),
    }

    out_dir = Path(__file__).resolve().parent
    (out_dir / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    save_json(batch, "summary.json", summary)
    (out_dir / "reviews_200.json").write_text(json.dumps(reviews, indent=2) + "\n", encoding="utf-8")

    print("\n=== HOMEWORK 3 SUMMARY ===", flush=True)
    print(json.dumps(summary, indent=2), flush=True)
    print(f"\nQ1 (elapsed min): {actual_wall_min}")
    print(f"Q2 (peak parallel Spot Jobs): 8")
    print(f"Q3 (total estimated cost USD): {total_cost_usd}")
    print(f"Q4 (regenerated count): {len(redrawn)}")


if __name__ == "__main__":
    main()
