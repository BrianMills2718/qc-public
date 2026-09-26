from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.d7_error_localization import (
    D7RetrievalErrorLocalizationReport,
    localize_d7_retrieval_errors,
)
from scripts import localize_d7_retrieval_errors as localization_script


def _gold() -> dict:
    return {
        "schema_version": 1,
        "gold_set_id": "fixture-gold",
        "dataset_name": "Fixture",
        "split": "public_comparator",
        "corpus_sha256": "a" * 64,
        "project_state_sha256": "b" * 64,
        "prompt_frozen": False,
        "contamination_checked": False,
        "adjudication": {
            "coder_count": 1,
            "adjudicator": "fixture",
            "protocol": "fixture protocol",
        },
        "contrary_evidence": [
            _anchor("c1", "d1", 0, 5),
            _anchor("c1", "d2", 0, 5),
            _anchor("c2", "d3", 0, 5),
            _anchor("c3", "d4", 0, 5),
        ],
    }


def _predictions() -> dict:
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
            "max_targets": 3,
            "target_claim_count": 3,
            "candidates_per_claim": 2,
            "candidate_count": 4,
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
                "name": "fixture-top2",
                "description": "fixture predictions",
                "contrary_evidence": [
                    _anchor("c1", "d1", 0, 5),
                    _anchor("c1", "d2", 10, 15),
                    _anchor("c2", "d3", 10, 15),
                    _anchor("c3", "d9", 0, 5),
                ],
            }
        ],
    }


def _anchor(target: str, doc: str, start: int, end: int) -> dict:
    return {
        "target_claim_id": target,
        "doc_id": doc,
        "start_char": start,
        "end_char": end,
        "segment_id": None,
        "quote_text": "unit text must not enter report",
    }


def _localize(gold: dict | None = None, predictions: dict | None = None) -> dict:
    return localize_d7_retrieval_errors(
        gold or _gold(),
        predictions or _predictions(),
        gold_file_sha256="c" * 64,
        prediction_file_sha256="d" * 64,
    )


def test_localization_partitions_all_aggregate_universes_and_ranks() -> None:
    report = D7RetrievalErrorLocalizationReport.model_validate(_localize())

    assert report.denominators.model_dump() == {
        "target_claim_count": 3,
        "gold_claim_document_pair_count": 4,
        "gold_anchor_count": 4,
        "prediction_count": 4,
    }
    assert _counts(report.claim_strata) == (1, 1, 1)
    assert _counts(report.gold_claim_document_pair_strata) == (1, 2, 1)
    assert _counts(report.gold_anchor_strata) == (1, 2, 1)
    assert _counts(report.prediction_strata) == (1, 2, 1)
    assert report.rank_diagnostics.model_dump() == {
        "exact_anchor_predictions_by_rank": {"1": 1},
        "first_exact_anchor_hit_claims_by_rank": {"1": 1},
        "first_gold_document_hit_claims_by_rank": {"1": 2},
    }
    assert all(report.checks.values())
    encoded = json.dumps(report.model_dump(mode="json"), sort_keys=True)
    for forbidden in (
        "target_claim_id",
        "doc_id",
        "segment_id",
        "quote_text",
        "unit text",
        '"c1"',
        '"d1"',
    ):
        assert forbidden not in encoded


def test_localization_rejects_duplicate_prediction_exact_key() -> None:
    predictions = _predictions()
    rows = predictions["disconfirmation_baselines"][0]["contrary_evidence"]
    rows.append(dict(rows[0]))
    predictions["retrieval_run"]["candidate_count"] = 5

    with pytest.raises(ValueError, match="Duplicate D7 prediction exact key"):
        _localize(predictions=predictions)


def test_localization_rejects_unknown_target_and_cross_hash_drift() -> None:
    predictions = _predictions()
    predictions["disconfirmation_baselines"][0]["contrary_evidence"][-1][
        "target_claim_id"
    ] = "unknown"
    with pytest.raises(ValueError, match="unknown target claim"):
        _localize(predictions=predictions)

    predictions = _predictions()
    predictions["retrieval_run"]["corpus_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="corpus_sha256 mismatch"):
        _localize(predictions=predictions)

    predictions = _predictions()
    predictions["retrieval_run"]["project_state_sha256"] = "e" * 64
    with pytest.raises(ValueError, match="project_state_sha256 mismatch"):
        _localize(predictions=predictions)


def test_localization_rejects_metadata_count_and_candidate_limit_drift() -> None:
    predictions = _predictions()
    predictions["retrieval_run"]["candidate_count"] = 5
    with pytest.raises(ValueError, match="candidate_count mismatch"):
        _localize(predictions=predictions)

    predictions = _predictions()
    predictions["retrieval_run"]["candidates_per_claim"] = 1
    with pytest.raises(ValueError, match="candidates_per_claim limit exceeded"):
        _localize(predictions=predictions)


def test_localization_script_is_deterministic_and_refuses_overwrite(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    gold_path = tmp_path / "gold.json"
    predictions_path = tmp_path / "predictions.json"
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"
    gold_path.write_text(json.dumps(_gold()), encoding="utf-8")
    predictions_path.write_text(json.dumps(_predictions()), encoding="utf-8")

    first_status = localization_script.main(
        [str(gold_path), str(predictions_path), str(first)]
    )
    first_output = json.loads(capsys.readouterr().out)
    second_status = localization_script.main(
        [str(gold_path), str(predictions_path), str(second)]
    )
    capsys.readouterr()

    assert first_status == second_status == 0
    assert first.read_bytes() == second.read_bytes()
    assert first_output["output_sha256"] == hashlib.sha256(first.read_bytes()).hexdigest()
    written = json.loads(first.read_text(encoding="utf-8"))
    assert written["input_sha256"] == {
        "corpus": "a" * 64,
        "gold_file": hashlib.sha256(gold_path.read_bytes()).hexdigest(),
        "prediction_file": hashlib.sha256(predictions_path.read_bytes()).hexdigest(),
        "project_state": "b" * 64,
    }
    assert localization_script.main(
        [str(gold_path), str(predictions_path), str(first)]
    ) == 1
    assert "already exists" in json.loads(capsys.readouterr().out)["error"]


def _counts(strata) -> tuple[int, int, int]:
    return (
        strata.exact_anchor_hit.count,
        strata.gold_document_only.count,
        strata.no_gold_document.count,
    )
