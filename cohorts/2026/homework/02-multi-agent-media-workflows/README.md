# Homework 2: Media Agent (ZoomCamp 2026 Edition)

**Student:** Carlos Saritama  
**Course:** [Production AI Agents for Generative Media](https://github.com/DataTalksClub/production-ai-agents-for-media-generation) (DataTalks.Club, Cohort 2026)  
**Infrastructure:** Nebius AI Cloud (`nebius-serverless` Endpoints & Jobs on NVIDIA® H100 spot @ `$2.07/h`, Object Storage `eu-north1`) + Nebius Token Factory (`zai-org/GLM-5.3-Flash`)  
**Total Out-of-Pocket Expense:** **$0.00** (Funded via Nebius promotional balance; zero leftover Endpoints/Jobs)

---

## 1. Official Answers (Questions 1 – 6)

| Question | Prompt | Measured Result | Selected Option |
| :--- | :--- | :--- | :--- |
| **Q1** | *How many tool calls did the agent make?* | `3` (`start_endpoint`, `generate_image`, `stop_endpoint`) | **`3`** |
| **Q2** | *How many images did the Jobs make (`len(options)`)?* | `4` (6-prompt attempt rejected via `ModelRetry`; 4-prompt Job succeeded) | **`4`** |
| **Q3** | *What did one image from the Q2 Job cost, in USD?* | `$0.0318` (`221.23s` @ `$2.07/h` = `$0.1272` / 4) | **`$0.03`** |
| **Q4** | *How many of the 3 images got `PASS`?* | `2` (`02-first-image.png`, `h100_k01_illustration.png`) | **`2`** |
| **Q5** | *How many of the 15 verdicts match the reference?* | `14 / 15` (`02-first-image.png`: 4/5, others: 5/5) | **`15`** |
| **Q6** | *How many reviews are in `card.reviews` after the run?* | `2` (`card.clips = None`) | **`2`** |

---

## 2. Reproducible Execution Scripts

- **`run_hw2_part1.py`**: Runs `03-gpu-tools.ipynb` Sections 1 & 2 live against Nebius Serverless Endpoints (`sana`) and Serverless Jobs (`santa-worker:v0.1.0`), enforces `finally: stop_endpoints()` + `delete_endpoints()` + `cancel_job()`, and downloads generated options from Object Storage.
- **`run_hw2_part2.py`**: Runs `04-judge-loop.ipynb` Sections 2–4 against Nebius Token Factory (`zai-org/GLM-5.3-Flash`), evaluating shorter-brief behavior, 15-call judge consistency, and `Card(max_batches=1)` gating.
- **Sample Output (`leo_keyframe_sample.png`)**:

![Leo's Birthday Card Keyframe](leo_keyframe_sample.png)

*(Note: Previous pre-Dec-7 Homework 2 artifacts — `review_loop.py`, `brief.yaml`, `events.jsonl`, `final_video.mp4` — remain preserved in this folder for reference.)*
