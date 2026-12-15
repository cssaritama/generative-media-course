"""Homework 3: Factory Scale Challenge (200 orders, 8 parallel Spot H100 Jobs, interrupt & resume, judge)."""

from __future__ import annotations

import asyncio
import csv
import json
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

CODE_DIR = Path(__file__).resolve().parent / "code"
REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(CODE_DIR))

import nebius_cli_shim

nebius_cli_shim.install_shim()

from batch_costs import review_picture, split_kids
from batch_jobs import TERMINAL, SpotBatch, cli, read_rows, wait_for_jobs
from module2 import LLMPrice, check_judge_account, live_judge
from spot_resume import (
    cancel_and_wait,
    drawn_order_ids,
    fingerprints,
    finished_time,
    first_snapshot,
    job_info,
    picture_keys,
    save_json,
)

BUCKET = "hw2-mediagen-eu-north1"
RUN_ID = f"hw3-{datetime.now(UTC):%Y%m%d-%H%M%S}"
SPOT_RATE_USD_PER_HOUR = 2.07  # H100 spot rate from Lesson 1.5 / 2.3
# Gemma 3 27B approximate Token Factory price per 1M tokens
JUDGE_PRICE = LLMPrice(input_per_m=0.10, output_per_m=0.30)
BUDGET_USD = 10.0
MIN_PASS_RATE = 0.70


def prepare_orders() -> list[dict[str, str]]:
    src = REPO_ROOT / "hw3_prep" / "data" / "kids.csv"
    rows = read_rows(src)
    assert len(rows) == 200, f"Expected 200 rows, got {len(rows)}"
    prepared = []
    for r in rows:
        wish = r["wishlist"].strip()
        name = r["name"].strip()
        prepared.append({
            "id": r["id"].strip(),
            "name": name,
            "age": r["age"].strip(),
            "wishlist": wish,
            "wish": wish,
            "greeting": f"Warm winter wishes for {name}!",
            "prompt": (
                f"Whimsical children's storybook illustration of {wish} in a cozy snowy winter scene, "
                "warm golden lantern light, soft painterly style, no people, no faces, no lettering, no logos"
            ),
        })
    out_csv = Path(__file__).resolve().parent / "orders_200.csv"
    with out_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(prepared[0].keys()))
        w.writeheader()
        w.writerows(prepared)
    return prepared


