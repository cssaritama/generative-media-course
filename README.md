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
| **Capstone** | **Production Multimodal Factory** | *In Preparation* | 100-record multimodal pipeline, human-vs-judge evals, `p95` observability & SLOs | **Planned** |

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
