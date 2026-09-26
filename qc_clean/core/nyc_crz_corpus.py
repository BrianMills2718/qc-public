"""Deterministic closure of the frozen NYC CRZ six-hearing corpus.

This module attests exact source bytes and PDF structure before any semantic
analysis.  It intentionally does not persist source bytes, extracted text, or
speaker identity in its durable receipt.
"""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from pathlib import Path
from pathlib import PurePosixPath
from typing import Any, Literal

import pypdf
from pydantic import BaseModel, ConfigDict, Field, model_validator
from pypdf import PdfReader

WORKBENCH_REVISION = "6f73dbe1c34fc41973806d38895f028b35b484bc"
SOURCE_MANIFEST_SHA256 = (
    "63dd0ec70180800e4678572570f97514849633eaa16284b706ea66615b0e63dc"
)
HUMAN_DISPOSITION_SHA256 = (
    "847e57e94eabbb0fc57a6416cabfd6e9b6712f424cd992862e7f45902651c067"
)
ACCEPTED_SOURCE_UNITS_SHA256 = (
    "974a95ec812e730c1cf74da03926eecd87674167e3f0137ae91ca1099fad881b"
)
EXPECTED_TOTAL_PAGES = 2_179
EXPECTED_TOTAL_BYTES = 8_973_152

ANCHOR_ARTIFACT_ID = "hearing_2022_08_25"
ANCHOR_PDF_PAGE_INDEX = 82
ANCHOR_READER_PAGE_OFFSET = 81
ANCHOR_PRINTED_PAGE_LABEL = "82"
ANCHOR_PRINTED_LINE_START = 13
ANCHOR_PRINTED_LINE_END = 17
ANCHOR_CONTEXT_SHA256 = (
    "30fd25e04b5aea4999c09ad3d274ad54cc0636c5ae956e799c0753e7be1b2ff1"
)
ANCHOR_SELECTED_TEXT_SHA256 = (
    "10b7d0ffadb1388a5b0bbc80372639eb9b5f2228dfb58fda87e12ee95de404c7"
)
_ANCHOR_SELECTED_TEXT = (
    "the EA concedes that some vulnerable populations would incur additional "
    "costs, especially those accessing medical appointments."
)
SOURCE_MANIFEST_REF = "docs/research/evidence/nyc_crz_mvp_v1/source_manifest.json"
HUMAN_DISPOSITION_REF = "docs/research/nyc_crz_human_disposition.json"
ACCEPTED_ANCHOR_REF = "examples/fixtures/nyc_crz_evidence_slice/source_units.json"


class NycCrzCorpusError(ValueError):
    """Raised when the frozen corpus cannot be reproduced exactly."""


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HearingSpec(_StrictModel):
    artifact_id: str = Field(pattern=r"^hearing_2022_08_[0-9]{2}$")
    official_url: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(gt=0)
    pages: int = Field(gt=0)

    @property
    def filename(self) -> str:
        return f"{self.artifact_id}.pdf"


HEARINGS: tuple[HearingSpec, ...] = (
    HearingSpec(
        artifact_id="hearing_2022_08_25",
        official_url="https://www.mta.info/document/95461",
        sha256="e42cbffeec77b2392cc6e74b36ba8978c08a69f63cfa5a341ee512c6e7a67cf1",
        bytes=1_470_785,
        pages=359,
    ),
    HearingSpec(
        artifact_id="hearing_2022_08_27",
        official_url="https://www.mta.info/document/95466",
        sha256="27fd05d49801c01cce35b55a5b2c259c4eb695af5f1523e46b58720aaba2b7d8",
        bytes=1_077_718,
        pages=261,
    ),
    HearingSpec(
        artifact_id="hearing_2022_08_28",
        official_url="https://www.mta.info/document/95471",
        sha256="c37786af710b9cca815e6ab8aa52108f2abba17e76e189f4be1918c1d7ad81c0",
        bytes=1_100_573,
        pages=267,
    ),
    HearingSpec(
        artifact_id="hearing_2022_08_29",
        official_url="https://www.mta.info/document/95476",
        sha256="f5f322b27c556f82eecfe153506ec89f32e6894305e0c9d54f7fde4073c0db5f",
        bytes=1_304_822,
        pages=317,
    ),
    HearingSpec(
        artifact_id="hearing_2022_08_30",
        official_url="https://www.mta.info/document/95481",
        sha256="f50fe89e5013ea3bbb18b8c42c69bf79994583d7a44b9d64b3afc6ac3af92842",
        bytes=1_777_546,
        pages=433,
    ),
    HearingSpec(
        artifact_id="hearing_2022_08_31",
        official_url="https://www.mta.info/document/95486",
        sha256="a52f3062fc7992a37bd8574a894df3685a3f333a239c5400416a5148895fc109",
        bytes=2_241_708,
        pages=542,
    ),
)


