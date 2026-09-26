from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.d7_gold import validate_d7_gold_set_payload
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.core.scifact_d7_public_comparator import (
    SCIFACT_PROJECT_ID,
    build_scifact_d7_public_comparator,
    write_scifact_d7_public_comparator_bundle,
)
from qc_clean.schemas.domain import ProjectState
from scripts import build_scifact_d7_public_comparator as build_script


FIXTURE_COUNTS = {
    "document_count": 2,
    "segment_count": 3,
    "development_claim_count": 3,
    "contradiction_claim_count": 2,
    "contradiction_pair_count": 2,
    "contradiction_rationale_count": 2,
    "contrary_evidence_count": 2,
}


def _rows() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    corpus = [
        {
            "doc_id": 10,
            "title": "Fixture alpha",
            "abstract": ["Alpha supports beta.", "However, beta failed."],
            "structured": False,
        },
        {
            "doc_id": 20,
            "title": "Fixture gamma",
            "abstract": ["Gamma was absent."],
            "structured": True,
        },
    ]
    claims = [
        {
            "id": 1,
            "claim": "Beta always succeeds.",
            "evidence": {
                "10": [
                    {"sentences": [1], "label": "CONTRADICT"},
                    {"sentences": [0], "label": "SUPPORT"},
                ]
            },
            "cited_doc_ids": [10],
        },
        {
            "id": 2,
            "claim": "Alpha supports beta.",
            "evidence": {"10": [{"sentences": [0], "label": "SUPPORT"}]},
            "cited_doc_ids": [10],
        },
        {
            "id": 3,
            "claim": "Gamma was present.",
            "evidence": {"20": [{"sentences": [0], "label": "CONTRADICT"}]},
            "cited_doc_ids": [20],
        },
    ]
    return corpus, claims


def _write_jsonl(path: Path, rows: list[dict[str, object]]) -> None:
    path.write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in rows),
        encoding="utf-8",
    )


def _fixture_sources(tmp_path: Path) -> tuple[Path, Path]:
    corpus_rows, claim_rows = _rows()
    corpus = tmp_path / "corpus.jsonl"
    claims = tmp_path / "claims_dev.jsonl"
    _write_jsonl(corpus, corpus_rows)
    _write_jsonl(claims, claim_rows)
    return corpus, claims


def _build_fixture(corpus: Path, claims: Path):
    return build_scifact_d7_public_comparator(
        corpus,
        claims,
        expected_corpus_sha256=hashlib.sha256(corpus.read_bytes()).hexdigest(),
        expected_claims_dev_sha256=hashlib.sha256(claims.read_bytes()).hexdigest(),
        expected_counts=FIXTURE_COUNTS,
    )


def test_build_scifact_comparator_has_stable_state_and_exact_gold(tmp_path: Path) -> None:
    corpus, claims = _fixture_sources(tmp_path)

    bundle = _build_fixture(corpus, claims)
    state = ProjectState.model_validate(bundle.project_state)
    gold = validate_d7_gold_set_payload(bundle.d7_gold)

    assert state.id == SCIFACT_PROJECT_ID
    assert [doc.id for doc in state.corpus.documents] == [
        "scifact-abstract-10",
        "scifact-abstract-20",
    ]
    assert state.corpus.documents[0].content == (
        "Alpha supports beta.\n\nHowever, beta failed."
    )
    assert [segment.id for segment in state.segments] == [
        "scifact-10-sentence-0",
        "scifact-10-sentence-1",
        "scifact-20-sentence-0",
    ]
    assert [claim.id for claim in state.claims] == ["scifact-claim-1", "scifact-claim-3"]
    assert all(claim.scope.corpus_level for claim in state.claims)
    assert all(not claim.scope.doc_ids for claim in state.claims)
    assert all(not claim.contrary_anchors for claim in state.claims)
    assert state.config.extra["gold_answers_present_in_state"] is False

    assert gold.split == "public_comparator"
    assert gold.prompt_frozen is False
    assert gold.contamination_checked is False
    assert gold.adjudication.coder_count == 1
    assert len(gold.contrary_evidence) == 2
    docs = {doc.id: doc for doc in state.corpus.documents}
    segments = {segment.id: segment for segment in state.segments}
    for anchor in gold.contrary_evidence:
        document = docs[anchor.doc_id]
        assert document.content[anchor.start_char : anchor.end_char] == anchor.quote_text
        assert anchor.segment_id is not None
        segment = segments[anchor.segment_id]
        assert (segment.start_char, segment.end_char, segment.text) == (
            anchor.start_char,
            anchor.end_char,
            anchor.quote_text,
        )
    assert bundle.source_manifest["selection"] == {
        "rule": "all public-development claims with at least one CONTRADICT rationale",
        **FIXTURE_COUNTS,
    }


