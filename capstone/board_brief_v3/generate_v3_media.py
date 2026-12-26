"""Generate live Nebius Serverless AI assets for 'The Board Brief' (v3 Flagship Film).

Produces on Nebius Spot H100 GPUs (strict teardown + zero-GPU verification):
  1. 6 executive narration tracks (`hexgrad/Kokoro-82M`, Apache-2.0) via single-load Spot Job.
  2. 5 cinematic 5-second motion clips (`Wan-AI/Wan2.2-I2V-A14B-Diffusers`, Apache-2.0)
     on `vllm/vllm-omni:v0.24.0` (`disk=500Gi`, `shm=16Gi`), stopped & deleted in `finally`.

All receipts, SHA-256 hashes, latencies, and costs are archived to `media_manifest.json`
and uploaded to S3 under `runs/capstone/board-brief-v3/`.
"""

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
from nebius.api.nebius.ai.v1 import (
    EndpointServiceClient,
    JobServiceClient,
    ListEndpointsRequest,
    ListJobsRequest,
)

V3_DIR = Path(__file__).resolve().parent
CAPSTONE_DIR = V3_DIR.parent
REPO_ROOT = CAPSTONE_DIR.parent
dotenv.load_dotenv(CAPSTONE_DIR / ".env", override=False)
dotenv.load_dotenv(REPO_ROOT / ".env", override=False)

sys.path.insert(0, str(CAPSTONE_DIR))
from run_capstone_live import (
    BUCKET,
    PROJECT_ID,
    SPOT_H100_RATE_USD_H,
    WORKER_IMAGE,
    init_clients,
    job_elapsed_s,
    s3_get_bytes,
    s3_get_json,
    utc_now,
    wait_for_jobs,
)

RUN_ID = "board-brief-v3"
S3_PREFIX = f"runs/capstone/{RUN_ID}"
OUT_AUDIO = V3_DIR / "audio"
OUT_CLIPS = V3_DIR / "clips"
PLATES_DIR = V3_DIR / "plates"

SHOTS = [
    {
        "id": "bb_01",
        "plate": "shot_01_penthouse.jpg",
        "narration": "Every quarter, boards read hundreds of pages. Now, audited data speaks in cinema.",
        "motion_prompt": (
            "Ultra-subtle architectural cinema camera push-in inside a calm pre-dawn executive penthouse, "
            "gentle drift of pearl-indigo morning mist over the distant skyline, steady dark smoked-oak "
            "wall on the right completely still and undisturbed, no people, no text, no flicker."
        ),
    },
    {
        "id": "bb_02",
        "plate": "shot_02_atelier.jpg",
        "narration": "Pure diffusion fails where precision matters most — leaking text, numbers, and brand logos.",
        "motion_prompt": (
            "Slow luxury commercial camera arc gliding gently around a matte-obsidian and brushed-brass "
            "acoustic monolith, soft chiaroscuro light beam shifting slightly across micro-milled ridges, "
            "wisps of cool mist drifting low over wet dark volcanic slate, no text, no flicker."
        ),
    },
    {
        "id": "bb_03",
        "plate": "shot_03_sanctuary.jpg",
        "narration": "Our closed-loop factory pairs Spot GPU rendering with dual-model vision auditing and vector overlays.",
        "motion_prompt": (
            "Slow poetic aerial glide beside a minimalist Nordic basalt compute sanctuary at golden hour, "
            "gentle ripples across the mirror-calm dark sea, delicate geothermal steam drifting softly "
            "upward along the cliff, warm low sunlight steady, no people, no text."
        ),
    },
    {
        "id": "bb_04",
        "plate": "shot_04_corridor.jpg",
        "narration": "Live on Nebius Spot H100s: one hundred keyframes, one hundred voiceovers, and hero motion at ten cents a bundle.",
        "motion_prompt": (
            "Smooth sweeping high-altitude aerial drone drift gliding slowly forward over a geometric "
            "solar mirror field and calm turquoise reservoir along a Mediterranean coastline at sunrise, "
            "soft golden atmospheric haze, steady horizon, no people, no text."
        ),
    },
    {
        "id": "bb_05",
        "plate": "shot_05_monoliths.jpg",
        "narration": "Two hundred seventy-four live assets. Zero redrawn on Spot recovery. Seamless judge failover under live outage.",
        "motion_prompt": (
            "Serene slow architectural dolly move inside a minimalist concrete gallery with seven tall "
            "amber smoked-glass and brass columns, crisp afternoon sunlight shaft moving imperceptibly, "
            "gentle mirror reflections on the still black pool below, no people, no text."
        ),
    },
    {
        "id": "bb_06",
        "plate": None,  # Reuses bb_01 slow midnight obsidian tail cleanly
        "narration": "The Board Brief. Audited media, built for decisions.",
        "motion_prompt": "",
    },
]


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def verify_zero_active(sdk) -> dict:
    ep_c = EndpointServiceClient(sdk)
    eps = ep_c.list(ListEndpointsRequest(parent_id=PROJECT_ID)).wait()
    active_eps = [(e.metadata.name, str(e.status.state)) for e in eps.items]
    job_c = JobServiceClient(sdk)
    jobs = job_c.list(ListJobsRequest(parent_id=PROJECT_ID)).wait()
    non_term = []
    for j in jobs.items:
        st = getattr(j.status.state, "name", str(j.status.state))
        if st not in {"COMPLETED", "FAILED", "CANCELLED", "CANCELED", "DELETED", "STATE_COMPLETED", "STATE_FAILED", "STATE_CANCELLED"}:
            non_term.append((j.metadata.name, j.metadata.id, st))
    return {"active_endpoints": active_eps, "non_terminal_jobs": non_term}


