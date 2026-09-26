"""Lossless printed-line units for the frozen NYC CRZ hearing corpus.

Speaker turns are deliberately out of scope here.  The transcripts contain
unlabelled speech and heterogeneous labels, so this module stops at the source
structure that can be reproduced without semantic inference.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Literal

import pypdf
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pypdf import PdfReader

from qc_clean.core.nyc_crz_corpus import (
    ANCHOR_CONTEXT_SHA256,
    ANCHOR_PDF_PAGE_INDEX,
    ANCHOR_PRINTED_LINE_END,
    ANCHOR_PRINTED_LINE_START,
    CorpusReceipt,
    HEARINGS,
    NycCrzCorpusError,
    verify_hearing,
)

CORPUS_RECEIPT_SHA256 = (
    "20c38830ebaf5353442211c9eb91c4211b0f2ae0118a7848cacf2300cb7344e0"
)
EXPECTED_TOTAL_ATOMS = 54_475
_PRINTED_LINE = re.compile(r"^\s*(\d{1,2})\s+(.*?)\s*$")


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _canonical_sha(value: object) -> str:
    return _sha256_bytes(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PrintedLineAtom(_StrictModel):
    """One exact court-reporter printed line with durable source lineage."""

    schema_version: Literal["qc.nyc_crz_printed_line_atom.v1"]
    atom_id: str = Field(
        pattern=r"^hearing_2022_08_[0-9]{2}:pdf-page-[0-9]{6}:printed-line-[0-9]{2}$"
    )
    artifact_id: str = Field(pattern=r"^hearing_2022_08_[0-9]{2}$")
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pdf_page_index: int = Field(ge=1)
    printed_page_label: str | None = Field(default=None, pattern=r"^[0-9]+$")
    printed_line_number: int = Field(ge=1, le=25)
    exact_text: str
    exact_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    extraction_engine: Literal["pypdf"]
    extraction_engine_version: str = Field(min_length=1)

    @model_validator(mode="after")
    def _lineage_replays(self) -> "PrintedLineAtom":
        expected_id = (
            f"{self.artifact_id}:pdf-page-{self.pdf_page_index:06d}:"
            f"printed-line-{self.printed_line_number:02d}"
        )
        if self.atom_id != expected_id:
            raise ValueError("nyc_crz_atom_id_mismatch")
        if _sha256_text(self.exact_text) != self.exact_text_sha256:
            raise ValueError("nyc_crz_atom_text_digest_mismatch")
        return self

    def content_free_manifest_entry(self) -> dict[str, object]:
        """Identity entry for corpus verification hashes.

        Excludes `exact_text` (content, hashed separately as `exact_text_sha256`)
        and `extraction_engine_version` (tool provenance, not content). A
        library patch/minor upgrade must not invalidate a frozen corpus's
        content-identity hash when the extracted text is byte-identical --
        observed 2026-09-24: re-running against pypdf 6.13.3 reproduced all
        8,975 printed-line atoms and all 358 labelled pages for
        hearing_2022_08_25 exactly, but `atom_manifest_sha256` still failed
        because the previous scheme baked the extracting pypdf version string
        into the identity hash. `extraction_engine_version` remains a real
        field on every atom for observability; it just isn't part of what
        "same content" means.
        """
        return self.model_dump(
            mode="json", exclude={"exact_text", "extraction_engine_version"}
        )


class DocumentSourceUnitReceipt(_StrictModel):
    artifact_id: str = Field(pattern=r"^hearing_2022_08_[0-9]{2}$")
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pages: int = Field(gt=0)
    printed_line_atoms: int = Field(gt=0)
    pages_with_printed_label: int = Field(ge=0)
    atom_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _count_is_complete(self) -> "DocumentSourceUnitReceipt":
        if self.printed_line_atoms != self.pages * 25:
            raise ValueError("nyc_crz_document_atom_count_mismatch")
        return self


class SourceUnitReceipt(_StrictModel):
    schema_version: Literal["qc.nyc_crz_source_unit_receipt.v1"]
    corpus_id: Literal["NYC-CRZ-MVP-v1-six-hearing-corpus"]
    corpus_receipt_sha256: Literal[CORPUS_RECEIPT_SHA256]
    extraction_engine: Literal["pypdf"]
    extraction_engine_version: str = Field(min_length=1)
    documents: tuple[DocumentSourceUnitReceipt, ...] = Field(
        min_length=6, max_length=6
    )
    document_count: Literal[6]
    total_pages: Literal[2_179]
    total_printed_line_atoms: Literal[EXPECTED_TOTAL_ATOMS]
    atom_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    accepted_anchor_context_sha256: Literal[ANCHOR_CONTEXT_SHA256]
    page_line_validation: Literal["exactly_1_through_25_on_every_page"]
    turn_derivation: Literal[
        "deferred_unlabelled_and_heterogeneous_speaker_boundaries"
    ]
    failures: tuple[str, ...] = Field(max_length=0)
    source_text_persisted: Literal[False]
    speaker_identity_persisted: Literal[False]

    @model_validator(mode="after")
    def _denominator_is_exact(self) -> "SourceUnitReceipt":
        expected = tuple(
            (spec.artifact_id, spec.sha256, spec.pages, spec.pages * 25)
            for spec in HEARINGS
        )
        observed = tuple(
            (doc.artifact_id, doc.source_sha256, doc.pages, doc.printed_line_atoms)
            for doc in self.documents
        )
        if observed != expected:
            raise ValueError("nyc_crz_source_unit_document_set_mismatch")
        if sum(doc.pages for doc in self.documents) != self.total_pages:
            raise ValueError("nyc_crz_source_unit_page_total_mismatch")
        if (
            sum(doc.printed_line_atoms for doc in self.documents)
            != self.total_printed_line_atoms
        ):
            raise ValueError("nyc_crz_source_unit_atom_total_mismatch")
        return self


def _printed_page_label(page_text: str, first_body_offset: int) -> str | None:
    candidates = tuple(
        line.strip()
        for line in page_text.splitlines()[:first_body_offset]
        if line.strip().isdigit()
    )
    if len(candidates) > 1:
        raise NycCrzCorpusError("printed_page_label_ambiguous")
    return candidates[0] if candidates else None


def extract_page_atoms(
    *,
    page_text: str,
    artifact_id: str,
    source_sha256: str,
    pdf_page_index: int,
) -> tuple[PrintedLineAtom, ...]:
    """Extract exactly 25 ordered printed-line atoms or fail closed."""

    parsed: list[tuple[int, str, int]] = []
    for offset, raw_line in enumerate(page_text.splitlines()):
        match = _PRINTED_LINE.match(raw_line)
        if not match:
            continue
        number = int(match.group(1))
        if 1 <= number <= 25:
            parsed.append((number, match.group(2), offset))
    numbers = tuple(number for number, _, _ in parsed)
    expected = tuple(range(1, 26))
    if len(numbers) != len(set(numbers)):
        raise NycCrzCorpusError(
            f"printed_line_duplicated:{artifact_id}:pdf-page-{pdf_page_index}"
        )
    if set(numbers) != set(expected):
        raise NycCrzCorpusError(
            f"printed_line_missing:{artifact_id}:pdf-page-{pdf_page_index}"
        )
    if numbers != expected:
        raise NycCrzCorpusError(
            f"printed_line_out_of_order:{artifact_id}:pdf-page-{pdf_page_index}"
        )
    label = _printed_page_label(page_text, parsed[0][2])
    return tuple(
        PrintedLineAtom(
            schema_version="qc.nyc_crz_printed_line_atom.v1",
            atom_id=(
                f"{artifact_id}:pdf-page-{pdf_page_index:06d}:"
                f"printed-line-{number:02d}"
            ),
            artifact_id=artifact_id,
            source_sha256=source_sha256,
            pdf_page_index=pdf_page_index,
            printed_page_label=label,
            printed_line_number=number,
            exact_text=text,
            exact_text_sha256=_sha256_text(text),
            extraction_engine="pypdf",
            extraction_engine_version=pypdf.__version__,
        )
        for number, text, _ in parsed
    )


def validate_accepted_anchor(atoms: tuple[PrintedLineAtom, ...]) -> None:
    selected = tuple(
        atom
        for atom in atoms
        if atom.artifact_id == HEARINGS[0].artifact_id
        and atom.pdf_page_index == ANCHOR_PDF_PAGE_INDEX
        and ANCHOR_PRINTED_LINE_START
        <= atom.printed_line_number
        <= ANCHOR_PRINTED_LINE_END
    )
    expected_lines = tuple(
        range(ANCHOR_PRINTED_LINE_START, ANCHOR_PRINTED_LINE_END + 1)
    )
    if tuple(atom.printed_line_number for atom in selected) != expected_lines:
        raise NycCrzCorpusError("accepted_anchor_atom_set_mismatch")
    context = " ".join(atom.exact_text for atom in selected)
    if _sha256_text(context) != ANCHOR_CONTEXT_SHA256:
        raise NycCrzCorpusError("accepted_anchor_context_digest_mismatch")


def _load_bound_corpus_receipt(path: Path) -> CorpusReceipt:
    blob = path.read_bytes()
    if _sha256_bytes(blob) != CORPUS_RECEIPT_SHA256:
        raise NycCrzCorpusError("corpus_receipt_digest_mismatch")
    try:
        receipt = CorpusReceipt.model_validate_json(blob)
    except ValueError as exc:
        raise NycCrzCorpusError("corpus_receipt_invalid") from exc
    # extraction_engine_version is retained on the receipt for observability
    # (which pypdf release verified the PDFs at receipt-creation time), but is
    # not gated here: a pypdf upgrade must not invalidate a frozen corpus by
    # itself when the actual extracted content still verifies byte-for-byte.
    # The per-atom content hashes (atom_manifest_sha256, atom_set_sha256) and
    # the accepted-anchor context digest below are the real content-identity
    # checks; this field used to duplicate that as a strictly stronger,
    # false-positive-prone proxy -- observed 2026-09-24, re-verifying this
    # exact corpus against pypdf 6.13.3 reproduced every atom and page label
    # exactly while still failing this unrelated version-string gate.
    return receipt


def build_source_units(
    cache_dir: Path, *, corpus_receipt_path: Path
) -> tuple[tuple[PrintedLineAtom, ...], SourceUnitReceipt]:
    """Replay the exact corpus into line atoms and a content-free receipt."""

    corpus_receipt = _load_bound_corpus_receipt(corpus_receipt_path)
    all_atoms: list[PrintedLineAtom] = []
    document_receipts: list[DocumentSourceUnitReceipt] = []
    for spec in HEARINGS:
        path = cache_dir / spec.filename
        verified = verify_hearing(path, spec)
        reader = PdfReader(path)
        document_atoms: list[PrintedLineAtom] = []
        for page_index, page in enumerate(reader.pages, start=1):
            try:
                page_text = page.extract_text()
            except Exception as exc:
                raise NycCrzCorpusError(
                    f"page_text_extraction_failed:{spec.artifact_id}:{page_index}"
                ) from exc
            if not page_text:
                raise NycCrzCorpusError(
                    f"page_text_missing:{spec.artifact_id}:{page_index}"
                )
            document_atoms.extend(
                extract_page_atoms(
                    page_text=page_text,
                    artifact_id=spec.artifact_id,
                    source_sha256=verified.sha256,
                    pdf_page_index=page_index,
                )
            )
        expected_count = spec.pages * 25
        if len(document_atoms) != expected_count:
            raise NycCrzCorpusError(f"document_atom_count_mismatch:{spec.artifact_id}")
        manifest = tuple(atom.content_free_manifest_entry() for atom in document_atoms)
        document_receipts.append(
            DocumentSourceUnitReceipt(
                artifact_id=spec.artifact_id,
                source_sha256=verified.sha256,
                pages=spec.pages,
                printed_line_atoms=len(document_atoms),
                pages_with_printed_label=len(
                    {atom.pdf_page_index for atom in document_atoms if atom.printed_page_label}
                ),
                atom_manifest_sha256=_canonical_sha(manifest),
            )
        )
        all_atoms.extend(document_atoms)
    atoms = tuple(all_atoms)
    if len(atoms) != EXPECTED_TOTAL_ATOMS:
        raise NycCrzCorpusError("corpus_atom_count_mismatch")
    if len({atom.atom_id for atom in atoms}) != len(atoms):
        raise NycCrzCorpusError("corpus_atom_id_duplicated")
    validate_accepted_anchor(atoms)
    manifest = tuple(atom.content_free_manifest_entry() for atom in atoms)
    receipt = SourceUnitReceipt(
        schema_version="qc.nyc_crz_source_unit_receipt.v1",
        corpus_id=corpus_receipt.corpus_id,
        corpus_receipt_sha256=CORPUS_RECEIPT_SHA256,
        extraction_engine="pypdf",
        extraction_engine_version=pypdf.__version__,
        documents=tuple(document_receipts),
        document_count=6,
        total_pages=corpus_receipt.total_pages,
        total_printed_line_atoms=len(atoms),
        atom_set_sha256=_canonical_sha(manifest),
        accepted_anchor_context_sha256=ANCHOR_CONTEXT_SHA256,
        page_line_validation="exactly_1_through_25_on_every_page",
        turn_derivation="deferred_unlabelled_and_heterogeneous_speaker_boundaries",
        failures=(),
        source_text_persisted=False,
        speaker_identity_persisted=False,
    )
    return atoms, receipt


def write_source_unit_receipt(receipt: SourceUnitReceipt, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        receipt.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    )
    output_path.write_text(payload + "\n", encoding="utf-8")
