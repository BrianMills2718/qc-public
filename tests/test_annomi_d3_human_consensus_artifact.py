"""Integrity and release-boundary checks for the Plan #255 replay record."""

from __future__ import annotations

import json
from pathlib import Path


ARTIFACT_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "annomi_d3_human_consensus_stratification_2026_07_22"
)


def test_annomi_consensus_summary_records_reproduced_strata() -> None:
    summary = json.loads((ARTIFACT_DIR / "run_summary.json").read_text())

    assert summary["new_model_calls"] == 0
    assert summary["prediction_metrics"]["correct_unit_count"] == 346
    assert summary["by_unanimity"]["unanimous"]["unit_count"] == 170
    assert summary["by_unanimity"]["unanimous"]["accuracy"] == 0.9117647058823529
    assert summary["by_unanimity"]["non_unanimous"]["accuracy"] == 0.7403100775193798
    assert summary["by_modal_tie"]["modal_tie"]["unit_count"] == 14
    assert summary["by_modal_tie"]["modal_tie"]["accuracy"] == 0.5


def test_annomi_consensus_record_preserves_local_only_boundary() -> None:
    assert sorted(path.name for path in ARTIFACT_DIR.iterdir()) == [
        "run_summary.json",
    ]
    combined = "\n".join(
        path.read_text(encoding="utf-8") for path in ARTIFACT_DIR.iterdir()
    )
    assert '"unit_key"' not in combined
    assert '"quote_text"' not in combined
    assert '"code_id"' not in combined
    assert "OPENROUTER_API_KEY" not in combined
    assert "/home/brian" not in combined
    assert "/tmp/" not in combined