class VerifiedHearing(_StrictModel):
    artifact_id: str
    official_url: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    bytes: int = Field(gt=0)
    pages: int = Field(gt=0)
    exact_byte_verified: Literal[True]
    readable_pdf_verified: Literal[True]


class AcceptedAnchorReceipt(_StrictModel):
    source_units_sha256: Literal[ACCEPTED_SOURCE_UNITS_SHA256]
    artifact_id: Literal[ANCHOR_ARTIFACT_ID]
    pdf_page_index: Literal[ANCHOR_PDF_PAGE_INDEX]
    printed_page_label: Literal[ANCHOR_PRINTED_PAGE_LABEL]
    printed_line_start: Literal[ANCHOR_PRINTED_LINE_START]
    printed_line_end: Literal[ANCHOR_PRINTED_LINE_END]
    context_text_sha256: Literal[ANCHOR_CONTEXT_SHA256]
    selected_text_sha256: Literal[ANCHOR_SELECTED_TEXT_SHA256]
    exact_anchor_recovered: Literal[True]


class AuthoritySourceReceipt(_StrictModel):
    source_manifest_ref: str
    source_manifest_sha256: Literal[SOURCE_MANIFEST_SHA256]
    human_disposition_ref: str
    human_disposition_sha256: Literal[HUMAN_DISPOSITION_SHA256]
    accepted_anchor_ref: str
    accepted_anchor_sha256: Literal[ACCEPTED_SOURCE_UNITS_SHA256]


class CorpusReceipt(_StrictModel):
    schema_version: Literal["qc.nyc_crz_corpus_receipt.v1"]
    corpus_id: Literal["NYC-CRZ-MVP-v1-six-hearing-corpus"]
    workbench_revision: Literal[WORKBENCH_REVISION]
    authority_sources: AuthoritySourceReceipt
    authority_sources_verified: Literal[True]
    extraction_engine: Literal["pypdf"]
    extraction_engine_version: str = Field(min_length=1)
    documents: tuple[VerifiedHearing, ...] = Field(min_length=6, max_length=6)
    document_count: Literal[6]
    total_pages: Literal[EXPECTED_TOTAL_PAGES]
    total_bytes: Literal[EXPECTED_TOTAL_BYTES]
    accepted_anchor: AcceptedAnchorReceipt
    source_material_persisted: Literal[False]

    @model_validator(mode="after")
    def _corpus_is_exact(self) -> "CorpusReceipt":
        observed = tuple(
            (doc.artifact_id, doc.sha256, doc.bytes, doc.pages)
            for doc in self.documents
        )
        expected = tuple(
            (spec.artifact_id, spec.sha256, spec.bytes, spec.pages)
            for spec in HEARINGS
        )
        if observed != expected:
            raise ValueError("nyc_crz_corpus_document_set_mismatch")
        if sum(doc.pages for doc in self.documents) != self.total_pages:
            raise ValueError("nyc_crz_corpus_total_pages_mismatch")
        if sum(doc.bytes for doc in self.documents) != self.total_bytes:
            raise ValueError("nyc_crz_corpus_total_bytes_mismatch")
        return self


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _bytes_sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _validate_git_ref_path(ref: str) -> None:
    path = PurePosixPath(ref)
    if (
        not ref
        or path.is_absolute()
        or ".." in path.parts
        or ref.startswith("-")
        or not re.fullmatch(r"[A-Za-z0-9._/-]+", ref)
    ):
        raise NycCrzCorpusError(f"unsafe_workbench_blob_ref:{ref}")