def main() -> None:
    OUT_AUDIO.mkdir(parents=True, exist_ok=True)
    OUT_CLIPS.mkdir(parents=True, exist_ok=True)
    sdk, s3 = init_clients()

    manifest: dict = {"run_id": RUN_ID, "s3_prefix": f"s3://{BUCKET}/{S3_PREFIX}", "audio": {}, "video": {}, "costs": {}}

    # --- PHASE 1: 6 Voiceovers (Kokoro-82M Spot H100 Job) ---
    print("=== [V3 PHASE 1] Generating 6 narration WAVs (Kokoro-82M) ===", flush=True)
    voice_csv = V3_DIR / "narration_6.csv"
    with voice_csv.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=["id", "voice_script"])
        w.writeheader()
        for sh in SHOTS:
            w.writerow({"id": sh["id"], "voice_script": sh["narration"]})
    csv_s3_key = f"{S3_PREFIX}/inputs/narration_6.csv"
    s3.upload_file(str(voice_csv), BUCKET, csv_s3_key)

    t_spc_start = time.monotonic()
    spc_job = ns.Job(
        name=f"{RUN_ID}-speech",
        image=WORKER_IMAGE,
        command=[
            "python", "/job/worker_capstone.py",
            "--records", f"/data/{csv_s3_key}",
            "--out", f"/data/{S3_PREFIX}",
            "--modality", "speech",
            "--shard-label", "v3-speech",
        ],
        gpu="h100",
        pricing="spot",
        timeout="15m",
        disk="100Gi",
        volumes=[f"s3://{BUCKET}:/data"],
        inject_files=[f"{CAPSTONE_DIR / 'worker_capstone.py'}:/job/worker_capstone.py"],
    ).create()
    print(f"Submitted speech job: {spc_job.id}", flush=True)
    spc_metas = wait_for_jobs(sdk, {"v3-speech": spc_job.id}, label_prefix="[V3-SPC] ")
    spc_s = job_elapsed_s(spc_metas["v3-speech"], fallback_end=time.time()) or (time.monotonic() - t_spc_start)
    spc_cost = round((spc_s / 3600.0) * SPOT_H100_RATE_USD_H, 4)
    print(f"Speech job done: {spc_metas['v3-speech']['state']} | {spc_s:.1f}s | ${spc_cost:.4f}", flush=True)

    for sh in SHOTS:
        sid = sh["id"]
        wav_bytes = s3_get_bytes(s3, f"{S3_PREFIX}/items/{sid}/voiceover.wav")
        rec = s3_get_json(s3, f"{S3_PREFIX}/items/{sid}/speech_result.json") or {}
        if wav_bytes:
            (OUT_AUDIO / f"{sid}.wav").write_bytes(wav_bytes)
            manifest["audio"][sid] = {"bytes": len(wav_bytes), "sha256": sha256_bytes(wav_bytes), "receipt": rec}
            print(f"  WAV {sid}: {len(wav_bytes)} bytes", flush=True)
        else:
            raise RuntimeError(f"Missing voiceover.wav for {sid}")

    manifest["costs"]["speech_job_id"] = spc_job.id
    manifest["costs"]["speech_s"] = round(spc_s, 1)
    manifest["costs"]["speech_usd"] = spc_cost

    # --- PHASE 2: 5 Cinematic Clips (Wan2.2-I2V-A14B on vllm-omni Endpoint) ---
    print("\n=== [V3 PHASE 2] Animating 5 hero plates (Wan2.2-I2V-A14B, vllm-omni 500Gi) ===", flush=True)
    ep_name = f"bbv3-wan-{datetime.now(UTC):%Y%m%d-%H%M%S}"
    t_ep_start = time.monotonic()
    ep = None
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
        print(f"Endpoint ready in {time.monotonic() - t_ep_start:.1f}s: {base_url}", flush=True)

        # Convert JPG plates to clean 1280x720 PNG reference bytes via PIL for crisp 16:9 Wan2.2 input!
        from io import BytesIO
        from PIL import Image

        video_shots = [sh for sh in SHOTS if sh["plate"]]
        for idx, sh in enumerate(video_shots, 1):
            sid = sh["id"]
            im = Image.open(PLATES_DIR / sh["plate"]).convert("RGB")
            im = im.resize((832, 468), Image.Resampling.LANCZOS)
            # Pad/crop cleanly to 832x480
            canvas = Image.new("RGB", (832, 480), (10, 12, 18))
            canvas.paste(im, (0, (480 - 468) // 2))
            buf = BytesIO()
            canvas.save(buf, format="PNG")
            png_bytes = buf.getvalue()

            print(f"[{idx}/{len(video_shots)}] Submitting {sid} ({sh['plate']})...", flush=True)
            t0 = time.monotonic()
            data = {
                "prompt": sh["motion_prompt"],
                "model": "Wan-AI/Wan2.2-I2V-A14B-Diffusers",
                "user": f"boardbrief-{sid}",
                "width": 832,
                "height": 480,
                "num_frames": 81,
                "fps": 16,
                "num_inference_steps": 20,
                "guidance_scale": 1.0,
                "seed": 100 + idx,
            }
            r = requests.post(videos_url, data=data, files={"input_reference": (f"{sid}.png", png_bytes, "image/png")}, headers=headers, timeout=90)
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
                        raise RuntimeError(f"Video {sid} failed: {pr.text}")
            if status not in ("completed", "done", "succeeded", "ready"):
                raise TimeoutError(f"Video {sid} timed out (status={status})")

            cr = requests.get(f"{videos_url}/{video_id}/content", headers=headers, timeout=300)
            cr.raise_for_status()
            mp4 = cr.content
            dt = round(time.monotonic() - t0, 2)

            mp4_key = f"{S3_PREFIX}/items/{sid}/clip.mp4"
            rec_key = f"{S3_PREFIX}/items/{sid}/video_result.json"
            s3.put_object(Bucket=BUCKET, Key=mp4_key, Body=mp4, ContentType="video/mp4")
            receipt = {
                "id": sid,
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
            (OUT_CLIPS / f"{sid}.mp4").write_bytes(mp4)
            manifest["video"][sid] = receipt
            print(f"  DONE {sid} in {dt:.1f}s ({len(mp4)} bytes)", flush=True)
    finally:
        if ep is not None:
            try:
                print(f"Stopping endpoint {ep.id}...", flush=True)
                ep.stop()
                ep.wait("10m", until="stopped")
            except Exception as exc:
                print(f"Warning stopping endpoint: {exc}", flush=True)
            try:
                print(f"Deleting endpoint {ep.id}...", flush=True)
                ep.delete()
            except Exception as exc:
                print(f"Warning deleting endpoint: {exc}", flush=True)

    ep_s = time.monotonic() - t_ep_start
    ep_cost = round((ep_s / 3600.0) * SPOT_H100_RATE_USD_H, 4)
    manifest["costs"]["video_endpoint_id"] = ep.id if ep else "none"
    manifest["costs"]["video_s"] = round(ep_s, 1)
    manifest["costs"]["video_usd"] = ep_cost
    manifest["costs"]["total_v3_usd"] = round(spc_cost + ep_cost, 4)
    manifest["cleanup_check"] = verify_zero_active(sdk)
    manifest["completed_at"] = utc_now()

    (V3_DIR / "media_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print("\n=== V3 MEDIA GENERATION COMPLETE ===", flush=True)
    print(json.dumps(manifest["costs"], indent=2), flush=True)
    print("Cleanup check:", manifest["cleanup_check"], flush=True)


if __name__ == "__main__":
    main()
