"""Prespecified all-hearing semantic canary for NYC CRZ qualitative description.

The canary is intentionally narrower than a complete Describe analysis.  It asks
one deductive question of every frozen transcript page, then uses the native QC
evidence selector to bind each positive decision to exact printed-line atoms.
Source text and checkpoints are runtime-only; the durable receipt contains only
identities, counts, hashes, locators, execution metadata, and claim limits.
"""

from __future__ import annotations

import hashlib
import gc
import json
import math
import subprocess
import sys
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
import pypdf
from pypdf import PdfReader

from qc_clean.core.narrow_evidence import (
    NarrowEvidenceResult,
    NarrowEvidenceTarget,
    build_narrow_evidence_prompt,
    run_narrow_evidence_async,
)
from qc_clean.core.nyc_crz_corpus import (
    ANCHOR_PDF_PAGE_INDEX,
    ANCHOR_PRINTED_LINE_END,
    ANCHOR_PRINTED_LINE_START,
    ANCHOR_SELECTED_TEXT_SHA256,
    HEARINGS,
    NycCrzCorpusError,
    verify_hearing,
)
from qc_clean.core.nyc_crz_transcript import (
    PrintedLineAtom,
    SourceUnitReceipt,
    extract_page_atoms,
)
from qc_clean.core.thematic_coverage import (
    ApplicationSelector,
    PrimaryCodingUnit,
    ThematicCoverageResult,
    build_thematic_coverage_prompt,
    run_frozen_codebook_application_async,
)
from qc_clean.schemas.analysis_schemas import ThematicCoverageDecision
from qc_clean.schemas.domain import Code, Codebook, Provenance

MEDICAL_ACCESS_CODE_ID = "MEDICAL_ACCESS_COST_OR_BURDEN"
EXPECTED_PAGE_UNITS = 2_179
EXPECTED_PRINTED_LINE_ATOMS = 54_475
DEFAULT_BATCH_SIZE = 24
DEFAULT_MAX_PROMPT_CHARS = 35_000
DEFAULT_MAX_APPLICATION_CALLS = 91
SOURCE_UNIT_RECEIPT_SHA256 = (
    "84efec14c683362a3bfcc3d2d96bcb1f8f9d946da3f1acb364674fac4db41c54"
)
CANARY_NONCLAIMS = (
    "No population prevalence or representativeness claim.",
    "No causal effect or policy-effect claim.",
    "No claim that absence of this code means absence of medical-access concerns.",
    "No full qualitative Describe result or policy recommendation.",
    "Model-generated decisions remain candidates until human review.",
)
_PROHIBITED_CLAIM_PATTERNS = (
    "population prevalence",
    "representative of",
    "most new yorkers",
    "new yorkers generally",
    "caused by congestion pricing",
    "causal effect",
)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def _canonical_sha(value: object) -> str:
    return _sha256_bytes(_canonical_bytes(value))


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class MedicalAccessCodeProtocol(_StrictModel):
    code_id: Literal[MEDICAL_ACCESS_CODE_ID]
    name: Literal["Medical-access cost or burden"]
    definition: str = Field(min_length=1)
    inclusion: tuple[str, ...] = Field(min_length=1)
    exclusion: tuple[str, ...] = Field(min_length=1)


class MedicalAccessProtocol(_StrictModel):
    schema_version: Literal["qc.nyc_crz_medical_access_protocol.v1"]
    protocol_id: Literal["NYC-CRZ-MVP-v1-medical-access-canary"]
    analytic_profile: Literal["deductive_qualitative_content_analysis"]
    unit_of_analysis: Literal["one complete court-reporter PDF page"]
    denominator: Literal["all 2,179 pages in all six frozen hearings"]
    codebook_created_at: Literal["2026-08-14T00:00:00Z"]
    code: MedicalAccessCodeProtocol
    nonclaims: tuple[str, ...] = Field(min_length=1)
    protocol_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _identity_replays(self) -> "MedicalAccessProtocol":
        payload = self.model_dump(mode="json", exclude={"protocol_sha256"})
        if _canonical_sha(payload) != self.protocol_sha256:
            raise ValueError("nyc_crz_medical_access_protocol_digest_mismatch")
        if self.nonclaims != CANARY_NONCLAIMS:
            raise ValueError("nyc_crz_medical_access_protocol_nonclaims_mismatch")
        return self

    def codebook(self) -> Codebook:
        return Codebook(
            version=1,
            methodology="qualitative_content_analysis",
            created_by=Provenance.HUMAN,
            created_at=self.codebook_created_at,
            codes=[
                Code(
                    id=self.code.code_id,
                    name=self.code.name,
                    description=self.code.definition,
                    definition=(
                        self.code.definition
                        + " Include: "
                        + " ".join(self.code.inclusion)
                        + " Exclude: "
                        + " ".join(self.code.exclusion)
                    ),
                    provenance=Provenance.HUMAN,
                    version=1,
                )
            ],
        )


