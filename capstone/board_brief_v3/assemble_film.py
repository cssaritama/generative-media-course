"""Assemble 'The Board Brief' (v3 Flagship Keynote Film — 1280x720 MP4).

Zero hallucinated text: renders crisp transparent 1280x720 RGBA vector/editorial overlays
(Georgia serif + brushed brass rules + REAL verified telemetry from v1 & v2 live runs)
via Pillow, synthesizes a copyright-free minimalist D-minor warm ambient drone in NumPy,
gentle-slows each 5s Wan2.2 clip to match its exact Kokoro-82M narration cadence, mixes
voiceover over ducked ambient score, and stitches all 6 shots with smooth cross-dissolves
via FFmpeg 9.1 into `the_board_brief_v3.mp4` (`H.264 yuv420p +faststart`).
"""

from __future__ import annotations

import json
import math
import subprocess
import wave
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

V3_DIR = Path(__file__).resolve().parent
OUT_AUDIO = V3_DIR / "audio"
OUT_CLIPS = V3_DIR / "clips"
OUT_OV = V3_DIR / "overlays"
OUT_SEG = V3_DIR / "segments"
PLATES_DIR = V3_DIR / "plates"
MASTER_MP4 = V3_DIR / "the_board_brief_v3.mp4"
POSTER_PNG = V3_DIR / "the_board_brief_v3_poster.png"
W, H = 1280, 720
FPS = 24
BRASS = (214, 179, 112, 255)
WHITE = (248, 250, 252, 255)
MUTED = (186, 198, 214, 232)
RED = (204, 102, 92, 240)
STEEL = (150, 184, 214, 230)


def font(names: list[str], size: int):
    for n in names:
        try:
            return ImageFont.truetype(n, size)
        except Exception:
            pass
    return ImageFont.load_default()


def add_right_veil(draw: ImageDraw.ImageDraw, x_start: float, max_alpha: int, rgb=(10, 14, 22)) -> None:
    x0 = int(W * x_start)
    for x in range(x0, W):
        t = max(0.0, (x - x0) / max(W - x0, 1))
        a = int(max_alpha * (t ** 0.78))
        draw.line([(x, 0), (x, H)], fill=(*rgb, a))


def add_full_veil(draw: ImageDraw.ImageDraw, alpha: int, rgb=(8, 12, 20)) -> None:
    draw.rectangle([0, 0, W, H], fill=(*rgb, alpha))


def add_tag(d: ImageDraw.ImageDraw, label: str) -> None:
    d.text((54, H - 50), label, fill=(224, 230, 238, 195), font=font(["arial.ttf"], 12))


