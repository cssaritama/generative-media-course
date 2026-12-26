# The Board Brief — Enterprise Multimodal Media Factory

**Track:** Standard (22-point rubric) · **Live Runs:** `cap-live-20261221-220833` (v1) + `cap-v2-retry-20261225-205824` (v2 closed-loop) + `board-brief-v3` (flagship film) · **License:** [MIT](LICENSE)  
**Infrastructure:** Nebius AI Cloud (Serverless Spot H100 GPUs & S3-compatible Object Storage) · Nebius Token Factory (`google/gemma-3-27b-it` v1 → failover `zai-org/GLM-5.3-Flash` v2)  
**Combined Live Run Cost (`v1 + v2 + v3`):** **`$3.6394 USD`** (`$2.5685` v1 + `$0.2742` v2 + `$0.7967` v3 film · `$0.00` out-of-pocket, `0` idle GPUs left running)

---

## Flagship Keynote Film (`v3`): *The Board Brief* (47.7s · `1280×720`)

[![The Board Brief v3 — Play Flagship Film](evidence/board_brief_v3/the_board_brief_v3_poster.png)](evidence/board_brief_v3/the_board_brief_v3.mp4)

- **Watch / Download Master MP4:** [`evidence/board_brief_v3/the_board_brief_v3.mp4`](evidence/board_brief_v3/the_board_brief_v3.mp4) (`47.67s`, `24 fps`, `11.2 MB`, `H.264 + AAC`)
- **Interactive Executive Demo (built-in video + FinOps calculator):** [`evidence/dashboard.html`](evidence/dashboard.html)
- **What makes it different:** Solves the exact defect exposed in `v2` (diffusion hallucinates numbers/text in UI & financial screens) by pairing **cinematic Nebius GPU motion & narration** with **100% deterministic Python/Pillow vector overlays** carrying real measured metrics—zero hallucinated numbers, zero brand-logo leaks.
- **Honest Provenance (`$0.7967 USD` on Nebius Spot H100):** `5` motion clips (`Wan-AI/Wan2.2-I2V-A14B-Diffusers` on `vllm/vllm-omni:v0.24.0`, **`$0.6633`**) + `6` executive narration tracks (`hexgrad/Kokoro-82M`, **`$0.1334`**), plus curated concept base plates, synthesized copyright-free D-minor ambient pad (NumPy), and FFmpeg 9.1 assembly. Code: [`board_brief_v3/`](board_brief_v3/) · Manifests: [`media_manifest.json`](evidence/board_brief_v3/media_manifest.json), [`film_manifest.json`](evidence/board_brief_v3/film_manifest.json).

---

