"""Integrity and release-boundary checks for the Plan #257 experiment record."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "annomi_d3_other_reflection_prompt_experiment_2026_07_22"
)


def test_annomi_prompt_experiment_records_frozen_criteria() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["comparison"]["original"]["correct_unit_count"] == 346
    assert summary["comparison"]["variant"]["correct_unit_count"] == 362
    assert summary["frozen_criteria"]["overall_status"] == "pass"
    assert all(
        criterion["status"] == "pass"
        for name, criterion in summary["frozen_criteria"].items()
        if name != "overall_status"
    )
    completed = summary["live_run_accounting"]["checkpoint_bound"]
    assert completed["successful_call_count"] == 428
    assert completed["failed_call_count"] == 0
    assert completed["observed_cost_usd"] < 0.25


def test_annomi_prompt_experiment_preserves_local_only_boundary() -> None:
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