def _git(repo: Path, *args: str) -> bytes:
    try:
        result = subprocess.run(
            ["git", "-C", str(repo), *args],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise NycCrzCorpusError(f"workbench_git_read_failed:{args[0]}") from exc
    return result.stdout


def load_workbench_blob(repo: Path, revision: str, ref: str) -> tuple[str, bytes]:
    """Resolve a commit and read one safe repository-relative blob from it."""

    _validate_git_ref_path(ref)
    resolved = _git(repo, "rev-parse", f"{revision}^{{commit}}").decode().strip()
    if resolved != WORKBENCH_REVISION:
        raise NycCrzCorpusError(f"workbench_revision_mismatch:{resolved}")
    return resolved, _git(repo, "show", f"{resolved}:{ref}")


def _json_object(blob: bytes, label: str) -> dict[str, Any]:
    try:
        value = json.loads(blob)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise NycCrzCorpusError(f"invalid_authority_json:{label}") from exc
    if not isinstance(value, dict):
        raise NycCrzCorpusError(f"invalid_authority_object:{label}")
    return value


def verify_authority_payloads(
    source_manifest_blob: bytes,
    human_disposition_blob: bytes,
    accepted_anchor_blob: bytes,
    *,
    source_manifest_sha256: str,
    human_disposition_sha256: str,
    accepted_anchor_sha256: str,
) -> None:
    """Verify exact upstream identities and the result-affecting semantics used here."""

    expected_digests = (
        ("source_manifest", source_manifest_blob, source_manifest_sha256, SOURCE_MANIFEST_SHA256),
        ("human_disposition", human_disposition_blob, human_disposition_sha256, HUMAN_DISPOSITION_SHA256),
        ("accepted_anchor", accepted_anchor_blob, accepted_anchor_sha256, ACCEPTED_SOURCE_UNITS_SHA256),
    )
    for label, blob, supplied, canonical in expected_digests:
        if supplied != canonical or _bytes_sha256(blob) != supplied:
            raise NycCrzCorpusError(f"authority_digest_mismatch:{label}")

    manifest = _json_object(source_manifest_blob, "source_manifest")
    manifest_hearings = tuple(
        (
            item.get("artifact_id"),
            item.get("url"),
            item.get("sha256"),
            item.get("bytes"),
            item.get("pages"),
        )
        for item in manifest.get("documents", [])
        if isinstance(item, dict) and str(item.get("artifact_id", "")).startswith("hearing_2022_08_")
    )
    expected_hearings = tuple(
        (spec.artifact_id, spec.official_url, spec.sha256, spec.bytes, spec.pages)
        for spec in HEARINGS
    )
    if manifest_hearings != expected_hearings:
        raise NycCrzCorpusError("authority_manifest_hearing_set_mismatch")

    disposition = _json_object(human_disposition_blob, "human_disposition")
    if disposition.get("status") != "current":
        raise NycCrzCorpusError("authority_disposition_not_current")
    decisions = {
        item.get("item_id"): item
        for item in disposition.get("dispositions", [])
        if isinstance(item, dict)
    }
    required_decisions = {
        "prediction-reevaluation-2-objective-2": "accepted_for_downstream_method_owned_analysis",
        "concern-hearing-2022-08-25-medical-access": "accepted_for_downstream_method_owned_analysis",
        "nyc-crz-predicted-observed-audit-v1": "accepted_for_policy_integration_input",
    }
    if set(decisions) != set(required_decisions) or any(
        decisions[item_id].get("decision") != decision
        for item_id, decision in required_decisions.items()
    ):
        raise NycCrzCorpusError("authority_disposition_decisions_mismatch")
    if (
        decisions["concern-hearing-2022-08-25-medical-access"].get("selected_text_sha256")
        != ANCHOR_SELECTED_TEXT_SHA256
    ):
        raise NycCrzCorpusError("authority_disposition_anchor_digest_mismatch")

    source_units = _json_object(accepted_anchor_blob, "accepted_anchor")
    unit = next(
        (
            item
            for item in source_units.get("source_units", [])
            if isinstance(item, dict)
            and item.get("source_unit_id")
            == "hearing_2022_08_25:pdf-page-82:printed-lines-13-17"
        ),
        None,
    )
    anchor = next(
        (
            item
            for item in source_units.get("anchors", [])
            if isinstance(item, dict)
            and item.get("anchor_id")
            == "anchor-concern-hearing-2022-08-25-medical-access"
        ),
        None,
    )
    if not unit or not anchor:
        raise NycCrzCorpusError("authority_anchor_missing")
    if (
        unit.get("artifact_id") != ANCHOR_ARTIFACT_ID
        or unit.get("pdf_page_index") != ANCHOR_PDF_PAGE_INDEX
        or unit.get("printed_page_label") != ANCHOR_PRINTED_PAGE_LABEL
        or unit.get("structural_locator") != "printed lines 13-17; public speaker turn"
        or unit.get("context_text_sha256") != ANCHOR_CONTEXT_SHA256
        or anchor.get("source_unit_id") != unit.get("source_unit_id")
        or anchor.get("source_artifact_sha256") != HEARINGS[0].sha256
        or anchor.get("context_text_sha256") != ANCHOR_CONTEXT_SHA256
        or anchor.get("selected_text_sha256") != ANCHOR_SELECTED_TEXT_SHA256
    ):
        raise NycCrzCorpusError("authority_anchor_semantics_mismatch")


def verify_workbench_authorities(
    repo: Path,
    revision: str,
    *,
    source_manifest_ref: str,
    source_manifest_sha256: str,
    human_disposition_ref: str,
    human_disposition_sha256: str,
    accepted_anchor_ref: str,
    accepted_anchor_sha256: str,
) -> AuthoritySourceReceipt:
    """Load and verify all three authority blobs at one exact Workbench commit."""

    if (
        source_manifest_ref != SOURCE_MANIFEST_REF
        or human_disposition_ref != HUMAN_DISPOSITION_REF
        or accepted_anchor_ref != ACCEPTED_ANCHOR_REF
    ):
        raise NycCrzCorpusError("workbench_authority_ref_mismatch")
    resolved, manifest_blob = load_workbench_blob(repo, revision, source_manifest_ref)
    _, disposition_blob = load_workbench_blob(repo, resolved, human_disposition_ref)
    _, anchor_blob = load_workbench_blob(repo, resolved, accepted_anchor_ref)
    verify_authority_payloads(
        manifest_blob,
        disposition_blob,
        anchor_blob,
        source_manifest_sha256=source_manifest_sha256,
        human_disposition_sha256=human_disposition_sha256,
        accepted_anchor_sha256=accepted_anchor_sha256,
    )
    return AuthoritySourceReceipt(
        source_manifest_ref=source_manifest_ref,
        source_manifest_sha256=source_manifest_sha256,
        human_disposition_ref=human_disposition_ref,
        human_disposition_sha256=human_disposition_sha256,
        accepted_anchor_ref=accepted_anchor_ref,
        accepted_anchor_sha256=accepted_anchor_sha256,
    )


def verify_hearing(path: Path, spec: HearingSpec) -> VerifiedHearing:
    """Verify exact bytes and page count, refusing missing or unreadable input."""

    if not path.is_file():
        raise NycCrzCorpusError(f"missing_frozen_document:{spec.artifact_id}")
    observed_bytes = path.stat().st_size
    if observed_bytes != spec.bytes:
        raise NycCrzCorpusError(f"source_byte_count_mismatch:{spec.artifact_id}")
    observed_sha256 = file_sha256(path)
    if observed_sha256 != spec.sha256:
        raise NycCrzCorpusError(f"source_digest_mismatch:{spec.artifact_id}")
    try:
        reader = PdfReader(path)
        observed_pages = len(reader.pages)
    except Exception as exc:
        raise NycCrzCorpusError(
            f"unreadable_pdf:{spec.artifact_id}:{type(exc).__name__}"
        ) from exc
    if observed_pages != spec.pages:
        raise NycCrzCorpusError(f"pdf_page_count_mismatch:{spec.artifact_id}")
    return VerifiedHearing(
        artifact_id=spec.artifact_id,
        official_url=spec.official_url,
        sha256=observed_sha256,
        bytes=observed_bytes,
        pages=observed_pages,
        exact_byte_verified=True,
        readable_pdf_verified=True,
    )


def _recover_printed_lines(page_text: str, start: int, end: int) -> str:
    recovered: dict[int, str] = {}
    pattern = re.compile(r"^\s*(\d{1,2})\s+(.*?)\s*$")
    for raw_line in page_text.splitlines():
        match = pattern.match(raw_line)
        if match:
            number = int(match.group(1))
            if start <= number <= end:
                if number in recovered:
                    raise NycCrzCorpusError(f"anchor_printed_line_duplicated:{number}")
                recovered[number] = match.group(2)
    expected_numbers = list(range(start, end + 1))
    if sorted(recovered) != expected_numbers:
        raise NycCrzCorpusError("anchor_printed_lines_missing")
    return " ".join(recovered[number] for number in expected_numbers)


def verify_accepted_anchor(path: Path) -> AcceptedAnchorReceipt:
    """Replay the accepted page/printed-line anchor without retaining its text."""

    try:
        reader = PdfReader(path)
        page_text = reader.pages[ANCHOR_READER_PAGE_OFFSET].extract_text()
    except Exception as exc:
        raise NycCrzCorpusError(
            f"anchor_extraction_failed:{type(exc).__name__}"
        ) from exc
    if not page_text:
        raise NycCrzCorpusError("anchor_page_has_no_text")
    context = _recover_printed_lines(
        page_text, ANCHOR_PRINTED_LINE_START, ANCHOR_PRINTED_LINE_END
    )
    context_sha256 = hashlib.sha256(context.encode("utf-8")).hexdigest()
    if context_sha256 != ANCHOR_CONTEXT_SHA256:
        raise NycCrzCorpusError("anchor_context_digest_mismatch")
    if context.count(_ANCHOR_SELECTED_TEXT) != 1:
        raise NycCrzCorpusError("anchor_selected_text_not_unique")
    selected_sha256 = hashlib.sha256(_ANCHOR_SELECTED_TEXT.encode("utf-8")).hexdigest()
    if selected_sha256 != ANCHOR_SELECTED_TEXT_SHA256:
        raise NycCrzCorpusError("anchor_selected_text_digest_mismatch")
    return AcceptedAnchorReceipt(
        source_units_sha256=ACCEPTED_SOURCE_UNITS_SHA256,
        artifact_id=ANCHOR_ARTIFACT_ID,
        pdf_page_index=ANCHOR_PDF_PAGE_INDEX,
        printed_page_label=ANCHOR_PRINTED_PAGE_LABEL,
        printed_line_start=ANCHOR_PRINTED_LINE_START,
        printed_line_end=ANCHOR_PRINTED_LINE_END,
        context_text_sha256=context_sha256,
        selected_text_sha256=selected_sha256,
        exact_anchor_recovered=True,
    )


def close_frozen_corpus(
    cache_dir: Path, *, authority_sources: AuthoritySourceReceipt
) -> CorpusReceipt:
    """Verify all six PDFs and return a deterministic, text-free receipt."""

    documents = tuple(
        verify_hearing(cache_dir / spec.filename, spec) for spec in HEARINGS
    )
    anchor = verify_accepted_anchor(cache_dir / f"{ANCHOR_ARTIFACT_ID}.pdf")
    return CorpusReceipt(
        schema_version="qc.nyc_crz_corpus_receipt.v1",
        corpus_id="NYC-CRZ-MVP-v1-six-hearing-corpus",
        workbench_revision=WORKBENCH_REVISION,
        authority_sources=authority_sources,
        authority_sources_verified=True,
        extraction_engine="pypdf",
        extraction_engine_version=pypdf.__version__,
        documents=documents,
        document_count=6,
        total_pages=EXPECTED_TOTAL_PAGES,
        total_bytes=EXPECTED_TOTAL_BYTES,
        accepted_anchor=anchor,
        source_material_persisted=False,
    )


def write_corpus_receipt(receipt: CorpusReceipt, output_path: Path) -> None:
    """Write canonical JSON only after the complete corpus validates."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(
        receipt.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        indent=2,
        allow_nan=False,
    )
    output_path.write_text(payload + "\n", encoding="utf-8")
