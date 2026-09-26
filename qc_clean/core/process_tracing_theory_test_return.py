"""Typed QC consumer for one publication-aware Process Tracing theory test."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ProcessTracingArtifactBindingRead(_StrictModel):
    artifact_id: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ProcessTracingTheoryTargetRead(_StrictModel):
    repository: Literal["qualitative_coding"]
    revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    theory_id: str = Field(min_length=1)
    theory_version: Literal["p5-v1"]
    theory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    proposition_id: Literal["P5"]
    authoritative_wording: str = Field(min_length=20)
    hypothesis_id: str = Field(min_length=1)


class ProcessTracingCaseScopeRead(_StrictModel):
    case_name: str
    research_question: str
    focal_window: str
    outcome: str
    selection_and_scope_limits: list[str] = Field(min_length=1)


class ProcessTracingSourceRead(_StrictModel):
    source_id: str
    title: str
    source_group: str
    source_kind: str
    status: str
    evidence_count: int = Field(ge=0)


class ProcessTracingEvidenceAnchorRead(_StrictModel):
    evidence_id: str
    description: str
    source_id: str
    source_title: str
    source_span_id: str | None = None
    source_quote: str | None = None


class ProcessTracingEvidencePacketRead(_StrictModel):
    source_count: int = Field(ge=1)
    evidence_count: int = Field(ge=1)
    sources: list[ProcessTracingSourceRead] = Field(min_length=1)
    selected_evidence: list[ProcessTracingEvidenceAnchorRead] = Field(min_length=1)
    high_priority_gaps: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_identity_and_counts(self) -> "ProcessTracingEvidencePacketRead":
        source_ids = [item.source_id for item in self.sources]
        evidence_ids = [item.evidence_id for item in self.selected_evidence]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Process Tracing return duplicates source IDs")
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("Process Tracing return duplicates evidence IDs")
        if self.source_count != len(self.sources):
            raise ValueError("Process Tracing source count does not match sources")
        unknown_sources = {item.source_id for item in self.selected_evidence} - set(
            source_ids
        )
        if unknown_sources:
            raise ValueError("Selected Process Tracing evidence has an unknown source")
        return self


class ProcessTracingPublicationFailureRead(_StrictModel):
    claim_id: str
    target_id: str
    claim_text: str
    source_field: str
    disposition: Literal["overstated", "unsupported"]
    reasoning: str


class ProcessTracingPublicationGateRead(_StrictModel):
    status: Literal["accepted", "blocked"]
    public_conclusion_status: Literal["available", "withheld_pending_repair"]
    failed_claims: list[ProcessTracingPublicationFailureRead]

    @model_validator(mode="after")
    def validate_gate(self) -> "ProcessTracingPublicationGateRead":
        if self.status == "blocked":
            if self.public_conclusion_status != "withheld_pending_repair":
                raise ValueError("Blocked publication must remain visibly withheld")
            if not self.failed_claims:
                raise ValueError("Blocked publication requires an exact failed claim")
        elif self.public_conclusion_status != "available" or self.failed_claims:
            raise ValueError("Accepted publication gate has inconsistent failure state")
        return self


class ProcessTracingHypothesisAppraisalRead(_StrictModel):
    hypothesis_id: str
    description: str
    is_theory_target: bool
    status: str
    robustness: str
    reasoning: str


class ProcessTracingMechanismEdgeRead(_StrictModel):
    edge_id: str
    source_stage: str
    target_stage: str
    relationship: str
    status: str
    evidence_ids: list[str]
    missing_test: str | None = None


class ProcessTracingMethodAppraisalRead(_StrictModel):
    inference_mode: str
    inference_status: str
    theory_evidence_relationship: str
    publication_gate: ProcessTracingPublicationGateRead
    target_status: str
    hypothesis_appraisals: list[ProcessTracingHypothesisAppraisalRead] = Field(
        min_length=1
    )
    rival_pairs_without_discriminators: list[tuple[str, str]]
    grade_cap_applied: bool
    mechanism_edges: list[ProcessTracingMechanismEdgeRead] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_target(self) -> "ProcessTracingMethodAppraisalRead":
        targets = [item for item in self.hypothesis_appraisals if item.is_theory_target]
        if len(targets) != 1:
            raise ValueError("Process Tracing return requires one target appraisal")
        if targets[0].status != self.target_status:
            raise ValueError("Target status disagrees with its hypothesis appraisal")
        return self


class ProcessTracingReviewedFindingRead(_StrictModel):
    finding_id: str
    wording: str
    evidence_ids: list[str] = Field(min_length=1)


class ProcessTracingUnresolvedQuestionRead(_StrictModel):
    question_id: str
    wording: str
    mechanism_edge_ids: list[str]
    rival_pairs: list[tuple[str, str]]
    source_gap_labels: list[str]


class ProcessTracingTheoryUpdateRead(_StrictModel):
    disposition: Literal[
        "retain_unconfirmed",
        "revision_required",
        "rejection_proposed",
        "withhold",
    ]
    headline: str
    summary: str
    findings: list[ProcessTracingReviewedFindingRead] = Field(min_length=1)
    unresolved: list[ProcessTracingUnresolvedQuestionRead] = Field(min_length=1)
    allowed_uses: list[str] = Field(min_length=1)
    excluded_inferences: list[str] = Field(min_length=1)


class ProcessTracingTheoryTestReturnRead(_StrictModel):
    """Public, method-owned appraisal returned to QC without a shared score."""

    schema_version: Literal["pt_theory_test_return_v1"]
    return_id: str
    producer_repository: Literal["process_tracing"]
    analysis_repository_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    result_artifact: ProcessTracingArtifactBindingRead
    central_review_artifact: ProcessTracingArtifactBindingRead
    theory_input_receipt_artifact: ProcessTracingArtifactBindingRead
    target: ProcessTracingTheoryTargetRead
    case_scope: ProcessTracingCaseScopeRead
    evidence_packet: ProcessTracingEvidencePacketRead
    method_appraisal: ProcessTracingMethodAppraisalRead
    theory_update: ProcessTracingTheoryUpdateRead

    @model_validator(mode="after")
    def validate_bounded_p5_return(self) -> "ProcessTracingTheoryTestReturnRead":
        target_appraisal = next(
            item
            for item in self.method_appraisal.hypothesis_appraisals
            if item.is_theory_target
        )
        if target_appraisal.hypothesis_id != self.target.hypothesis_id:
            raise ValueError("Theory target and method target disagree")
        selected_ids = {
            item.evidence_id for item in self.evidence_packet.selected_evidence
        }
        missing = {
            evidence_id
            for finding in self.theory_update.findings
            for evidence_id in finding.evidence_ids
            if evidence_id not in selected_ids
        }
        if missing:
            raise ValueError("Theory update references unavailable selected evidence")
        if self.method_appraisal.publication_gate.status == "blocked":
            if self.theory_update.disposition in {
                "revision_required",
                "rejection_proposed",
            }:
                raise ValueError(
                    "A publication-blocked PT result cannot force QC theory revision"
                )
        if self.method_appraisal.target_status == "indeterminate" and (
            self.theory_update.disposition != "retain_unconfirmed"
        ):
            raise ValueError(
                "An indeterminate P5 appraisal must retain the theory unconfirmed"
            )
        return self
