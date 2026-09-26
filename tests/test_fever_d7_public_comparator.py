from __future__ import annotations

import hashlib
import json
import unicodedata
import zipfile
from pathlib import Path

import pytest

from qc_clean.core.d7_gold import validate_d7_gold_set_payload
from qc_clean.core.fever_d7_public_comparator import (
    FEVER_PROJECT_ID,
    build_fever_d7_public_comparator,
    write_fever_d7_public_comparator_bundle,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import ProjectState
from scripts import build_fever_d7_public_comparator as build_script


def _is_selected(page_id: str) -> bool:
    return int(hashlib.sha256(page_id.encode()).hexdigest(), 16) % 64 == 0


def _page_id(prefix: str, *, selected: bool) -> str:
    counter = 0
    while True:
        candidate = f"{prefix}_{counter}"
        if _is_selected(candidate) is selected:
            return candidate
        counter += 1


def _fixture_rows() -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    alpha = _page_id("Álpha", selected=True)
    alpha_reference = unicodedata.normalize("NFD", alpha)
    beta = _page_id("Beta", selected=True)
    empty = _page_id("Empty", selected=True)
    outside = _page_id("Outside", selected=False)
    pages = [
        {"id": "", "text": "", "lines": ""},
        {
            "id": alpha,
            "text": "Alpha is present. Beta is absent.",
            "lines": "0\tAlpha is present.\n1\tBeta is absent.",
        },
        {
            "id": beta,
            "text": "Gamma remains.",
            "lines": "0\tGamma remains.\nentity\tauxiliary continuation",
        },
        {"id": empty, "text": "", "lines": "0\t"},
        {"id": outside, "text": "Outside evidence.", "lines": "0\tOutside evidence."},
    ]
    claims = [
        {
            "id": 1,
            "verifiable": "VERIFIABLE",
            "label": "REFUTES",
            "claim": "Everything is present.",
            "evidence": [
                [[10, 100, alpha, 0]],
                [[10, 101, alpha, 1], [10, 102, beta, 0]],
                [[10, 103, outside, 0]],
            ],
        },
        {
            "id": 2,
            "verifiable": "VERIFIABLE",
            "label": "REFUTES",
            "claim": "Outside evidence is absent.",
            "evidence": [[[20, 200, outside, 0]]],
        },
        {
            "id": 3,
            "verifiable": "VERIFIABLE",
            "label": "SUPPORTS",
            "claim": "Alpha is present.",
            "evidence": [[[30, 300, alpha_reference, 0]]],
        },
        {
            "id": 4,
            "verifiable": "NOT VERIFIABLE",
            "label": "NOT ENOUGH INFO",
            "claim": "Unknown claim.",
            "evidence": [[[40, None, None, None]]],
        },
    ]
    return pages, claims


def _write_fixture(
    root: Path,
    *,
    pages: list[dict[str, object]] | None = None,
    claims: list[dict[str, object]] | None = None,
    unsafe_member: bool = False,
) -> tuple[Path, Path, bytes]:
    default_pages, default_claims = _fixture_rows()
    pages = default_pages if pages is None else pages
    claims = default_claims if claims is None else claims
    wiki = root / "wiki.zip"
    license_bytes = b"fixture FEVER license"
    with zipfile.ZipFile(wiki, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("license.html", license_bytes)
        archive.writestr(
            "wiki-pages/wiki-001.jsonl",
            "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in pages),
        )
        if unsafe_member:
            archive.writestr("../unsafe.txt", "unsafe")
    claims_path = root / "dev.jsonl"
    claims_path.write_text(
        "".join(json.dumps(row, separators=(",", ":")) + "\n" for row in claims),
        encoding="utf-8",
    )
    return wiki, claims_path, license_bytes


def _expected_counts(pages: list[dict[str, object]]) -> dict[str, int]:
    selected_rows = [row for row in pages if row["id"] and _is_selected(str(row["id"]))]
    usable = [row for row in selected_rows if any(
        len(record.split("\t")) >= 2
        and record.split("\t")[0].isdigit()
        and bool(record.split("\t")[1])
        for record in str(row["lines"]).splitlines()
    )]
    return {
        "source_page_count": len(pages),
        "empty_page_id_count": sum(not row["id"] for row in pages),
        "unique_page_count": sum(bool(row["id"]) for row in pages),
        "selected_page_count": len(selected_rows),
        "selected_empty_page_count": len(selected_rows) - len(usable),
        "document_count": len(usable),
        "segment_count": 3,
        "document_character_count": sum(len(str(row["text"])) for row in usable),
        "auxiliary_continuation_line_count": 1,
        "development_claim_count": 4,
        "development_refutes_count": 2,
        "eligible_claim_count": 1,
        "complete_evidence_set_count": 2,
        "contrary_evidence_count": 3,
        "unique_source_sentence_count": 3,
    }


def _build_fixture(wiki: Path, claims: Path, license_bytes: bytes, pages=None):
    fixture_pages = _fixture_rows()[0] if pages is None else pages
    return build_fever_d7_public_comparator(
        wiki,
        claims,
        expected_wiki_zip_sha256=hashlib.sha256(wiki.read_bytes()).hexdigest(),
        expected_claims_dev_sha256=hashlib.sha256(claims.read_bytes()).hexdigest(),
        expected_license_sha256=hashlib.sha256(license_bytes).hexdigest(),
        expected_counts=_expected_counts(fixture_pages),
    )


def test_build_fever_comparator_has_stable_shard_state_and_exact_gold(tmp_path: Path) -> None:
    pages, _ = _fixture_rows()
    wiki, claims, license_bytes = _write_fixture(tmp_path, pages=pages)

    bundle = _build_fixture(wiki, claims, license_bytes, pages)
    state = ProjectState.model_validate(bundle.project_state)
    gold = validate_d7_gold_set_payload(bundle.d7_gold)

    assert state.id == FEVER_PROJECT_ID
    assert len(state.corpus.documents) == 2
    assert len(state.segments) == 3
    assert len(state.claims) == 1
    assert state.claims[0].id == "fever-claim-1"
    assert state.claims[0].scope.corpus_level is True
    assert not state.claims[0].scope.doc_ids
    assert not state.claims[0].contrary_anchors
    assert state.config.extra["gold_answers_present_in_state"] is False
    assert all(document.content in {"Alpha is present. Beta is absent.", "Gamma remains."}
               for document in state.corpus.documents)

    assert gold.split == "public_comparator"
    assert gold.prompt_frozen is False
    assert gold.contamination_checked is False
    assert len(gold.contrary_evidence) == 3
    documents = {document.id: document for document in state.corpus.documents}
    segments = {segment.id: segment for segment in state.segments}
    for anchor in gold.contrary_evidence:
        document = documents[anchor.doc_id]
        assert document.content[anchor.start_char : anchor.end_char] == anchor.quote_text
        segment = segments[anchor.segment_id]
        assert (segment.start_char, segment.end_char, segment.text) == (
            anchor.start_char,
            anchor.end_char,
            anchor.quote_text,
        )
    assert bundle.source_manifest["selection"]["complete_evidence_set_count"] == 2


def test_build_fever_comparator_rejects_hash_and_license_drift(tmp_path: Path) -> None:
    wiki, claims, license_bytes = _write_fixture(tmp_path)
    kwargs = {
        "expected_wiki_zip_sha256": hashlib.sha256(wiki.read_bytes()).hexdigest(),
        "expected_claims_dev_sha256": hashlib.sha256(claims.read_bytes()).hexdigest(),
        "expected_license_sha256": hashlib.sha256(license_bytes).hexdigest(),
        "expected_counts": _expected_counts(_fixture_rows()[0]),
    }

    with pytest.raises(ValueError, match="wiki.zip SHA-256 mismatch"):
        build_fever_d7_public_comparator(wiki, claims, **{**kwargs, "expected_wiki_zip_sha256": "0" * 64})
    with pytest.raises(ValueError, match="license.html SHA-256 mismatch"):
        build_fever_d7_public_comparator(wiki, claims, **{**kwargs, "expected_license_sha256": "0" * 64})


def test_build_fever_comparator_rejects_unsafe_archive_member(tmp_path: Path) -> None:
    wiki, claims, license_bytes = _write_fixture(tmp_path, unsafe_member=True)

    with pytest.raises(ValueError, match="Unsafe FEVER ZIP member path"):
        _build_fixture(wiki, claims, license_bytes)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        ("schema", "Unexpected FEVER wiki row"),
        ("duplicate_page", "Duplicate FEVER page ID"),
        ("bad_indexed_line", "malformed indexed sentence line"),
        ("missing_sentence", "selected evidence sentence reference is missing"),
        ("missing_page", "is missing from snapshot"),
    ],
)
def test_build_fever_comparator_rejects_source_and_evidence_drift(
    tmp_path: Path,
    mutation: str,
    message: str,
) -> None:
    pages, claims = _fixture_rows()
    if mutation == "schema":
        pages[1]["extra"] = True
    elif mutation == "duplicate_page":
        pages.append(dict(pages[1]))
    elif mutation == "bad_indexed_line":
        pages[1]["lines"] = "0"
    elif mutation == "missing_sentence":
        first_set = claims[0]["evidence"]
        assert isinstance(first_set, list)
        first_set[0][0][3] = 99
    else:
        first_set = claims[0]["evidence"]
        assert isinstance(first_set, list)
        first_set[0][0][2] = "Missing_page"
    wiki, claims_path, license_bytes = _write_fixture(tmp_path, pages=pages, claims=claims)

    with pytest.raises(ValueError, match=message):
        _build_fixture(wiki, claims_path, license_bytes, pages)


def test_write_fever_bundle_is_reproducible_loadable_and_no_overwrite(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    wiki, claims, license_bytes = _write_fixture(sources)
    bundle = _build_fixture(wiki, claims, license_bytes)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_report = write_fever_d7_public_comparator_bundle(bundle, first)
    second_report = write_fever_d7_public_comparator_bundle(bundle, second)

    assert first_report["files"] == second_report["files"]
    assert first_report["project_state_sha256"] == bundle.d7_gold["project_state_sha256"]
    state = ProjectStore(first / "projects").load(FEVER_PROJECT_ID)
    assert len(state.corpus.documents) == 2
    assert len(state.segments) == 3
    assert len(state.claims) == 1
    with pytest.raises(ValueError, match="output already exists"):
        write_fever_d7_public_comparator_bundle(bundle, first)


def test_build_script_enforces_official_hashes_by_default(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    wiki, claims, _ = _write_fixture(tmp_path)

    status = build_script.main([str(wiki), str(claims), str(tmp_path / "output")])

    assert status == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "error"
    assert "wiki.zip SHA-256 mismatch" in payload["error"]
    assert not (tmp_path / "output").exists()
