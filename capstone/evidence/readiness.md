# Production Readiness Checklist (`cap-live-20261221-220833`)

| Check | Status | Evidence |
| :--- | :---: | :--- |
| Interruption recovery | **GREEN** | `0` regenerated across simulated/live kill & resume (`tickets.json`, `events.jsonl`) |
| Safety & secret hygiene | **GREEN** | `.env` gitignored; public repo parameterized via env vars |
| Permissions & least privilege | **GREEN** | Dedicated Service Account (`mediagen-sa`) scoped to project |
| Model licences | **GREEN** | Sana 1.6B (Apache-2.0), Kokoro-82M (Apache-2.0), Wan2.2 (Apache-2.0) |
| AI-content disclosure | **GREEN** | Assets tagged in `*_result.json` metadata receipts (`model`, `sha256`, `finished_at`) |
| SLO check | **AMBER** | `slo_report.json` (`NO-GO`) |
