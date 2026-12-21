"""Live End-to-End Runner for the Enterprise Multimodal Media Factory Capstone (Standard Track).

Executes on Nebius Serverless AI Spot H100 GPUs + Object Storage + Token Factory:
  1. 100 Images (Sana 1.6B) in 2 parallel Spot H100 shards (50 + 50), interrupting `img-s01`
     after >= 10 PNGs reach S3, snapshotting SHA-256 fingerprints, and resuming ONLY missing IDs
     to prove `regenerated_count == 0`.
  2. 100 Multimodal Judge Reviews (`google/gemma-3-27b-it` via Nebius Token Factory).
  3. 100 Voiceovers (Kokoro-82M) in 1 Spot H100 shard (single model load).
  4. 10 Hero Videos (Wan2.2-I2V-A14B) in 1 Spot H100 shard for judge-accepted `include_video=true` records.
  5. Collects receipts, writes `events.jsonl`, `tickets.json`, `state.json`, `summary.json`,
     `slo_report.json`, `capstone_brief.md`, `readiness.md`, `dashboard.html`, and populates
     `golden_set_with_judge.csv` + downloads 15 golden-set PNGs locally for human labeling.
"""

from __future__ import annotations

import asyncio
import base64
import csv
import json
import math
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import boto3
import certifi
import dotenv
import grpc
import nebius_serverless as ns
import yaml
from botocore.exceptions import ClientError
from nebius.sdk import SDK
from openai import AsyncOpenAI
from pydantic import BaseModel
from typing import Literal

CAPSTONE_DIR = Path(__file__).resolve().parent
REPO_ROOT = CAPSTONE_DIR.parent
dotenv.load_dotenv(CAPSTONE_DIR / ".env", override=False)
dotenv.load_dotenv(REPO_ROOT / ".env", override=False)

sys.path.insert(0, str(CAPSTONE_DIR))
from dashboard import generate_reports
from run_capstone import evaluate_slo, percentile

BUCKET = os.environ["BUCKET"]
PROJECT_ID = os.environ["NEBIUS_PROJECT_ID"]
REGION = os.environ.get("NEBIUS_REGION", "eu-north1")
WORKER_IMAGE = "docker.io/mnrozhkov/santa-worker:v0.1.0"
SPOT_H100_RATE_USD_H = 2.07
JUDGE_MODEL = "google/gemma-3-27b-it"
JUDGE_PRICE_IN_PER_M = 0.10
JUDGE_PRICE_OUT_PER_M = 0.30
TERMINAL = {"COMPLETED", "CANCELLED", "CANCELED", "FAILED", "ERROR", "DELETING"}

RUN_ID = f"cap-live-{datetime.now(UTC):%Y%m%d-%H%M%S}"
RUN_DIR = CAPSTONE_DIR / "runs" / RUN_ID
S3_PREFIX = f"runs/capstone/{RUN_ID}"


class JudgeReview(BaseModel):
    verdict: Literal["PASS", "RETRY"]
    problems: list[str]
    fix: str


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def init_clients() -> tuple[SDK, Any]:
    with open(certifi.where(), "rb") as f:
        root_certs = f.read()
    sdk = SDK(
        service_account_id=os.environ["NEBIUS_SA_ID"],
        service_account_public_key_id=os.environ["NEBIUS_PUBLIC_KEY_ID"],
        service_account_private_key_file_name=os.environ.get(
            "NEBIUS_PRIVATE_KEY_FILE",
            str(REPO_ROOT / ".nebius-sa-private.pem"),
        ),
        parent_id=PROJECT_ID,
        user_agent_prefix="capstone-live/1.0",
        tls_credentials=grpc.ssl_channel_credentials(root_certificates=root_certs),
    )
    ns.configure(sdk=sdk, project=PROJECT_ID, region=REGION)
    s3 = boto3.client(
        "s3",
        region_name=REGION,
        endpoint_url=os.environ["S3_ENDPOINT_URL"],
        aws_access_key_id=os.environ["AWS_ACCESS_KEY_ID"],
        aws_secret_access_key=os.environ["AWS_SECRET_ACCESS_KEY"],
    )
    return sdk, s3


def s3_get_json(s3: Any, key: str) -> dict | None:
    try:
        r = s3.get_object(Bucket=BUCKET, Key=key)
        return json.loads(r["Body"].read().decode("utf-8"))
    except ClientError as exc:
        if exc.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
            return None
        raise


