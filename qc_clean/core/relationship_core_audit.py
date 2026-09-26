"""Complete endpoint-passage audits for the selected relationship core."""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.relationship_consolidation import (
    RelationshipConsolidationCheckpoint,
    canonical_digest,
)
from qc_clean.core.relationship_core import (
    CoreRelationshipDecision,
    RelationshipCoreCandidate,
    RelationshipCoreCheckpoint,
    project_relationship_core_candidates,
    project_relationship_core_read,
)
from qc_clean.core.relationship_discovery import RelationshipDiscoveryCheckpoint
from qc_clean.core.relationship_evidence_audit import (
    RelationshipAuditProposal,
    RelationshipCandidateSet,
    project_relationship_candidate_set,
    validate_relationship_audit_proposal,
)
from qc_clean.schemas.domain import CodeRelationship, ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CoreRelationshipAuditEntry(_StrictModel):
    relationship_id: str
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    supporting_passage_ids: list[str] = Field(default_factory=list)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)
    logical_call_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)


class CoreRelationshipAuditPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_core_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    relationship_audits: list[CoreRelationshipAuditEntry] = Field(
        default_factory=list
    )

    @model_validator(mode="after")
    def require_unique_relationships_and_calls(self) -> "CoreRelationshipAuditPackage":
        relationship_ids = [item.relationship_id for item in self.relationship_audits]
        if len(relationship_ids) != len(set(relationship_ids)):
            raise ValueError("Core relationship audit repeats a relationship")
        logical_call_ids = [item.logical_call_id for item in self.relationship_audits]
        if len(logical_call_ids) != len(set(logical_call_ids)):
            raise ValueError("Core relationship audit repeats a logical call")
        trace_ids = [item.trace_id for item in self.relationship_audits]
        if len(trace_ids) != len(set(trace_ids)):
            raise ValueError("Core relationship audit repeats a trace")
        return self


class CoreRelationshipAuditRead(_StrictModel):
    selected_core_count: int = Field(ge=0)
    terminal_audit_count: int = Field(ge=0)
    promotable_relationship_count: int = Field(ge=0)
    zero_support_relationship_count: int = Field(ge=0)
    complete: bool
    missing_relationship_ids: list[str]
    zero_support_relationship_ids: list[str]
    supporting_passage_assignment_count: int = Field(ge=0)
    qualifying_passage_assignment_count: int = Field(ge=0)
    contradictory_passage_assignment_count: int = Field(ge=0)
    candidate_passage_appearance_count: int = Field(ge=0)
    supporting_documents_by_relationship: dict[str, int]


def relationship_core_checkpoint_sha256(
    checkpoint: RelationshipCoreCheckpoint,
) -> str:
    return canonical_digest(checkpoint.model_dump(mode="json"))


def project_core_code_relationship(
    candidate: RelationshipCoreCandidate,
    decision: CoreRelationshipDecision,
) -> CodeRelationship:
    if candidate.pair_id != decision.pair_id:
        raise ValueError("Core relationship candidate and decision do not match")
    if candidate.direction == "right_to_left":
        source_code_id = candidate.right_code_id
        target_code_id = candidate.left_code_id
    else:
        source_code_id = candidate.left_code_id
        target_code_id = candidate.right_code_id
    return CodeRelationship(
        id=candidate.pair_id,
        source_code_id=source_code_id,
        target_code_id=target_code_id,
        relationship_type=candidate.relationship_family,
        evidence=[candidate.rationale],
        conditions=[decision.selection_reason],
    )


def project_core_relationship_candidate_sets(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    consolidation: RelationshipConsolidationCheckpoint,
    core: RelationshipCoreCheckpoint,
) -> list[RelationshipCandidateSet]:
    read = project_relationship_core_read(state, discovery, consolidation, core)
    if not read.complete:
        raise ValueError("Core evidence audit requires complete core selection")
    candidate_by_id = {
        item.pair_id: item
        for item in project_relationship_core_candidates(state, discovery, consolidation)
    }
    return [
        project_relationship_candidate_set(
            state,
            project_core_code_relationship(candidate_by_id[item.pair_id], item),
        )
        for item in core.decisions
        if isinstance(item, CoreRelationshipDecision)
    ]


def validate_core_relationship_audit_entry(
    candidate_set: RelationshipCandidateSet,
    entry: CoreRelationshipAuditEntry,
) -> CoreRelationshipAuditEntry:
    if entry.relationship_id != candidate_set.relationship_id:
        raise ValueError("Core relationship audit identity does not match candidate")
    validated = validate_relationship_audit_proposal(
        candidate_set,
        RelationshipAuditProposal(
            candidate_set_sha256=entry.candidate_set_sha256,
            review_complete=True,
            supporting_passage_ids=entry.supporting_passage_ids,
            qualifying_passage_ids=entry.qualifying_passage_ids,
            contradictory_passage_ids=entry.contradictory_passage_ids,
        ),
    )
    if validated.relationship_id != entry.relationship_id:
        raise ValueError("Core relationship audit validation changed identity")
    return entry


def project_core_relationship_audit_read(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    consolidation: RelationshipConsolidationCheckpoint,
    core: RelationshipCoreCheckpoint,
    package: CoreRelationshipAuditPackage,
) -> CoreRelationshipAuditRead:
    if package.source_state_sha256 != discovery.source_state_sha256:
        raise ValueError("Core relationship audit source state drifted")
    if package.source_core_sha256 != relationship_core_checkpoint_sha256(core):
        raise ValueError("Core relationship audit selection checkpoint drifted")
    candidate_sets = project_core_relationship_candidate_sets(
        state, discovery, consolidation, core
    )
    by_id = {item.relationship_id: item for item in candidate_sets}
    audits = {item.relationship_id: item for item in package.relationship_audits}
    unknown = set(audits) - set(by_id)
    if unknown:
        raise ValueError(
            f"Core relationship audit references unknown relationships: {sorted(unknown)}"
        )
    for relationship_id, entry in audits.items():
        validate_core_relationship_audit_entry(by_id[relationship_id], entry)
    zero_support = sorted(
        relationship_id
        for relationship_id, entry in audits.items()
        if not entry.supporting_passage_ids
    )
    supporting_documents = {
        relationship_id: len(
            {
                passage.document_id
                for passage in by_id[relationship_id].passages
                if passage.passage_id in set(entry.supporting_passage_ids)
            }
        )
        for relationship_id, entry in audits.items()
    }
    disposition_counts: Counter[str] = Counter()
    for entry in audits.values():
        disposition_counts["supporting"] += len(entry.supporting_passage_ids)
        disposition_counts["qualifying"] += len(entry.qualifying_passage_ids)
        disposition_counts["contradictory"] += len(entry.contradictory_passage_ids)
    return CoreRelationshipAuditRead(
        selected_core_count=len(candidate_sets),
        terminal_audit_count=len(audits),
        promotable_relationship_count=len(audits) - len(zero_support),
        zero_support_relationship_count=len(zero_support),
        complete=len(audits) == len(candidate_sets),
        missing_relationship_ids=[
            item.relationship_id
            for item in candidate_sets
            if item.relationship_id not in audits
        ],
        zero_support_relationship_ids=zero_support,
        supporting_passage_assignment_count=disposition_counts["supporting"],
        qualifying_passage_assignment_count=disposition_counts["qualifying"],
        contradictory_passage_assignment_count=disposition_counts["contradictory"],
        candidate_passage_appearance_count=sum(
            len(item.passages) for item in candidate_sets
        ),
        supporting_documents_by_relationship=dict(sorted(supporting_documents.items())),
    )
