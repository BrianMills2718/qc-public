from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.d7_title_signal_diagnostic import (
    TitleSignalExpectedCorpus,
    diagnose_d7_title_signal,
    write_d7_title_signal_diagnostic,
)
from qc_clean.schemas.domain import AnalyticClaim, ClaimKind, Corpus, Document, ProjectState
from scripts import diagnose_d7_title_signal as diagnostic_script


def _state(project_id: str, *, content_suffix: str = "") -> ProjectState:
    documents = [
        Document(id="d1", name="Alpha_Beta", content="one" + content_suffix),
        Document(id="d2", name="Alpha-Beta-Gamma", content="two" + content_suffix),
        Document(id="d3", name="Delta", content="three" + content_suffix),
        Document(
            id="d4",
            name="-LRB-_Alpha_-RRB-",
            content="four" + content_suffix,
            metadata={"ignored": content_suffix},
        ),
    ]
    claims = [_claim("c1", "Alpha beta changed"), _claim("c2", "Delta only")]
    claims.extend([_claim("c3", "Gamma alpha beta"), _claim("c4", "Nothing relevant")])
    return ProjectState(id=project_id, corpus=Corpus(documents=documents), claims=claims)


def _claim(claim_id: str, text: str) -> AnalyticClaim:
    return AnalyticClaim(
        id=claim_id,
        claim_kind=ClaimKind.SYNTHESIS_FINDING,
        source_stage="fixture",
        claim_text=text,
        origin_object_type="fixture",
        origin_object_id=claim_id,
    )


def _hash_payload(payload) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def _inputs(*, suffix: str = ""):
    left = _state("left-project", content_suffix=suffix)
    right = _state("right-project", content_suffix=suffix)
    states = {
        "left": left.model_dump(mode="json"),
        "right": right.model_dump(mode="json"),
    }
    expected = tuple(
        TitleSignalExpectedCorpus(
            corpus_key=key,
            project_id=state.id,
            project_state_sha256=_hash_payload(state.model_dump(mode="json")),
            document_count=4,
            claim_count=4,
        )
        for key, state in (("left", left), ("right", right))
    )
    return states, expected


def _diagnose(*, suffix: str = ""):
    states, expected = _inputs(suffix=suffix)
    return diagnose_d7_title_signal(
        states,
        input_file_sha256={"left": "a" * 64, "right": "b" * 64},
        expected_corpora=expected,
    )


def test_title_signal_diagnostic_normalizes_and_applies_frozen_gates() -> None:
    report = _diagnose()

    assert report["status"] == "diagnosed"
    assert report["nomination_status"] == "nominated"
    assert report["normalization"]["unicode"] == "NFKC_then_casefold"
    for result in report["corpora"]:
        assert result["document_count"] == 4
        assert result["documents_with_title_terms"] == 4
        assert result["claim_count"] == 4
        assert result["claims_with_matching_documents"]["1"] == {
            "count": 3,
            "rate": 0.75,
        }
        assert result["claims_with_matching_documents"]["2"] == {
            "count": 2,
            "rate": 0.5,
        }
        assert result["claims_with_matching_documents"]["3"] == {
            "count": 1,
            "rate": 0.25,
        }
        assert result["claims_with_contiguous_title_phrase"]["count"] == 2
        assert result["matching_document_count_histogram_at_two_terms"] == {
            "0": 2,
            "2_to_5": 2,
        }
        assert result["median_matching_documents_at_two_terms"] == 2.0
        assert result["maximum_matching_documents_at_two_terms"] == 2
        assert result["nomination_gates"]["coverage_passed"] is True
        assert result["nomination_gates"]["selectivity_passed"] is True
        assert result["nomination_gates"]["nomination_passed"] is True
    assert all(report["checks"].values())


def test_title_signal_statistics_ignore_document_content_and_metadata() -> None:
    original = _diagnose(suffix="original")
    changed = _diagnose(suffix="changed")

    assert original["corpora"] == changed["corpora"]
    assert original["input_sha256"] != changed["input_sha256"]


@pytest.mark.parametrize("mutation", ["project_id", "state_hash", "document_count", "claim_count"])
def test_title_signal_diagnostic_rejects_pinned_input_drift(mutation: str) -> None:
    states, expected = _inputs()
    specs = list(expected)
    first = specs[0]
    if mutation == "project_id":
        states["left"]["id"] = "wrong"
    elif mutation == "state_hash":
        first = TitleSignalExpectedCorpus(**{**first.__dict__, "project_state_sha256": "0" * 64})
    elif mutation == "document_count":
        first = TitleSignalExpectedCorpus(**{**first.__dict__, "document_count": 5})
    else:
        first = TitleSignalExpectedCorpus(**{**first.__dict__, "claim_count": 5})
    specs[0] = first

    with pytest.raises(ValueError, match="mismatch"):
        diagnose_d7_title_signal(
            states,
            input_file_sha256={"left": "a" * 64, "right": "b" * 64},
            expected_corpora=specs,
        )


def test_title_signal_report_contains_no_source_or_unit_values() -> None:
    report = _diagnose()
    serialized = json.dumps(report, sort_keys=True).casefold()

    for prohibited in (
        "alpha_beta",
        "alpha-beta-gamma",
        "alpha beta changed",
        "delta only",
        '"d1"',
        '"c1"',
        "original",
    ):
        assert prohibited not in serialized
    assert "gold" not in report["input_sha256"]
    assert "predictions" not in report["input_sha256"]


def test_title_signal_writer_is_deterministic_and_refuses_overwrite(tmp_path: Path) -> None:
    report = _diagnose()
    first = tmp_path / "first.json"
    second = tmp_path / "second.json"

    first_hash = write_d7_title_signal_diagnostic(report, first)
    second_hash = write_d7_title_signal_diagnostic(report, second)

    assert first_hash == second_hash
    assert first.read_bytes() == second.read_bytes()
    with pytest.raises(ValueError, match="output already exists"):
        write_d7_title_signal_diagnostic(report, first)


def test_title_signal_script_enforces_official_pins_by_default(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    states, _ = _inputs()
    left = tmp_path / "left.json"
    right = tmp_path / "right.json"
    left.write_text(json.dumps(states["left"]), encoding="utf-8")
    right.write_text(json.dumps(states["right"]), encoding="utf-8")

    status = diagnostic_script.main([str(left), str(right), str(tmp_path / "out.json")])

    assert status == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"
    assert "project ID mismatch" in payload["error"]