def s3_get_bytes(s3: Any, key: str) -> bytes | None:
    try:
        r = s3.get_object(Bucket=BUCKET, Key=key)
        return r["Body"].read()
    except ClientError as exc:
        if exc.response["Error"]["Code"] in {"NoSuchKey", "404", "NotFound"}:
            return None
        raise


def list_receipts(s3: Any, modality: str) -> dict[str, dict]:
    found: dict[str, dict] = {}
    prefix = f"{S3_PREFIX}/items/"
    suffix = f"/{modality}_result.json"
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=BUCKET, Prefix=prefix):
        for obj in page.get("Contents", []):
            k = obj["Key"]
            if k.endswith(suffix):
                cid = k.split("/")[-2]
                data = s3_get_json(s3, k)
                if data and data.get("status") == "completed":
                    found[cid] = data
    return found


def job_state(sdk: SDK, job_id: str) -> tuple[str, dict]:
    from nebius.api.nebius.ai.v1 import GetJobRequest, JobServiceClient

    j = JobServiceClient(sdk).get(GetJobRequest(id=job_id)).wait()
    st = getattr(j.status.state, "name", str(j.status.state))
    if "." in st:
        st = st.split(".")[-1]
    if st.startswith("STATE_"):
        st = st.removeprefix("STATE_")
    meta = {
        "id": j.metadata.id,
        "name": j.metadata.name,
        "state": st,
        "created_at": j.metadata.created_at.isoformat() if j.metadata.created_at else None,
        "finished_at": j.status.finished_at.isoformat() if getattr(j.status, "finished_at", None) else None,
    }
    return st, meta


def cancel_job_and_wait(sdk: SDK, job_id: str) -> dict:
    from nebius.api.nebius.ai.v1 import CancelJobRequest, JobServiceClient

    st, meta = job_state(sdk, job_id)
    if st not in TERMINAL and st not in {"CANCELLING", "CANCELING"}:
        JobServiceClient(sdk).cancel(CancelJobRequest(id=job_id)).wait()
    for _ in range(120):
        st, meta = job_state(sdk, job_id)
        if st in TERMINAL:
            return meta
        time.sleep(5)
    return meta


def submit_job(label: str, modality: str, rows: list[dict[str, str]]) -> Any:
    shard_csv = RUN_DIR / "shards" / f"{label}.csv"
    shard_csv.parent.mkdir(parents=True, exist_ok=True)
    with shard_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    cmd = [
        "python",
        "/job/worker_capstone.py",
        "--records",
        "/job/records.csv",
        "--out",
        f"/data/{S3_PREFIX}",
        "--modality",
        modality,
        "--shard-label",
        label,
    ]
    job = ns.Job(
        name=f"{RUN_ID}-{label}",
        image=WORKER_IMAGE,
        command=cmd,
        gpu="h100",
        pricing="spot",
        timeout="1h",
        disk="100Gi",
        volumes=[f"s3://{BUCKET}:/data"],
        inject_files=[
            f"{CAPSTONE_DIR / 'worker_capstone.py'}:/job/worker_capstone.py",
            f"{shard_csv.resolve()}:/job/records.csv",
        ],
    ).create()
    print(f"Submitted {label} ({modality}, {len(rows)} rows): {job.id}", flush=True)
    return job


def wait_for_jobs(sdk: SDK, job_map: dict[str, str], label_prefix: str = "") -> dict[str, dict]:
    metas: dict[str, dict] = {}
    last_states: dict[str, str] = {}
    deadline = time.monotonic() + 50 * 60
    while time.monotonic() < deadline:
        all_done = True
        for lbl, jid in job_map.items():
            if lbl in metas and metas[lbl]["state"] in TERMINAL:
                continue
            st, meta = job_state(sdk, jid)
            metas[lbl] = meta
            if last_states.get(lbl) != st:
                print(f"{label_prefix}{lbl} ({jid}): {st}", flush=True)
                last_states[lbl] = st
            if st not in TERMINAL:
                all_done = False
        if all_done:
            return metas
        time.sleep(15)
    raise TimeoutError(f"Timed out waiting for jobs: {job_map}")


def emit(event: dict[str, Any]) -> None:
    p = RUN_DIR / "events.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": utc_now(), "run_id": RUN_ID, **event}) + "\n")


