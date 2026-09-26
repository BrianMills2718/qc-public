"""Consolidate high-recall relationship proposals into reviewable code-pair decisions."""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, model_validator

from qc_clean.core.proposition_evidence_audit import EvidenceCandidate
from qc_clean.core.relationship_discovery import (
    FocalRelationshipScreen,
    ProposedFocalRelationship,
    RelationshipDiscoveryCheckpoint,
    RelationshipTarget,
    project_focal_relationship_candidate_set,
    project_relationship_discovery_read,
)
from qc_clean.schemas.domain import ProjectState


RelationshipFamily = Literal[
    "enables",
    "constrains",
    "requires",
    "leads_to",
    "qualifies",
    "tensions_with",
    "constitutes",
    "motivates",
    "varies_by",
    "associated_with",
]
RejectionReason = Literal[
    "topical_overlap",
    "hierarchy_only",
    "insufficient_direct_connection",
    "duplicate_formulation",
]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PairSourceProposal(_StrictModel):
    focal_code_id: str
    source_code_id: str | None
    target_code_id: str | None
    relationship_type: str
    rationale: str
    supporting_passage_ids: list[str]


class RelationshipPairCandidate(_StrictModel):
    pair_id: str
    left_code: RelationshipTarget
    right_code: RelationshipTarget
    source_proposals: list[PairSourceProposal]
    passages: list[EvidenceCandidate]
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class RetainedPairDecision(_StrictModel):
    pair_id: str
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["retain"]
    direction: Literal["left_to_right", "right_to_left", "symmetric"]
    relationship_family: RelationshipFamily
    relationship_label: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    evidence_passage_ids: list[str] = Field(min_length=1)


class RejectedPairDecision(_StrictModel):
    pair_id: str
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    status: Literal["reject"]
    rejection_reason: RejectionReason


PairConsolidationDecision = Annotated[
    RetainedPairDecision | RejectedPairDecision,
    Field(discriminator="status"),
]
PAIR_DECISION_ADAPTER = TypeAdapter(PairConsolidationDecision)


class PairConsolidationCall(_StrictModel):
    logical_call_id: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    pair_ids: list[str] = Field(min_length=1)


