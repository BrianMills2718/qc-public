from __future__ import annotations

from pathlib import Path

import pytest

from qc_clean.core.nyc_crz_corpus import (
    ANCHOR_PDF_PAGE_INDEX,
    HEARINGS,
    NycCrzCorpusError,
)
from qc_clean.core.nyc_crz_transcript import (
    CORPUS_RECEIPT_SHA256,
    EXPECTED_TOTAL_ATOMS,
    PrintedLineAtom,
    SourceUnitReceipt,
    _load_bound_corpus_receipt,
    extract_page_atoms,
    validate_accepted_anchor,
)


def _page_text(numbers: tuple[int, ...] = tuple(range(1, 26))) -> str:
    return "\n".join(
        ["Hearing", "August 25, 2022", " 82", "  "]
        + [f"{number} line {number}" for number in numbers]
        + ["LH REPORTING SERVICES, INC. 718-526-7100"]
    )


def _extract(numbers: tuple[int, ...]) -> tuple[PrintedLineAtom, ...]:
    return extract_page_atoms(
        page_text=_page_text(numbers),
        artifact_id=HEARINGS[0].artifact_id,
        source_sha256=HEARINGS[0].sha256,
        pdf_page_index=82,
    )


def test_printed_line_atoms_are_ordered_and_replay_exact_text() -> None:
    atoms = _extract(tuple(range(1, 26)))
    assert len(atoms) == 25
    assert tuple(atom.printed_line_number for atom in atoms) == tuple(range(1, 26))
    assert atoms[0].printed_page_label == "82"
    assert atoms[0].atom_id.endswith("pdf-page-000082:printed-line-01")
    assert PrintedLineAtom.model_validate(atoms[0].model_dump()) == atoms[0]


def test_missing_printed_line_fails_closed() -> None:
    with pytest.raises(NycCrzCorpusError, match="printed_line_missing"):
        _extract(tuple(number for number in range(1, 26) if number != 13))


def test_duplicate_printed_line_fails_closed() -> None:
    with pytest.raises(NycCrzCorpusError, match="printed_line_duplicated"):
        _extract(tuple(range(1, 26)) + (25,))


def test_out_of_order_printed_line_fails_closed() -> None:
    numbers = list(range(1, 26))
    numbers[12], numbers[13] = numbers[13], numbers[12]
    with pytest.raises(NycCrzCorpusError, match="printed_line_out_of_order"):
        _extract(tuple(numbers))


def test_anchor_text_mutation_fails_closed() -> None:
    lines = {
        13: "the EA concedes that some",
        14: "vulnerable populations would incur",
        15: "additional costs, especially those",
        16: "accessing medical appointments.  This",
        17: "is problematic.",
    }
    atoms = tuple(
        PrintedLineAtom(
            schema_version="qc.nyc_crz_printed_line_atom.v1",
            atom_id=(
                f"{HEARINGS[0].artifact_id}:pdf-page-{ANCHOR_PDF_PAGE_INDEX:06d}:"
                f"printed-line-{number:02d}"
            ),
            artifact_id=HEARINGS[0].artifact_id,
            source_sha256=HEARINGS[0].sha256,
            pdf_page_index=ANCHOR_PDF_PAGE_INDEX,
            printed_page_label=str(ANCHOR_PDF_PAGE_INDEX),
            printed_line_number=number,
            exact_text=text,
            exact_text_sha256=__import__("hashlib").sha256(text.encode()).hexdigest(),
            extraction_engine="pypdf",
            extraction_engine_version="test",
        )
        for number, text in lines.items()
    )
    mutated = atoms[2].model_copy(
        update={
            "exact_text": "additional costs, especially somebody",
            "exact_text_sha256": __import__("hashlib").sha256(
                b"additional costs, especially somebody"
            ).hexdigest(),
        }
    )
    with pytest.raises(NycCrzCorpusError, match="accepted_anchor_context_digest"):
        validate_accepted_anchor(atoms[:2] + (mutated,) + atoms[3:])


def test_bound_corpus_receipt_rejects_byte_drift(tmp_path: Path) -> None:
    path = tmp_path / "corpus_receipt.json"
    path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(NycCrzCorpusError, match="corpus_receipt_digest_mismatch"):
        _load_bound_corpus_receipt(path)


def test_durable_source_unit_receipt_is_content_free() -> None:
    path = (
        Path(__file__).resolve().parents[1]
        / "docs"
        / "benchmarks"
        / "nyc_crz_describe_v1_2026_08_14"
        / "source_unit_receipt.json"
    )
    receipt = SourceUnitReceipt.model_validate_json(path.read_bytes())
    assert receipt.corpus_receipt_sha256 == CORPUS_RECEIPT_SHA256
    assert receipt.total_printed_line_atoms == EXPECTED_TOTAL_ATOMS
    assert receipt.failures == ()
    payload = path.read_text(encoding="utf-8")
    assert "exact_text" not in payload
    assert "MR. " not in payload
    assert "MS. " not in payload
