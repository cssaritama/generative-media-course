"""Unified single-load GPU batch worker for the Enterprise Multimodal Media Factory.

Injected into `docker.io/mnrozhkov/santa-worker:v0.1.0` (uses the exact battle-tested
helpers from `/app/batch_inference.py`: `load_image_model`, `load_voice`, `load_video_model`,
`staged`, `SANA`, `KOKORO`, `WAN_I2V`).

Supports three modalities via `--modality`:
  - `image`:  Efficient-Large-Model/Sana_1600M_1024px_diffusers -> 832x480 PNG
  - `speech`: hexgrad/Kokoro-82M -> 16-bit mono WAV
  - `video`:  Wan-AI/Wan2.2-I2V-A14B-Diffusers -> 832x480 5s MP4 (from saved keyframe PNG)
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
import tempfile
import time
import wave
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, "/app")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(msg: str) -> None:
    print(f"{utc_now()} {msg}", flush=True)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_bytes_staged(dest: Path, data: bytes) -> None:
    """Write via local temp file then copyfile (safe on Nebius S3 FUSE mounts)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=dest.suffix, delete=False) as tmp:
        tmp_path = Path(tmp.name)
        tmp.write(data)
    try:
        shutil.copyfile(tmp_path, dest)
    finally:
        tmp_path.unlink(missing_ok=True)


def write_json_staged(dest: Path, payload: dict) -> None:
    write_bytes_staged(dest, (json.dumps(payload, indent=2) + "\n").encode("utf-8"))


def already_complete(asset_path: Path, receipt_path: Path) -> bool:
    if not asset_path.is_file() or not receipt_path.is_file():
        return False
    try:
        rec = json.loads(receipt_path.read_text(encoding="utf-8"))
        if rec.get("status") != "completed":
            return False
        data = asset_path.read_bytes()
        return sha256_bytes(data) == rec.get("sha256")
    except Exception:
        return False


def render_image_batch(rows: list[dict], out_root: Path, width: int, height: int) -> dict:
    import io
    import torch
    from batch_inference import load_image_model
    from models import SANA

    t0 = time.monotonic()
    pipe = load_image_model()
    load_s = round(time.monotonic() - t0, 3)
    log(f"Loaded Sana in {load_s:.2f}s ({SANA.model})")

    latencies, skipped, generated = {}, [], []
    for i, row in enumerate(rows):
        cid = row["id"]
        item_dir = out_root / "items" / cid
        asset_path = item_dir / "keyframe.png"
        receipt_path = item_dir / "image_result.json"
        if already_complete(asset_path, receipt_path):
            skipped.append(cid)
            log(f"[SKIP] {cid} keyframe.png already verified")
            continue

        t1 = time.monotonic()
        gen = torch.Generator(device="cuda").manual_seed(SANA.seed + i)
        img = pipe(prompt=row["image_prompt"], **SANA.params, generator=gen).images[0]
        if img.size != (width, height):
            img = img.resize((width, height))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()
        dt = round(time.monotonic() - t1, 3)

        write_bytes_staged(asset_path, data)
        write_json_staged(receipt_path, {
            "id": cid,
            "modality": "image",
            "model": SANA.model,
            "status": "completed",
            "latency_s": dt,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "width": width,
            "height": height,
            "finished_at": utc_now(),
        })
        latencies[cid] = dt
        generated.append(cid)
        log(f"[IMAGE] {cid} ({i+1}/{len(rows)}) done in {dt:.2f}s ({len(data)} bytes)")

    return {"modality": "image", "model": SANA.model, "load_s": load_s, "generated": generated, "skipped": skipped, "latency_s": latencies}


