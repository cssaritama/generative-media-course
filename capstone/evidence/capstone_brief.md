# Capstone Brief: Enterprise Multimodal Media Factory

**Track:** Standard (22-point rubric) · **Run ID:** `cap-live-20261221-220833` · **Mode:** `live`  
**Records:** `100` images + `100` voiceovers + `10` videos

## What the Factory Does
Transforms structured enterprise campaign briefs (`campaigns_100.csv`) into governed 3-modality media bundles—keyframe PNG (`Efficient-Large-Model/Sana_1600M_1024px_diffusers`), spoken voiceover WAV (`hexgrad/Kokoro-82M`), and 5-second motion clip MP4 (`Wan-AI/Wan2.2-I2V-A14B-Diffusers`)—using a PydanticAI agent with async GPU job tools, SHA-256 checkpoint resume, and automated multimodal quality gating (`google/gemma-3-27b-it`).

## SLO Evaluation & Decision: **`NO-GO`**

| Metric | Target | Measured | Pass? |
| :--- | :---: | :---: | :---: |
| `image_success_rate` | `>= 0.9` | `0.36` | FAIL |
| `p95_image_time_s` | `<= 15.0s` | `0.789` | PASS |
| `p95_speech_time_s` | `<= 10.0s` | `0.119` | PASS |
| `cost_per_accepted_image_usd` | `<= $0.025` | `0.02153` | PASS |
| `cost_per_video_usd` | `<= $0.35` | `0.087` | PASS |
| `regenerated_on_resume` | `<= 0` | `0` | PASS |

## Cost Breakdown (Per Asset & Modality)
- **Image (`Sana 1.6B`)**: `$0.7687` total (`$0.00769` / asset)
- **Speech (`Kokoro-82M`)**: `$0.1443` total (`$0.00144` / asset)
- **Video (`Wan2.2-I2V`)**: `$1.6490` total (`$0.0870` / asset)
- **Judge (`google/gemma-3-27b-it`)**: `$0.0065` total
- **Total Run Cost**: **`$2.5685` USD**

## Reliability & Interruption Recovery
- Pre-interruption completed IDs: `24`
- Generated on resume: `26`
- **Regenerated (duplicate) count**: **`0`**

## Golden-Set Judge Agreement
- Labeled samples: `0` · Agreement: **`N/A%`**