@dataclass(frozen=True, slots=True)
class PrintedLineLocator:
    atom_id: str
    artifact_id: str
    source_sha256: str
    pdf_page_index: int
    printed_page_label: str | None
    printed_line_number: int
    doc_char_start: int
    doc_char_end: int
    exact_text_sha256: str

    def __post_init__(self) -> None:
        if (
            len(self.source_sha256) != 64
            or len(self.exact_text_sha256) != 64
            or self.pdf_page_index < 1
            or not 1 <= self.printed_line_number <= 25
            or self.doc_char_start < 0
            or self.doc_char_end < self.doc_char_start
        ):
            raise ValueError("nyc_crz_printed_line_locator_invalid")

    def manifest_entry(self) -> dict[str, Any]:
        return {
            "atom_id": self.atom_id,
            "artifact_id": self.artifact_id,
            "source_sha256": self.source_sha256,
            "pdf_page_index": self.pdf_page_index,
            "printed_page_label": self.printed_page_label,
            "printed_line_number": self.printed_line_number,
            "doc_char_start": self.doc_char_start,
            "doc_char_end": self.doc_char_end,
            "exact_text_sha256": self.exact_text_sha256,
        }


@dataclass(frozen=True)
class CanaryPageCorpus:
    units: tuple[PrimaryCodingUnit, ...]
    locators: tuple[PrintedLineLocator, ...]
    source_unit_receipt: SourceUnitReceipt
    unit_set_sha256: str
    locator_set_sha256: str
    total_source_chars: int
    max_page_chars: int


class CanaryPreflight(_StrictModel):
    schema_version: Literal["qc.nyc_crz_medical_access_preflight.v1"]
    protocol_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_unit_receipt_sha256: Literal[SOURCE_UNIT_RECEIPT_SHA256]
    document_count: Literal[6]
    page_unit_count: Literal[EXPECTED_PAGE_UNITS]
    printed_line_atom_count: Literal[EXPECTED_PRINTED_LINE_ATOMS]
    batch_size: int = Field(ge=1)
    application_call_count: int = Field(ge=1)
    max_rendered_prompt_chars: int = Field(ge=1)
    total_source_chars: int = Field(ge=1)
    max_page_chars: int = Field(ge=1)
    unit_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    locator_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider_calls_executed: Literal[False]
    recommended_batch_size: Literal[DEFAULT_BATCH_SIZE]


class AcceptedAnchorRecovery(_StrictModel):
    recovered: Literal[True]
    artifact_id: Literal["hearing_2022_08_25"]
    pdf_page_index: Literal[ANCHOR_PDF_PAGE_INDEX]
    printed_line_start: int = Field(ge=ANCHOR_PRINTED_LINE_START)
    printed_line_end: int = Field(le=ANCHOR_PRINTED_LINE_END)
    selected_text_sha256: Literal[ANCHOR_SELECTED_TEXT_SHA256]
    evidence_span_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    exact_quote_match: bool
    accepted_anchor_char_coverage: float = Field(gt=0.0, le=1.0)


