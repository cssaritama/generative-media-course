"""Continue live Capstone run `cap-live-20261221-220833` from Phase 3 (Speech + Video + Reports).

Reuses the completed 100 Sana images + interrupt/resume proof (`regenerated=0`) + 100 Gemma 3 judge reviews.
Fixes the 64 KiB `inject_files` limit by staging CSV inputs directly on S3 (`/data/...`).
"""

from __future__ import annotations

import csv
import json
import os
import sys
import time
from pathlib import Path
from typing import Any

import boto3
import dotenv
import nebius_serverless as ns
import yaml

CAPSTONE_DIR = Path(__file__).resolve().parent
REPO_ROOT = CAPSTONE_DIR.parent
dotenv.load_dotenv(CAPSTONE_DIR / ".env", override=False)
dotenv.load_dotenv(REPO_ROOT / ".env", override=False)

sys.path.insert(0, str(CAPSTONE_DIR))
from dashboard import generate_reports
from run_capstone import evaluate_slo, percentile
from run_capstone_live import (
    BUCKET,
    JUDGE_PRICE_IN_PER_M,
    JUDGE_PRICE_OUT_PER_M,
    SPOT_H100_RATE_USD_H,
    TERMINAL,
    WORKER_IMAGE,
    cancel_job_and_wait,
    init_clients,
    job_elapsed_s,
    job_state,
    s3_get_bytes,
    s3_get_json,
    utc_now,
    wait_for_jobs,
)

RUN_ID = "cap-live-20261221-220833"
RUN_DIR = CAPSTONE_DIR / "runs" / RUN_ID
S3_PREFIX = f"runs/capstone/{RUN_ID}"

PREV_IMAGE_JOBS = {
    "img-s01": "aijob-e00hk1rc72k7yz9r94",
    "img-s02": "aijob-e00rv81bf749595w95",
    "img-s01-resume": "aijob-e00d5j7sawc5qqr3v5",
}


def list_receipts_for_run(s3: Any, modality: str) -> dict[str, dict]:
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


def emit(event: dict[str, Any]) -> None:
    p = RUN_DIR / "events.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"ts": utc_now(), "run_id": RUN_ID, **event}) + "\n")


def submit_s3_csv_job(s3: Any, label: str, modality: str, rows: list[dict[str, str]], fieldnames: list[str]) -> Any:
    shard_csv = RUN_DIR / "shards" / f"{label}.csv"
    shard_csv.parent.mkdir(parents=True, exist_ok=True)
    with shard_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)

    s3_key = f"{S3_PREFIX}/inputs/{label}.csv"
    s3.upload_file(str(shard_csv), BUCKET, s3_key)
    print(f"Uploaded {s3_key} ({shard_csv.stat().st_size} bytes)", flush=True)

    cmd = [
        "python",
        "/job/worker_capstone.py",
        "--records",
        f"/data/{s3_key}",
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
        ],
    ).create()
    print(f"Submitted {label} ({modality}, {len(rows)} rows): {job.id}", flush=True)
    return job


