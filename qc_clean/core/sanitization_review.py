"""Staged sanitizer review-packet preparation without fabricated decisions."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.cli.utils.file_handler import read_file_content
from qc_clean.core.sanitization import (
    DeidentificationDecisionV1,
    IdentifierCandidateV1,
    ResidualRiskInputV1,
    SanitizationAction,
    SanitizationError,
    SanitizationProtocolV1,
    SanitizationRunRequestV1,
    SanitizationSourceV1,
)


DetectorName = Literal["interviewee_name", "title_date", "email", "phone"]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

_EMAIL_RE = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
_PHONE_RE = re.compile(
    r"(?<!\d)(?:(?:\+?1[ .-]?)?\(?\d{3}\)?[ .-])?\d{3}[ .-]\d{4}(?!\d)"
)
_INTERVIEWEE_RE = re.compile(
    r"\bINTERVIEW\s+WITH\s+([A-Z][A-Z .'-]{2,80}?)(?=\r?\n|$)",
    re.IGNORECASE | re.MULTILINE,
)
_TITLE_NAME_RE = re.compile(
    r"ORAL\s+HISTORY\s+TRANSCRIPT\s+([A-Z][A-Z .'-]{2,80}?)\s+INTERVIEWED\s+BY",
    re.IGNORECASE,
)
_TITLE_DATE_RE = re.compile(
    r"\b(?:(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2}(?:st|nd|rd|th)?,?\s+\d{4}|\d{1,2}\s+(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4})\b",
    re.IGNORECASE,
)


class StrictModel(BaseModel):
    """Strict producer contract base."""

    model_config = ConfigDict(extra="forbid")


class SanitizationReviewSourceV1(StrictModel):
    """Explicit public/restricted source reference and raw-byte hash."""

    doc_id: str = Field(min_length=1, description="Stable document identifier")
    path: str = Field(min_length=1, description="Explicit source path")
    expected_sha256: Sha256 = Field(description="Expected SHA-256 of raw source bytes")


class SanitizationReviewRequestV1(StrictModel):
    """Request for deterministic preparation up to the human decision gate."""

    schema_version: Literal[1] = Field(description="Request schema version")
    package_type: Literal["sanitization_review_request"] = Field(
        description="Request discriminator"
    )
    protocol: SanitizationProtocolV1 = Field(description="Approved source-use protocol")
    sources: list[SanitizationReviewSourceV1] = Field(
        min_length=1,
        description="Explicit source files",
    )
    detectors: list[DetectorName] = Field(
        min_length=1,
        description="Deterministic detectors to run",
    )

    @model_validator(mode="after")
    def _validate_unique_values(self) -> "SanitizationReviewRequestV1":
        doc_ids = [source.doc_id for source in self.sources]
        if len(doc_ids) != len(set(doc_ids)):
            raise ValueError("sources must use unique doc_id values")
        if len(self.detectors) != len(set(self.detectors)):
            raise ValueError("detectors must not contain duplicates")
        return self


class SanitizationReviewDocumentV1(StrictModel):
    """Restricted raw-to-normalized document lineage."""

    doc_id: str = Field(description="Stable document identifier")
    source_path: str = Field(description="Explicit source path; restricted workspace only")
    source_sha256: Sha256 = Field(description="Observed raw-byte SHA-256")
    normalized_path: str = Field(description="Normalized text path in restricted workspace")
    normalized_sha256: Sha256 = Field(description="Normalized UTF-8 text SHA-256")
    char_count: int = Field(ge=0, description="Normalized character count")
    source_format: str = Field(description="Original filename suffix")


class SanitizationReviewCandidateV1(StrictModel):
    """Restricted candidate row with local review context."""

    candidate_id: str = Field(description="Stable content-derived candidate ID")
    doc_id: str = Field(description="Normalized document identifier")
    start_char: int = Field(ge=0, description="Inclusive normalized-text offset")
    end_char: int = Field(gt=0, description="Exclusive normalized-text offset")
    span_sha256: Sha256 = Field(description="SHA-256 of candidate text")
    category: DetectorName = Field(description="Detector/category that produced the row")
    detector: str = Field(description="Deterministic detector implementation")
    quote_text: str = Field(description="Candidate text for restricted human review")
    context: str = Field(description="Bounded local context for restricted review")
    limitation: str = Field(description="Detector-specific false-positive/coverage caveat")


class PendingDecisionV1(StrictModel):
    """Unfilled decision template row; no approval may be inferred."""

    candidate_id: str = Field(description="Candidate awaiting human review")
    action: None = Field(default=None, description="Must be filled by a human later")
    replacement: None = Field(default=None, description="Must be filled when required")
    rationale: None = Field(default=None, description="Must be filled by a human")
    reviewer: None = Field(default=None, description="Must be filled by a human")
    reviewer_kind: None = Field(default=None, description="Must remain null until review")
    decided_at: None = Field(default=None, description="Must remain null until review")


class PendingDecisionTemplateV1(StrictModel):
    """Restricted empty human-decision template."""

    schema_version: Literal[1] = 1
    package_type: Literal["sanitization_decision_template"] = (
        "sanitization_decision_template"
    )
    state: Literal["decisions_in_review"] = "decisions_in_review"
    protocol_id: str
    revision_id: str
    review_packet_sha256: Sha256
    decisions: list[PendingDecisionV1]
    instruction: str


class SanitizationReviewPacketV1(StrictModel):
    """Restricted candidate packet stopping at the human decision gate."""

    schema_version: Literal[1] = 1
    package_type: Literal["sanitization_review_packet"] = "sanitization_review_packet"
    state: Literal["decisions_in_review"] = "decisions_in_review"
    protocol_id: str
    revision_id: str
    source_authority_label: str
    detectors: list[DetectorName]
    documents: list[SanitizationReviewDocumentV1]
    candidate_count: int
    candidates: list[SanitizationReviewCandidateV1]
    caveats: list[str]


class SanitizationResponseDecisionV1(StrictModel):
    """One human response row bound to a review candidate."""

    candidate_id: str = Field(min_length=1, description="Reviewed candidate ID")
    action: SanitizationAction = Field(description="Human disposition")
    replacement: str | None = Field(
        default=None,
        description="Human-approved replacement for content-changing actions",
    )
    rationale: str = Field(min_length=1, description="Human rationale")

    @model_validator(mode="after")
    def _validate_replacement(self) -> "SanitizationResponseDecisionV1":
        changes_content = self.action in {"redact", "generalize", "pseudonymize"}
        if changes_content and not self.replacement:
            raise ValueError(f"action={self.action} requires a replacement")
        if not changes_content and self.replacement is not None:
            raise ValueError(f"action={self.action} must not include a replacement")
        return self


class SanitizationReviewResponseV1(StrictModel):
    """Complete human response to one exact review packet."""

    schema_version: Literal[1] = Field(description="Response schema version")
    package_type: Literal["sanitization_review_response"] = Field(
        description="Response discriminator"
    )
    review_packet_sha256: Sha256 = Field(description="Canonical review packet hash")
    reviewer: str = Field(min_length=1, description="Human or stable redacted reviewer")
    reviewer_kind: Literal["human"] = Field(description="Human-only reviewer assertion")
    reviewed_at: str = Field(min_length=1, description="Review completion timestamp")
    decisions: list[SanitizationResponseDecisionV1] = Field(
        description="Exactly one human decision per packet candidate"
    )
    residual_risk: ResidualRiskInputV1 = Field(
        description="Human-accepted residual risk for the local-only run"
    )


def prepare_sanitization_review(
    request: SanitizationReviewRequestV1,
    *,
    workspace: str | Path,
) -> SanitizationReviewPacketV1:
    """Inventory, normalize, detect, and stop before human decisions."""
    if not request.protocol.source_authority_confirmed:
        raise SanitizationError(
            "source_authority_missing",
            "Human source authority must be explicitly confirmed",
        )
    if request.protocol.release_class != "local_only":
        raise SanitizationError(
            "release_class_mismatch",
            "Review preparation is local_only and does not approve a release",
        )

    output = Path(workspace).resolve()
    if output.exists() and any(output.iterdir()):
        raise SanitizationError("output_not_empty", "Review workspace must be absent or empty")
    normalized_dir = output / "normalized_sources"
    normalized_dir.mkdir(parents=True, exist_ok=True)

    documents: list[SanitizationReviewDocumentV1] = []
    candidates: list[SanitizationReviewCandidateV1] = []
    safe_ids: set[str] = set()
    for source in request.sources:
        path = Path(source.path).resolve()
        try:
            source_bytes = path.read_bytes()
        except OSError as exc:
            raise SanitizationError(
                "unsupported_document",
                f"Could not read source doc_id={source.doc_id}: {exc}",
            ) from exc
        actual_sha = _sha256_bytes(source_bytes)
        if actual_sha != source.expected_sha256:
            raise SanitizationError(
                "source_hash_mismatch",
                f"Source hash mismatch for doc_id={source.doc_id}",
            )
        safe_id = _safe_id(source.doc_id)
        if safe_id in safe_ids:
            raise SanitizationError(
                "release_path_invalid",
                "Document IDs collide after filename normalization",
            )
        safe_ids.add(safe_id)
        try:
            text = read_file_content(str(path))
        except Exception as exc:
            raise SanitizationError(
                "unsupported_document",
                f"Could not extract source doc_id={source.doc_id}: {exc}",
            ) from exc
        normalized_path = normalized_dir / f"{safe_id}.txt"
        normalized_path.write_text(text, encoding="utf-8")
        documents.append(SanitizationReviewDocumentV1(
            doc_id=source.doc_id,
            source_path=str(path),
            source_sha256=actual_sha,
            normalized_path=str(normalized_path),
            normalized_sha256=_sha256_text(text),
            char_count=len(text),
            source_format=path.suffix.lower(),
        ))
        candidates.extend(_detect_candidates(source.doc_id, text, request.detectors))

    candidates.sort(key=lambda row: (row.doc_id, row.start_char, row.category))
    packet = SanitizationReviewPacketV1(
        protocol_id=request.protocol.protocol_id,
        revision_id=request.protocol.revision_id,
        source_authority_label=request.protocol.source_authority_label,
        detectors=list(request.detectors),
        documents=sorted(documents, key=lambda row: row.doc_id),
        candidate_count=len(candidates),
        candidates=candidates,
        caveats=[
            "This packet is restricted review material and may contain public or private identifier text.",
            "Deterministic candidates are incomplete proposals with possible false positives; no sanitization decision or release approval has occurred.",
        ],
    )
    _write_model(output / "protocol.json", request.protocol)
    _write_model(output / "review_packet.json", packet)
    template = PendingDecisionTemplateV1(
        protocol_id=request.protocol.protocol_id,
        revision_id=request.protocol.revision_id,
        review_packet_sha256=_model_hash(packet),
        decisions=[
            PendingDecisionV1(candidate_id=candidate.candidate_id)
            for candidate in candidates
        ],
        instruction=(
            "A human reviewer must fill every decision in a new response artifact; "
            "null values are not approval and this template cannot build a package."
        ),
    )
    _write_model(output / "decision_template.json", template)
    return packet


def finalize_sanitization_review(
    *,
    review_workspace: str | Path,
    response: SanitizationReviewResponseV1,
    output_path: str | Path,
    producer_commit: str,
    generation_command: str,
) -> SanitizationRunRequestV1:
    """Bind a complete human response into a strict sanitizer run request."""
    workspace = Path(review_workspace).resolve()
    try:
        protocol = SanitizationProtocolV1.model_validate_json(
            (workspace / "protocol.json").read_text(encoding="utf-8")
        )
        packet = SanitizationReviewPacketV1.model_validate_json(
            (workspace / "review_packet.json").read_text(encoding="utf-8")
        )
    except (OSError, ValueError) as exc:
        raise SanitizationError(
            "invalid_review_workspace",
            f"Could not load bound review workspace: {exc}",
        ) from exc

    actual_packet_hash = _model_hash(packet)
    if response.review_packet_sha256 != actual_packet_hash:
        raise SanitizationError(
            "review_packet_hash_mismatch",
            "Response review_packet_sha256 does not match the review packet",
        )
    if (
        protocol.protocol_id != packet.protocol_id
        or protocol.revision_id != packet.revision_id
    ):
        raise SanitizationError(
            "decision_source_mismatch",
            "Protocol and review packet IDs do not match",
        )

    candidate_ids = {candidate.candidate_id for candidate in packet.candidates}
    decision_counts = Counter(decision.candidate_id for decision in response.decisions)
    if duplicates := sorted(
        candidate_id for candidate_id, count in decision_counts.items() if count > 1
    ):
        raise SanitizationError(
            "decision_conflict",
            f"Multiple response decisions for candidates: {duplicates}",
        )
    decision_ids = set(decision_counts)
    if unknown := sorted(decision_ids - candidate_ids):
        raise SanitizationError(
            "decision_source_mismatch",
            f"Response references missing candidates: {unknown}",
        )
    if unresolved := sorted(candidate_ids - decision_ids):
        raise SanitizationError(
            "candidate_unresolved",
            f"Review candidates lack human decisions: {unresolved}",
        )

    sources: list[SanitizationSourceV1] = []
    for document in packet.documents:
        normalized_path = Path(document.normalized_path)
        try:
            actual_hash = _sha256_bytes(normalized_path.read_bytes())
        except OSError as exc:
            raise SanitizationError(
                "source_hash_mismatch",
                f"Could not read normalized source doc_id={document.doc_id}: {exc}",
            ) from exc
        if actual_hash != document.normalized_sha256:
            raise SanitizationError(
                "source_hash_mismatch",
                f"Normalized source hash mismatch for doc_id={document.doc_id}",
            )
        sources.append(SanitizationSourceV1(
            doc_id=document.doc_id,
            path=str(normalized_path),
            expected_sha256=document.normalized_sha256,
        ))

    response_by_id = {
        decision.candidate_id: decision for decision in response.decisions
    }
    request = SanitizationRunRequestV1(
        schema_version=1,
        package_type="sanitization_run_request",
        producer_commit=producer_commit,
        generation_command=generation_command,
        protocol=protocol,
        sources=sources,
        candidates=[
            IdentifierCandidateV1(
                candidate_id=candidate.candidate_id,
                doc_id=candidate.doc_id,
                start_char=candidate.start_char,
                end_char=candidate.end_char,
                span_sha256=candidate.span_sha256,
                category=candidate.category,
                detector=candidate.detector,
                reason=candidate.limitation,
            )
            for candidate in packet.candidates
        ],
        decisions=[
            DeidentificationDecisionV1(
                candidate_id=candidate.candidate_id,
                action=response_by_id[candidate.candidate_id].action,
                replacement=response_by_id[candidate.candidate_id].replacement,
                rationale=response_by_id[candidate.candidate_id].rationale,
                reviewer=response.reviewer,
                reviewer_kind=response.reviewer_kind,
                decided_at=response.reviewed_at,
            )
            for candidate in packet.candidates
        ],
        residual_risk=response.residual_risk,
    )

    destination = Path(output_path)
    if destination.exists():
        raise SanitizationError(
            "output_not_empty",
            f"Finalized run request already exists: {destination}",
        )
    response_record = workspace / "review_response.json"
    if response_record.exists():
        raise SanitizationError(
            "output_not_empty",
            f"Review workspace already contains a finalized response: {response_record}",
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    _write_model(response_record, response)
    _write_model(destination, request)
    return request


def _detect_candidates(
    doc_id: str,
    text: str,
    detectors: list[DetectorName],
) -> list[SanitizationReviewCandidateV1]:
    rows: list[SanitizationReviewCandidateV1] = []
    seen: set[tuple[int, int, str]] = set()
    title_window = text[:4000]
    for detector in detectors:
        matches: list[tuple[int, int]] = []
        if detector == "email":
            matches = [(match.start(), match.end()) for match in _EMAIL_RE.finditer(text)]
        elif detector == "phone":
            matches = [(match.start(), match.end()) for match in _PHONE_RE.finditer(text)]
        elif detector == "title_date":
            matches = [
                (match.start(), match.end())
                for match in _TITLE_DATE_RE.finditer(title_window)
            ]
        elif detector == "interviewee_name":
            matches = [
                (match.start(1), match.end(1))
                for match in _INTERVIEWEE_RE.finditer(title_window)
            ]
            if not matches:
                matches = [
                    (match.start(1), match.end(1))
                    for match in _TITLE_NAME_RE.finditer(title_window)
                ]
        for start, end in matches:
            key = (start, end, detector)
            if key in seen:
                continue
            seen.add(key)
            quote = text[start:end]
            identity = f"{doc_id}:{start}:{end}:{detector}:{_sha256_text(quote)}"
            rows.append(SanitizationReviewCandidateV1(
                candidate_id=f"candidate:{_sha256_text(identity)[:24]}",
                doc_id=doc_id,
                start_char=start,
                end_char=end,
                span_sha256=_sha256_text(quote),
                category=detector,
                detector=f"deterministic_regex_v1:{detector}",
                quote_text=quote,
                context=text[max(0, start - 80):min(len(text), end + 80)],
                limitation=_limitation(detector),
            ))
    return rows


def _limitation(detector: DetectorName) -> str:
    return {
        "email": "Pattern-only detection may miss obfuscated addresses or flag prose-like strings.",
        "phone": "US-style pattern only; dates and other numeric strings can be false positives.",
        "interviewee_name": "Only names following an INTERVIEW WITH title marker are detected.",
        "title_date": "Only month-name dates in the first 4,000 normalized characters are detected.",
    }[detector]


def _safe_id(value: str) -> str:
    safe = "".join(
        character if character.isalnum() or character in "-_" else "_"
        for character in value
    )
    if not safe or safe in {".", ".."}:
        raise SanitizationError("release_path_invalid", f"Unsafe doc_id: {value!r}")
    return safe


def _write_model(path: Path, model: BaseModel) -> None:
    path.write_text(
        json.dumps(model.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _model_hash(model: BaseModel) -> str:
    payload = json.dumps(
        model.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    )
    return _sha256_text(payload)


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
