"""Golden-set human-vs-judge evaluation & quality baseline (Module 4.1)."""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def compute_agreement(rows: list[dict[str, str]]) -> dict[str, Any]:
    """Compare human_label (`PASS`/`RETRY`) against judge_verdict (`PASS`/`RETRY`)."""
    labeled = [
        r for r in rows
        if r.get("human_label", "").strip().upper() in {"PASS", "RETRY"}
        and r.get("judge_verdict", "").strip().upper() in {"PASS", "RETRY"}
    ]
    if not labeled:
        return {"labeled_count": 0, "agreement_rate": None, "note": "Awaiting human labels"}

    tp = fp = tn = fn = 0
    for r in labeled:
        h = r["human_label"].strip().upper()
        j = r["judge_verdict"].strip().upper()
        if h == "PASS" and j == "PASS":
            tp += 1
        elif h == "RETRY" and j == "PASS":
            fp += 1  # False acceptance (most costly: lets bad keyframe into video)
        elif h == "RETRY" and j == "RETRY":
            tn += 1
        elif h == "PASS" and j == "RETRY":
            fn += 1  # False rejection (costs extra regeneration)

    total = len(labeled)
    agreement = (tp + tn) / total
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    human_pass_rate = (tp + fn) / total
    judge_pass_rate = (tp + fp) / total

    return {
        "labeled_count": total,
        "agreement_rate": round(agreement, 4),
        "agreement_pct": round(agreement * 100.0, 1),
        "confusion_matrix": {"tp": tp, "fp_false_accept": fp, "tn": tn, "fn_false_reject": fn},
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "human_baseline_pass_rate": round(human_pass_rate, 4),
        "judge_pass_rate": round(judge_pass_rate, 4),
    }


def evaluate_golden_csv(csv_path: Path, out_json: Path | None = None) -> dict[str, Any]:
    with csv_path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    report = compute_agreement(rows)
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


if __name__ == "__main__":
    base = Path(__file__).resolve().parent
    res = evaluate_golden_csv(base / "data" / "golden_set_with_judge.csv", base / "evidence" / "eval_report.json")
    print(json.dumps(res, indent=2))