def test_build_scifact_comparator_rejects_source_hash_drift(tmp_path: Path) -> None:
    corpus, claims = _fixture_sources(tmp_path)

    with pytest.raises(ValueError, match="corpus.jsonl SHA-256 mismatch"):
        build_scifact_d7_public_comparator(
            corpus,
            claims,
            expected_corpus_sha256="0" * 64,
            expected_claims_dev_sha256=hashlib.sha256(claims.read_bytes()).hexdigest(),
            expected_counts=FIXTURE_COUNTS,
        )


def test_build_scifact_comparator_tolerates_duplicate_auxiliary_citations(
    tmp_path: Path,
) -> None:
    corpus, claims = _fixture_sources(tmp_path)
    _, claim_rows = _rows()
    claim_rows[1]["cited_doc_ids"] = [10, 10]
    _write_jsonl(claims, claim_rows)

    bundle = _build_fixture(corpus, claims)

    assert len(bundle.project_state["claims"]) == 2
    assert len(bundle.d7_gold["contrary_evidence"]) == 2


def test_build_scifact_comparator_rejects_schema_and_frozen_count_drift(
    tmp_path: Path,
) -> None:
    corpus, claims = _fixture_sources(tmp_path)
    corpus_rows, _ = _rows()
    corpus_rows[0]["unexpected"] = True
    _write_jsonl(corpus, corpus_rows)

    with pytest.raises(ValueError, match="Unexpected SciFact corpus row 1 schema"):
        _build_fixture(corpus, claims)

    corpus_rows[0].pop("unexpected")
    _write_jsonl(corpus, corpus_rows)
    wrong_counts = {**FIXTURE_COUNTS, "segment_count": 4}
    with pytest.raises(ValueError, match="segment_count: expected 4, found 3"):
        build_scifact_d7_public_comparator(
            corpus,
            claims,
            expected_corpus_sha256=hashlib.sha256(corpus.read_bytes()).hexdigest(),
            expected_claims_dev_sha256=hashlib.sha256(claims.read_bytes()).hexdigest(),
            expected_counts=wrong_counts,
        )


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("bad_label", "unsupported evidence label"),
        ("bad_sentence", "evidence sentence reference is out of range"),
        ("missing_document", "evidence doc_id 999 is missing"),
        ("duplicate_anchor", "Duplicate SciFact contradiction sentence reference"),
    ],
)
def test_build_scifact_comparator_rejects_invalid_evidence(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    corpus, claims = _fixture_sources(tmp_path)
    _, claim_rows = _rows()
    first_evidence = claim_rows[0]["evidence"]
    assert isinstance(first_evidence, dict)
    first_rationales = first_evidence["10"]
    assert isinstance(first_rationales, list)
    if mutation == "bad_label":
        first_rationales[0]["label"] = "REFUTES"
    elif mutation == "bad_sentence":
        first_rationales[0]["sentences"] = [99]
    elif mutation == "missing_document":
        first_evidence["999"] = first_evidence.pop("10")
        claim_rows[0]["cited_doc_ids"] = [999]
    else:
        first_rationales.insert(1, {"sentences": [1], "label": "CONTRADICT"})
    _write_jsonl(claims, claim_rows)

    with pytest.raises(ValueError, match=message):
        _build_fixture(corpus, claims)


def test_write_scifact_bundle_is_reproducible_loadable_and_no_overwrite(
    tmp_path: Path,
) -> None:
    corpus, claims = _fixture_sources(tmp_path)
    bundle = _build_fixture(corpus, claims)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_report = write_scifact_d7_public_comparator_bundle(bundle, first)
    second_report = write_scifact_d7_public_comparator_bundle(bundle, second)

    assert first_report["files"] == second_report["files"]
    assert first_report["project_state_sha256"] == bundle.d7_gold["project_state_sha256"]
    assert first_report["corpus_sha256"] == bundle.d7_gold["corpus_sha256"]
    state = ProjectStore(first / "projects").load(SCIFACT_PROJECT_ID)
    assert len(state.corpus.documents) == 2
    assert len(state.segments) == 3
    assert len(state.claims) == 2
    with pytest.raises(ValueError, match="output already exists"):
        write_scifact_d7_public_comparator_bundle(bundle, first)


def test_build_script_enforces_official_hashes_by_default(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    corpus, claims = _fixture_sources(tmp_path)

    status = build_script.main([str(corpus), str(claims), str(tmp_path / "output")])

    assert status == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"
    assert "corpus.jsonl SHA-256 mismatch" in payload["error"]
    assert not (tmp_path / "output").exists()
