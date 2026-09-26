"""Hash-bound public projection of the audited semantic relationship core.

The source ``ProjectState`` remains unchanged.  This package records the
semantic decisions made by relationship discovery/consolidation/core selection
and the complete endpoint-passage audits, while deterministic projection owns
identity, source custody, exact counts, and the unrelated remainder.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.relationship_consolidation import (
    RelationshipConsolidationCheckpoint,
    canonical_digest,
    discovery_checkpoint_sha256,
    project_relationship_pair_candidates,
)
from qc_clean.core.relationship_core import (
    CoreRelationshipDecision,
    RelationshipCoreCheckpoint,
    consolidation_checkpoint_sha256,
    project_relationship_core_candidates,
    project_relationship_core_read,
)
from qc_clean.core.relationship_core_audit import (
    CoreRelationshipAuditPackage,
    project_core_code_relationship,
    project_core_relationship_audit_read,
    project_core_relationship_candidate_sets,
    relationship_core_checkpoint_sha256,
)
from qc_clean.core.relationship_discovery import RelationshipDiscoveryCheckpoint
from qc_clean.core.relationship_evidence_audit import (
    RelationshipAuditPackage,
    RelationshipEvidenceAudit,
    RelationshipEvidenceAuditPackageRead,
    project_relationship_evidence_audit,
)
from qc_clean.schemas.domain import CodeRelationship, ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PublicCoreRelationship(_StrictModel):
    pair_id: str = Field(min_length=1)
    left_code_id: str = Field(min_length=1)
    left_code_name: str = Field(min_length=1)
    right_code_id: str = Field(min_length=1)
    right_code_name: str = Field(min_length=1)
    source_code_id: str = Field(min_length=1)
    target_code_id: str = Field(min_length=1)
    direction: Literal["left_to_right", "right_to_left", "symmetric"]
    relationship_family: str = Field(min_length=1)
    relationship_label: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    analytic_role: Literal[
        "mechanism", "qualification", "tension", "contextual_variation"
    ]
    research_question_indices: list[int] = Field(min_length=1)
    selection_reason: str = Field(min_length=1)
    consolidation_candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    core_candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    supporting_passage_ids: list[str] = Field(min_length=1)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)
    audit_logical_call_id: str = Field(min_length=1)
    audit_trace_id: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_identity_and_sets(self) -> "PublicCoreRelationship":
        if self.left_code_id == self.right_code_id:
            raise ValueError("Public core relationship endpoints must differ")
        expected_endpoints = {self.left_code_id, self.right_code_id}
        if {self.source_code_id, self.target_code_id} != expected_endpoints:
            raise ValueError("Public core relationship direction does not cover its pair")
        if self.direction == "left_to_right" and (
            self.source_code_id != self.left_code_id
            or self.target_code_id != self.right_code_id
        ):
            raise ValueError("Public core left-to-right direction is inconsistent")
        if self.direction == "right_to_left" and (
            self.source_code_id != self.right_code_id
            or self.target_code_id != self.left_code_id
        ):
            raise ValueError("Public core right-to-left direction is inconsistent")
        if len(self.research_question_indices) != len(
            set(self.research_question_indices)
        ) or any(index < 1 for index in self.research_question_indices):
            raise ValueError("Public core relationship has invalid RQ references")
        for values in (
            self.supporting_passage_ids,
            self.qualifying_passage_ids,
            self.contradictory_passage_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("Public core relationship repeats a passage disposition")
        return self


class PublicRelationshipCorePackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_discovery_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_consolidation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_core_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_core_audit_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    selection_model_name: str = Field(min_length=1)
    selection_reasoning_effort: str = Field(min_length=1)
    selection_trace_id: str = Field(min_length=1)
    selection_logical_call_id: str = Field(min_length=1)
    selection_prompt_revision: str = Field(min_length=1)
    audit_model_name: str = Field(min_length=1)
    audit_reasoning_effort: str = Field(min_length=1)
    audit_trace_id: str = Field(min_length=1)
    audit_prompt_revision: str = Field(min_length=1)
    relationships: list[PublicCoreRelationship] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_relationships_and_calls(self) -> "PublicRelationshipCorePackage":
        pair_ids = [item.pair_id for item in self.relationships]
        if len(pair_ids) != len(set(pair_ids)):
            raise ValueError("Public relationship core repeats a pair")
        call_ids = [item.audit_logical_call_id for item in self.relationships]
        if len(call_ids) != len(set(call_ids)):
            raise ValueError("Public relationship core repeats an audit call")
        return self


def core_audit_package_sha256(package: CoreRelationshipAuditPackage) -> str:
    return canonical_digest(package.model_dump(mode="json"))


def build_public_relationship_core_package(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    consolidation: RelationshipConsolidationCheckpoint,
    core: RelationshipCoreCheckpoint,
    audit: CoreRelationshipAuditPackage,
) -> PublicRelationshipCorePackage:
    """Validate all source checkpoints and build the self-contained public artifact."""
    core_read = project_relationship_core_read(state, discovery, consolidation, core)
    audit_read = project_core_relationship_audit_read(
        state, discovery, consolidation, core, audit
    )
    if not core_read.complete or not audit_read.complete:
        raise ValueError("Public relationship core requires complete selection and audit")
    if audit_read.zero_support_relationship_count:
        raise ValueError("Public relationship core cannot promote a zero-support link")
    candidates = {
        item.pair_id: item
        for item in project_relationship_core_candidates(state, discovery, consolidation)
    }
    consolidation_candidates = {
        item.pair_id: item
        for item in project_relationship_pair_candidates(state, discovery)
    }
    candidate_sets = {
        item.relationship_id: item
        for item in project_core_relationship_candidate_sets(
            state, discovery, consolidation, core
        )
    }
    audits = {item.relationship_id: item for item in audit.relationship_audits}
    relationships: list[PublicCoreRelationship] = []
    for decision in core.decisions:
        if not isinstance(decision, CoreRelationshipDecision):
            continue
        candidate = candidates[decision.pair_id]
        source_relationship = project_core_code_relationship(candidate, decision)
        candidate_set = candidate_sets[decision.pair_id]
        audit_entry = audits[decision.pair_id]
        relationships.append(
            PublicCoreRelationship(
                pair_id=decision.pair_id,
                left_code_id=candidate.left_code_id,
                left_code_name=candidate.left_code_name,
                right_code_id=candidate.right_code_id,
                right_code_name=candidate.right_code_name,
                source_code_id=source_relationship.source_code_id,
                target_code_id=source_relationship.target_code_id,
                direction=candidate.direction,
                relationship_family=candidate.relationship_family,
                relationship_label=candidate.relationship_label,
                rationale=candidate.rationale,
                analytic_role=decision.core_role,
                research_question_indices=decision.research_question_indices,
                selection_reason=decision.selection_reason,
                consolidation_candidate_sha256=consolidation_candidates[
                    decision.pair_id
                ].candidate_sha256,
                core_candidate_sha256=candidate.candidate_sha256,
                candidate_set_sha256=candidate_set.candidate_set_sha256,
                supporting_passage_ids=audit_entry.supporting_passage_ids,
                qualifying_passage_ids=audit_entry.qualifying_passage_ids,
                contradictory_passage_ids=audit_entry.contradictory_passage_ids,
                audit_logical_call_id=audit_entry.logical_call_id,
                audit_trace_id=audit_entry.trace_id,
            )
        )
    return PublicRelationshipCorePackage(
        source_state_sha256=core.source_state_sha256,
        source_discovery_sha256=discovery_checkpoint_sha256(discovery),
        source_consolidation_sha256=consolidation_checkpoint_sha256(consolidation),
        source_core_sha256=relationship_core_checkpoint_sha256(core),
        source_core_audit_sha256=core_audit_package_sha256(audit),
        analytic_goal_sha256=core.analytic_goal_sha256,
        selection_model_name=core.model_name,
        selection_reasoning_effort=core.reasoning_effort,
        selection_trace_id=core.trace_id,
        selection_logical_call_id=core.logical_call_id,
        selection_prompt_revision=core.prompt_revision,
        audit_model_name=audit.model_name,
        audit_reasoning_effort=audit.reasoning_effort,
        audit_trace_id=audit.trace_id,
        audit_prompt_revision=audit.prompt_revision,
        relationships=relationships,
    )


def project_public_relationship_core(
    state: ProjectState,
    package: PublicRelationshipCorePackage,
    *,
    source_state_sha256: str,
) -> RelationshipEvidenceAuditPackageRead:
    """Re-derive exact source passages and counts from one installed core package."""
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("Public relationship core source state drifted")
    frozen_goal = state.last_run_analytic_goal
    if frozen_goal is None or frozen_goal.goal_sha256 != package.analytic_goal_sha256:
        raise ValueError("Public relationship core analytic goal drifted")
    active_codes = {
        item.id: item.name for item in state.codebook.codes if not item.deprecated
    }
    relationships: list[CodeRelationship] = []
    audits: list[RelationshipEvidenceAudit] = []
    for item in package.relationships:
        expected_pair_id = "pair:" + canonical_digest(
            {
                "left_code_id": min(item.left_code_id, item.right_code_id),
                "right_code_id": max(item.left_code_id, item.right_code_id),
            }
        )
        if item.pair_id != expected_pair_id:
            raise ValueError(f"Public relationship pair identity drifted: {item.pair_id}")
        if (
            active_codes.get(item.left_code_id) != item.left_code_name
            or active_codes.get(item.right_code_id) != item.right_code_name
        ):
            raise ValueError(f"Public relationship code identity drifted: {item.pair_id}")
        if any(
            index > len(frozen_goal.goal.research_questions)
            for index in item.research_question_indices
        ):
            raise ValueError(f"Public relationship RQ reference drifted: {item.pair_id}")
        relationship = CodeRelationship(
            id=item.pair_id,
            source_code_id=item.source_code_id,
            target_code_id=item.target_code_id,
            relationship_type=item.relationship_family,
            evidence=[item.rationale],
            # The accepted audit candidate used this value in the legacy
            # ``conditions`` slot.  Reproduce it only to verify the frozen
            # candidate digest, then project it through its truthful
            # ``selection_reason`` field below.
            conditions=[item.selection_reason],
        )
        relationships.append(relationship)
        audits.append(
            RelationshipEvidenceAudit(
                relationship_id=item.pair_id,
                candidate_set_sha256=item.candidate_set_sha256,
                supporting_passage_ids=item.supporting_passage_ids,
                qualifying_passage_ids=item.qualifying_passage_ids,
                contradictory_passage_ids=item.contradictory_passage_ids,
            )
        )
    projected = project_relationship_evidence_audit(
        state,
        RelationshipAuditPackage(
            source_state_sha256=package.source_state_sha256,
            model_name=package.audit_model_name,
            reasoning_effort=package.audit_reasoning_effort,
            trace_id=package.audit_trace_id,
            prompt_revision=package.audit_prompt_revision,
            relationship_audits=audits,
        ),
        relationships=relationships,
    )
    metadata = {item.pair_id: item for item in package.relationships}
    enriched = []
    for row in projected.relationships:
        item = metadata[row.relationship_id]
        if row.supporting_passage_count < 1:
            raise ValueError(f"Public relationship has no direct support: {row.relationship_id}")
        enriched.append(
            row.model_copy(
                update={
                    "relationship_label": item.relationship_label,
                    "direction": item.direction,
                    "analytic_role": item.analytic_role,
                    "research_question_indices": item.research_question_indices,
                    "selection_reason": item.selection_reason,
                    "conditions": [],
                    "selection_logical_call_id": package.selection_logical_call_id,
                    "audit_logical_call_id": item.audit_logical_call_id,
                }
            )
        )
    return projected.model_copy(update={"relationships": enriched})
