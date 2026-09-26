from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.d7_allocation_diagnostic import (
    D7AllocationDiagnosticReport,
    diagnose_d7_allocation,
)
from scripts import diagnose_d7_allocation as allocation_script


def _predictions() -> dict:
    rows: list[dict] = []
    for claim_index in range(64):
        document_indexes = [1, 1, 1, 2, 2, 3, *range(4, 48)]
        for rank, document_index in enumerate(document_indexes, start=1):
            rows.append(
                {
                    "target_claim_id": f"claim-{claim_index}",
                    "doc_id": f"doc-{claim_index}-{document_index}",
                    "start_char": rank * 10,
                    "end_char": rank * 10 + 5,
                    "segment_id": f"segment-{claim_index}-{rank}",
                    "quote_text": "unit text must not enter report",
                }
            )
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.d7_retrieval_predictions",
        "retrieval_run": {
            "schema_version": 1,
            "project_id": "fixture-project",
            "project_state_sha256": "b" * 64,
            "corpus_sha256": "a" * 64,
            "retrieval_mode": "lexical_bm25",
            "embedding_model": None,
            "embedding_dimensions": None,
            "max_targets": 64,
            "target_claim_count": 64,
            "candidates_per_claim": 50,
            "candidate_count": 3200,
            "bm25_k1": 1.2,
            "bm25_b": 0.75,
            "contrary_cue_weight": 1.25,
            "expanded_term_weight": 0.5,
            "semantic_weight": 1.0,
            "min_semantic_similarity": 0.0,
            "trace_id": "fixture-trace",
            "max_budget": 0.0,
            "note": "fixture",
        },
        "disconfirmation_baselines": [
            {
                "name": "fixture-top50",
                "description": "fixture predictions",
                "contrary_evidence": rows,
            }
        ],
    }


def _diagnose(predictions: dict | None = None) -> dict:
    return diagnose_d7_allocation(
        predictions or _predictions(),
        prediction_file_sha256="c" * 64,
    )


def test_allocation_diagnostic_simulates_caps_and_emits_only_aggregates() -> None:
    report = D7AllocationDiagnosticReport.model_validate(_diagnose())

    assert [result.document_cap for result in report.cap_results] == [1, 2, 3, 4, 5]
    cap_one, cap_two, cap_three, cap_four, cap_five = report.cap_results
    assert cap_one.distinct_document_count_histogram == {"5": 64}
    assert cap_one.original_top_five_retained_histogram == {"2": 64}
    assert cap_one.deepest_input_rank_for_filled_claims_histogram == {"8": 64}
    assert cap_two.distinct_document_count_histogram == {"3": 64}
    assert cap_two.original_top_five_retained_histogram == {"4": 64}
    assert cap_two.deepest_input_rank_for_filled_claims_histogram == {"6": 64}
    for result in (cap_three, cap_four, cap_five):
        assert result.distinct_document_count_histogram == {"2": 64}
        assert result.original_top_five_retained_histogram == {"5": 64}
        assert result.deepest_input_rank_for_filled_claims_histogram == {"5": 64}
    assert all(result.claims_filled_to_five == 64 for result in report.cap_results)
    assert all(report.checks.values())

    encoded = json.dumps(report.model_dump(mode="json"), sort_keys=True)
    for forbidden in (
        "target_claim_id",
        "doc_id",
        "segment_id",
        "quote_text",
        "unit text",
        "claim-0",
        "doc-0-1",
    ):
        assert forbidden not in encoded


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("retrieval_mode", "lexical_bm25_document_max", "retrieval_mode"),
        ("target_claim_count", 63, "target_claim_count"),
        ("candidates_per_claim", 49, "candidates_per_claim"),
        ("candidate_count", 3199, "candidate_count"),
        ("max_budget", 0.1, "max_budget"),
    ],
)
def test_allocation_diagnostic_rejects_configuration_drift(
    field: str,
    value: object,
    message: str,
) -> None:
    predictions = _predictions()
    predictions["retrieval_run"][field] = value
    with pytest.raises(ValueError, match=message):
        _diagnose(predictions)


def test_allocation_diagnostic_rejects_duplicate_and_noncontiguous_rows() -> None:
    predictions = _predictions()
    rows = predictions["disconfirmation_baselines"][0]["contrary_evidence"]
    rows[1] = dict(rows[0])
    with pytest.raises(ValueError, match="duplicate candidate"):
        _diagnose(predictions)

    predictions = _predictions()
    rows = predictions["disconfirmation_baselines"][0]["contrary_evidence"]
    rows[50], rows[100] = rows[100], rows[50]
    with pytest.raises(ValueError, match="contiguous"):
        _diagnose(predictions)


def test_allocation_script_is_deterministic_and_refuses_overwrite(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    predictions_path = tmp_path / "predictions.json"
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    predictions_path.write_text(json.dumps(_predictions()), encoding="utf-8")

    assert allocation_script.main([str(predictions_path), str(first)]) == 0
    first_output = json.loads(capsys.readouterr().out)
    assert allocation_script.main([str(predictions_path), str(second)]) == 0
    capsys.readouterr()

    assert first.read_bytes() == second.read_bytes()
    assert first_output["output_sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    written = json.loads(first.read_text(encoding="utf-8"))
    assert written["input_sha256"]["prediction_file"] == hashlib.sha256(
        predictions_path.read_bytes()
    ).hexdigest()
    assert allocation_script.main([str(predictions_path), str(first)]) == 1
    assert "already exists" in json.loads(capsys.readouterr().out)["error"]
