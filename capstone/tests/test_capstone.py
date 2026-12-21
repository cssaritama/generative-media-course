"""Offline verification suite for the Enterprise Multimodal Media Factory Capstone."""

from pathlib import Path
import json
import sys

CAPSTONE_DIR = Path(__file__).resolve().parents[1]
if str(CAPSTONE_DIR) not in sys.path:
    sys.path.insert(0, str(CAPSTONE_DIR))

from evaluate_capstone import compute_agreement
from run_capstone import run_factory


def test_fake_end_to_end_100_records_with_interrupt_resume(tmp_path):
    import shutil
    rid = "test-e2e-100"
    existing = CAPSTONE_DIR / "runs" / rid
    if existing.exists():
        shutil.rmtree(existing)
    run_dir = run_factory(mode="fake", run_id=rid, interrupt_test=True)
    summary = json.loads((run_dir / "summary.json").read_text(encoding="utf-8"))
    slo = json.loads((run_dir / "slo_report.json").read_text(encoding="utf-8"))

    assert summary["records"] == 100
    assert summary["image_completed"] == 100
    assert summary["speech_completed"] == 96  # 4 scripted RETRY items gated out
    assert summary["video_completed"] == 10
    assert len(summary["completed_before_interruption"]) > 0
    assert len(summary["generated_on_resume"]) > 0
    assert summary["regenerated_count"] == 0
    assert slo["decision"] == "GO"

    # Verify artifacts & executive dashboard exist
    for fname in ("events.jsonl", "tickets.json", "state.json", "capstone_brief.md", "dashboard.html", "readiness.md"):
        assert (run_dir / fname).is_file(), f"Missing {fname}"


def test_golden_set_agreement_math():
    rows = [
        {"human_label": "PASS", "judge_verdict": "PASS"},
        {"human_label": "PASS", "judge_verdict": "PASS"},
        {"human_label": "RETRY", "judge_verdict": "RETRY"},
        {"human_label": "PASS", "judge_verdict": "RETRY"},
    ]
    res = compute_agreement(rows)
    assert res["labeled_count"] == 4
    assert res["agreement_rate"] == 0.75
    assert res["confusion_matrix"]["fn_false_reject"] == 1
    assert res["confusion_matrix"]["fp_false_accept"] == 0