Production multimodal pipeline built for [DataTalks.Club's Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (Cohort 2026). It converts 100 structured B2B campaign briefs (`data/campaigns_100.csv`) into governed 3-modality media bundles—keyframe PNG, spoken voiceover WAV, and 5-second motion MP4—enforcing SHA-256 checkpoint resume, automated vision quality gating, `p95` latency and unit-cost telemetry, and an honest SLO release decision.

---

## Problem & Intended Users

- **Who needs the media:** Enterprise B2B marketing, creative operations, and brand-governance teams that produce high-volume multi-sector campaign kits under strict unbranded guidelines (no unintended logos, faces, or unreadable chart text).
- **What each run produces:** `100` 832×480 PNG keyframes, `100` spoken WAV voiceovers, `10` 5-second MP4 hero motion clips, `100` structured vision-judge audits, per-request cost/latency traces (`events.jsonl`), and an automated `GO` / `NO-GO` release brief (`capstone_brief.md`, `dashboard.html`).
- **What it helps them do:** Ship governed campaign assets in minutes at predictable Spot GPU unit economics (`$2.5685` total per live run, `$0.00769`/image, `$0.00144`/audio, `$0.0870`/warm video clip) while automatically blocking off-brand images before expensive video rendering or publication.

---

## Live Run Snapshot (`cap-live-20261221-220833`)

| Modality / Stage | Model (License) | Count | `p50` Latency | `p95` Latency | Total Cost | Unit Cost |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Image** | `Efficient-Large-Model/Sana_1600M_1024px_diffusers` (Apache-2.0) | `100` PNGs | `0.752s` | `0.789s` | `$0.7687` | **`$0.00769`** / img |
| **Judge** | `google/gemma-3-27b-it` (Token Factory) | `100` reviews | — | — | `$0.0065` | `$0.000065` / review |
| **Audio** | `hexgrad/Kokoro-82M` (Apache-2.0) | `100` WAVs | `0.064s` | `0.119s` | `$0.1443` | **`$0.00144`** / wav |
| **Video (warm Endpoint)** | `Wan-AI/Wan2.2-I2V-A14B-Diffusers` (Apache-2.0, `vllm/vllm-omni:v0.24.0`) | `10` MP4s | `64.39s` | `66.33s` | `$0.8696` | **`$0.0870`** / clip |
| **Video (incl. failed 100Gi Job)** | `vid-s01` (`santa-worker:v0.1.0`, `disk=100Gi`) | — | — | — | `$1.6490` | `$0.1649` / clip |
| **Total Run (v1)** | — | **210 assets** | — | — | **`$2.5685`** | — |
| **v2 Closed-Loop Retry** | `Sana 1.6B` + `GLM-5.3-Flash` (64 retried) | `64` PNGs + `64` audits | `0.744s` | `0.764s` | **`$0.2742`** | **`$0.01666`** blended/accepted |
| **Combined (v1 + v2)** | — | **274 assets** | — | — | **`$2.8427`** | — |
| **v3 Flagship Film (*The Board Brief*)** | `Wan2.2` + `Kokoro-82M` + FFmpeg | `5` MP4 + `6` WAV → `1` master | `62.9s` video | `63.3s` video | **`$0.7967`** | `$0.133`/clip + voice |
| **Grand Total (`v1 + v2 + v3`)** | — | **285 live assets + master** | — | — | **`$3.6394`** | — |

> **SLO Decision: `NO-GO` (`5/6 PASS` in both v1 and v2)** — Infrastructure latency, blended unit cost (`$0.01666` vs `≤ $0.025`), and Spot interrupt/resume reliability all passed. The closed-loop v2 retry lifted acceptance from **`36%` (Gemma v1) / `55%` (GLM v1)** to **`63%` replaced (`73%` best-of-2)**, reaching **`85%` (`68/80`) across non-UI sectors**, while honestly holding `NO-GO` due to diffusion limits in `Digital Payments` (`0/10`) and `Financial Analytics` (`0–5/10`). Interactive demo: [`evidence/dashboard.html`](evidence/dashboard.html) · Full scorecards: [`evidence/slo_report.json`](evidence/slo_report.json), [`evidence/summary_v2.json`](evidence/summary_v2.json).

---

## SLO Evaluation

| Check | Target | Measured | Result |
| :--- | :---: | :---: | :---: |
| `image_success_rate` | `>= 0.90` | **`0.36`** | FAIL |
| `p95_image_time_s` | `<= 15.0s` | **`0.789s`** | PASS |
| `p95_speech_time_s` | `<= 10.0s` | **`0.119s`** | PASS |
| `cost_per_accepted_image_usd` | `<= $0.025` | **`$0.02153`** | PASS |
| `cost_per_video_usd` | `<= $0.35` | **`$0.0870`** | PASS |
| `regenerated_on_resume` | `<= 0` | **`0`** | PASS |

---

## Sample Output Bundle (`cmp_029` — Smart Manufacturing)

Judge verdict: **`PASS`** (`problems: []`, `tokens_in: 406`, `tokens_out: 16`) · Image: `0.73s` (`$0.00765`) · Audio: `0.062s` (`$0.00144`) · Video: `66.33s` (`$0.0870`, 832×480 @ 16 fps)

![cmp_029 generated keyframe](evidence/samples/cmp_029.png)

- Keyframe PNG: [`evidence/samples/cmp_029.png`](evidence/samples/cmp_029.png) (303,876 bytes)
- Voiceover WAV: [`evidence/samples/cmp_029.wav`](evidence/samples/cmp_029.wav) (475,244 bytes)
- Motion Clip MP4: [`evidence/samples/cmp_029.mp4`](evidence/samples/cmp_029.mp4) (1,399,646 bytes)

### Visual Proof: Judge-Rejected (`v1`) vs Regenerated (`v2`)

| Case | `v1` Rejected | `v2` Regenerated | Outcome |
| :--- | :---: | :---: | :--- |
| **`cmp_007`** (AI Dev Tools) | ![cmp_007 v1](evidence/samples/cmp_007_rejected.png) | ![cmp_007 v2](evidence/samples/cmp_007_v2.png) | **`RETRY` → `PASS`** — Apple logo eliminated (both Gemma & GLM caught v1; GLM approved v2). |
| **`cmp_005`** (Biotech & Health) | ![cmp_005 v1](evidence/samples/cmp_005_v1.png) | ![cmp_005 v2](evidence/samples/cmp_005_v2.png) | **`RETRY` → `PASS`** — Vases replaced by cylindrical borosilicate lab vials (`0/10` → `8/10` sector). |
| **`cmp_004`** (Cybersecurity) | ![cmp_004 v1](evidence/samples/cmp_004_v1.png) | ![cmp_004 v2](evidence/samples/cmp_004_v2.png) | **`PASS`** — Truss tunnel upgraded to glowing hexagonal shield (`10/10` sector). |
| **`cmp_008`** (Digital Payments) | ![cmp_008 v1](evidence/samples/cmp_008_v1.png) | ![cmp_008 v2](evidence/samples/cmp_008_v2.png) | **`RETRY` → `RETRY`** — Terminal silhouette fixed, keypad symbols still garbled (diffusion limit). |
| **`cmp_002`** (Financial Analytics) | ![cmp_002 v1](evidence/samples/cmp_002_rejected.png) | ![cmp_002 v2](evidence/samples/cmp_002_v2.png) | **`RETRY`** — Faint screen text/numerals persist despite `"zero numbers"` prompt (needs overlay). |

---

## Closed-Loop v2 Retry & Judge-Failover Experiment (`cap-v2-retry-20261225-205824`)

Between **21 and 25 Dec 2026**, Nebius Token Factory retired `google/gemma-3-27b-it` (`HTTP 404`). To maintain strict A/B validity with zero judge drift, the pipeline failed over to **`zai-org/GLM-5.3-Flash`** and scored **all `100` v1 images AND all `64` v2 retried images** (`0` unparseable, `0` active GPUs after completion; [`evidence/summary_v2.json`](evidence/summary_v2.json), [`evidence/judge_v1_glm.json`](evidence/judge_v1_glm.json), [`evidence/judge_v2_glm.json`](evidence/judge_v2_glm.json)).

- **Inter-judge agreement (`100/100` v1 PNGs):** **`73.0%`** (`both_pass=32`, `both_retry=41`, `gemma_only=4`, `glm_only=23` — Gemma 3 was stricter on abstract cues).
- **Lift on the `64` retried items (same judge `GLM-5.3-Flash`):** **`23/64` (`35.9%`) → `31/64` (`48.4%`) = `+12.5 pp`**.
- **Portfolio acceptance (`100` briefs):** `v1` Gemma `36%` / `v1` GLM `55%` → **`63%` replaced (`73%` best-of-2)**; **`85.0%` (`68/80`)** across the 8 non-UI sectors.
- **Incremental v2 cost:** **`$0.2742 USD`** (`$0.2570` Spot H100 `aijob-e00kt0ew44j8pmsw86` + `$0.0172` GLM judge). Blended cost per accepted image dropped to **`$0.01666`** (SLO `≤ $0.025` **PASS**).

---

## Quality Judge Findings (`google/gemma-3-27b-it`)

Zero-retry first-pass audit across all 100 keyframes (`40,910` input + `7,989` output tokens, **`36 PASS / 64 RETRY`**, full outputs in [`evidence/judge_results.json`](evidence/judge_results.json)):

- **Real brand-safety catches:**
  - `cmp_007` (AI Developer Tools): *"The laptop has an Apple logo, which is a forbidden logo."*
  - `cmp_002` (Financial Analytics): *"The chart appears to have readable x-axis labels (numbers). There is a faint line of text visible on the desk surface."*
- **Pass rate by sector (10 campaigns each):**

| Sector | `PASS` | `RETRY` | Pattern Observed |
| :--- | :---: | :---: | :--- |
| Renewable Energy | `10` | `0` | Concrete outdoor scene; zero text/logo drift |
| AI Developer Tools | `7` | `3` | Occasional laptop branding (`cmp_007`) |
| Smart Manufacturing | `6` | `4` | Clean physical hardware (`cmp_029`) |
| Enterprise Sustainability | `5` | `5` | Occasional glare/composition variance |
| Cloud Infrastructure | `4` | `6` | Rack lights / signage drift |
| Autonomous Logistics | `3` | `7` | Harsh lighting or obscured shuttles (`cmp_006`) |
| Biotech & Health | `1` | `9` | Glass vessel geometry mismatch (`cmp_005`) |
| Cybersecurity | `0` | `10` | Too abstract; missing network-shield cues (`cmp_004`) |
| Digital Payments | `0` | `10` | Generic geometric object instead of terminal (`cmp_008`) |
| Financial Analytics | `0` | `10` | Leaked axis numbers / desk text (`cmp_002`) |

> **Engineering takeaway:** Physical subjects hit `60–100%` first-pass approval without retries, whereas abstract security metaphors and text-prone UI subjects fail strict unbranded rules. Moving from `NO-GO` to `GO` requires wiring `judge.fix` into a bounded 1–2 retry loop with sector-specific negative prompts—not relaxing the quality gate.

> **Human golden set:** `data/golden_set_with_judge.csv` contains 15 judge-scored items (`cmp_001`–`cmp_015`) with `human_label` intentionally left blank (zero fabricated labels). Once labeled by a human reviewer, run `python evaluate_capstone.py` to compute exact agreement rate and confusion matrix.

---

## Architecture & Spot Reliability

```mermaid
flowchart LR
    CSV["campaigns_100.csv (100 briefs)"] --> A["PydanticAI Orchestrator (run_capstone.py)"]
    A --> IMG["Spot H100 Shards x2 (Sana 1.6B)"]
    IMG --> S3["S3 Receipts & SHA-256 (before_resume.json)"]
    S3 --> J["Multimodal Judge (google/gemma-3-27b-it)"]
    S3 --> SPC["Spot H100 Batch (Kokoro-82M)"]
    J --> VID["vllm-omni Spot H100 Endpoint (Wan2.2-I2V, 500Gi)"]
    IMG & SPC & VID & J --> OBS["events.jsonl · summary.json · slo_report.json · dashboard.html"]
```

- **Orchestrator vs live execution runners (transparency note):** `run_capstone.py` implements the PydanticAI agent (`dispatch_image_batch`, `dispatch_speech_batch`, `dispatch_video_batch`) with persisted `tickets.json` and `state.json`, verified end-to-end offline via `pytest` (`--mode fake --interrupt-test`). The live Nebius run (`cap-live-20261221-220833`) executed via the companion SDK helpers (`run_capstone_live.py`, `finish_capstone_live.py`, `run_capstone_videos.py`) to handle Windows gRPC TLS certificates, the `64 KiB` `inject_files` cap, and the `500Gi` `vllm-omni` video pivot.
- **Live interrupt & resume proof:** Shard `img-s01` (`aijob-e00hk1rc72k7yz9r94`) was cancelled mid-run after writing `24` PNGs (`cmp_001`–`cmp_024`, snapshotted in [`evidence/before_resume.json`](evidence/before_resume.json)). Resume shard `img-s01-resume` (`aijob-e00d5j7sawc5qqr3v5`) processed strictly the remaining `26` IDs (`cmp_025`–`cmp_050`), achieving **`regenerated_count = 0`**.
- **Per-request observability (`events.jsonl`):** `310` JSONL records covering `image_gen` (`100`), `judge` (`100`, backfilled from `judge_results.json` with exact `tokens_in`/`tokens_out` and token cost; phase timestamp approximate), `speech_gen` (`100`), and `video_gen` (`10`).
- **Video infrastructure pivot (documented failure):** Initial `vid-s01` Job (`aijob-e00pehmz8sype7t8q5`, `disk=100Gi`) failed after `1355.5s` (`$0.7794`). Switching to `vllm/vllm-omni:v0.24.0` on a Spot H100 Endpoint with `disk="500Gi"` and `shm="16Gi"` (`aiendpoint-e00vp6wgwt64k9yp2e`, deleted in `finally`) generated `10/10` MP4s (`64.39s` `p50`). Both costs are reported transparently in [`evidence/summary.json`](evidence/summary.json).
- **Large CSV handling:** Because `nebius_serverless` caps `inject_files` at `64 KiB`, `finish_capstone_live.py` stages shard CSVs on S3 (`/data/...`) and writes outputs via local tempfile before copying to S3 FUSE.
- **Post-run GPU verification:** `0` active Endpoints and `0` non-terminal Jobs verified via Nebius SDK after teardown.

---

## Standard Track Rubric Mapping (22-Point Rubric)

| Criterion | Evidence File(s) |
| :--- | :--- |
| **1. Problem framing** | [`evidence/capstone_brief.md`](evidence/capstone_brief.md), [`slo.yaml`](slo.yaml), [`data/campaigns_100.csv`](data/campaigns_100.csv) |
| **2. System design** | [`run_capstone.py`](run_capstone.py), [`worker_capstone.py`](worker_capstone.py), [`run_capstone_videos.py`](run_capstone_videos.py) |
| **3. Agent orchestration** | PydanticAI orchestrator with 3 async GPU tools + persisted [`evidence/tickets.json`](evidence/tickets.json) & [`evidence/state.json`](evidence/state.json) |
| **4. Image modality (100)** | `100` Sana 1.6B PNGs, `$0.00769`/img, [`evidence/summary.json`](evidence/summary.json), [`evidence/samples/cmp_029.png`](evidence/samples/cmp_029.png) |
| **5. Audio modality (100)** | `100` Kokoro-82M WAVs, `$0.00144`/wav, [`evidence/summary.json`](evidence/summary.json), [`evidence/samples/cmp_029.wav`](evidence/samples/cmp_029.wav) |
| **6. Video modality (10)** | `10` Wan2.2-I2V MP4s, `$0.0870`/clip warm, [`evidence/summary.json`](evidence/summary.json), [`evidence/samples/cmp_029.mp4`](evidence/samples/cmp_029.mp4) |
| **7. Cost & unit economics** | [`evidence/summary.json`](evidence/summary.json) (`$2.5685` total incl. failed attempt), [`evidence/slo_report.json`](evidence/slo_report.json) |
| **8. Reliability & recovery** | [`evidence/before_resume.json`](evidence/before_resume.json), [`evidence/tickets.json`](evidence/tickets.json) (`regenerated_count = 0`) |
| **9. Observability & SLOs** | [`evidence/events.jsonl`](evidence/events.jsonl), [`evidence/judge_results.json`](evidence/judge_results.json), [`evidence/dashboard.html`](evidence/dashboard.html), [`evidence/readiness.md`](evidence/readiness.md) |
| **10. Reproducibility & MIT** | [`LICENSE`](LICENSE), [`requirements.txt`](requirements.txt), [`.env.example`](.env.example), [`tests/test_capstone.py`](tests/test_capstone.py) |
| **11. Presentation / Sharing** | Optional public write-up not yet published (max without social post: `20/22`) |

---

## Reproducibility

1. Install dependencies (Python 3.11+):
   ```bash
   pip install -r requirements.txt
   ```
2. Run offline verification (zero GPU spend):
   ```bash
   python -m pytest tests -v
   python run_capstone.py --mode fake --interrupt-test
   ```
3. Run live on Nebius Serverless AI (copy `.env.example` to `.env` with your own credentials first; never commit `.env`):
   ```bash
   python run_capstone_live.py
   python finish_capstone_live.py
   python run_capstone_videos.py
   ```
4. Score human golden-set labels after filling `human_label` in `data/golden_set_with_judge.csv` (outputs `evidence/eval_report.json`):
   ```bash
   python evaluate_capstone.py
   ```

## License

Released under the [MIT License](LICENSE). All generated models (`Sana 1.6B`, `Kokoro-82M`, `Wan2.2-I2V-A14B`) are Apache-2.0 licensed.