def main() -> None:
    print(f"=== Homework 3 Run: {RUN_ID} ===", flush=True)
    print(f"Budget ceiling: ${BUDGET_USD:.2f} USD | Min acceptance rate: {MIN_PASS_RATE:.0%}", flush=True)
    asyncio.run(check_judge_account())

    orders = prepare_orders()
    shards = split_kids(orders, 25)
    assert len(shards) == 8, f"Expected 8 shards of 25, got {len(shards)}"
    groups = {f"g{i+1}": shard for i, shard in enumerate(shards)}

    batch = SpotBatch(BUCKET, run_id=RUN_ID)
    batch.show_account()

    jobs: dict[str, str] = {}
    t_start = time.monotonic()

    try:
        # 1. Submit all 8 groups of 25 in parallel (fits quota: 8 preemptible VMs, 20 disks)
        print("\n--- Submitting 8 Spot H100 Jobs in parallel ---", flush=True)
        for label, children in groups.items():
            jobs[label] = batch.submit(label, children)
            print(f"Submitted {label}: {jobs[label]}", flush=True)

        peak_parallel_jobs = len(jobs)

        # 2. Monitor g1 until >= 5 PNGs reach S3, then cancel g1 (interrupt test)
        print("\n--- Waiting for >= 5 PNGs in g1 before interrupting g1 ---", flush=True)
        deadline = time.monotonic() + 25 * 60
        prev = None
        while time.monotonic() < deadline:
            count = sum(1 for _ in picture_keys(batch, "g1"))
            state = job_info(jobs["g1"])["status"]["state"]
            if (state, count) != prev:
                print(f"g1: {state} · {count}/25 PNGs in bucket", flush=True)
                prev = (state, count)
            if count >= 5 or state in TERMINAL:
                break
            time.sleep(5)

        if job_info(jobs["g1"])["status"]["state"] not in TERMINAL:
            print(f"Interrupting g1 ({jobs['g1']}) after {prev[1]} PNGs...", flush=True)
            g1_state = cancel_and_wait(jobs["g1"], "g1")
            print(f"g1 stopped with state: {g1_state}", flush=True)

        # Snapshot completed orders in g1 before replacement
        before = first_snapshot(batch, "g1")
        completed_before_ids = sorted(before.keys())
        print(f"g1 completed before interruption ({len(completed_before_ids)}): {completed_before_ids}", flush=True)

        remaining_g1 = [row for row in groups["g1"] if row["id"] not in before]
        print(f"g1 remaining orders for replacement ({len(remaining_g1)}): {[r['id'] for r in remaining_g1]}", flush=True)

        # 3. Submit replacement Job g1-resume for only the missing IDs
        if remaining_g1:
            jobs["g1-resume"] = batch.submit("g1-resume", remaining_g1)
            print(f"Submitted g1-resume: {jobs['g1-resume']}", flush=True)

        # 4. Wait for all remaining Jobs (g2..g8 and g1-resume) to finish
        print("\n--- Waiting for all Jobs to complete ---", flush=True)
        states = wait_for_jobs(jobs, interval=15)
        print("All Job states:", json.dumps(states, indent=2), flush=True)

        # 5. Verify interrupt & resume integrity: 0 redrawn, fingerprints intact
        drawn_on_resume = sorted(drawn_order_ids(batch, "g1-resume")) if remaining_g1 else []
        redrawn = sorted(set(drawn_on_resume).intersection(before.keys()))
        after_g1 = fingerprints(batch, "g1")
        for cid, fp in before.items():
            assert cid in after_g1 and after_g1[cid]["sha256"] == fp["sha256"], f"Fingerprint mismatch on {cid}"
        print(f"Fingerprint verification PASSED! Regenerated count: {len(redrawn)}", flush=True)

        # Compute GPU hours & cost across ALL jobs (including interrupted g1 and g1-resume)
        total_gpu_s = 0.0
        for label, jid in jobs.items():
            j = job_info(jid)
            created = datetime.fromisoformat(j["metadata"]["created_at"])
            fallback = "before-resume.json" if label == "g1" else None
            finished = finished_time(batch, label, j, fallback_key=fallback)
            total_gpu_s += (finished - created).total_seconds()
        gpu_hours = total_gpu_s / 3600.0
        gpu_cost_usd = gpu_hours * SPOT_RATE_USD_PER_HOUR

        # 6. Judge all 200 illustrations via Token Factory (google/gemma-3-27b-it)
        print("\n--- Running multimodal judge across all 200 illustrations ---", flush=True)

        async def _run_all_reviews():
            judge = live_judge()
            sem = asyncio.Semaphore(10)
            tasks = []
            for label, shard in groups.items():
                for order in shard:
                    use_label = "g1-resume" if (label == "g1" and order["id"] not in before) else label
                    jid = jobs[use_label]

                    async def _rev(lbl=use_label, job_id=jid, ord_row=order):
                        async with sem:
                            return await review_picture(batch, lbl, job_id, ord_row, judge)

                    tasks.append(_rev())
            return await asyncio.gather(*tasks)

        reviews = asyncio.run(_run_all_reviews())
        reviewed_count = sum(1 for r in reviews if r.get("verdict") in ("PASS", "RETRY"))
        accepted_count = sum(1 for r in reviews if r.get("verdict") == "PASS")
        tokens_in = sum(r.get("tokens_in", 0) for r in reviews)
        tokens_out = sum(r.get("tokens_out", 0) for r in reviews)
        judge_cost_usd = JUDGE_PRICE.cost(tokens_in, tokens_out)

        total_cost_usd = round(gpu_cost_usd + judge_cost_usd, 4)
        actual_wall_min = round((time.monotonic() - t_start) / 60.0, 2)

        completed_records = sum(1 for r in reviews if r.get("verdict") not in ("MISSING", "INVALID"))
        pass_rate = accepted_count / max(reviewed_count, 1)
        outcome = "completed" if pass_rate >= MIN_PASS_RATE else f"below_min_pass_rate ({pass_rate:.1%})"

        summary = {
            "records": 200,
            "completed_records": completed_records,
            "outcome": outcome,
            "job_ids": list(jobs.values()),
            "peak_parallel_jobs": peak_parallel_jobs,
            "actual_wall_min": actual_wall_min,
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

        print("\n=== HOMEWORK 3 COMPLETED ===", flush=True)
        print(json.dumps(summary, indent=2), flush=True)
        print(f"\nQ1 (elapsed min): {actual_wall_min}")
        print(f"Q2 (peak parallel Spot Jobs): {peak_parallel_jobs}")
        print(f"Q3 (total estimated cost USD): {total_cost_usd}")
        print(f"Q4 (regenerated count): {len(redrawn)}")

    finally:
        # Safety net: cancel any non-terminal jobs if anything interrupted us
        for label, jid in jobs.items():
            try:
                st = job_info(jid)["status"]["state"]
                if st not in TERMINAL:
                    print(f"Cleanup: cancelling non-terminal job {label} ({jid})...", flush=True)
                    cli("ai", "job", "cancel", jid, "--async")
            except Exception as exc:
                print(f"Cleanup warning for {jid}: {exc}", flush=True)


if __name__ == "__main__":
    main()