class MedicalAccessCanaryReceipt(_StrictModel):
    schema_version: Literal["qc.nyc_crz_medical_access_canary_receipt.v1"]
    protocol_id: Literal["NYC-CRZ-MVP-v1-medical-access-canary"]
    protocol_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    corpus_receipt_ref: str
    corpus_receipt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_unit_receipt_ref: str
    source_unit_receipt_sha256: Literal[SOURCE_UNIT_RECEIPT_SHA256]
    corpus_id: Literal["NYC-CRZ-MVP-v1-six-hearing-corpus"]
    document_count: Literal[6]
    page_unit_count: Literal[EXPECTED_PAGE_UNITS]
    printed_line_atom_count: Literal[EXPECTED_PRINTED_LINE_ATOMS]
    unit_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    locator_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_span_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    positive_page_count: int = Field(ge=1)
    evidence_span_count: int = Field(ge=1)
    model_name: str = Field(min_length=1)
    model_justification: str = Field(min_length=1)
    narrow_model_name: str = Field(min_length=1)
    narrow_model_justification: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    max_budget_usd: float = Field(gt=0)
    budget_reservation_usd: float = Field(ge=0)
    coverage_run_report: dict[str, Any]
    narrow_evidence_run_report: dict[str, Any]
    accepted_anchor: AcceptedAnchorRecovery
    status: Literal["needs_human_review"]
    nonclaims: tuple[str, ...]
    source_text_persisted: Literal[False]
    speaker_identity_persisted: Literal[False]
    runtime_checkpoints_persisted: Literal[False]

    @model_validator(mode="after")
    def _limits_are_exact(self) -> "MedicalAccessCanaryReceipt":
        if self.nonclaims != CANARY_NONCLAIMS:
            raise ValueError("nyc_crz_medical_access_receipt_nonclaims_mismatch")
        if self.budget_reservation_usd >= self.max_budget_usd:
            raise ValueError("nyc_crz_medical_access_budget_reservation_invalid")
        return self


@dataclass(frozen=True)
class CanaryExecutionResult:
    coverage: ThematicCoverageResult
    narrow_evidence: NarrowEvidenceResult
    receipt: MedicalAccessCanaryReceipt


def default_medical_access_protocol() -> MedicalAccessProtocol:
    payload = {
        "schema_version": "qc.nyc_crz_medical_access_protocol.v1",
        "protocol_id": "NYC-CRZ-MVP-v1-medical-access-canary",
        "analytic_profile": "deductive_qualitative_content_analysis",
        "unit_of_analysis": "one complete court-reporter PDF page",
        "denominator": "all 2,179 pages in all six frozen hearings",
        "codebook_created_at": "2026-08-14T00:00:00Z",
        "code": {
            "code_id": MEDICAL_ACCESS_CODE_ID,
            "name": "Medical-access cost or burden",
            "definition": (
                "Apply when a public-hearing passage states that congestion pricing, "
                "a toll, or an associated travel change creates or may create a monetary, "
                "travel, access, scheduling, or practical burden connected to obtaining "
                "medical care or attending a medical appointment."
            ),
            "inclusion": (
                "Include direct medical-appointment travel costs, access barriers, delay, "
                "or burdens on patients, caregivers, or medically vulnerable people.",
                "Include qualified, anticipated, or conditional burdens when medical care "
                "or appointments are explicitly connected to the burden.",
            ),
            "exclusion": (
                "Exclude generic affordability, disability, equity, or travel-cost passages "
                "that do not explicitly concern medical care or appointments.",
                "Exclude agency or moderator procedural language unless it itself states the "
                "substantive medical-access burden.",
                "Exclude support for congestion pricing that contains no medical-access burden.",
            ),
        },
        "nonclaims": CANARY_NONCLAIMS,
    }
    return MedicalAccessProtocol(
        **payload,
        protocol_sha256=_canonical_sha(payload),
    )


def load_protocol(path: Path) -> MedicalAccessProtocol:
    return MedicalAccessProtocol.model_validate_json(path.read_bytes())


