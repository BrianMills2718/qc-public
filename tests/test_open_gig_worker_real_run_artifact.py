"""Integrity and release-boundary checks for the Plan #250 real-run record."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]
ARTIFACT_DIR = (
    REPO_ROOT
    / "docs"
    / "benchmarks"
    / "open_gig_worker_real_run_2026_07_22"
)


def _load(name: str) -> dict:
    return json.loads((ARTIFACT_DIR / name).read_text(encoding="utf-8"))


def test_source_manifest_freezes_attribution_hashes_and_local_only_boundary() -> None:
    manifest = _load("source_manifest.json")
    collection = manifest["collection"]
    selection = manifest["selection"]

    assert manifest["package_type"] == "qualitative_coding.open_corpus_source_manifest"
    assert collection["doi"] == "10.34770/4324-yn77"
    assert collection["license"]["identifier"] == "CC BY 4.0"
    assert collection["published_transcript_count"] == 39
    assert [row["name"] for row in selection["files"]] == [
        "A6.pdf",
        "A21.pdf",
        "UE3.pdf",
    ]
    for row in selection["files"]:
        assert len(row["pdf_sha256"]) == 64
        assert len(row["extracted_text_sha256"]) == 64
        assert row["download_url"].startswith("https://")

    assert manifest["release"] == {
        "classification": "local_only",
        "raw_sources_committed": False,
        "extracted_text_committed": False,
        "source_quotes_committed": False,
    }


def test_run_summary_is_bound_and_preserves_missing_human_evidence() -> None:
    summary = _load("run_summary.json")
    manifest_bytes = (ARTIFACT_DIR / "source_manifest.json").read_bytes()

    assert hashlib.sha256(manifest_bytes).hexdigest() == summary["source_manifest_sha256"]
    assert summary["project"]["pipeline_status"] == "completed"
    assert summary["run"]["phase_count"] == 7
    assert summary["structural_counts"]["documents"] == 3
    assert summary["grounding"]["applications_anchor_verified"] == 22
    assert summary["grounding"]["applications_total"] == 22
    assert summary["claim_ledger"]["verified_source_anchor_count"] == 517
    assert summary["claim_ledger"]["source_anchor_count"] == 517
    assert summary["phase0"]["application_validity_d3"] == "not_available"
    assert summary["phase0"]["disconfirmation_d7"] == "not_available"
    assert summary["human_evidence"] == {
        "manual_annotations_created": False,
        "review_decisions_created": 0,
        "human_gold_created": False,
    }
    assert summary["observability_d10"]["prompt_tokens"] == 176146
    assert summary["observability_d10"]["completion_tokens"] == 26233
    assert summary["observability_d10"]["total_tokens"] == 202379
    assert summary["observability_d10"]["total_cost_usd"] == 0.0965025


def test_committed_real_run_record_contains_no_corpus_or_generated_report() -> None:
    files = sorted(path.name for path in ARTIFACT_DIR.iterdir() if path.is_file())

    assert files == ["run_summary.json", "source_manifest.json"]
    assert not any(path.suffix.lower() in {".pdf", ".txt"} for path in ARTIFACT_DIR.iterdir())

    combined = "\n".join(
        path.read_text(encoding="utf-8")
        for path in ARTIFACT_DIR.iterdir()
        if path.is_file()
    )
    assert '"quote_text"' not in combined
    assert '"messages"' not in combined
    assert "OPENROUTER_API_KEY" not in combined
    assert "/home/brian" not in combined
    assert "/tmp/" not in combined
