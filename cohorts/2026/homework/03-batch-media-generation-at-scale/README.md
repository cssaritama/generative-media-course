# Homework 3: Factory Scale Challenge

**Author:** Carlos Saritama  
**Course:** [Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (DataTalks.Club, Cohort 2026)  
**Infrastructure:** Nebius AI Cloud Serverless Jobs (`gpu-h100-sxm`, `1gpu-16vcpu-200gb`, Spot @ `$2.07/h`, `eu-north1`) · Nebius Object Storage · Nebius Token Factory (`google/gemma-3-27b-it`)  
**Out-of-Pocket Expense:** **$0.00** (Funded via Nebius promotional balance; `0` active Jobs/Endpoints post-run)

---

## 1. Official Answers (Questions 1 – 4)

| Question | Prompt | Measured Result |
| :--- | :--- | :--- |
| **Q1** | *How many minutes elapsed from the first Job submission to the end of your run?* | **`16.28`** (`14.88` min GPU + `1.40` min multimodal judge) |
| **Q2** | *What was the highest number of Spot Jobs running at the same time?* | **`8`** (8 shards of 25 orders matching `compute.instance.preemptible.count = 8`) |
| **Q3** | *What was the estimated cost of the illustration run, including recovery and reviews, in USD?* | **`2.1587`** (`$2.1445` GPU across `1.0360` GPU-hours + `$0.0142` judge tokens) |
| **Q4** | *How many previously saved pictures did the replacement Job draw again?* | **`0`** (`16` completed before interruption `k01`–`k16`; `9` drawn on resume `k17`–`k25`; 100% SHA-256 fingerprint match) |

---

## 2. Execution Architecture & Fault Tolerance

1. **Batch Sharding (`200` orders)**: `orders_200.csv` split into 8 shards of 25 (`g1`–`g8`) executed concurrently on Spot H100s (`docker.io/mnrozhkov/santa-worker:v0.1.0`, `--step text --step illustration`).
2. **Controlled Spot Interruption & Resume**:
   - Shard `g1` (`aijob-e00qrdgsqyrq2cg5g6`) was cancelled mid-run (`CANCELLED`) after persisting 16 valid PNGs (`k01`–`k16`) to Object Storage.
   - SHA-256 fingerprints were snapshotted (`before-resume.json`), and replacement Job `g1-resume` (`aijob-e00wqtkn5qf1j3fme4`) processed only the 9 remaining IDs (`k17`–`k25`).
   - Post-run verification confirmed **`0` regenerated assets** and identical SHA-256 hashes for all pre-interruption PNGs.
3. **Quality Gate & Unit Economics**:
   - All `200 / 200` PNGs passed structural validation (`512×512` PNG with valid `IEND` marker).
   - Automated multimodal review (`google/gemma-3-27b-it`) evaluated all 200 images against the strict brief (`24` `PASS` / `12.0%` pass rate, flagged `below_min_pass_rate` against the `70%` threshold for human/prompt iteration).

---

## 3. Deliverables in This Folder

- [`summary.json`](summary.json): Complete run telemetry, Job IDs, timing, cost breakdown, and interruption recovery proof.
- [`run_hw3.py`](run_hw3.py): Parallel Spot Job orchestrator with mid-run interruption, snapshot, and resume.
- [`finish_hw3_judge.py`](finish_hw3_judge.py): Multimodal judge evaluation and `summary.json` compiler.
- [`nebius_cli_shim.py`](nebius_cli_shim.py): Native Windows SDK adapter for `SpotBatch`.
- [`orders_200.csv`](orders_200.csv): 200-record input batch.