async def judge_all_images(s3: Any, records: list[dict[str, str]], img_receipts: dict[str, dict]) -> list[dict]:
    client = AsyncOpenAI(
        base_url="https://api.tokenfactory.nebius.com/v1/",
        api_key=os.environ["NEBIUS_API_KEY"],
    )
    sem = asyncio.Semaphore(12)

    async def _one(row: dict[str, str]) -> dict:
        cid = row["id"]
        if cid not in img_receipts:
            return {"id": cid, "verdict": "MISSING", "tokens_in": 0, "tokens_out": 0}
        data = s3_get_bytes(s3, f"{S3_PREFIX}/items/{cid}/keyframe.png")
        if data is None:
            return {"id": cid, "verdict": "MISSING", "tokens_in": 0, "tokens_out": 0}
        b64 = base64.b64encode(data).decode("ascii")
        prompt = (
            "Review this generated campaign image against the brief. "
            "PASS only if the main subject is clearly visible and nothing forbidden appears. "
            "Otherwise RETRY with specific problems and a prompt fix.\n\n"
            f"Scene prompt: {row['image_prompt']}\n"
            f"Must show: {row['must_show']}\n"
            f"Must not show: {row['must_not_show']}\n\n"
            'Reply ONLY with JSON matching {"verdict": "PASS" | "RETRY", "problems": [...], "fix": "..."}.'
        )
        async with sem:
            for attempt in range(3):
                try:
                    resp = await client.chat.completions.create(
                        model=JUDGE_MODEL,
                        messages=[{
                            "role": "user",
                            "content": [
                                {"type": "text", "text": prompt},
                                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
                            ],
                        }],
                        temperature=0,
                        max_tokens=300,
                        response_format={
                            "type": "json_schema",
                            "json_schema": {"name": "review", "schema": JudgeReview.model_json_schema()},
                        },
                    )
                    raw = resp.choices[0].message.content.strip().strip("`").removeprefix("json").strip()
                    rev = JudgeReview.model_validate_json(raw)
                    return {
                        "id": cid,
                        "verdict": rev.verdict,
                        "problems": rev.problems,
                        "fix": rev.fix,
                        "tokens_in": resp.usage.prompt_tokens if resp.usage else 0,
                        "tokens_out": resp.usage.completion_tokens if resp.usage else 0,
                    }
                except Exception as exc:
                    if attempt == 2:
                        return {"id": cid, "verdict": "UNPARSEABLE", "problems": [str(exc)[:120]], "tokens_in": 0, "tokens_out": 0}
                    await asyncio.sleep(1.5 * (attempt + 1))

    return await asyncio.gather(*[_one(r) for r in records])


def job_elapsed_s(meta: dict, fallback_end: float | None = None) -> float:
    c = datetime.fromisoformat(meta["created_at"]) if meta.get("created_at") else None
    f = datetime.fromisoformat(meta["finished_at"]) if meta.get("finished_at") else None
    if c and f:
        return max(0.0, (f - c).total_seconds())
    if c and fallback_end is not None:
        return max(0.0, (datetime.fromtimestamp(fallback_end, tz=UTC) - c).total_seconds())
    return 0.0


