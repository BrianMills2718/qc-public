"""Integrity checks for the Plan #258 disjoint-dialogue comparison record."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "annomi_d3_disjoint_dialogue_prompt_confirmation_2026_07_22"
)


def test_disjoint_prompt_summary_records_frozen_pair_and_criteria() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["sample"]["utterance_count"] == 640
    assert summary["sample"]["overlap_with_plan257_dialogues"] == 0
    assert summary["comparison"]["default"]["overall_correct_count"] == 501
    assert summary["comparison"]["variant"]["overall_correct_count"] == 506
    assert summary["frozen_criteria"]["overall_status"] == "pass"
    assert all(
        criterion["status"] == "pass"
        for name, criterion in summary["frozen_criteria"].items()
        if name != "overall_status"
    )
    combined = summary["runs"]["combined"]
    assert combined["successful_call_count"] == 1280
    assert combined["failed_call_count"] == 0
    assert combined["observed_cost_usd"] < combined["budget_usd"]


def test_disjoint_prompt_record_preserves_local_only_boundary() -> None:
    assert sorted(path.name for path in ARTIFACT_DIR.iterdir()) == [
        "run_summary.json",
    ]
    combined = "\n".join(
        path.read_text(encoding="utf-8") for path in ARTIFACT_DIR.iterdir()
    )
    assert '"unit_key"' not in combined
    assert '"quote_text"' not in combined
    assert '"segment_id"' not in combined
    assert '"decision_records"' not in combined
    assert "OPENROUTER_API_KEY" not in combined
    assert "/home/brian" not in combined
    assert "/tmp/" not in combined