def make_overlays() -> dict[str, Path]:
    OUT_OV.mkdir(parents=True, exist_ok=True)
    paths: dict[str, Path] = {}

    f_k = font(["arialbd.ttf"], 13)
    f_t = font(["georgia.ttf", "times.ttf"], 42)
    f_t2 = font(["georgia.ttf", "times.ttf"], 34)
    f_s = font(["arial.ttf"], 16)
    f_num = font(["georgia.ttf", "times.ttf"], 48)
    f_row = font(["arial.ttf"], 15)
    f_val = font(["arialbd.ttf"], 15)
    f_sm = font(["arial.ttf"], 12)

    # --- Shot 01: Opening Hook ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    add_right_veil(d, 0.36, 195)
    px, py = 560, 185
    d.rectangle([px, py, px + 44, py + 2], fill=BRASS)
    d.text((px, py + 14), "THE BOARD BRIEF   ·   INVESTOR KEYNOTE ENGINE", fill=BRASS, font=f_k)
    d.text((px, py + 44), "Quarterly Reports,", fill=WHITE, font=f_t)
    d.text((px, py + 96), "Rendered for the Boardroom.", fill=WHITE, font=f_t)
    d.text((px, py + 160), "Audited figures, executive narration, and cinema-grade motion.\nZero hallucinated text.", fill=MUTED, font=f_s, spacing=6)
    d.line([(px, py + 236), (1210, py + 236)], fill=(255, 255, 255, 55), width=1)
    d.text((px, py + 252), "NEBIUS SERVERLESS AI   ·   WAN2.2   ·   KOKORO-82M   ·   VECTOR ENGINE", fill=(214, 179, 112, 225), font=f_sm)
    add_tag(d, "01 / THE PREMISE   ·   THE BOARD BRIEF")
    p1 = OUT_OV / "bb_01.png"
    ov.save(p1)
    paths["bb_01"] = p1

    # --- Shot 02: Why Pure Diffusion Fails ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    # Left side calm black void in concept_5! Place crisp graphic on LEFT!
    for x in range(0, int(W * 0.62)):
        t = 1.0 - (x / (W * 0.62))
        d.line([(x, 0), (x, H)], fill=(8, 10, 15, int(190 * (t ** 0.7))))
    px, py = 64, 150
    d.rectangle([px, py, px + 44, py + 2], fill=BRASS)
    d.text((px, py + 14), "02 / THE FAILURE MODE   ·   LIVE AUDIT EVIDENCE", fill=BRASS, font=f_k)
    d.text((px, py + 44), "Where Pure Diffusion Breaks", fill=WHITE, font=f_t2)
    d.text((px, py + 94), "100 B2B briefs tested on Sana 1.6B with strict unbranded rules:", fill=MUTED, font=f_s)
    items = [
        ("Financial Analytics (UI text)", "0 – 50%", RED, 0.25),
        ("Digital Payments (keypad icons)", "0%", RED, 0.02),
        ("Forbidden Brand Logo Caught", "cmp_007", BRASS, 0.50),
        ("Programmatic Vector Overlay", "100%", (120, 210, 150, 245), 1.00),
    ]
    ry = py + 150
    for lbl, val, col, frac in items:
        d.text((px, ry), lbl, fill=WHITE, font=f_row)
        d.rectangle([px, ry + 26, px + 410, ry + 36], fill=(255, 255, 255, 32))
        d.rectangle([px, ry + 26, px + int(410 * frac), ry + 36], fill=col)
        d.text((px + 428, ry + 18), val, fill=col, font=f_val)
        ry += 64
    d.text((px, ry + 12), "Solution: keep diffusion for atmosphere; render every number in code.", fill=MUTED, font=f_sm)
    p2 = OUT_OV / "bb_02.png"
    ov.save(p2)
    paths["bb_02"] = p2

    # --- Shot 03: Sector Readiness Chart ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    add_right_veil(d, 0.30, 232)
    px, py = 524, 108
    d.rounded_rectangle([px - 28, py - 24, 1226, 636], radius=12, fill=(10, 14, 22, 165), outline=(214, 179, 112, 70), width=1)
    d.rectangle([px, py, px + 44, py + 2], fill=BRASS)
    d.text((px, py + 14), "03 / CLOSED-LOOP QUALITY   ·   DUAL-JUDGE VERIFIED", fill=BRASS, font=f_k)
    d.text((px, py + 44), "Where Generative Media Passes", fill=WHITE, font=f_t2)
    d.text((px, py + 92), "Measured best-of-2 acceptance across 8 non-UI verticals: 85% (68/80)", fill=MUTED, font=f_s)
    sectors = [
        ("Renewable Energy", 100, BRASS),
        ("Cybersecurity", 100, BRASS),
        ("Enterprise Sustainability", 90, BRASS),
        ("Autonomous Logistics", 90, BRASS),
        ("AI Developer Tools", 80, STEEL),
        ("Biotech & Health", 80, STEEL),
        ("Cloud Infrastructure", 70, STEEL),
        ("Smart Manufacturing", 70, STEEL),
    ]
    ry = py + 142
    for lbl, pct, col in sectors:
        d.text((px, ry), lbl, fill=WHITE, font=f_row)
        bx, bw = px + 225, 360
        d.rectangle([bx, ry + 4, bx + bw, ry + 16], fill=(255, 255, 255, 36))
        d.rectangle([bx, ry + 4, bx + int(bw * pct / 100.0), ry + 16], fill=col)
        d.text((bx + bw + 14, ry), f"{pct}%", fill=WHITE, font=f_val)
        ry += 44
    d.text((px, ry + 12), "v2 retry loop lifted Biotech 0% → 80% and cleared Apple logo on cmp_007.", fill=MUTED, font=f_sm)
    add_tag(d, "03 / THE ARCHITECTURE   ·   CLOSED-LOOP QUALITY GATE")
    p3 = OUT_OV / "bb_03.png"
    ov.save(p3)
    paths["bb_03"] = p3

    # --- Shot 04: Real FinOps Unit Economics ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    add_right_veil(d, 0.34, 185, rgb=(10, 16, 26))
    px, py = 548, 148
    d.rounded_rectangle([px - 30, py - 32, 1236, 578], radius=12, fill=(10, 15, 24, 212), outline=(214, 179, 112, 85), width=1)
    d.rectangle([px, py, px + 44, py + 2], fill=BRASS)
    d.text((px, py + 14), "04 / UNIT ECONOMICS   ·   LIVE NEBIUS SPOT H100", fill=BRASS, font=f_k)
    d.text((px, py + 44), "Boardroom Scale,", fill=WHITE, font=f_t)
    d.text((px, py + 94), "Pennies per Bundle.", fill=WHITE, font=f_t)
    ky = py + 178
    d.line([(px, ky), (1206, ky)], fill=(255, 255, 255, 75), width=1)
    kpis = [
        ("$0.105", "PER HERO BUNDLE\nimg + wav + 5s clip"),
        ("0.76s", "P95 IMAGE LATENCY\nSana 1.6B Spot H100"),
        ("0.12s", "P95 SPEECH LATENCY\nKokoro-82M batch"),
    ]
    cw = 226
    for i, (num, cap) in enumerate(kpis):
        cx = px + i * cw
        if i > 0:
            d.line([(cx - 18, ky + 22), (cx - 18, ky + 124)], fill=(255, 255, 255, 45), width=1)
        d.text((cx, ky + 24), num, fill=BRASS if i == 0 else WHITE, font=f_num)
        d.multiline_text((cx, ky + 86), cap, fill=MUTED, font=f_sm, spacing=4)
    by = ky + 158
    d.line([(px, by), (1206, by)], fill=(255, 255, 255, 75), width=1)
    d.text((px, by + 18), "IMAGE $0.01666 (blended)   ·   VOICE $0.00144   ·   WARM VIDEO $0.0870", fill=WHITE, font=f_sm)
    add_tag(d, "04 / FINOPS   ·   VERIFIED UNIT COST TELEMETRY")
    p4 = OUT_OV / "bb_04.png"
    ov.save(p4)
    paths["bb_04"] = p4

    # --- Shot 05: Production Proof & Resilience ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for x in range(0, int(W * 0.50)):
        t = 1.0 - (x / (W * 0.50))
        d.line([(x, 0), (x, H)], fill=(12, 14, 18, int(222 * (t ** 0.72))))
    px, py = 58, 128
    d.rounded_rectangle([px - 22, py - 24, 520, 594], radius=12, fill=(10, 13, 18, 175), outline=(214, 179, 112, 70), width=1)
    d.rectangle([px, py, px + 44, py + 2], fill=BRASS)
    d.text((px, py + 14), "05 / PRODUCTION RELIABILITY   ·   AUDIT TRAIL", fill=BRASS, font=f_k)
    d.text((px, py + 44), "Built to Survive\nReal Outages", fill=WHITE, font=f_t2, spacing=4)
    stats = [
        ("274", "Live v1 + v2 assets across\n3 modalities on Spot H100"),
        ("0", "Duplicate assets redrawn\nafter live cancel & resume"),
        ("73%", "Inter-judge agreement\nGemma 3 vs GLM-5.3-Flash"),
        ("404", "Judge deprecation caught\nlive → failover, 0 drift"),
    ]
    sy = py + 144
    for big, desc in stats:
        d.text((px, sy), big, fill=BRASS, font=font(["georgia.ttf"], 32))
        d.multiline_text((px + 108, sy + 2), desc, fill=WHITE, font=f_row, spacing=3)
        sy += 68
    d.line([(px, sy + 4), (496, sy + 4)], fill=(255, 255, 255, 60), width=1)
    d.multiline_text((px, sy + 18), "BENCHMARK TOTAL: $2.8427 USD\n310+ PER-REQUEST TRACES  ·  0 IDLE GPUs", fill=MUTED, font=f_sm, spacing=4)
    p5 = OUT_OV / "bb_05.png"
    ov.save(p5)
    paths["bb_05"] = p5

    # --- Shot 06: Signature Closing Slate ---
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    add_full_veil(d, 190, rgb=(9, 12, 18))
    cx = W // 2
    d.rectangle([cx - 28, 224, cx + 28, 227], fill=BRASS)
    f_big = font(["georgia.ttf"], 58)
    f_tag = font(["arial.ttf"], 20)
    f_foot = font(["arial.ttf"], 13)
    for txt, fnt, y, col in [
        ("THE BOARD BRIEF", f_big, 250, WHITE),
        ("Audited Media. Built for Decisions.", f_tag, 336, BRASS),
        ("MIT Open Source   ·   Carlos Saritama   ·   DataTalks.Club Cohort 2026", f_foot, 412, MUTED),
        ("github.com/cssaritama/generative-media-course", f_foot, 438, (150, 170, 195, 220)),
    ]:
        bbox = d.textbbox((0, 0), txt, font=fnt)
        tw = bbox[2] - bbox[0]
        d.text((cx - tw // 2, y), txt, fill=col, font=fnt)
    p6 = OUT_OV / "bb_06.png"
    ov.save(p6)
    paths["bb_06"] = p6
    return paths


def wav_duration(path: Path) -> float:
    with wave.open(str(path), "rb") as wf:
        return wf.getnframes() / float(wf.getframerate())


def build_ambient_score(total_s: float, out_wav: Path, sr: int = 44100) -> None:
    """Synthesize a calm, copyright-free minimalist D-minor warm harmonic pad."""
    n = int(total_s * sr)
    t = np.linspace(0.0, total_s, n, endpoint=False)
    # Warm slow harmonic bed: D2 (73.42), A2 (110.0), D3 (146.83), E3 (164.81), F3 (174.61)
    freqs = [(73.42, 0.34, 0.05), (110.00, 0.24, 0.07), (146.83, 0.16, 0.04), (164.81, 0.08, 0.06), (220.00, 0.07, 0.09)]
    sig = np.zeros(n, dtype=np.float64)
    for f, amp, lfo_hz in freqs:
        mod = 0.72 + 0.28 * np.sin(2.0 * math.pi * lfo_hz * t)
        sig += amp * mod * (np.sin(2.0 * math.pi * f * t) + 0.22 * np.sin(2.0 * math.pi * (f * 2.002) * t))
    # Gentle breathing envelope & fade in/out
    fade_in = np.clip(t / 2.2, 0.0, 1.0)
    fade_out = np.clip((total_s - t) / 2.8, 0.0, 1.0)
    sig *= fade_in * fade_out
    sig = sig / max(np.max(np.abs(sig)), 1e-6) * 0.14  # restrained executive bed
    pcm = (sig * 32767.0).astype(np.int16)
    stereo = np.column_stack((pcm, pcm)).ravel()
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(stereo.tobytes())


def run_ff(cmd: list[str]) -> None:
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"FFmpeg failed:\n{' '.join(cmd)}\n{res.stderr[-1200:]}")


def main() -> None:
    OUT_SEG.mkdir(parents=True, exist_ok=True)
    ov_paths = make_overlays()
    shot_ids = ["bb_01", "bb_02", "bb_03", "bb_04", "bb_05", "bb_06"]
    pad_lead = 0.55
    pad_tail = 0.95
    xfade_d = 0.70

    # First compute each shot duration from its actual Kokoro WAV duration
    durations: dict[str, float] = {}
    seg_paths: list[Path] = []
    for sid in shot_ids:
        wav_p = OUT_AUDIO / f"{sid}.wav"
        ad = wav_duration(wav_p)
        target_d = max(5.8 if sid != "bb_06" else 5.2, round(ad + pad_lead + pad_tail, 2))
        durations[sid] = target_d

        clip_src = OUT_CLIPS / ("bb_01.mp4" if sid == "bb_06" else f"{sid}.mp4")
        # Measure source clip duration via ffprobe
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(clip_src)],
            capture_output=True, text=True, check=True,
        )
        src_d = float(probe.stdout.strip())
        pts_factor = max(1.0, (target_d + 0.15) / max(src_d, 0.1))

        seg_out = OUT_SEG / f"{sid}_seg.mp4"
        delay_ms = int(pad_lead * 1000)
        # Smooth slow-mo upscale + crisp RGBA overlay fade-in + delayed Kokoro WAV padded to target_d
        vf = (
            f"[0:v]setpts={pts_factor:.4f}*PTS,scale={W}:{H}:force_original_aspect_ratio=increase,"
            f"crop={W}:{H},fps={FPS},format=yuv420p[bg];"
            f"[1:v]format=rgba,fade=t=in:st=0.25:d=0.65:alpha=1[ov];"
            f"[bg][ov]overlay=0:0:shortest=1,trim=duration={target_d:.3f},setpts=PTS-STARTPTS[v]"
        )
        af = (
            f"[2:a]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"adelay={delay_ms}|{delay_ms},apad=whole_dur={target_d:.3f},atrim=duration={target_d:.3f},"
            f"volume=1.18[a]"
        )
        run_ff([
            "ffmpeg", "-y",
            "-i", str(clip_src),
            "-loop", "1", "-t", f"{target_d:.3f}", "-i", str(ov_paths[sid]),
            "-i", str(wav_p),
            "-filter_complex", f"{vf};{af}",
            "-map", "[v]", "-map", "[a]",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
            str(seg_out),
        ])
        seg_paths.append(seg_out)
        print(f"Built segment {sid}: audio={ad:.2f}s -> seg={target_d:.2f}s (slowmo={pts_factor:.2f}x)", flush=True)

    # Concatenate all 6 segments with smooth cross-dissolves
    inputs = []
    for sp in seg_paths:
        inputs += ["-i", str(sp)]

    total_d = sum(durations[s] for s in shot_ids) - xfade_d * (len(shot_ids) - 1)
    ambient_wav = V3_DIR / "ambient_score.wav"
    build_ambient_score(total_d + 0.5, ambient_wav)
    inputs += ["-i", str(ambient_wav)]

    v_chain = []
    a_chain = []
    offset = durations[shot_ids[0]] - xfade_d
    prev_v, prev_a = "[0:v]", "[0:a]"
    for i in range(1, len(shot_ids)):
        nv = f"[v{i}]"
        na = f"[a{i}]"
        v_chain.append(f"{prev_v}[{i}:v]xfade=transition=fade:duration={xfade_d:.2f}:offset={offset:.3f}{nv}")
        a_chain.append(f"{prev_a}[{i}:a]acrossfade=d={xfade_d:.2f}:c1=tri:c2=tri{na}")
        prev_v, prev_a = nv, na
        if i < len(shot_ids) - 1:
            offset += durations[shot_ids[i]] - xfade_d

    score_idx = len(shot_ids)
    mix = f"{prev_a}[{score_idx}:a]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
    filter_complex = ";".join(v_chain + a_chain + [mix])

    run_ff([
        "ffmpeg", "-y",
        *inputs,
        "-filter_complex", filter_complex,
        "-map", prev_v, "-map", "[aout]",
        "-c:v", "libx264", "-preset", "slow", "-crf", "20", "-pix_fmt", "yuv420p",
        "-movflags", "+faststart",
        "-c:a", "aac", "-b:a", "192k", "-ar", "44100",
        str(MASTER_MP4),
    ])

    # Export crisp hero poster frame (Shot 01 plate + Shot 01 overlay)
    p_base = Image.open(PLATES_DIR / "shot_01_penthouse.jpg").convert("RGBA").resize((W, H), Image.Resampling.LANCZOS)
    p_ov = Image.open(ov_paths["bb_01"]).convert("RGBA")
    Image.alpha_composite(p_base, p_ov).convert("RGB").save(POSTER_PNG, optimize=True)

    meta = {
        "film": MASTER_MP4.name,
        "resolution": f"{W}x{H}",
        "fps": FPS,
        "duration_s": round(total_d, 2),
        "bytes": MASTER_MP4.stat().st_size,
        "shot_durations_s": durations,
    }
    (V3_DIR / "film_manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    print("\n=== MASTER FILM COMPLETE ===", flush=True)
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    main()
