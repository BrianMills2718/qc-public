"""Project a complete relationship catalog into an RQ-useful semantic core."""

from __future__ import annotations

from collections import Counter
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from qc_clean.core.relationship_consolidation import (
    RelationshipConsolidationCheckpoint,
    RelationshipPairCandidate,
    RetainedPairDecision,
    canonical_digest,
    discovery_checkpoint_sha256,
    project_relationship_consolidation_read,
    project_relationship_pair_candidates,
)
from qc_clean.core.relationship_discovery import RelationshipDiscoveryCheckpoint
from qc_clean.schemas.domain import ProjectState


CoreRole = Literal["mechanism", "qualification", "tension", "contextual_variation"]
CatalogOnlyReason = Literal[
    "redundant",
    "too_local_for_core",
    "descriptive_without_explanatory_value",
    "not_material_to_declared_questions",
]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RelationshipCoreCandidate(_StrictModel):
    pair_id: str
    left_code_id: str
    left_code_name: str
    right_code_id: str
    right_code_name: str
    direction: Literal["left_to_right", "right_to_left", "symmetric"]
    relationship_family: str
    relationship_label: str
    rationale: str
    evidence_passage_ids: list[str] = Field(min_length=1)
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class CoreRelationshipDecision(_StrictModel):
    pair_id: str
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["core"]
    core_role: CoreRole
    research_question_indices: list[int] = Field(min_length=1)
    selection_reason: str = Field(min_length=1)


class CatalogOnlyRelationshipDecision(_StrictModel):
    pair_id: str
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["catalog_only"]
    reason: CatalogOnlyReason


RelationshipCoreDecision = Annotated[
    CoreRelationshipDecision | CatalogOnlyRelationshipDecision,
    Field(discriminator="status"),
]
CORE_DECISION_ADAPTER = TypeAdapter(RelationshipCoreDecision)