def render_speech_batch(rows: list[dict], out_root: Path) -> dict:
    import numpy as np
    from batch_inference import load_voice
    from models import KOKORO

    t0 = time.monotonic()
    voice = load_voice()
    load_s = round(time.monotonic() - t0, 3)
    log(f"Loaded Kokoro-82M in {load_s:.2f}s (voice={KOKORO.voice}, sr={KOKORO.sample_rate})")

    latencies, skipped, generated = {}, [], []
    for i, row in enumerate(rows):
        cid = row["id"]
        item_dir = out_root / "items" / cid
        asset_path = item_dir / "voiceover.wav"
        receipt_path = item_dir / "speech_result.json"
        if already_complete(asset_path, receipt_path):
            skipped.append(cid)
            log(f"[SKIP] {cid} voiceover.wav already verified")
            continue

        t1 = time.monotonic()
        chunks = [np.asarray(chunk) for _, _, chunk in voice(row["voice_script"], voice=KOKORO.voice)]
        audio = np.concatenate(chunks) if chunks else np.zeros(KOKORO.sample_rate, dtype=np.float32)
        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_wav = Path(tmp.name)
        try:
            with wave.open(str(tmp_wav), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(KOKORO.sample_rate)
                wf.writeframes((audio.clip(-1, 1) * 32767).astype("<i2").tobytes())
            data = tmp_wav.read_bytes()
        finally:
            tmp_wav.unlink(missing_ok=True)
        dt = round(time.monotonic() - t1, 3)

        write_bytes_staged(asset_path, data)
        write_json_staged(receipt_path, {
            "id": cid,
            "modality": "speech",
            "model": KOKORO.model,
            "voice": KOKORO.voice,
            "status": "completed",
            "latency_s": dt,
            "duration_s": round(len(audio) / KOKORO.sample_rate, 2),
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "finished_at": utc_now(),
        })
        latencies[cid] = dt
        generated.append(cid)
        log(f"[SPEECH] {cid} ({i+1}/{len(rows)}) done in {dt:.2f}s ({len(data)} bytes)")

    return {"modality": "speech", "model": KOKORO.model, "load_s": load_s, "generated": generated, "skipped": skipped, "latency_s": latencies}


def render_video_batch(rows: list[dict], out_root: Path) -> dict:
    import torch
    from diffusers.utils import export_to_video
    from PIL import Image, ImageOps
    from batch_inference import load_video_model
    from models import WAN_I2V

    t0 = time.monotonic()
    pipe = load_video_model()
    load_s = round(time.monotonic() - t0, 3)
    log(f"Loaded Wan2.2 in {load_s:.2f}s ({WAN_I2V.model})")

    latencies, skipped, generated = {}, [], []
    for i, row in enumerate(rows):
        cid = row["id"]
        item_dir = out_root / "items" / cid
        keyframe_path = item_dir / "keyframe.png"
        asset_path = item_dir / "clip.mp4"
        receipt_path = item_dir / "video_result.json"
        if already_complete(asset_path, receipt_path):
            skipped.append(cid)
            log(f"[SKIP] {cid} clip.mp4 already verified")
            continue
        if not keyframe_path.is_file():
            log(f"[MISS] {cid} keyframe.png missing; skipping video")
            continue

        t1 = time.monotonic()
        with Image.open(keyframe_path) as still:
            first_frame = ImageOps.fit(still.convert("RGB"), WAN_I2V.size)
        gen = torch.Generator(device="cuda").manual_seed(WAN_I2V.seed + i)
        frames = pipe(image=first_frame, prompt=row["motion_prompt"], **WAN_I2V.params, generator=gen).frames[0]
        with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
            tmp_mp4 = Path(tmp.name)
        try:
            export_to_video(frames, str(tmp_mp4), fps=WAN_I2V.fps)
            data = tmp_mp4.read_bytes()
        finally:
            tmp_mp4.unlink(missing_ok=True)
        dt = round(time.monotonic() - t1, 3)

        write_bytes_staged(asset_path, data)
        write_json_staged(receipt_path, {
            "id": cid,
            "modality": "video",
            "model": WAN_I2V.model,
            "status": "completed",
            "latency_s": dt,
            "bytes": len(data),
            "sha256": sha256_bytes(data),
            "width": WAN_I2V.size[0],
            "height": WAN_I2V.size[1],
            "fps": WAN_I2V.fps,
            "finished_at": utc_now(),
        })
        latencies[cid] = dt
        generated.append(cid)
        log(f"[VIDEO] {cid} ({i+1}/{len(rows)}) done in {dt:.2f}s ({len(data)} bytes)")

    return {"modality": "video", "model": WAN_I2V.model, "load_s": load_s, "generated": generated, "skipped": skipped, "latency_s": latencies}


def main() -> None:
    parser = argparse.ArgumentParser(description="Capstone single-load multimodal GPU batch worker")
    parser.add_argument("--records", required=True, help="CSV shard path")
    parser.add_argument("--out", required=True, help="Output run root directory on /data")
    parser.add_argument("--modality", choices=["image", "speech", "video"], required=True)
    parser.add_argument("--shard-label", required=True)
    parser.add_argument("--width", type=int, default=832)
    parser.add_argument("--height", type=int, default=480)
    args = parser.parse_args()

    started_at = utc_now()
    with Path(args.records).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out_root = Path(args.out)

    log(f"Starting {args.modality} shard={args.shard_label} records={len(rows)}")
    if args.modality == "image":
        res = render_image_batch(rows, out_root, args.width, args.height)
    elif args.modality == "speech":
        res = render_speech_batch(rows, out_root)
    else:
        res = render_video_batch(rows, out_root)

    metrics = {
        "shard_label": args.shard_label,
        "started_at": started_at,
        "finished_at": utc_now(),
        **res,
    }
    write_json_staged(out_root / "shards" / f"{args.shard_label}_metrics.json", metrics)
    log(f"Finished shard={args.shard_label} generated={len(res['generated'])} skipped={len(res['skipped'])}")


if __name__ == "__main__":
    main()
