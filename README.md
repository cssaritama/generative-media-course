# Production AI Agents for Generative Media

Production engineering implementations, FinOps unit economics benchmarks, and multimodal agent pipelines for [DataTalks.Club's Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (Cohort 2026).

**Author:** Carlos Saritama  
**Infrastructure:** Nebius AI Cloud (Serverless GPUs & Object Storage) · Nebius Token Factory (OpenAI-compatible LLM Inference)  
**Cost Governance:** $0.00 Out-of-Pocket (Strict ephemeral provisioning & programmatic teardown)

---

## Course Architecture & Deliverables

| Module | Scope | Deliverable | Key Engineering Patterns | Status |
| :--- | :--- | :--- | :--- | :--- |
| **01** | **Serverless GPU Unit Economics** | [Homework 1](cohorts/2026/homework/01-consistent-media-generation-on-serverless-gpus/) | Sana 1.6B (fp16) on L40S spot, latency telemetry, breakeven analysis ($N \ge 14$) | **SUBMITTED** |
| **02** | **Autonomous GPU Tools & Quality Gates** | [Homework 2](cohorts/2026/homework/02-multi-agent-media-workflows/) | PydanticAI ephemeral Endpoints/Jobs (`nebius-serverless`), `ModelRetry` guardrails, LLM-as-a-Judge consistency | **SUBMITTED** |
| **03** | **Batch Scaling & Spot Resilience** | [Homework 3](cohorts/2026/homework/03-batch-media-generation-at-scale/) | 8 parallel Spot H100 Jobs (200 records), interrupt/resume (`0` redrawn), `summary.json` (`$2.1587`) | **COMPLETED** |
| **Capstone** | **Production Multimodal Factory** | [The Board Brief (Standard)](capstone/) | `v3` flagship film (`47.7s` MP4) + `100` PNG + `100` WAV + `10` MP4 + `64` v2 retries, dual-judge (`73%` best-of-2), `0` redrawn (`$3.6394`) | **SUBMITTED** |

---

## Capstone Highlights: *The Board Brief* — Enterprise Multimodal Media Factory

* **Flagship Keynote Film (`v3`, `47.7s`, `$0.7967`)**: Pairs `5` Nebius Spot H100 `Wan2.2-I2V-A14B` motion shots (`$0.6633`) and `6` `Kokoro-82M` narrations (`$0.1334`) with deterministic Python/Pillow vector data overlays (zero hallucinated numbers), synthesized ambient score, and FFmpeg 9.1 master assembly ([`the_board_brief_v3.mp4`](capstone/evidence/board_brief_v3/the_board_brief_v3.mp4)).
* **3-Modality Benchmark + Closed-Loop v2 (`$2.8427`)**: `100` Sana 1.6B keyframes (`$0.00769`/img, `0.789s` `p95`), `100` Kokoro-82M voiceovers (`$0.00144`/wav, `0.119s` `p95`), `10` Wan2.2-I2V-A14B clips (`$0.0870`/clip warm on `vllm/vllm-omni:v0.24.0`, `66.33s` `p95`; `$1.6490` incl. failed `100Gi` attempt), plus `64` v2 closed-loop retries (`$0.2742`, blended **`$0.01666`/accepted img**). Grand total: **`$3.6394 USD`** (`$0.00` out-of-pocket, `0` idle GPUs).
* **Spot Resilience**: Live cancellation of shard `img-s01` after `24` PNGs followed by checkpointed resume of `26` missing IDs with **`regenerated_count = 0`**.
* **Dual-Judge Failover & Honest Gate (`NO-GO`, 5/6 SLOs PASS)**: When `google/gemma-3-27b-it` returned `HTTP 404` on 25 Dec, auditing failed over to `zai-org/GLM-5.3-Flash` across all `100` v1 + `64` v2 PNGs (`73.0%` inter-judge agreement). Best-of-2 reached **`73%` overall / `85%` non-UI** while exposing true diffusion ceilings in `Digital Payments` (`0/10`) and `Financial Analytics` (`0–5/10`).

For architecture, MIT license, flagship film, interactive dashboard (`dashboard.html`), visual `v1 → v2` gallery, and sample bundle (`cmp_029`), see [Capstone README](capstone/README.md).

---

## Module 2 Highlights: Ephemeral GPU Orchestration & Quality Gates

* **Ephemeral Lifecycle (`03-gpu-tools`)**: PydanticAI agent managing Serverless GPU Endpoints (`start_endpoint` → `generate_image` → `stop_endpoint`) with `finally` teardown guarantees (`0` idle GPU cost).
* **Batch Job Economics**: Single-load multi-prompt execution (`MAX_OPTIONS = 4` enforced via `ModelRetry`) on H100 spot (`$2.07/h`), achieving **`$0.0318` / image** across 4 options (`221.23s` total).
* **Multimodal Judge & Gate (`04-judge-loop`)**: Typed Pydantic `Review` verdicts (`zai-org/GLM-5.3-Flash`) achieving **14/15 consistency** against reference labels, paired with deterministic `gate()` enforcement preventing video generation without `PASS`.

For reproducible scripts and empirical answers (Q1–Q6), see [Homework 2 README](cohorts/2026/homework/02-multi-agent-media-workflows/README.md).

---

## Module 1 Highlights: Serverless GPU Benchmark

Empirical latency and unit-cost study on **NVIDIA® L40S spot** (`$0.79/h`) generating 1024×1024 PNG assets (`Efficient-Large-Model/Sana_1600M_1024px_diffusers`):

* **Median Generation Latency**: **3.74 seconds**
* **Projected Unit Cost ($N = 1000$)**: **$0.0009 USD**
* **Breakeven vs Managed APIs (Fal.ai @ $0.0050)**: Cheaper starting at **$N \ge 14$ assets** (>82% cost reduction at scale).

For full methodology and benchmarks, see [Homework 1 README](cohorts/2026/homework/01-consistent-media-generation-on-serverless-gpus/README.md).
