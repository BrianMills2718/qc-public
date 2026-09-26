"""Integrity and release-boundary checks for the Plan #254 replay record."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "annomi_d3_multiclass_diagnostics_2026_07_22"
)


def test_annomi_multiclass_summary_records_reproduced_metrics_and_ties() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["new_model_calls"] == 0
    assert summary["exact_anchor_metrics"]["true_positives"] == 346
    assert summary["exact_anchor_metrics"]["f1"] == 0.808411214953271
    assert summary["multiclass_metrics"]["macro_f1"] == 0.7839852247870264
    assert summary["multiclass_metrics"]["balanced_accuracy"] == 0.8016461066588707
    assert summary["gold_tie_metadata"]["modal_tie_unit_count"] == 14
    assert summary["gold_tie_metadata"]["by_group"] == {
        "client_talk_type": 10,
        "main_therapist_behaviour": 4,
    }


def test_annomi_multiclass_record_preserves_local_only_boundary() -> None:
    assert sorted(path.name for path in ARTIFACT_DIR.iterdir()) == [
        "run_summary.json",
    ]
    combined = "\n".join(
        path.read_text(encoding="utf-8") for path in ARTIFACT_DIR.iterdir()
    )
    assert '"quote_text"' not in combined
    assert '"decision_records"' not in combined
    assert "OPENROUTER_API_KEY" not in combined
    assert "/home/brian" not in combined
    assert "/tmp/" not in combined
