"""Strict synthetic-first contracts for governed plain-text sanitization."""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


ReleaseClass = Literal["local_only", "controlled_review", "public"]
SourceKind = Literal["restricted", "public_source", "synthetic_fixture"]
SanitizationAction = Literal[
    "redact",
    "generalize",
    "pseudonymize",
    "retain",
    "not_identifier",
]
SanitizationState = Literal[
    "draft",
    "inventoried",
    "candidates_ready",
    "decisions_in_review",
    "transformations_approved",
    "sanitized_built",
    "verification_passed",
    "release_approved",
]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

_LEGAL_TRANSITIONS: dict[str, str] = {
    "draft": "inventoried",
    "inventoried": "candidates_ready",
    "candidates_ready": "decisions_in_review",
    "decisions_in_review": "transformations_approved",
    "transformations_approved": "sanitized_built",
    "sanitized_built": "verification_passed",
    "verification_passed": "release_approved",
}


class StrictModel(BaseModel):
    """Base model for strict producer-owned sanitization contracts."""

    model_config = ConfigDict(extra="forbid")


class SanitizationError(ValueError):
    """Fail-loud sanitizer error carrying a stable code."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.message = message
        super().__init__(f"{code}: {message}")


class SanitizationProtocolV1(StrictModel):
    """Human-approved purpose, authority, and release boundary."""

    schema_version: Literal[1] = Field(description="Protocol schema version")
    package_type: Literal["sanitization_protocol"] = Field(
        description="Protocol discriminator"
    )
    protocol_id: str = Field(min_length=1, description="Stable protocol identifier")
    revision_id: str = Field(min_length=1, description="Sanitization revision identifier")
    purpose: str = Field(min_length=1, description="Authorized sanitization purpose")
    release_class: ReleaseClass = Field(description="Maximum requested release class")
    source_kind: SourceKind = Field(
        default="restricted",
        description="Declared source class used by release-policy gates",
    )
    source_authority_confirmed: bool = Field(
        description="Human confirmation that source access is authorized"
    )
    source_authority_label: str = Field(
        min_length=1,
        description="Human or stable redacted source-authority label",
    )
    network_detection_allowed: Literal[False] = Field(
        description="Plan 243 forbids network-backed detection"
    )
    approved_by: str = Field(min_length=1, description="Human protocol approver")
    approved_at: str = Field(min_length=1, description="Protocol approval timestamp")
    public_release_approved: bool = Field(
        default=False,
        description="Explicit human approval for a public synthetic-fixture package",
    )
    public_release_approved_by: str | None = Field(
        default=None,
        description="Human public-release approver; required for public synthetic fixtures",
    )
    public_release_approved_at: str | None = Field(
        default=None,
        description="Public-release approval timestamp",
    )


class SanitizationSourceV1(StrictModel):
    """Explicit restricted input reference and expected content hash."""

    doc_id: str = Field(min_length=1, description="Stable document identifier")
    path: str = Field(min_length=1, description="Explicit restricted source path")
    expected_sha256: Sha256 = Field(description="Expected SHA-256 of UTF-8 text")


class IdentifierCandidateV1(StrictModel):
    """One proposed identifier span, without the plaintext value."""

    candidate_id: str = Field(min_length=1, description="Stable candidate identifier")
    doc_id: str = Field(min_length=1, description="Source document identifier")
    start_char: int = Field(ge=0, description="Inclusive source character offset")
    end_char: int = Field(gt=0, description="Exclusive source character offset")
    span_sha256: Sha256 = Field(description="SHA-256 of the source span")
    category: str = Field(min_length=1, description="Identifier-risk category")
    detector: str = Field(min_length=1, description="Detector or fixture provenance")
    reason: str = Field(min_length=1, description="Reason the span needs review")

    @model_validator(mode="after")
    def _validate_offsets(self) -> "IdentifierCandidateV1":
        if self.end_char <= self.start_char:
            raise ValueError("end_char must be greater than start_char")
        return self


class DeidentificationDecisionV1(StrictModel):
    """One explicit human decision for a candidate."""

    candidate_id: str = Field(min_length=1, description="Candidate being decided")
    action: SanitizationAction = Field(description="Approved disposition")
    replacement: str | None = Field(
        default=None,
        description="Approved replacement for content-changing actions",
    )
    rationale: str = Field(min_length=1, description="Human decision rationale")
    reviewer: str = Field(min_length=1, description="Human or stable redacted reviewer")
    reviewer_kind: Literal["human"] = Field(description="Human-only review assertion")
    decided_at: str = Field(min_length=1, description="Decision timestamp")

    @model_validator(mode="after")
    def _validate_replacement(self) -> "DeidentificationDecisionV1":
        changes_content = self.action in {"redact", "generalize", "pseudonymize"}
        if changes_content and not self.replacement:
            raise ValueError(f"action={self.action} requires a non-empty replacement")
        if not changes_content and self.replacement is not None:
            raise ValueError(f"action={self.action} must not include a replacement")
        return self


class ResidualRiskInputV1(StrictModel):
    """Human-accepted residual-risk input for the revision."""

    record_id: str = Field(min_length=1, description="Stable risk record identifier")
    risks: list[str] = Field(description="Named remaining disclosure risks")
    mitigations: list[str] = Field(description="Mitigations and release constraints")
    accepted_by: str = Field(min_length=1, description="Human risk acceptor")
    accepted_at: str = Field(min_length=1, description="Risk acceptance timestamp")


class SanitizationRunRequestV1(StrictModel):
    """Complete explicit input for one deterministic plain-text run."""

    schema_version: Literal[1] = Field(description="Run-request schema version")
    package_type: Literal["sanitization_run_request"] = Field(
        description="Run-request discriminator"
    )
    producer_commit: str = Field(min_length=1, description="Producer Git commit or label")
    generation_command: str = Field(min_length=1, description="Reproduction command")
    protocol: SanitizationProtocolV1 = Field(description="Human-approved protocol")
    sources: list[SanitizationSourceV1] = Field(min_length=1, description="Explicit sources")
    candidates: list[IdentifierCandidateV1] = Field(
        description="Identifier candidates already surfaced for human review"
    )
    decisions: list[DeidentificationDecisionV1] = Field(
        description="Human-authored candidate decisions"
    )
    residual_risk: ResidualRiskInputV1 = Field(
        description="Human-accepted residual-risk record"
    )


class RawInventoryDocumentV1(StrictModel):
    """Restricted source inventory row."""

    doc_id: str = Field(description="Stable document identifier")
    source_path: str = Field(description="Restricted source path")
    source_sha256: Sha256 = Field(description="Observed source SHA-256")
    size_bytes: int = Field(ge=0, description="UTF-8 source size")
    char_count: int = Field(ge=0, description="Source character count")
    media_type: Literal["text/plain"] = Field(description="Supported source media type")


class RawInventoryV1(StrictModel):
    """Restricted hash inventory bound to the protocol."""

    schema_version: Literal[1] = 1
    package_type: Literal["raw_inventory"] = "raw_inventory"
    state: Literal["inventoried"] = "inventoried"
    protocol_sha256: Sha256
    documents: list[RawInventoryDocumentV1]


class IdentifierCandidateSetV1(StrictModel):
    """Restricted candidate set with provenance bindings."""

    schema_version: Literal[1] = 1
    package_type: Literal["identifier_candidate_set"] = "identifier_candidate_set"
    state: Literal["candidates_ready"] = "candidates_ready"
    protocol_sha256: Sha256
    inventory_sha256: Sha256
    candidates: list[IdentifierCandidateV1]


class DeidentificationDecisionLogV1(StrictModel):
    """Restricted approved decision set."""

    schema_version: Literal[1] = 1
    package_type: Literal["deidentification_decision_log"] = (
        "deidentification_decision_log"
    )
    state: Literal["transformations_approved"] = "transformations_approved"
    protocol_sha256: Sha256
    inventory_sha256: Sha256
    candidates_sha256: Sha256
    decisions: list[DeidentificationDecisionV1]
    approved_by: str
    approved_at: str


class TransformationEntryV1(StrictModel):
    """Restricted record of one approved applied transformation."""

    candidate_id: str
    doc_id: str
    action: SanitizationAction
    start_char: int
    end_char: int
    before_span_sha256: Sha256
    after_span_sha256: Sha256


class SanitizedWorkspaceDocumentV1(StrictModel):
    """Restricted sanitized document locator and hash."""

    doc_id: str
    path: str
    sha256: Sha256
    size_bytes: int
    char_count: int


class TransformationLogV1(StrictModel):
    """Restricted log binding decisions to sanitized outputs."""

    schema_version: Literal[1] = 1
    package_type: Literal["transformation_log"] = "transformation_log"
    state: Literal["sanitized_built"] = "sanitized_built"
    decision_log_sha256: Sha256
    documents: list[SanitizedWorkspaceDocumentV1]
    transformations: list[TransformationEntryV1]


class SanitizationValidationReportV1(StrictModel):
    """Release-safe verification report."""

    schema_version: Literal[1] = 1
    package_type: Literal["sanitization_validation_report"] = (
        "sanitization_validation_report"
    )
    state: Literal["verification_passed"] = "verification_passed"
    status: Literal["pass", "fail"]
    document_count: int
    candidate_count: int
    decision_count: int
    transformation_count: int
    failure_count: int
    failures: list[dict[str, str]]
    caveat: str


class ResidualRiskRecordV1(StrictModel):
    """Release-safe residual-risk disclosure."""

    schema_version: Literal[1] = 1
    package_type: Literal["residual_risk_record"] = "residual_risk_record"
    record_id: str
    release_class: ReleaseClass
    risks: list[str]
    mitigations: list[str]
    accepted_by: str
    accepted_at: str
    caveat: str


class ReleaseDecisionSummaryV1(StrictModel):
    """Release-safe aggregate approval summary."""

    schema_version: Literal[1] = 1
    package_type: Literal["release_decision_summary"] = "release_decision_summary"
    release_class: ReleaseClass
    source_kind: SourceKind
    reviewed_candidate_count: int
    transformed_candidate_count: int
    retained_candidate_count: int
    protocol_approved_by: str
    residual_risk_accepted_by: str
    public_release_approved_by: str | None
    role_overlap: bool
    decision: Literal["local_only_approved", "public_approved"]
    caveat: str


class SanitizedPackageArtifactV1(StrictModel):
    """One release-safe package artifact hash."""

    path: str
    size_bytes: int
    sha256: Sha256


class SanitizedCorpusManifestV1(StrictModel):
    """Self-hashed release-safe sanitized corpus manifest."""

    schema_version: Literal[1] = 1
    package_type: Literal["sanitized_corpus_manifest"] = "sanitized_corpus_manifest"
    state: Literal["release_approved"] = "release_approved"
    protocol_id: str
    revision_id: str
    release_class: Literal["local_only", "public"]
    source_kind: SourceKind
    document_count: int
    transformation_count: int
    validation_status: Literal["pass"]
    producer_commit: str
    generation_command: str
    artifacts: list[SanitizedPackageArtifactV1]
    manifest_sha256: Sha256
    caveats: list[str]


class SanitizationPackageVerificationV1(StrictModel):
    """Verification result for a release-safe sanitized package."""

    schema_version: Literal[1] = 1
    package_type: Literal["sanitized_package_verification"] = (
        "sanitized_package_verification"
    )
    status: Literal["pass", "fail"]
    checked_artifact_count: int
    failure_count: int
    failures: list[dict[str, str]]
    caveat: str


def validate_state_transition(current: SanitizationState, target: SanitizationState) -> None:
    """Reject an out-of-order workflow state transition."""
    if _LEGAL_TRANSITIONS.get(current) != target:
        raise SanitizationError(
            "invalid_state_transition",
            f"Cannot transition sanitization revision from {current} to {target}",
        )


def run_plain_text_sanitization(
    request: SanitizationRunRequestV1,
    *,
    restricted_workspace: str | Path,
    package_dir: str | Path,
) -> SanitizedCorpusManifestV1:
    """Run one deterministic, human-decided plain-text revision."""
    _validate_protocol(request.protocol)

    workspace = Path(restricted_workspace).resolve()
    package = Path(package_dir).resolve()
    if workspace == package or workspace in package.parents or package in workspace.parents:
        raise SanitizationError(
            "release_class_mismatch",
            "Restricted workspace and release package must be separate directories",
        )
    if package.exists() and any(package.iterdir()):
        raise SanitizationError(
            "output_not_empty",
            "Release package directory must be absent or empty",
        )

    safe_doc_ids = [_safe_id(source.doc_id) for source in request.sources]
    if len(safe_doc_ids) != len(set(safe_doc_ids)):
        raise SanitizationError(
            "release_path_invalid",
            "Document IDs collide after release-safe filename normalization",
        )
    for source in request.sources:
        source_path = Path(source.path).resolve()
        if package in source_path.parents:
            raise SanitizationError(
                "release_path_invalid",
                "Release package must be outside every raw source directory",
            )

    protocol_hash = _model_hash(request.protocol)
    source_texts, inventory = _inventory_sources(request, protocol_hash)
    inventory_hash = _model_hash(inventory)
    candidate_set = _validate_candidates(
        request,
        source_texts=source_texts,
        protocol_hash=protocol_hash,
        inventory_hash=inventory_hash,
    )
    candidate_hash = _model_hash(candidate_set)
    decision_log = _validate_decisions(
        request,
        protocol_hash=protocol_hash,
        inventory_hash=inventory_hash,
        candidate_hash=candidate_hash,
    )

    workspace.mkdir(parents=True, exist_ok=True)
    _write_model(workspace / "protocol.json", request.protocol)
    _write_model(workspace / "raw_inventory.json", inventory)
    _write_model(workspace / "candidate_set.json", candidate_set)
    _write_model(workspace / "decision_log.json", decision_log)

    package_documents = package / "documents"
    package_documents.mkdir(parents=True, exist_ok=True)
    transformation_log = _apply_transformations(
        request,
        source_texts=source_texts,
        decision_log=decision_log,
        document_output_dir=package_documents,
    )
    _write_model(workspace / "transformation_log.json", transformation_log)
    _reject_residual_transformed_values(
        request,
        source_texts=source_texts,
        package_documents=package_documents,
    )

    validation_report = SanitizationValidationReportV1(
        status="pass",
        document_count=len(request.sources),
        candidate_count=len(request.candidates),
        decision_count=len(request.decisions),
        transformation_count=len(transformation_log.transformations),
        failure_count=0,
        failures=[],
        caveat=(
            "Pass verifies declared hashes, references, decisions, and transformations "
            "for this synthetic-first workflow; it is not proof of anonymity, privacy "
            "compliance, publication authority, or methodological validity."
        ),
    )
    residual_risk = ResidualRiskRecordV1(
        record_id=request.residual_risk.record_id,
        release_class=request.protocol.release_class,
        risks=list(request.residual_risk.risks),
        mitigations=list(request.residual_risk.mitigations),
        accepted_by=request.residual_risk.accepted_by,
        accepted_at=request.residual_risk.accepted_at,
        caveat="Human acceptance records residual risk; it does not guarantee anonymity.",
    )
    changed_actions = {"redact", "generalize", "pseudonymize"}
    release_summary = ReleaseDecisionSummaryV1(
        release_class=request.protocol.release_class,
        source_kind=request.protocol.source_kind,
        reviewed_candidate_count=len(request.candidates),
        transformed_candidate_count=sum(
            decision.action in changed_actions for decision in request.decisions
        ),
        retained_candidate_count=sum(
            decision.action not in changed_actions for decision in request.decisions
        ),
        protocol_approved_by=request.protocol.approved_by,
        residual_risk_accepted_by=request.residual_risk.accepted_by,
        public_release_approved_by=request.protocol.public_release_approved_by,
        role_overlap=(
            request.protocol.approved_by == request.residual_risk.accepted_by
        ),
        decision=(
            "public_approved"
            if request.protocol.release_class == "public"
            else "local_only_approved"
        ),
        caveat=(
            "This approval covers only the declared hand-authored synthetic fixture; "
            "it does not authorize release of real or third-party data."
            if request.protocol.release_class == "public"
            else "This approval is local-only and does not authorize controlled or public release."
        ),
    )

    _write_model(package / "validation_report.json", validation_report)
    _write_model(package / "residual_risk.json", residual_risk)
    _write_model(package / "release_decision_summary.json", release_summary)
    _assert_release_json_boundary(request, package=package, source_texts=source_texts)

    artifact_paths = sorted(
        [*package_documents.glob("*.txt")]
        + [
            package / "validation_report.json",
            package / "residual_risk.json",
            package / "release_decision_summary.json",
        ]
    )
    artifacts = [_artifact(path, base=package) for path in artifact_paths]
    manifest = SanitizedCorpusManifestV1(
        protocol_id=request.protocol.protocol_id,
        revision_id=request.protocol.revision_id,
        release_class=request.protocol.release_class,
        source_kind=request.protocol.source_kind,
        document_count=len(request.sources),
        transformation_count=len(transformation_log.transformations),
        validation_status="pass",
        producer_commit=request.producer_commit,
        generation_command=request.generation_command,
        artifacts=artifacts,
        manifest_sha256="0" * 64,
        caveats=(
            [
                "This public package is limited to hand-authored synthetic fixture content under explicit human approval.",
                "It is not evidence that real data can be de-identified or publicly released safely.",
                "Sanitization does not establish anonymity, methodological validity, representativeness, endorsement, or SOTA status.",
            ]
            if request.protocol.release_class == "public"
            else [
                "This package is approved for local use only.",
                "Sanitization does not establish anonymity, publication authority, methodological validity, representativeness, endorsement, or SOTA status.",
            ]
        ),
    )
    manifest.manifest_sha256 = _manifest_hash(manifest)
    _write_model(package / "manifest.json", manifest)

    verification = load_and_verify_sanitized_package(package)
    if verification.status != "pass":
        raise SanitizationError(
            "sanitized_hash_mismatch",
            f"New package failed verification: {verification.failures}",
        )
    return manifest


def load_and_verify_sanitized_package(
    package_dir: str | Path,
) -> SanitizationPackageVerificationV1:
    """Load a sanitized package and verify manifest and artifact hashes."""
    package = Path(package_dir).resolve()
    failures: list[dict[str, str]] = []
    try:
        manifest_payload = json.loads(
            (package / "manifest.json").read_text(encoding="utf-8")
        )
        manifest = SanitizedCorpusManifestV1.model_validate(manifest_payload)
    except Exception as exc:
        return _verification_report([
            {"code": "invalid_manifest", "message": str(exc)}
        ], checked=0)

    if _manifest_hash(manifest) != manifest.manifest_sha256:
        failures.append({
            "code": "manifest_sha256_mismatch",
            "message": "Manifest self-hash does not match",
        })

    checked = 0
    expected_paths = {artifact.path for artifact in manifest.artifacts}
    actual_paths = {
        path.relative_to(package).as_posix()
        for path in package.rglob("*")
        if path.is_file() and path.name != "manifest.json"
    }
    if unlisted := sorted(actual_paths - expected_paths):
        failures.append({
            "code": "unlisted_artifact",
            "message": f"Package contains unlisted files: {unlisted}",
        })
    if missing_listings := sorted(expected_paths - actual_paths):
        failures.append({
            "code": "artifact_missing",
            "message": f"Manifest-listed files are missing: {missing_listings}",
        })
    for artifact in manifest.artifacts:
        relative = Path(artifact.path)
        if relative.is_absolute() or ".." in relative.parts:
            failures.append({
                "code": "release_path_invalid",
                "message": f"Unsafe artifact path: {artifact.path}",
            })
            continue
        path = package / relative
        if not path.is_file():
            failures.append({
                "code": "artifact_missing",
                "message": f"Missing artifact: {artifact.path}",
            })
            continue
        checked += 1
        payload = path.read_bytes()
        if len(payload) != artifact.size_bytes:
            failures.append({
                "code": "artifact_size_mismatch",
                "message": f"Size mismatch: {artifact.path}",
            })
        if _sha256_bytes(payload) != artifact.sha256:
            failures.append({
                "code": "artifact_sha256_mismatch",
                "message": f"SHA-256 mismatch: {artifact.path}",
            })
    return _verification_report(failures, checked=checked)


def _validate_protocol(protocol: SanitizationProtocolV1) -> None:
    if not protocol.source_authority_confirmed:
        raise SanitizationError(
            "source_authority_missing",
            "Human source authority must be explicitly confirmed",
        )
    if protocol.release_class == "local_only":
        return
    if protocol.release_class == "controlled_review":
        raise SanitizationError(
            "release_class_mismatch",
            "Controlled-review packaging is not implemented",
        )
    if protocol.source_kind != "synthetic_fixture":
        raise SanitizationError(
            "release_class_mismatch",
            "Public packaging is limited to explicitly declared synthetic fixtures",
        )
    if not (
        protocol.public_release_approved
        and protocol.public_release_approved_by
        and protocol.public_release_approved_at
    ):
        raise SanitizationError(
            "release_approval_missing",
            "Public synthetic packaging requires explicit human release approval",
        )


def _inventory_sources(
    request: SanitizationRunRequestV1,
    protocol_hash: str,
) -> tuple[dict[str, str], RawInventoryV1]:
    doc_counts = Counter(source.doc_id for source in request.sources)
    if duplicates := sorted(doc_id for doc_id, count in doc_counts.items() if count > 1):
        raise SanitizationError("decision_conflict", f"Duplicate doc_id values: {duplicates}")

    source_texts: dict[str, str] = {}
    documents: list[RawInventoryDocumentV1] = []
    for source in request.sources:
        path = Path(source.path).resolve()
        if path.suffix.lower() != ".txt":
            raise SanitizationError(
                "unsupported_document",
                f"Plan 243 supports plain-text .txt sources only: {path.name}",
            )
        try:
            raw_bytes = path.read_bytes()
            text = raw_bytes.decode("utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise SanitizationError(
                "unsupported_document",
                f"Could not read UTF-8 source for doc_id={source.doc_id}: {exc}",
            ) from exc
        actual_sha = _sha256_bytes(raw_bytes)
        if actual_sha != source.expected_sha256:
            raise SanitizationError(
                "source_hash_mismatch",
                f"Source hash mismatch for doc_id={source.doc_id}",
            )
        source_texts[source.doc_id] = text
        documents.append(RawInventoryDocumentV1(
            doc_id=source.doc_id,
            source_path=str(path),
            source_sha256=actual_sha,
            size_bytes=len(raw_bytes),
            char_count=len(text),
            media_type="text/plain",
        ))
    documents.sort(key=lambda document: document.doc_id)
    return source_texts, RawInventoryV1(
        protocol_sha256=protocol_hash,
        documents=documents,
    )


def _validate_candidates(
    request: SanitizationRunRequestV1,
    *,
    source_texts: dict[str, str],
    protocol_hash: str,
    inventory_hash: str,
) -> IdentifierCandidateSetV1:
    candidate_counts = Counter(candidate.candidate_id for candidate in request.candidates)
    if duplicates := sorted(
        candidate_id for candidate_id, count in candidate_counts.items() if count > 1
    ):
        raise SanitizationError(
            "decision_conflict",
            f"Duplicate candidate_id values: {duplicates}",
        )

    by_doc: dict[str, list[IdentifierCandidateV1]] = {}
    for candidate in request.candidates:
        if candidate.doc_id not in source_texts:
            raise SanitizationError(
                "decision_source_mismatch",
                f"Candidate references missing doc_id={candidate.doc_id}",
            )
        by_doc.setdefault(candidate.doc_id, []).append(candidate)

    for doc_id, candidates in by_doc.items():
        ordered = sorted(candidates, key=lambda item: (item.start_char, item.end_char))
        previous_end = -1
        for candidate in ordered:
            if candidate.start_char < previous_end:
                raise SanitizationError(
                    "invalid_or_overlapping_span",
                    f"Overlapping candidate spans in doc_id={doc_id}",
                )
            previous_end = candidate.end_char
        text = source_texts[doc_id]
        for candidate in ordered:
            if candidate.end_char > len(text):
                raise SanitizationError(
                    "invalid_or_overlapping_span",
                    f"Candidate span exceeds doc_id={doc_id}",
                )
            if _sha256_text(text[candidate.start_char:candidate.end_char]) != candidate.span_sha256:
                raise SanitizationError(
                    "decision_source_mismatch",
                    f"Candidate span hash mismatch for {candidate.candidate_id}",
                )

    return IdentifierCandidateSetV1(
        protocol_sha256=protocol_hash,
        inventory_sha256=inventory_hash,
        candidates=sorted(request.candidates, key=lambda item: item.candidate_id),
    )


def _validate_decisions(
    request: SanitizationRunRequestV1,
    *,
    protocol_hash: str,
    inventory_hash: str,
    candidate_hash: str,
) -> DeidentificationDecisionLogV1:
    candidate_ids = {candidate.candidate_id for candidate in request.candidates}
    decision_counts = Counter(decision.candidate_id for decision in request.decisions)
    if duplicates := sorted(
        candidate_id for candidate_id, count in decision_counts.items() if count > 1
    ):
        raise SanitizationError(
            "decision_conflict",
            f"Multiple decisions for candidates: {duplicates}",
        )
    decision_ids = set(decision_counts)
    if unknown := sorted(decision_ids - candidate_ids):
        raise SanitizationError(
            "decision_source_mismatch",
            f"Decisions reference missing candidates: {unknown}",
        )
    if unresolved := sorted(candidate_ids - decision_ids):
        raise SanitizationError(
            "candidate_unresolved",
            f"Candidates lack human decisions: {unresolved}",
        )
    return DeidentificationDecisionLogV1(
        protocol_sha256=protocol_hash,
        inventory_sha256=inventory_hash,
        candidates_sha256=candidate_hash,
        decisions=sorted(request.decisions, key=lambda item: item.candidate_id),
        approved_by=request.protocol.approved_by,
        approved_at=request.protocol.approved_at,
    )


def _apply_transformations(
    request: SanitizationRunRequestV1,
    *,
    source_texts: dict[str, str],
    decision_log: DeidentificationDecisionLogV1,
    document_output_dir: Path,
) -> TransformationLogV1:
    decisions = {decision.candidate_id: decision for decision in request.decisions}
    entries: list[TransformationEntryV1] = []
    output_documents: list[SanitizedWorkspaceDocumentV1] = []

    for doc_id, source_text in sorted(source_texts.items()):
        sanitized = source_text
        doc_candidates = sorted(
            (candidate for candidate in request.candidates if candidate.doc_id == doc_id),
            key=lambda item: item.start_char,
            reverse=True,
        )
        for candidate in doc_candidates:
            decision = decisions[candidate.candidate_id]
            if decision.action not in {"redact", "generalize", "pseudonymize"}:
                continue
            replacement = decision.replacement or ""
            sanitized = (
                sanitized[:candidate.start_char]
                + replacement
                + sanitized[candidate.end_char:]
            )
            entries.append(TransformationEntryV1(
                candidate_id=candidate.candidate_id,
                doc_id=doc_id,
                action=decision.action,
                start_char=candidate.start_char,
                end_char=candidate.end_char,
                before_span_sha256=candidate.span_sha256,
                after_span_sha256=_sha256_text(replacement),
            ))

        output_path = document_output_dir / f"{_safe_id(doc_id)}.txt"
        output_path.write_text(sanitized, encoding="utf-8")
        output_bytes = output_path.read_bytes()
        output_documents.append(SanitizedWorkspaceDocumentV1(
            doc_id=doc_id,
            path=str(output_path),
            sha256=_sha256_bytes(output_bytes),
            size_bytes=len(output_bytes),
            char_count=len(sanitized),
        ))

    return TransformationLogV1(
        decision_log_sha256=_model_hash(decision_log),
        documents=output_documents,
        transformations=sorted(entries, key=lambda item: item.candidate_id),
    )


def _safe_id(value: str) -> str:
    safe = "".join(character if character.isalnum() or character in "-_" else "_" for character in value)
    if not safe or safe in {".", ".."}:
        raise SanitizationError("release_path_invalid", f"Unsafe doc_id: {value!r}")
    return safe


def _reject_residual_transformed_values(
    request: SanitizationRunRequestV1,
    *,
    source_texts: dict[str, str],
    package_documents: Path,
) -> None:
    decisions = {decision.candidate_id: decision for decision in request.decisions}
    changed_actions = {"redact", "generalize", "pseudonymize"}
    transformed_values = {
        source_texts[candidate.doc_id][candidate.start_char:candidate.end_char]
        for candidate in request.candidates
        if decisions[candidate.candidate_id].action in changed_actions
    }
    sanitized_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(package_documents.glob("*.txt"))
    )
    if residual := sorted(value for value in transformed_values if value in sanitized_text):
        raise SanitizationError(
            "post_scan_candidate_unresolved",
            f"Approved transformed values remain in sanitized documents: {len(residual)}",
        )


def _assert_release_json_boundary(
    request: SanitizationRunRequestV1,
    *,
    package: Path,
    source_texts: dict[str, str],
) -> None:
    decisions = {decision.candidate_id: decision for decision in request.decisions}
    changed_actions = {"redact", "generalize", "pseudonymize"}
    forbidden_values = {
        source.path for source in request.sources
    } | {
        source_texts[candidate.doc_id][candidate.start_char:candidate.end_char]
        for candidate in request.candidates
        if decisions[candidate.candidate_id].action in changed_actions
    }
    release_json = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(package.glob("*.json"))
    )
    if leaked := sorted(value for value in forbidden_values if value in release_json):
        raise SanitizationError(
            "raw_value_leakage",
            f"Release-safe JSON contains {len(leaked)} forbidden raw value(s)",
        )


def _artifact(path: Path, *, base: Path) -> SanitizedPackageArtifactV1:
    payload = path.read_bytes()
    return SanitizedPackageArtifactV1(
        path=path.relative_to(base).as_posix(),
        size_bytes=len(payload),
        sha256=_sha256_bytes(payload),
    )


def _verification_report(
    failures: list[dict[str, str]],
    *,
    checked: int,
) -> SanitizationPackageVerificationV1:
    return SanitizationPackageVerificationV1(
        status="fail" if failures else "pass",
        checked_artifact_count=checked,
        failure_count=len(failures),
        failures=failures,
        caveat=(
            "Verification checks package structure and hashes only; it does not prove "
            "anonymity, publication authority, privacy compliance, or methodological validity."
        ),
    )


def _write_model(path: Path, model: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(model.model_dump(mode="json"), indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _model_hash(model: BaseModel) -> str:
    return _sha256_jsonable(model.model_dump(mode="json"))


def _manifest_hash(manifest: SanitizedCorpusManifestV1) -> str:
    payload = manifest.model_dump(mode="json")
    payload["manifest_sha256"] = ""
    return _sha256_jsonable(payload)


def _sha256_jsonable(payload: Any) -> str:
    return _sha256_text(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