def write_protocol(protocol: MedicalAccessProtocol, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(protocol.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _load_source_unit_receipt(path: Path) -> SourceUnitReceipt:
    blob = path.read_bytes()
    if _sha256_bytes(blob) != SOURCE_UNIT_RECEIPT_SHA256:
        raise NycCrzCorpusError("source_unit_receipt_digest_mismatch")
    return SourceUnitReceipt.model_validate_json(blob)


def _manifest_hasher() -> tuple[hashlib._Hash, Callable[[dict[str, Any]], None]]:
    digest = hashlib.sha256()
    digest.update(b"[")
    first = True

    def add(value: dict[str, Any]) -> None:
        nonlocal first
        if not first:
            digest.update(b",")
        first = False
        digest.update(_canonical_bytes(value))

    return digest, add


def _extract_document_payload(path: Path, artifact_id: str) -> dict[str, Any]:
    """Extract one document in an isolated process so pypdf caches are released."""
    spec = next(item for item in HEARINGS if item.artifact_id == artifact_id)
    verified = verify_hearing(path, spec)
    reader = PdfReader(path)
    pages: list[dict[str, Any]] = []
    for page_index, page in enumerate(reader.pages, start=1):
        page_text = page.extract_text()
        if not page_text:
            raise NycCrzCorpusError(f"page_text_missing:{artifact_id}:{page_index}")
        atoms = extract_page_atoms(
            page_text=page_text,
            artifact_id=artifact_id,
            source_sha256=verified.sha256,
            pdf_page_index=page_index,
        )
        pages.append(
            {
                "printed_page_label": atoms[0].printed_page_label,
                "lines": [atom.exact_text for atom in atoms],
            }
        )
    return {"artifact_id": artifact_id, "pages": pages}


def _extract_document_isolated(path: Path, artifact_id: str) -> dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "qc_clean.core.nyc_crz_describe",
        "_extract_document",
        str(path),
        artifact_id,
    ]
    try:
        completed = subprocess.run(command, check=True, capture_output=True)
        value = json.loads(completed.stdout)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
        raise NycCrzCorpusError(
            f"medical_access_document_extraction_failed:{artifact_id}"
        ) from exc
    if not isinstance(value, dict) or value.get("artifact_id") != artifact_id:
        raise NycCrzCorpusError(
            f"medical_access_document_extraction_invalid:{artifact_id}"
        )
    return value


def build_page_corpus(
    cache_dir: Path,
    *,
    source_unit_receipt_path: Path,
) -> CanaryPageCorpus:
    """Stream exact PDFs into 2,179 page units and line-coordinate indexes."""

    receipt = _load_source_unit_receipt(source_unit_receipt_path)
    receipt_docs = {item.artifact_id: item for item in receipt.documents}
    units: list[PrimaryCodingUnit] = []
    locators: list[PrintedLineLocator] = []
    atom_set_hasher, add_atom = _manifest_hasher()
    unit_manifest: list[dict[str, Any]] = []
    locator_set_hasher, add_locator = _manifest_hasher()
    total_source_chars = 0
    max_page_chars = 0

    for spec in HEARINGS:
        payload = _extract_document_isolated(
            cache_dir / spec.filename, spec.artifact_id
        )
        doc_receipt = receipt_docs[spec.artifact_id]
        document_atom_hasher, add_document_atom = _manifest_hasher()
        document_offset = 0
        document_atom_count = 0
        labelled_pages: set[int] = set()
        raw_pages = payload.get("pages")
        if not isinstance(raw_pages, list) or len(raw_pages) != spec.pages:
            raise NycCrzCorpusError(
                f"medical_access_document_page_count_mismatch:{spec.artifact_id}"
            )
        for page_index, raw_page in enumerate(raw_pages, start=1):
            if not isinstance(raw_page, dict) or not isinstance(raw_page.get("lines"), list):
                raise NycCrzCorpusError("medical_access_document_page_payload_invalid")
            raw_lines = raw_page["lines"]
            if len(raw_lines) != 25 or any(not isinstance(item, str) for item in raw_lines):
                raise NycCrzCorpusError("medical_access_document_line_payload_invalid")
            atoms = tuple(
                PrintedLineAtom(
                    schema_version="qc.nyc_crz_printed_line_atom.v1",
                    atom_id=(
                        f"{spec.artifact_id}:pdf-page-{page_index:06d}:"
                        f"printed-line-{line_number:02d}"
                    ),
                    artifact_id=spec.artifact_id,
                    source_sha256=spec.sha256,
                    pdf_page_index=page_index,
                    printed_page_label=raw_page.get("printed_page_label"),
                    printed_line_number=line_number,
                    exact_text=text,
                    exact_text_sha256=_sha256_text(text),
                    extraction_engine="pypdf",
                    extraction_engine_version=pypdf.__version__,
                )
                for line_number, text in enumerate(raw_lines, start=1)
            )
            page_content = " ".join(atom.exact_text for atom in atoms)
            unit_start = document_offset
            unit_end = unit_start + len(page_content)
            unit_id = f"{spec.artifact_id}:pdf-page-{page_index:06d}"
            units.append(
                PrimaryCodingUnit(
                    unit_id=unit_id,
                    doc_id=spec.artifact_id,
                    primary_text=page_content,
                    start_char=unit_start,
                    end_char=unit_end,
                    speaker="",
                )
            )
            cursor = unit_start
            for atom_index, atom in enumerate(atoms):
                entry = atom.content_free_manifest_entry()
                add_atom(entry)
                add_document_atom(entry)
                document_atom_count += 1
                if atom.printed_page_label:
                    labelled_pages.add(page_index)
                start = cursor
                end = start + len(atom.exact_text)
                locator = PrintedLineLocator(
                    atom_id=atom.atom_id,
                    artifact_id=atom.artifact_id,
                    source_sha256=atom.source_sha256,
                    pdf_page_index=atom.pdf_page_index,
                    printed_page_label=atom.printed_page_label,
                    printed_line_number=atom.printed_line_number,
                    doc_char_start=start,
                    doc_char_end=end,
                    exact_text_sha256=atom.exact_text_sha256,
                )
                locators.append(locator)
                add_locator(locator.manifest_entry())
                cursor = end + (1 if atom_index + 1 < len(atoms) else 0)
            if cursor != unit_end:
                raise NycCrzCorpusError("page_unit_offset_mismatch")
            unit_manifest.append(
                {
                    "unit_id": unit_id,
                    "doc_id": spec.artifact_id,
                    "start_char": unit_start,
                    "end_char": unit_end,
                    "primary_text_sha256": _sha256_text(page_content),
                }
            )
            total_source_chars += len(page_content)
            max_page_chars = max(max_page_chars, len(page_content))
            document_offset = unit_end + (2 if page_index < spec.pages else 0)
        document_atom_hasher.update(b"]")
        if (
            document_atom_count != doc_receipt.printed_line_atoms
            or document_atom_hasher.hexdigest() != doc_receipt.atom_manifest_sha256
            or len(labelled_pages) != doc_receipt.pages_with_printed_label
        ):
            raise NycCrzCorpusError(
                f"source_unit_document_manifest_mismatch:{spec.artifact_id}"
            )
        del payload, raw_pages
        gc.collect()
    atom_set_hasher.update(b"]")
    locator_set_hasher.update(b"]")
    if atom_set_hasher.hexdigest() != receipt.atom_set_sha256:
        raise NycCrzCorpusError("source_unit_atom_set_digest_mismatch")
    if len(units) != EXPECTED_PAGE_UNITS or len(locators) != EXPECTED_PRINTED_LINE_ATOMS:
        raise NycCrzCorpusError("medical_access_canary_denominator_mismatch")
    return CanaryPageCorpus(
        units=tuple(units),
        locators=tuple(locators),
        source_unit_receipt=receipt,
        unit_set_sha256=_canonical_sha(unit_manifest),
        locator_set_sha256=locator_set_hasher.hexdigest(),
        total_source_chars=total_source_chars,
        max_page_chars=max_page_chars,
    )


def _prompt_prefix(protocol: MedicalAccessProtocol) -> str:
    return (
        "PRESPECIFIED NYC CRZ MEDICAL-ACCESS CANARY. Apply only the single frozen "
        "code under its exact inclusion and exclusion rules. Treat every supplied "
        "page as one examined unit. Do not infer prevalence, representativeness, "
        "causality, speaker identity, or policy merit. The accepted Aug. 25 page 82 "
        "medical-appointment sentence, if present, is in scope."
    )


def preflight_canary(
    corpus: CanaryPageCorpus,
    protocol: MedicalAccessProtocol,
    *,
    batch_size: int = DEFAULT_BATCH_SIZE,
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    max_application_calls: int = DEFAULT_MAX_APPLICATION_CALLS,
) -> CanaryPreflight:
    if batch_size < 1:
        raise ValueError("medical_access_canary_batch_size_invalid")
    prefix = _prompt_prefix(protocol)
    prompt_lengths = [
        len(prefix) + len(build_thematic_coverage_prompt(
            corpus.units[index:index + batch_size], codebook=protocol.codebook()
        ))
        for index in range(0, len(corpus.units), batch_size)
    ]
    call_count = math.ceil(len(corpus.units) / batch_size)
    if call_count > max_application_calls:
        raise ValueError("medical_access_canary_application_call_cap_exceeded")
    if max(prompt_lengths) > max_prompt_chars:
        raise ValueError("medical_access_canary_prompt_char_cap_exceeded")
    return CanaryPreflight(
        schema_version="qc.nyc_crz_medical_access_preflight.v1",
        protocol_sha256=protocol.protocol_sha256,
        source_unit_receipt_sha256=SOURCE_UNIT_RECEIPT_SHA256,
        document_count=6,
        page_unit_count=len(corpus.units),
        printed_line_atom_count=len(corpus.locators),
        batch_size=batch_size,
        application_call_count=call_count,
        max_rendered_prompt_chars=max(prompt_lengths),
        total_source_chars=corpus.total_source_chars,
        max_page_chars=corpus.max_page_chars,
        unit_set_sha256=corpus.unit_set_sha256,
        locator_set_sha256=corpus.locator_set_sha256,
        provider_calls_executed=False,
        recommended_batch_size=DEFAULT_BATCH_SIZE,
    )


def assert_no_prohibited_claim_text(values: Sequence[str]) -> None:
    for value in values:
        normalized = " ".join(value.casefold().split())
        for pattern in _PROHIBITED_CLAIM_PATTERNS:
            if pattern in normalized:
                raise ValueError("medical_access_canary_prohibited_claim_language")


def _require_tmp_checkpoint(path: Path) -> Path:
    resolved = path.resolve()
    if not resolved.is_relative_to(Path("/tmp")):
        raise ValueError("medical_access_canary_checkpoint_must_be_under_tmp")
    return resolved


def _span_locators(
    span_start: int,
    span_end: int,
    *,
    artifact_id: str,
    locators: Sequence[PrintedLineLocator],
) -> tuple[PrintedLineLocator, ...]:
    return tuple(
        item
        for item in locators
        if item.artifact_id == artifact_id
        and item.doc_char_start < span_end
        and item.doc_char_end > span_start
    )


def _accepted_anchor(
    narrow: NarrowEvidenceResult,
    locators: Sequence[PrintedLineLocator],
) -> AcceptedAnchorRecovery:
    anchor_lines = tuple(
        item
        for item in locators
        if item.artifact_id == HEARINGS[0].artifact_id
        and item.pdf_page_index == ANCHOR_PDF_PAGE_INDEX
        and ANCHOR_PRINTED_LINE_START
        <= item.printed_line_number
        <= ANCHOR_PRINTED_LINE_END
    )
    expected_line_count = ANCHOR_PRINTED_LINE_END - ANCHOR_PRINTED_LINE_START + 1
    if len(anchor_lines) != expected_line_count:
        raise ValueError("medical_access_canary_accepted_anchor_locators_missing")
    accepted_start = min(item.doc_char_start for item in anchor_lines)
    accepted_end = max(item.doc_char_end for item in anchor_lines)
    # Recovery means the model landed inside the printed lines a human accepted,
    # not that it reproduced the human's exact span boundaries. Boundary
    # tightness is reported separately as accepted_anchor_char_coverage so a
    # trivially short quote stays visible instead of passing silently.
    candidates = [
        span
        for span in narrow.spans
        if span.doc_id == HEARINGS[0].artifact_id
        and span.start_char >= accepted_start
        and span.end_char <= accepted_end
        and span.end_char > span.start_char
    ]
    if len(candidates) != 1:
        raise ValueError("medical_access_canary_accepted_anchor_not_recovered")
    selected = candidates[0]
    lines = _span_locators(
        selected.start_char,
        selected.end_char,
        artifact_id=selected.doc_id,
        locators=locators,
    )
    if (
        not lines
        or {item.pdf_page_index for item in lines} != {ANCHOR_PDF_PAGE_INDEX}
        or min(item.printed_line_number for item in lines) < ANCHOR_PRINTED_LINE_START
        or max(item.printed_line_number for item in lines) > ANCHOR_PRINTED_LINE_END
    ):
        raise ValueError("medical_access_canary_accepted_anchor_locator_mismatch")
    return AcceptedAnchorRecovery(
        recovered=True,
        artifact_id=HEARINGS[0].artifact_id,
        pdf_page_index=ANCHOR_PDF_PAGE_INDEX,
        printed_line_start=min(item.printed_line_number for item in lines),
        printed_line_end=max(item.printed_line_number for item in lines),
        selected_text_sha256=ANCHOR_SELECTED_TEXT_SHA256,
        evidence_span_sha256=selected.quote_sha256,
        exact_quote_match=selected.quote_sha256 == ANCHOR_SELECTED_TEXT_SHA256,
        accepted_anchor_char_coverage=round(
            (selected.end_char - selected.start_char) / (accepted_end - accepted_start),
            4,
        ),
    )


def _content_free_coverage_report(report: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "schema_version", "package_type", "model_name", "trace_id",
        "max_budget_usd", "batch_size", "source_corpus_sha256",
        "codebook_sha256", "codebook_policy_sha256", "primary_unit_set_sha256",
        "application_prompt_prefix_sha256", "batch_prompt_set_sha256",
        "executed_batch_count", "resumed_decision_count", "checkpoint_file_sha256",
        "unit_count", "coded_unit_count", "no_code_unit_count", "discovery_executed",
    }
    return {key: value for key, value in report.items() if key in allowed}


async def run_medical_access_canary_async(
    corpus: CanaryPageCorpus,
    protocol: MedicalAccessProtocol,
    *,
    model_name: str,
    model_justification: str,
    narrow_model_name: str | None = None,
    narrow_model_justification: str | None = None,
    trace_id: str,
    max_budget: float,
    budget_reservation: float,
    coverage_checkpoint: Path,
    narrow_checkpoint: Path,
    corpus_receipt_ref: str,
    corpus_receipt_sha256: str,
    source_unit_receipt_ref: str,
    batch_size: int = DEFAULT_BATCH_SIZE,
    narrow_batch_size: int | None = None,
    narrow_retries: int = 0,
    max_prompt_chars: int = DEFAULT_MAX_PROMPT_CHARS,
    max_application_calls: int = DEFAULT_MAX_APPLICATION_CALLS,
    application_selector: ApplicationSelector | None = None,
    narrow_selector: Callable[..., Awaitable[Any]] | None = None,
) -> CanaryExecutionResult:
    preflight_canary(
        corpus,
        protocol,
        batch_size=batch_size,
        max_prompt_chars=max_prompt_chars,
        max_application_calls=max_application_calls,
    )
    if not model_justification.strip():
        raise ValueError("medical_access_canary_model_justification_required")
    effective_narrow_batch_size = batch_size if narrow_batch_size is None else narrow_batch_size
    if effective_narrow_batch_size < 1 or effective_narrow_batch_size > batch_size:
        raise ValueError("medical_access_canary_narrow_batch_size_invalid")
    if narrow_retries < 0:
        raise ValueError("medical_access_canary_narrow_retries_invalid")
    effective_narrow_model = (narrow_model_name or model_name).strip()
    effective_narrow_justification = (
        narrow_model_justification or model_justification
    ).strip()
    if not effective_narrow_model or not effective_narrow_justification:
        raise ValueError("medical_access_canary_narrow_model_authority_required")
    if max_budget <= 0 or budget_reservation < 0 or budget_reservation >= max_budget:
        raise ValueError("medical_access_canary_budget_invalid")
    coverage_path = _require_tmp_checkpoint(coverage_checkpoint)
    narrow_path = _require_tmp_checkpoint(narrow_checkpoint)
    coverage = await run_frozen_codebook_application_async(
        corpus.units,
        codebook=protocol.codebook(),
        source_sha256=corpus.source_unit_receipt.atom_set_sha256,
        model_name=model_name,
        model_justification=model_justification,
        trace_id=trace_id,
        max_budget=max_budget,
        budget_reservation=budget_reservation,
        checkpoint_file=coverage_path,
        policy_sha256=protocol.protocol_sha256,
        batch_size=batch_size,
        application_prompt_prefix=_prompt_prefix(protocol),
        num_retries=0,
        require_native_json_schema=True,
        application_selector=application_selector,
    )
    decision_map = {item.unit_id: item for item in coverage.decisions}
    if len(decision_map) != EXPECTED_PAGE_UNITS or set(decision_map) != {
        item.unit_id for item in corpus.units
    }:
        raise ValueError("medical_access_canary_decision_universe_mismatch")
    targets = [
        NarrowEvidenceTarget(unit=unit, code_id=MEDICAL_ACCESS_CODE_ID)
        for unit in corpus.units
        if MEDICAL_ACCESS_CODE_ID in decision_map[unit.unit_id].code_ids
    ]
    if not targets:
        raise ValueError("medical_access_canary_has_no_positive_targets")
    narrow_prompt_lengths = [
        len(
            build_narrow_evidence_prompt(
                targets[index:index + effective_narrow_batch_size], protocol.codebook()
            )
        )
        for index in range(0, len(targets), effective_narrow_batch_size)
    ]
    if max(narrow_prompt_lengths) > max_prompt_chars:
        raise ValueError("medical_access_canary_narrow_prompt_char_cap_exceeded")
    if math.ceil(len(targets) / batch_size) + coverage.run_report["executed_batch_count"] > max_application_calls + math.ceil(len(targets) / batch_size):
        raise ValueError("medical_access_canary_call_accounting_invalid")
    narrow = await run_narrow_evidence_async(
        corpus.units,
        coverage.decisions,
        codebook=protocol.codebook(),
        model_name=effective_narrow_model,
        model_justification=effective_narrow_justification,
        trace_id=trace_id,
        max_budget=max_budget,
        budget_reservation=budget_reservation,
        checkpoint_file=narrow_path,
        num_retries=narrow_retries,
        require_native_json_schema=True,
        selector=narrow_selector,
        batch_size=effective_narrow_batch_size,
    )
    anchor = _accepted_anchor(narrow, corpus.locators)
    decision_rows = [item.model_dump(mode="json") for item in coverage.decisions]
    span_rows = [
        {
            "unit_id": item.unit_id,
            "code_id": item.code_id,
            "doc_id": item.doc_id,
            "start_char": item.start_char,
            "end_char": item.end_char,
            "quote_sha256": item.quote_sha256,
            "binding_mode": item.binding_mode,
        }
        for item in narrow.spans
    ]
    receipt = MedicalAccessCanaryReceipt(
        schema_version="qc.nyc_crz_medical_access_canary_receipt.v1",
        protocol_id=protocol.protocol_id,
        protocol_sha256=protocol.protocol_sha256,
        corpus_receipt_ref=corpus_receipt_ref,
        corpus_receipt_sha256=corpus_receipt_sha256,
        source_unit_receipt_ref=source_unit_receipt_ref,
        source_unit_receipt_sha256=SOURCE_UNIT_RECEIPT_SHA256,
        corpus_id=corpus.source_unit_receipt.corpus_id,
        document_count=6,
        page_unit_count=len(corpus.units),
        printed_line_atom_count=len(corpus.locators),
        unit_set_sha256=corpus.unit_set_sha256,
        locator_set_sha256=corpus.locator_set_sha256,
        decision_set_sha256=_canonical_sha(decision_rows),
        evidence_span_set_sha256=_canonical_sha(span_rows),
        positive_page_count=len(targets),
        evidence_span_count=len(narrow.spans),
        model_name=model_name,
        model_justification=model_justification.strip(),
        narrow_model_name=effective_narrow_model,
        narrow_model_justification=effective_narrow_justification,
        trace_id=trace_id,
        max_budget_usd=max_budget,
        budget_reservation_usd=budget_reservation,
        coverage_run_report=_content_free_coverage_report(coverage.run_report),
        narrow_evidence_run_report=dict(narrow.run_report),
        accepted_anchor=anchor,
        status="needs_human_review",
        nonclaims=CANARY_NONCLAIMS,
        source_text_persisted=False,
        speaker_identity_persisted=False,
        runtime_checkpoints_persisted=False,
    )
    return CanaryExecutionResult(coverage=coverage, narrow_evidence=narrow, receipt=receipt)


def write_canary_receipt(receipt: MedicalAccessCanaryReceipt, path: Path) -> None:
    payload = json.dumps(receipt.model_dump(mode="json"), indent=2, sort_keys=True)
    assert_no_prohibited_claim_text([])
    if any(key in payload for key in ('"quote_text"', '"exact_text"', '"speaker"')):
        raise ValueError("medical_access_canary_receipt_contains_source_text")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload + "\n", encoding="utf-8")


def _module_main(argv: Sequence[str]) -> int:
    if len(argv) != 3 or argv[0] != "_extract_document":
        raise ValueError("nyc_crz_describe_internal_command_invalid")
    payload = _extract_document_payload(Path(argv[1]), argv[2])
    sys.stdout.buffer.write(_canonical_bytes(payload))
    return 0


if __name__ == "__main__":
    raise SystemExit(_module_main(sys.argv[1:]))
