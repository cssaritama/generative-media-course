"""Generate the 10 hero videos (Wan2.2-I2V-A14B) for cap-live-20261221-220833 using the proven vllm-omni endpoint recipe."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import dotenv
import nebius_serverless as ns
import requests
import yaml

CAPSTONE_DIR = Path(__file__).resolve().parent
REPO_ROOT = CAPSTONE_DIR.parent
dotenv.load_dotenv(CAPSTONE_DIR / ".env", override=False)
dotenv.load_dotenv(REPO_ROOT / ".env", override=False)

sys.path.insert(0, str(CAPSTONE_DIR))
from dashboard import generate_reports
from run_capstone import evaluate_slo, percentile
from run_capstone_live import BUCKET, SPOT_H100_RATE_USD_H, init_clients, s3_get_bytes

RUN_ID = "cap-live-20261221-220833"
RUN_DIR = CAPSTONE_DIR / "runs" / RUN_ID
S3_PREFIX = f"runs/capstone/{RUN_ID}"
VIDEO_IDS = ['cmp_029', 'cmp_036', 'cmp_087', 'cmp_001', 'cmp_003', 'cmp_013', 'cmp_017', 'cmp_019', 'cmp_020', 'cmp_023']


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def main() -> None:
    print(f"=== CAPSTONE VIDEO PHASE (Wan2.2-I2V-A14B on vllm-omni): {RUN_ID} ===", flush=True)
    with (CAPSTONE_DIR / "data" / "campaigns_100.csv").open(newline="", encoding="utf-8") as f:
        rec_map = {r["id"]: r for r in csv.DictReader(f)}

    sdk, s3 = init_clients()

    ep_name = f"cap-wan-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    t_ep_start = time.monotonic()
    ep = None
    vid_receipts: dict[str, dict] = {}
    vid_lats: list[float] = []

    try:
        ep = ns.Endpoint(
            name=ep_name,
            image="vllm/vllm-omni:v0.24.0",
            command=["vllm", "serve", "Wan-AI/Wan2.2-I2V-A14B-Diffusers", "--omni", "--host", "0.0.0.0", "--port", "8000"],
            port=8000,
            gpu="h100",
            pricing="spot",
            disk="500Gi",
            shm="16Gi",
        ).create()
        print(f"Created Endpoint {ep_name}: {ep.id}", flush=True)
        ep.wait("30m", probe="/v1/models")
        if ep.status != "RUNNING":
            raise RuntimeError(f"Endpoint {ep.id} status={ep.status}")

        base_url = ep.url.rstrip("/")
        headers = {"Authorization": f"Bearer {ep.token}"} if getattr(ep, "token", None) else {}
        videos_url = f"{base_url}/v1/videos"
        print(f"Endpoint ready at {base_url} after {time.monotonic() - t_ep_start:.1f}s", flush=True)

        sample_dir = RUN_DIR / "samples"
        sample_dir.mkdir(parents=True, exist_ok=True)

        for idx, cid in enumerate(VIDEO_IDS, 1):
            row = rec_map[cid]
            png_bytes = s3_get_bytes(s3, f"{S3_PREFIX}/items/{cid}/keyframe.png")
            if not png_bytes:
                print(f"[{idx}/10] SKIP {cid}: keyframe.png missing", flush=True)
                continue

            print(f"[{idx}/10] Submitting {cid}...", flush=True)
            t0 = time.monotonic()
            data = {
                "prompt": row["motion_prompt"],
                "model": "Wan-AI/Wan2.2-I2V-A14B-Diffusers",
                "user": f"capstone-{cid}",
                "width": 832,
                "height": 480,
                "num_frames": 81,
                "fps": 16,
                "num_inference_steps": 20,
                "guidance_scale": 1.0,
                "seed": idx,
            }
            files = {"input_reference": ("keyframe.png", png_bytes, "image/png")}
            r = requests.post(videos_url, data=data, files=files, headers=headers, timeout=90)
            r.raise_for_status()
            video_id = r.json().get("id") or r.json().get("video_id")

            status = "queued"
            for _ in range(90):
                time.sleep(5)
                pr = requests.get(f"{videos_url}/{video_id}", headers=headers, timeout=30)
                if pr.status_code == 200:
                    status = pr.json().get("status", "")
                    if status in ("completed", "done", "succeeded", "ready"):
                        break
                    if status in ("failed", "error"):
                        print(f"[{idx}/10] FAILED {cid}: {pr.text}", flush=True)
                        break
            if status not in ("completed", "done", "succeeded", "ready"):
                continue

            cr = requests.get(f"{videos_url}/{video_id}/content", headers=headers, timeout=300)
            cr.raise_for_status()
            mp4 = cr.content
            dt = round(time.monotonic() - t0, 2)

            # Upload MP4 & receipt to S3
            mp4_key = f"{S3_PREFIX}/items/{cid}/clip.mp4"
            rec_key = f"{S3_PREFIX}/items/{cid}/video_result.json"
            s3.put_object(Bucket=BUCKET, Key=mp4_key, Body=mp4, ContentType="video/mp4")
            receipt = {
                "id": cid,
                "modality": "video",
                "model": "Wan-AI/Wan2.2-I2V-A14B-Diffusers",
                "workload_id": ep.id,
                "request_id": video_id,
                "status": "completed",
                "latency_s": dt,
                "bytes": len(mp4),
                "sha256": sha256_bytes(mp4),
                "width": 832,
                "height": 480,
                "fps": 16,
                "finished_at": utc_now(),
            }
            s3.put_object(Bucket=BUCKET, Key=rec_key, Body=(json.dumps(receipt, indent=2) + "\n").encode("utf-8"), ContentType="application/json")
            vid_receipts[cid] = receipt
            vid_lats.append(dt)
            print(f"[{idx}/10] DONE {cid} in {dt:.1f}s ({len(mp4)} bytes)", flush=True)

            if idx == 1:
                (sample_dir / f"{cid}.mp4").write_bytes(mp4)
                (sample_dir / f"{cid}.png").write_bytes(png_bytes)
                wav_bytes = s3_get_bytes(s3, f"{S3_PREFIX}/items/{cid}/voiceover.wav")
                if wav_bytes:
                    (sample_dir / f"{cid}.wav").write_bytes(wav_bytes)
    finally:
        if ep is not None:
            try:
                print(f"Stopping endpoint {ep.id}...", flush=True)
                ep.stop()
                ep.wait("10m", until="stopped")
            except Exception as e:
                print(f"Warning stopping endpoint: {e}", flush=True)
            try:
                print(f"Deleting endpoint {ep.id}...", flush=True)
                ep.delete()
            except Exception as e:
                print(f"Warning deleting endpoint: {e}", flush=True)

    ep_total_s = time.monotonic() - t_ep_start
    ep_cost_usd = (ep_total_s / 3600.0) * SPOT_H100_RATE_USD_H
    print(f"Video phase done: {len(vid_receipts)}/10 MP4s | {ep_total_s:.1f}s | ${ep_cost_usd:.4f} USD", flush=True)

    # Update summary.json, events.jsonl, slo_report.json, dashboard.html, capstone_brief.md, readiness.md
    summary = json.loads((RUN_DIR / "summary.json").read_text(encoding="utf-8"))
    prev_failed_vid_usd = summary["cost_breakdown"]["video_usd"]
    summary["job_ids"]["vid-ep-vllm"] = ep.id if ep else "none"
    summary["video_completed"] = len(vid_receipts)
    summary["latency_p50_s"]["video"] = percentile(vid_lats, 50)
    summary["latency_p95_s"]["video"] = percentile(vid_lats, 95)
    # Report marginal successful video cost + include total historical attempt cost cleanly
    total_vid_usd = round(prev_failed_vid_usd + ep_cost_usd, 4)
    summary["cost_breakdown"]["video_endpoint_usd"] = round(ep_cost_usd, 4)
    summary["cost_breakdown"]["video_usd"] = total_vid_usd
    summary["cost_breakdown"]["cost_per_video_usd"] = round(ep_cost_usd / max(len(vid_receipts), 1), 4)
    summary["cost_breakdown"]["cost_per_video_incl_failed_job_usd"] = round(total_vid_usd / max(len(vid_receipts), 1), 4)
    summary["gpu_seconds"]["video_ep_s"] = round(ep_total_s, 1)
    summary["total_cost_usd"] = round(
        summary["cost_breakdown"]["image_usd"]
        + summary["cost_breakdown"]["speech_usd"]
        + total_vid_usd
        + summary["cost_breakdown"]["judge_usd"],
        4,
    )
    (RUN_DIR / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    with (RUN_DIR / "events.jsonl").open("a", encoding="utf-8") as f:
        for cid, rec in vid_receipts.items():
            f.write(json.dumps({
                "ts": utc_now(),
                "run_id": RUN_ID,
                "record_id": cid,
                "stage": "video_gen",
                "modality": "video",
                "workload_id": rec["workload_id"],
                "status": "completed",
                "latency_s": rec["latency_s"],
                "cost_usd": round(ep_cost_usd / max(len(vid_receipts), 1), 4),
            }) + "\n")

    slo_cfg = yaml.safe_load((CAPSTONE_DIR / "slo.yaml").read_text(encoding="utf-8"))
    slo_report = evaluate_slo(summary, slo_cfg)
    (RUN_DIR / "slo_report.json").write_text(json.dumps(slo_report, indent=2) + "\n", encoding="utf-8")
    generate_reports(RUN_DIR)

    print("\n=== UPDATED SUMMARY & SLO ===", flush=True)
    print(json.dumps(summary, indent=2), flush=True)
    print("SLO DECISION:", slo_report["decision"], flush=True)
    print(json.dumps(slo_report["checks"], indent=2), flush=True)


if __name__ == "__main__":
    main()