class RelationshipCoreCheckpoint(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_discovery_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_consolidation_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    candidate_catalog_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    decisions: list[RelationshipCoreDecision] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_pairs(self) -> "RelationshipCoreCheckpoint":
        pair_ids = [item.pair_id for item in self.decisions]
        if len(pair_ids) != len(set(pair_ids)):
            raise ValueError("Relationship core repeats a pair decision")
        return self


class RelationshipCoreRead(_StrictModel):
    catalog_relationship_count: int = Field(ge=0)
    terminal_relationship_count: int = Field(ge=0)
    core_relationship_count: int = Field(ge=0)
    catalog_only_relationship_count: int = Field(ge=0)
    complete: bool
    missing_pair_ids: list[str]
    core_by_role: dict[str, int]
    core_by_research_question: dict[str, int]
    catalog_only_by_reason: dict[str, int]


def consolidation_checkpoint_sha256(
    checkpoint: RelationshipConsolidationCheckpoint,
) -> str:
    return canonical_digest(checkpoint.model_dump(mode="json"))


def _candidate_from_decision(
    pair: RelationshipPairCandidate, decision: RetainedPairDecision
) -> RelationshipCoreCandidate:
    digest = canonical_digest(
        {
            "pair_id": pair.pair_id,
            "left_code_id": pair.left_code.code_id,
            "right_code_id": pair.right_code.code_id,
            "direction": decision.direction,
            "relationship_family": decision.relationship_family,
            "relationship_label": decision.relationship_label,
            "rationale": decision.rationale,
            "evidence_passage_ids": decision.evidence_passage_ids,
            "consolidation_candidate_sha256": decision.candidate_sha256,
        }
    )
    return RelationshipCoreCandidate(
        pair_id=pair.pair_id,
        left_code_id=pair.left_code.code_id,
        left_code_name=pair.left_code.name,
        right_code_id=pair.right_code.code_id,
        right_code_name=pair.right_code.name,
        direction=decision.direction,
        relationship_family=decision.relationship_family,
        relationship_label=decision.relationship_label,
        rationale=decision.rationale,
        evidence_passage_ids=decision.evidence_passage_ids,
        candidate_sha256=digest,
    )


def project_relationship_core_candidates(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    consolidation: RelationshipConsolidationCheckpoint,
) -> list[RelationshipCoreCandidate]:
    """Return every retained relationship exactly once in stable pair order."""
    read = project_relationship_consolidation_read(state, discovery, consolidation)
    if not read.complete:
        raise ValueError("Relationship core requires complete pair consolidation")
    pair_by_id = {
        item.pair_id: item
        for item in project_relationship_pair_candidates(state, discovery)
    }
    retained = {
        item.pair_id: item
        for item in consolidation.decisions
        if isinstance(item, RetainedPairDecision)
    }
    return [
        _candidate_from_decision(pair_by_id[pair_id], retained[pair_id])
        for pair_id in pair_by_id
        if pair_id in retained
    ]


def relationship_core_catalog_sha256(
    candidates: list[RelationshipCoreCandidate],
) -> str:
    return canonical_digest([item.model_dump(mode="json") for item in candidates])


def validate_relationship_core_decision(
    candidate: RelationshipCoreCandidate,
    decision: RelationshipCoreDecision,
    *,
    research_question_count: int,
) -> RelationshipCoreDecision:
    if decision.pair_id != candidate.pair_id:
        raise ValueError("Relationship-core decision identity does not match candidate")
    if decision.candidate_sha256 != candidate.candidate_sha256:
        raise ValueError("Relationship-core decision candidate digest does not match")
    if isinstance(decision, CoreRelationshipDecision):
        indices = decision.research_question_indices
        if len(indices) != len(set(indices)):
            raise ValueError("Core relationship repeats a research-question index")
        if any(index < 1 or index > research_question_count for index in indices):
            raise ValueError("Core relationship references an unknown research question")
    return decision


def project_relationship_core_read(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    consolidation: RelationshipConsolidationCheckpoint,
    checkpoint: RelationshipCoreCheckpoint,
) -> RelationshipCoreRead:
    goal = state.last_run_analytic_goal
    if goal is None:
        raise ValueError("Relationship core requires a frozen analytic goal")
    if checkpoint.source_state_sha256 != discovery.source_state_sha256:
        raise ValueError("Relationship-core source state drifted")
    if checkpoint.source_discovery_sha256 != discovery_checkpoint_sha256(discovery):
        raise ValueError("Relationship-core discovery checkpoint drifted")
    if checkpoint.source_consolidation_sha256 != consolidation_checkpoint_sha256(
        consolidation
    ):
        raise ValueError("Relationship-core consolidation checkpoint drifted")
    if checkpoint.analytic_goal_sha256 != goal.goal_sha256:
        raise ValueError("Relationship-core analytic goal drifted")
    candidates = project_relationship_core_candidates(state, discovery, consolidation)
    if checkpoint.candidate_catalog_sha256 != relationship_core_catalog_sha256(candidates):
        raise ValueError("Relationship-core candidate catalog drifted")
    by_id = {item.pair_id: item for item in candidates}
    decisions = {item.pair_id: item for item in checkpoint.decisions}
    unknown = set(decisions) - set(by_id)
    if unknown:
        raise ValueError(
            f"Relationship core references unknown pairs: {sorted(unknown)}"
        )
    for pair_id, decision in decisions.items():
        validate_relationship_core_decision(
            by_id[pair_id],
            decision,
            research_question_count=len(goal.goal.research_questions),
        )
    core = [
        item for item in decisions.values() if isinstance(item, CoreRelationshipDecision)
    ]
    catalog_only = [
        item
        for item in decisions.values()
        if isinstance(item, CatalogOnlyRelationshipDecision)
    ]
    rq_counts: Counter[str] = Counter()
    for item in core:
        rq_counts.update(f"RQ{index}" for index in item.research_question_indices)
    return RelationshipCoreRead(
        catalog_relationship_count=len(candidates),
        terminal_relationship_count=len(decisions),
        core_relationship_count=len(core),
        catalog_only_relationship_count=len(catalog_only),
        complete=len(decisions) == len(candidates),
        missing_pair_ids=[item.pair_id for item in candidates if item.pair_id not in decisions],
        core_by_role=dict(sorted(Counter(item.core_role for item in core).items())),
        core_by_research_question=dict(sorted(rq_counts.items())),
        catalog_only_by_reason=dict(
            sorted(Counter(item.reason for item in catalog_only).items())
        ),
    )