class RelationshipConsolidationCheckpoint(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_discovery_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    decisions: list[PairConsolidationDecision] = Field(default_factory=list)
    calls: list[PairConsolidationCall] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_unique_identity(self) -> "RelationshipConsolidationCheckpoint":
        pair_ids = [item.pair_id for item in self.decisions]
        if len(pair_ids) != len(set(pair_ids)):
            raise ValueError("Relationship consolidation repeats a pair decision")
        logical_ids = [item.logical_call_id for item in self.calls]
        if len(logical_ids) != len(set(logical_ids)):
            raise ValueError("Relationship consolidation repeats a logical call")
        called_pair_ids = [
            pair_id for call in self.calls for pair_id in call.pair_ids
        ]
        if len(called_pair_ids) != len(set(called_pair_ids)):
            raise ValueError("Relationship consolidation calls repeat a pair")
        if set(pair_ids) != set(called_pair_ids):
            raise ValueError(
                "Relationship consolidation decisions must match traced call pairs"
            )
        return self


class RelationshipConsolidationRead(_StrictModel):
    candidate_pair_count: int = Field(ge=0)
    terminal_pair_count: int = Field(ge=0)
    retained_pair_count: int = Field(ge=0)
    rejected_pair_count: int = Field(ge=0)
    complete: bool
    missing_pair_ids: list[str]
    retained_by_family: dict[str, int]
    rejected_by_reason: dict[str, int]


def canonical_digest(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def discovery_checkpoint_sha256(checkpoint: RelationshipDiscoveryCheckpoint) -> str:
    return canonical_digest(checkpoint.model_dump(mode="json"))


def _absolute_direction(
    screen: FocalRelationshipScreen, other_code_id: str, direction: str
) -> tuple[str | None, str | None]:
    if direction == "symmetric":
        return None, None
    if direction == "focal_to_other":
        return screen.focal_code_id, other_code_id
    if direction == "other_to_focal":
        return other_code_id, screen.focal_code_id
    raise ValueError(f"Unknown focal relationship direction {direction!r}")


def project_relationship_pair_candidates(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
) -> list[RelationshipPairCandidate]:
    """Merge reciprocal focal proposals into one source-bound unordered-pair universe."""
    read = project_relationship_discovery_read(state, discovery)
    if not read.complete:
        raise ValueError("Relationship pair consolidation requires complete focal discovery")
    active_codes = {
        code.id: RelationshipTarget(
            code_id=code.id,
            name=code.name,
            description=code.description,
            definition=code.definition,
        )
        for code in state.codebook.codes
        if not code.deprecated
    }
    passage_by_focal: dict[str, dict[str, EvidenceCandidate]] = {}
    grouped: dict[
        tuple[str, str],
        list[tuple[FocalRelationshipScreen, ProposedFocalRelationship]],
    ] = defaultdict(list)
    for screen in discovery.focal_screens:
        candidate_set = project_focal_relationship_candidate_set(
            state, screen.focal_code_id
        )
        passage_by_focal[screen.focal_code_id] = {
            passage.passage_id: passage for passage in candidate_set.passages
        }
        for proposal in screen.proposed_relationships:
            pair = tuple(sorted((screen.focal_code_id, proposal.other_code_id)))
            grouped[pair].append((screen, proposal))

    candidates: list[RelationshipPairCandidate] = []
    for (left_id, right_id), rows in sorted(grouped.items()):
        pair_id = "pair:" + canonical_digest(
            {"left_code_id": left_id, "right_code_id": right_id}
        )
        proposals: list[PairSourceProposal] = []
        passages: dict[str, EvidenceCandidate] = {}
        for screen, proposal in rows:
            source_id, target_id = _absolute_direction(
                screen, proposal.other_code_id, proposal.direction
            )
            proposals.append(
                PairSourceProposal(
                    focal_code_id=screen.focal_code_id,
                    source_code_id=source_id,
                    target_code_id=target_id,
                    relationship_type=proposal.relationship_type,
                    rationale=proposal.rationale,
                    supporting_passage_ids=proposal.supporting_passage_ids,
                )
            )
            focal_passages = passage_by_focal[screen.focal_code_id]
            for passage_id in proposal.supporting_passage_ids:
                passage = focal_passages.get(passage_id)
                if passage is None:
                    raise ValueError(
                        f"Pair proposal references unknown focal passage {passage_id!r}"
                    )
                passages[passage_id] = passage
        ordered_passages = [passages[key] for key in sorted(passages)]
        digest = canonical_digest(
            {
                "pair_id": pair_id,
                "left_code": active_codes[left_id].model_dump(mode="json"),
                "right_code": active_codes[right_id].model_dump(mode="json"),
                "source_proposals": [
                    item.model_dump(mode="json") for item in proposals
                ],
                "passages": [
                    {
                        "passage_id": item.passage_id,
                        "application_ids": item.application_ids,
                        "quote_hash": item.quote_hash,
                    }
                    for item in ordered_passages
                ],
            }
        )
        candidates.append(
            RelationshipPairCandidate(
                pair_id=pair_id,
                left_code=active_codes[left_id],
                right_code=active_codes[right_id],
                source_proposals=proposals,
                passages=ordered_passages,
                candidate_sha256=digest,
            )
        )
    return candidates


def validate_pair_decision(
    candidate: RelationshipPairCandidate,
    decision: PairConsolidationDecision,
) -> PairConsolidationDecision:
    if decision.pair_id != candidate.pair_id:
        raise ValueError("Pair decision identity does not match candidate")
    if decision.candidate_sha256 != candidate.candidate_sha256:
        raise ValueError("Pair decision candidate digest does not match")
    if isinstance(decision, RetainedPairDecision):
        if len(decision.evidence_passage_ids) != len(
            set(decision.evidence_passage_ids)
        ):
            raise ValueError("Retained pair repeats evidence passages")
        available = {item.passage_id for item in candidate.passages}
        unknown = set(decision.evidence_passage_ids) - available
        if unknown:
            raise ValueError(
                f"Retained pair references unknown evidence passages: {sorted(unknown)}"
            )
        if decision.relationship_family in {"tensions_with", "associated_with"}:
            if decision.direction != "symmetric":
                raise ValueError(
                    f"{decision.relationship_family} relationships must be symmetric"
                )
        elif decision.direction == "symmetric":
            raise ValueError(
                f"{decision.relationship_family} relationships require a direction"
            )
    return decision


def project_relationship_consolidation_read(
    state: ProjectState,
    discovery: RelationshipDiscoveryCheckpoint,
    checkpoint: RelationshipConsolidationCheckpoint,
) -> RelationshipConsolidationRead:
    if checkpoint.source_state_sha256 != discovery.source_state_sha256:
        raise ValueError(
            "Relationship consolidation and discovery source states do not match"
        )
    if checkpoint.source_discovery_sha256 != discovery_checkpoint_sha256(discovery):
        raise ValueError("Relationship consolidation discovery checkpoint drifted")
    candidates = project_relationship_pair_candidates(state, discovery)
    by_id = {item.pair_id: item for item in candidates}
    decisions = {item.pair_id: item for item in checkpoint.decisions}
    called_pair_ids = {
        pair_id for call in checkpoint.calls for pair_id in call.pair_ids
    }
    unknown_calls = called_pair_ids - set(by_id)
    if unknown_calls:
        raise ValueError(
            "Relationship consolidation calls reference unknown pairs: "
            f"{sorted(unknown_calls)}"
        )
    unknown = set(decisions) - set(by_id)
    if unknown:
        raise ValueError(
            f"Relationship consolidation references unknown pairs: {sorted(unknown)}"
        )
    for pair_id, decision in decisions.items():
        validate_pair_decision(by_id[pair_id], decision)
    retained = [
        item for item in decisions.values() if isinstance(item, RetainedPairDecision)
    ]
    rejected = [
        item for item in decisions.values() if isinstance(item, RejectedPairDecision)
    ]
    return RelationshipConsolidationRead(
        candidate_pair_count=len(candidates),
        terminal_pair_count=len(decisions),
        retained_pair_count=len(retained),
        rejected_pair_count=len(rejected),
        complete=len(decisions) == len(candidates),
        missing_pair_ids=[item.pair_id for item in candidates if item.pair_id not in decisions],
        retained_by_family=dict(sorted(Counter(item.relationship_family for item in retained).items())),
        rejected_by_reason=dict(sorted(Counter(item.rejection_reason for item in rejected).items())),
    )