def main() -> None:
    print(f"=== CONTINUING LIVE CAPSTONE: {RUN_ID} ===", flush=True)
    t_cont_start = time.monotonic()

    with (CAPSTONE_DIR / "data" / "campaigns_100.csv").open(newline="", encoding="utf-8") as f:
        records = list(csv.DictReader(f))
    sdk, s3 = init_clients()

    all_jobs: dict[str, str] = dict(PREV_IMAGE_JOBS)
    all_metas: dict[str, dict] = {}
    tickets: dict[str, dict] = {}
    for lbl, jid in PREV_IMAGE_JOBS.items():
        st, meta = job_state(sdk, jid)
        all_metas[lbl] = meta
        tickets[lbl] = {"modality": "image", "workload_id": jid, "state": st}

    # Reconstruct Phase 1 & Phase 2 stats
    before_s1 = json.loads((RUN_DIR / "before_resume.json").read_text(encoding="utf-8"))
    completed_before = sorted(before_s1.keys())
    img_receipts = list_receipts_for_run(s3, "image")
    s1r_metrics = s3_get_json(s3, f"{S3_PREFIX}/shards/img-s01-resume_metrics.json") or {}
    generated_on_resume = sorted(s1r_metrics.get("generated", []))
    regenerated_ids = sorted(set(generated_on_resume).intersection(before_s1.keys()))
    print(f"Verified Phase 1: {len(img_receipts)}/100 PNGs | pre-kill={len(completed_before)} | resume={len(generated_on_resume)} | redrawn={len(regenerated_ids)}", flush=True)

    # Fallback end for cancelled img-s01 if finished_at missing
    img_s01_fallback = (RUN_DIR / "before_resume.json").stat().st_mtime
    img_gpu_s = (
        job_elapsed_s(all_metas["img-s01"], fallback_end=img_s01_fallback)
        + job_elapsed_s(all_metas["img-s02"])
        + job_elapsed_s(all_metas["img-s01-resume"])
    )
    img_usd = (img_gpu_s / 3600.0) * SPOT_H100_RATE_USD_H

    judge_results = json.loads((RUN_DIR / "judge_results.json").read_text(encoding="utf-8"))
    verdict_map = {r["id"]: r["verdict"] for r in judge_results}
    img_accepted = sum(1 for v in verdict_map.values() if v == "PASS")
    tokens_in = sum(r.get("tokens_in", 0) for r in judge_results)
    tokens_out = sum(r.get("tokens_out", 0) for r in judge_results)
    judge_usd = (tokens_in * JUDGE_PRICE_IN_PER_M + tokens_out * JUDGE_PRICE_OUT_PER_M) / 1e6
    print(f"Verified Phase 2: {img_accepted}/{len(judge_results)} PASS | ${judge_usd:.4f}", flush=True)

    new_jobs: dict[str, str] = {}
    try:
        # ---------------- PHASE 3: 100 VOICEOVERS (Kokoro-82M) ----------------
        print("\n--- PHASE 3: 100 Voiceovers (Kokoro-82M) ---", flush=True)
        jspc = submit_s3_csv_job(s3, "spc-s01", "speech", records, ["id", "voice_script"])
        all_jobs["spc-s01"] = jspc.id
        new_jobs["spc-s01"] = jspc.id
        tickets["spc-s01"] = {"modality": "speech", "workload_id": jspc.id, "records": len(records), "state": "submitted"}
        spc_metas = wait_for_jobs(sdk, {"spc-s01": jspc.id})
        all_metas.update(spc_metas)
        tickets["spc-s01"]["state"] = spc_metas["spc-s01"]["state"]

        spc_receipts = list_receipts_for_run(s3, "speech")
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
        print(f"Selected {len(video_rows)} judge-PASS records for video: {[r['id'] for r in video_rows]}", flush=True)

        jvid = submit_s3_csv_job(s3, "vid-s01", "video", video_rows, ["id", "motion_prompt"])
        all_jobs["vid-s01"] = jvid.id
        new_jobs["vid-s01"] = jvid.id
        tickets["vid-s01"] = {"modality": "video", "workload_id": jvid.id, "records": len(video_rows), "state": "submitted"}
        vid_metas = wait_for_jobs(sdk, {"vid-s01": jvid.id})
        all_metas.update(vid_metas)
        tickets["vid-s01"]["state"] = vid_metas["vid-s01"]["state"]

        vid_receipts = list_receipts_for_run(s3, "video")
        vid_gpu_s = job_elapsed_s(vid_metas["vid-s01"])
        vid_usd = (vid_gpu_s / 3600.0) * SPOT_H100_RATE_USD_H
        print(f"Video complete: {len(vid_receipts)}/{len(video_rows)} MP4s | {vid_gpu_s:.1f}s | ${vid_usd:.4f}", flush=True)
        for cid, rec in vid_receipts.items():
            emit({"record_id": cid, "stage": "video_gen", "modality": "video", "status": "completed", "latency_s": rec["latency_s"], "cost_usd": round(vid_usd / max(len(vid_receipts), 1), 4)})

        # Download 1 sample bundle (PNG + WAV + MP4) locally
        sample_dir = RUN_DIR / "samples"
        sample_dir.mkdir(parents=True, exist_ok=True)
        if vid_receipts:
            first_vid = sorted(vid_receipts.keys())[0]
            for ext, fname in (("clip.mp4", f"{first_vid}.mp4"), ("keyframe.png", f"{first_vid}.png"), ("voiceover.wav", f"{first_vid}.wav")):
                blob = s3_get_bytes(s3, f"{S3_PREFIX}/items/{first_vid}/{ext}")
                if blob:
                    (sample_dir / fname).write_bytes(blob)

        # Ensure image events are recorded cleanly (only if not yet logged)
        if not (RUN_DIR / "events.jsonl").exists() or "image_gen" not in (RUN_DIR / "events.jsonl").read_text(encoding="utf-8"):
            for cid, rec in img_receipts.items():
                emit({"record_id": cid, "stage": "image_gen", "modality": "image", "status": "completed", "latency_s": rec["latency_s"], "cost_usd": round(img_usd / max(len(img_receipts), 1), 5), "verdict": verdict_map.get(cid)})

        # ---------------- PHASE 5: REPORTS, SLO & DASHBOARD ----------------
        img_lats = [r["latency_s"] for r in img_receipts.values()]
        spc_lats = [r["latency_s"] for r in spc_receipts.values()]
        vid_lats = [r["latency_s"] for r in vid_receipts.values()]
        total_cost = round(img_usd + spc_usd + vid_usd + judge_usd, 4)

        summary = {
            "run_id": RUN_ID,
            "mode": "live",
            "records": len(records),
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
            "gpu_seconds": {
                "image_s": round(img_gpu_s, 1),
                "speech_s": round(spc_gpu_s, 1),
                "video_s": round(vid_gpu_s, 1),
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
        for lbl, jid in new_jobs.items():
            try:
                st, _ = job_state(sdk, jid)
                if st not in TERMINAL:
                    print(f"Cleanup: cancelling {lbl} ({jid})...", flush=True)
                    cancel_job_and_wait(sdk, jid)
            except Exception as exc:
                print(f"Cleanup warning {lbl} ({jid}): {exc}", flush=True)


if __name__ == "__main__":
    main()