def main() -> None:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    print(f"=== LIVE CAPSTONE RUN: {RUN_ID} ===", flush=True)
    t_run_start = time.monotonic()

    with (CAPSTONE_DIR / "data" / "campaigns_100.csv").open(newline="", encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    assert len(records) == 100

    sdk, s3 = init_clients()
    all_jobs: dict[str, str] = {}
    all_metas: dict[str, dict] = {}
    tickets: dict[str, dict] = {}

    try:
        # ---------------- PHASE 1: 100 IMAGES (Sana 1.6B) + LIVE INTERRUPT & RESUME ----------------
        print("\n--- PHASE 1: 100 Images (Sana 1.6B) with Interrupt & Resume ---", flush=True)
        shard1, shard2 = records[:50], records[50:]
        j1 = submit_job("img-s01", "image", shard1)
        j2 = submit_job("img-s02", "image", shard2)
        all_jobs["img-s01"] = j1.id
        all_jobs["img-s02"] = j2.id
        tickets["img-s01"] = {"modality": "image", "workload_id": j1.id, "records": len(shard1), "state": "submitted"}
        tickets["img-s02"] = {"modality": "image", "workload_id": j2.id, "records": len(shard2), "state": "submitted"}

        # Wait until img-s01 saves >= 10 images, then cancel it
        cancel_time = None
        last_cnt = -1
        for _ in range(180):
            st1, _ = job_state(sdk, j1.id)
            s1_receipts = {k: v for k, v in list_receipts(s3, "image").items() if int(k.split("_")[1]) <= 50}
            if len(s1_receipts) != last_cnt:
                print(f"img-s01: {st1} · {len(s1_receipts)}/50 PNGs saved", flush=True)
                last_cnt = len(s1_receipts)
            if len(s1_receipts) >= 10 or st1 in TERMINAL:
                break
            time.sleep(5)

        if job_state(sdk, j1.id)[0] not in TERMINAL:
            print(f"Interrupting img-s01 ({j1.id}) after {last_cnt} PNGs...", flush=True)
            m1 = cancel_job_and_wait(sdk, j1.id)
            cancel_time = time.time()
            all_metas["img-s01"] = m1
            tickets["img-s01"]["state"] = m1["state"]
            print(f"img-s01 stopped: {m1['state']}", flush=True)

        # Snapshot pre-interruption SHA-256 fingerprints for shard 1
        before_s1 = {k: v for k, v in list_receipts(s3, "image").items() if int(k.split("_")[1]) <= 50}
        completed_before = sorted(before_s1.keys())
        (RUN_DIR / "before_resume.json").write_text(json.dumps(before_s1, indent=2) + "\n", encoding="utf-8")
        print(f"Completed before interruption ({len(completed_before)}): {completed_before[:5]}...{completed_before[-3:]}", flush=True)

        remaining_s1 = [r for r in shard1 if r["id"] not in before_s1]
        print(f"Submitting img-s01-resume for {len(remaining_s1)} missing records...", flush=True)
        j1r = submit_job("img-s01-resume", "image", remaining_s1)
        all_jobs["img-s01-resume"] = j1r.id
        tickets["img-s01-resume"] = {"modality": "image", "workload_id": j1r.id, "records": len(remaining_s1), "state": "submitted"}

        img_metas = wait_for_jobs(sdk, {"img-s02": j2.id, "img-s01-resume": j1r.id})
        all_metas.update(img_metas)
        tickets["img-s02"]["state"] = img_metas["img-s02"]["state"]
        tickets["img-s01-resume"]["state"] = img_metas["img-s01-resume"]["state"]

        # Verify SHA-256 integrity & 0 regenerated
        img_receipts = list_receipts(s3, "image")
        s1r_metrics = s3_get_json(s3, f"{S3_PREFIX}/shards/img-s01-resume_metrics.json") or {}
        generated_on_resume = sorted(s1r_metrics.get("generated", []))
        regenerated_ids = sorted(set(generated_on_resume).intersection(before_s1.keys()))
        for cid, rec in before_s1.items():
            assert cid in img_receipts and img_receipts[cid]["sha256"] == rec["sha256"], f"SHA mismatch on {cid}"
        print(f"Image phase complete: {len(img_receipts)}/100 PNGs | regenerated={len(regenerated_ids)}", flush=True)

        img_gpu_s = (
            job_elapsed_s(all_metas.get("img-s01", {}), fallback_end=cancel_time)
            + job_elapsed_s(all_metas["img-s02"])
            + job_elapsed_s(all_metas["img-s01-resume"])
        )
        img_usd = (img_gpu_s / 3600.0) * SPOT_H100_RATE_USD_H
        for cid, rec in img_receipts.items():
            emit({"record_id": cid, "stage": "image_gen", "modality": "image", "status": "completed", "latency_s": rec["latency_s"], "cost_usd": round(img_usd / max(len(img_receipts), 1), 5)})

        # ---------------- PHASE 2: MULTIMODAL JUDGE (100 IMAGES) ----------------
        print("\n--- PHASE 2: Multimodal Judge (google/gemma-3-27b-it) ---", flush=True)
        judge_results = asyncio.run(judge_all_images(s3, records, img_receipts))
        (RUN_DIR / "judge_results.json").write_text(json.dumps(judge_results, indent=2) + "\n", encoding="utf-8")
        verdict_map = {r["id"]: r["verdict"] for r in judge_results}
        img_accepted = sum(1 for v in verdict_map.values() if v == "PASS")
        tokens_in = sum(r.get("tokens_in", 0) for r in judge_results)
        tokens_out = sum(r.get("tokens_out", 0) for r in judge_results)
        judge_usd = (tokens_in * JUDGE_PRICE_IN_PER_M + tokens_out * JUDGE_PRICE_OUT_PER_M) / 1e6
        print(f"Judge complete: {img_accepted}/{len(judge_results)} PASS | tokens={tokens_in}+{tokens_out} | ${judge_usd:.4f}", flush=True)

        # Download 15 golden-set PNGs locally for human labeling + populate golden_set_with_judge.csv
        golden_dir = RUN_DIR / "golden_set"
        golden_dir.mkdir(parents=True, exist_ok=True)
        golden_rows = []
        for r in records[:15]:
            cid = r["id"]
            png_bytes = s3_get_bytes(s3, f"{S3_PREFIX}/items/{cid}/keyframe.png")
            if png_bytes:
                (golden_dir / f"{cid}.png").write_bytes(png_bytes)
            golden_rows.append({
                "id": cid,
                "sector": r["sector"],
                "must_show": r["must_show"],
                "must_not_show": r["must_not_show"],
                "human_label": "",
                "judge_verdict": verdict_map.get(cid, "MISSING"),
            })
        with (RUN_DIR / "golden_set_with_judge.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(golden_rows[0].keys()))
            w.writeheader()
            w.writerows(golden_rows)

        # ---------------- PHASE 3: 100 VOICEOVERS (Kokoro-82M) ----------------
        print("\n--- PHASE 3: 100 Voiceovers (Kokoro-82M) ---", flush=True)
        jspc = submit_job("spc-s01", "speech", records)
        all_jobs["spc-s01"] = jspc.id
        tickets["spc-s01"] = {"modality": "speech", "workload_id": jspc.id, "records": len(records), "state": "submitted"}
        spc_metas = wait_for_jobs(sdk, {"spc-s01": jspc.id})
        all_metas.update(spc_metas)
        tickets["spc-s01"]["state"] = spc_metas["spc-s01"]["state"]

        spc_receipts = list_receipts(s3, "speech")
        spc_gpu_s = job_elapsed_s(spc_metas["spc-s01"])
        spc_usd = (spc_gpu_s / 3600.0) * SPOT_H100_RATE_USD_H
        print(f"Speech complete: {len(spc_receipts)}/100 WAVs | {spc_gpu_s:.1f}s | ${spc_usd:.4f}", flush=True)
        for cid, rec in spc_receipts.items():
            emit({"record_id": cid, "stage": "speech_gen", "modality": "speech", "status": "completed", "latency_s": rec["latency_s"], "cost_usd": round(spc_usd / max(len(spc_receipts), 1), 5)})

        # ---------------- PHASE 4: 10 HERO VIDEOS (Wan2.2-I2V-A14B) ----------------
        print("\n--- PHASE 4: 10 Hero Videos (Wan2.2-I2V-A14B) ---", flush=True)
        video_rows = [r for r in records if r["include_video"].lower() == "true" and verdict_map.get(r["id"]) == "PASS"]
        if len(video_rows) < 10:
            extra = [r for r in records if r not in video_rows and verdict_map.get(r["id"]) == "PASS" and r["id"] in img_receipts]
            video_rows.extend(extra[: 10 - len(video_rows)])
        video_rows = video_rows[:10]
        jvid = submit_job("vid-s01", "video", video_rows)
        all_jobs["vid-s01"] = jvid.id
        tickets["vid-s01"] = {"modality": "video", "workload_id": jvid.id, "records": len(video_rows), "state": "submitted"}
        vid_metas = wait_for_jobs(sdk, {"vid-s01": jvid.id})
        all_metas.update(vid_metas)
        tickets["vid-s01"]["state"] = vid_metas["vid-s01"]["state"]

        vid_receipts = list_receipts(s3, "video")
        vid_gpu_s = job_elapsed_s(vid_metas["vid-s01"])
        vid_usd = (vid_gpu_s / 3600.0) * SPOT_H100_RATE_USD_H
        print(f"Video complete: {len(vid_receipts)}/{len(video_rows)} MP4s | {vid_gpu_s:.1f}s | ${vid_usd:.4f}", flush=True)
        for cid, rec in vid_receipts.items():
            emit({"record_id": cid, "stage": "video_gen", "modality": "video", "status": "completed", "latency_s": rec["latency_s"], "cost_usd": round(vid_usd / max(len(vid_receipts), 1), 4)})

        # Download 1 sample clip & 1 sample wav locally for showcase
        sample_dir = RUN_DIR / "samples"
        sample_dir.mkdir(parents=True, exist_ok=True)
        if vid_receipts:
            first_vid = sorted(vid_receipts.keys())[0]
            mp4 = s3_get_bytes(s3, f"{S3_PREFIX}/items/{first_vid}/clip.mp4")
            if mp4:
                (sample_dir / f"{first_vid}.mp4").write_bytes(mp4)
            png = s3_get_bytes(s3, f"{S3_PREFIX}/items/{first_vid}/keyframe.png")
            if png:
                (sample_dir / f"{first_vid}.png").write_bytes(png)
            wav = s3_get_bytes(s3, f"{S3_PREFIX}/items/{first_vid}/voiceover.wav")
            if wav:
                (sample_dir / f"{first_vid}.wav").write_bytes(wav)

        # ---------------- PHASE 5: REPORTS, SLO & DASHBOARD ----------------
        img_lats = [r["latency_s"] for r in img_receipts.values()]
        spc_lats = [r["latency_s"] for r in spc_receipts.values()]
        vid_lats = [r["latency_s"] for r in vid_receipts.values()]
        total_cost = round(img_usd + spc_usd + vid_usd + judge_usd, 4)
        wall_min = round((time.monotonic() - t_run_start) / 60.0, 2)

        summary = {
            "run_id": RUN_ID,
            "mode": "live",
            "records": len(records),
            "wall_min": wall_min,
            "s3_prefix": f"s3://{BUCKET}/{S3_PREFIX}",
            "job_ids": all_jobs,
            "image_completed": len(img_receipts),
            "image_reviewed": len(judge_results),
            "image_accepted": img_accepted,
            "image_pass_rate": round(img_accepted / max(len(judge_results), 1), 4),
            "speech_completed": len(spc_receipts),
            "video_completed": len(vid_receipts),
            "completed_before_interruption": completed_before,
            "generated_on_resume": generated_on_resume,
            "regenerated_count": len(regenerated_ids),
            "latency_p50_s": {"image": percentile(img_lats, 50), "speech": percentile(spc_lats, 50), "video": percentile(vid_lats, 50)},
            "latency_p95_s": {"image": percentile(img_lats, 95), "speech": percentile(spc_lats, 95), "video": percentile(vid_lats, 95)},
            "cost_breakdown": {
                "image_usd": round(img_usd, 4),
                "speech_usd": round(spc_usd, 4),
                "video_usd": round(vid_usd, 4),
                "judge_usd": round(judge_usd, 4),
                "cost_per_image_usd": round(img_usd / max(len(img_receipts), 1), 5),
                "cost_per_speech_usd": round(spc_usd / max(len(spc_receipts), 1), 5),
                "cost_per_video_usd": round(vid_usd / max(len(vid_receipts), 1), 4),
            },
            "total_cost_usd": total_cost,
        }
        (RUN_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
        (RUN_DIR / "tickets.json").write_text(json.dumps(tickets, indent=2) + "\n", encoding="utf-8")
        (RUN_DIR / "state.json").write_text(json.dumps({"run_id": RUN_ID, "jobs": all_metas}, indent=2) + "\n", encoding="utf-8")

        slo_cfg = yaml.safe_load((CAPSTONE_DIR / "slo.yaml").read_text(encoding="utf-8"))
        slo_report = evaluate_slo(summary, slo_cfg)
        (RUN_DIR / "slo_report.json").write_text(json.dumps(slo_report, indent=2) + "\n", encoding="utf-8")

        generate_reports(RUN_DIR)

        print("\n=== LIVE CAPSTONE COMPLETED ===", flush=True)
        print(json.dumps(summary, indent=2), flush=True)
        print("\nSLO DECISION:", slo_report["decision"], flush=True)
        print(json.dumps(slo_report["checks"], indent=2), flush=True)

    finally:
        for lbl, jid in all_jobs.items():
            try:
                st, _ = job_state(sdk, jid)
                if st not in TERMINAL:
                    print(f"Cleanup: cancelling {lbl} ({jid})...", flush=True)
                    cancel_job_and_wait(sdk, jid)
            except Exception as exc:
                print(f"Cleanup warning {lbl} ({jid}): {exc}", flush=True)


if __name__ == "__main__":
    main()
