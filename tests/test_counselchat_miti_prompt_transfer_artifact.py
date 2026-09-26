"""Integrity checks for the privacy-minimized Plan #259 result."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "counselchat_miti_independent_prompt_transfer_2026_07_22"
)


def test_counselchat_transfer_records_frozen_failure() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["sample"]["dialogue_count"] == 50
    assert summary["sample"]["evaluation_unit_count"] == 465
    assert summary["comparison"]["default"]["overall_correct_count"] == 362
    assert summary["comparison"]["variant"]["overall_correct_count"] == 369
    assert summary["frozen_criteria"]["overall_status"] == "fail"
    assert summary["frozen_criteria"][
        "question_therapist_input_decline_at_most_2"
    ]["status"] == "fail"
    assert summary["runs"]["combined"]["checkpoint_bound_cost_usd"] < 0.5


def test_counselchat_transfer_preserves_local_only_boundary() -> None:
    assert sorted(path.name for path in ARTIFACT_DIR.iterdir()) == [
        "run_summary.json",
    ]
    combined = "\n".join(path.read_text() for path in ARTIFACT_DIR.iterdir())
    for forbidden in (
        '"dialog_ids"',
        '"quote_text"',
        '"segment_id"',
        '"decision_records"',
        "OPENROUTER_API_KEY",
        "/home/brian",
        "/tmp/",
    ):
        assert forbidden not in combined
