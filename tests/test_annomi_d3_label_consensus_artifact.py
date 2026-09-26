"""Integrity and release-boundary checks for the Plan #256 replay record."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "annomi_d3_label_consensus_error_localization_2026_07_22"
)


def test_annomi_label_consensus_summary_accounts_for_errors() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["new_model_calls"] == 0
    assert summary["error_accounting"]["incorrect_unit_count"] == 82
    assert summary["error_accounting"]["unanimous_incorrect_unit_count"] == 15
    unanimous = summary["unanimous_incorrect_confusion_counts"]
    assert sum(sum(row.values()) for row in unanimous.values()) == 15
    assert unanimous["annomi.main_therapist_behaviour.other"] == {
        "annomi.main_therapist_behaviour.reflection": 12
    }


def test_annomi_label_consensus_record_preserves_local_only_boundary() -> None:
    assert sorted(path.name for path in ARTIFACT_DIR.iterdir()) == [
        "run_summary.json",
    ]
    combined = "\n".join(
        path.read_text(encoding="utf-8") for path in ARTIFACT_DIR.iterdir()
    )
    assert '"unit_key"' not in combined
    assert '"quote_text"' not in combined
    assert '"segment_id"' not in combined
    assert "OPENROUTER_API_KEY" not in combined
    assert "/home/brian" not in combined
    assert "/tmp/" not in combined
