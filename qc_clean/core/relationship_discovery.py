"""Complete, source-bound screening inputs for analytic code relationships.

Deterministic code owns the active-code denominator, exact source passages,
identity validation, and terminal coverage accounting.  It never infers that a
semantic relationship exists.  An LLM or researcher must make that judgment.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.proposition_evidence_audit import EvidenceCandidate
from qc_clean.schemas.domain import Code, CodeApplication, ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RelationshipTarget(_StrictModel):
    code_id: str
    name: str
    description: str
    definition: str


class FocalRelationshipCandidateSet(_StrictModel):
    focal_code: RelationshipTarget
    other_codes: list[RelationshipTarget]
    passages: list[EvidenceCandidate]
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class ProposedFocalRelationship(_StrictModel):
    other_code_id: str
    direction: Literal["focal_to_other", "other_to_focal", "symmetric"]
    relationship_type: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    supporting_passage_ids: list[str] = Field(min_length=1)


class FocalRelationshipScreen(_StrictModel):
    focal_code_id: str
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    logical_call_id: str = Field(min_length=1)
    review_complete: Literal[True]
    proposed_relationships: list[ProposedFocalRelationship] = Field(
        default_factory=list
    )
    not_supported_code_ids: list[str] = Field(default_factory=list)


class RelationshipDiscoveryCheckpoint(_StrictModel):
    schema_version: Literal[2] = 2
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    focal_screens: list[FocalRelationshipScreen] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_unique_focal_codes(self) -> "RelationshipDiscoveryCheckpoint":
        focal_ids = [item.focal_code_id for item in self.focal_screens]
        if len(focal_ids) != len(set(focal_ids)):
            raise ValueError("Relationship discovery contains duplicate focal screens")
        return self


class RelationshipDiscoveryRead(_StrictModel):
    active_code_count: int = Field(ge=0)
    unordered_pair_count: int = Field(ge=0)
    directed_check_count: int = Field(ge=0)
    completed_focal_code_count: int = Field(ge=0)
    completed_directed_check_count: int = Field(ge=0)
    proposed_directed_relationship_count: int = Field(ge=0)
    terminal_not_supported_count: int = Field(ge=0)
    complete: bool
    codes_without_completed_screen: list[str]


def _canonical_digest(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _target(code: Code) -> RelationshipTarget:
    return RelationshipTarget(
        code_id=code.id,
        name=code.name,
        description=code.description,
        definition=code.definition,
    )


def _validate_source_application(
    state: ProjectState, application: CodeApplication
) -> None:
    document = state.corpus.get_document(application.doc_id)
    if document is None:
        raise ValueError(
            f"Relationship discovery references unknown document {application.doc_id!r}"
        )
    if application.start_char is None or application.end_char is None:
        raise ValueError(
            f"Relationship discovery application {application.id!r} lacks an exact interval"
        )
    if document.content[application.start_char : application.end_char] != application.quote_text:
        raise ValueError(
            f"Relationship discovery source text drifted for {application.id!r}"
        )
    expected_hash = hashlib.sha256(application.quote_text.encode("utf-8")).hexdigest()
    if application.quote_hash != expected_hash:
        raise ValueError(
            f"Relationship discovery quote hash drifted for {application.id!r}"
        )


def _passage_id(application: CodeApplication) -> str:
    if application.start_char is None or application.end_char is None:
        raise ValueError("Relationship discovery passage lacks an exact interval")
    return "passage:" + _canonical_digest(
        {
            "document_id": application.doc_id,
            "start_char": application.start_char,
            "end_char": application.end_char,
            "quote_hash": application.quote_hash,
        }
    )


def project_focal_relationship_candidate_set(
    state: ProjectState, focal_code_id: str
) -> FocalRelationshipCandidateSet:
    """Project every exact focal-code passage plus every other active code."""
    active_codes = sorted(
        (code for code in state.codebook.codes if not code.deprecated),
        key=lambda item: item.id,
    )
    codes = {code.id: code for code in active_codes}
    focal_code = codes.get(focal_code_id)
    if focal_code is None:
        raise ValueError(f"Unknown active focal code {focal_code_id!r}")
    other_codes = [code for code in active_codes if code.id != focal_code_id]
    if not other_codes:
        raise ValueError("Relationship discovery requires at least two active codes")

    grouped: dict[str, list[CodeApplication]] = defaultdict(list)
    for application in state.code_applications:
        if application.code_id != focal_code_id:
            continue
        _validate_source_application(state, application)
        grouped[_passage_id(application)].append(application)
    if not grouped:
        raise ValueError(
            f"Active focal code {focal_code_id!r} has no source-bound applications"
        )

    passages: list[EvidenceCandidate] = []
    for passage_id in sorted(grouped):
        applications = sorted(grouped[passage_id], key=lambda item: item.id)
        first = applications[0]
        if any(
            (item.doc_id, item.start_char, item.end_char, item.quote_text, item.quote_hash)
            != (
                first.doc_id,
                first.start_char,
                first.end_char,
                first.quote_text,
                first.quote_hash,
            )
            for item in applications[1:]
        ):
            raise ValueError(
                f"Relationship discovery passage identity collision for {passage_id!r}"
            )
        document = state.corpus.get_document(first.doc_id)
        if document is None:  # guarded above; retained for type narrowing
            raise ValueError(f"Unknown source document {first.doc_id!r}")
        passages.append(
            EvidenceCandidate(
                passage_id=passage_id,
                document_id=first.doc_id,
                document_name=document.name,
                speaker=first.speaker,
                start_char=first.start_char,
                end_char=first.end_char,
                quote_text=first.quote_text,
                quote_hash=first.quote_hash,
                source_kind="coded_evidence",
                application_ids=[item.id for item in applications],
                code_ids=[focal_code_id],
                emphasis=sorted(
                    {
                        (item.start_char, item.end_char, item.exact_text): item
                        for application in applications
                        for item in application.emphasis
                    }.values(),
                    key=lambda item: (item.start_char, item.end_char, item.exact_text),
                ),
            )
        )

    digest = _canonical_digest(
        {
            "focal_code": _target(focal_code).model_dump(mode="json"),
            "other_codes": [
                _target(code).model_dump(mode="json") for code in other_codes
            ],
            "passages": [
                {
                    "passage_id": passage.passage_id,
                    "application_ids": passage.application_ids,
                    "quote_hash": passage.quote_hash,
                }
                for passage in passages
            ],
        }
    )
    return FocalRelationshipCandidateSet(
        focal_code=_target(focal_code),
        other_codes=[_target(code) for code in other_codes],
        passages=passages,
        candidate_set_sha256=digest,
    )


def validate_focal_relationship_screen(
    candidate_set: FocalRelationshipCandidateSet,
    screen: FocalRelationshipScreen,
) -> FocalRelationshipScreen:
    """Require one and only one terminal semantic decision for every other code."""
    if screen.focal_code_id != candidate_set.focal_code.code_id:
        raise ValueError("Relationship screen focal code does not match candidate set")
    if screen.candidate_set_sha256 != candidate_set.candidate_set_sha256:
        raise ValueError("Relationship screen candidate-set digest does not match")

    expected_other_ids = {item.code_id for item in candidate_set.other_codes}
    proposed_ids = [item.other_code_id for item in screen.proposed_relationships]
    not_supported_ids = screen.not_supported_code_ids
    if len(proposed_ids) != len(set(proposed_ids)):
        raise ValueError("Relationship screen proposes the same other code more than once")
    if len(not_supported_ids) != len(set(not_supported_ids)):
        raise ValueError("Relationship screen repeats a not-supported code")
    if set(proposed_ids) & set(not_supported_ids):
        raise ValueError("Relationship screen gives contradictory terminal decisions")
    terminal_ids = set(proposed_ids) | set(not_supported_ids)
    if terminal_ids != expected_other_ids:
        missing = sorted(expected_other_ids - terminal_ids)
        unknown = sorted(terminal_ids - expected_other_ids)
        raise ValueError(
            f"Relationship screen does not cover the exact other-code universe; "
            f"missing={missing}, unknown={unknown}"
        )

    available_passages = {item.passage_id for item in candidate_set.passages}
    for proposal in screen.proposed_relationships:
        if len(proposal.supporting_passage_ids) != len(
            set(proposal.supporting_passage_ids)
        ):
            raise ValueError("Proposed relationship repeats a supporting passage")
        unknown_passages = set(proposal.supporting_passage_ids) - available_passages
        if unknown_passages:
            raise ValueError(
                "Proposed relationship references unknown focal passages: "
                f"{sorted(unknown_passages)}"
            )
    return screen


def project_relationship_discovery_read(
    state: ProjectState, checkpoint: RelationshipDiscoveryCheckpoint
) -> RelationshipDiscoveryRead:
    active_codes = sorted(
        (code.id for code in state.codebook.codes if not code.deprecated)
    )
    completed = {item.focal_code_id: item for item in checkpoint.focal_screens}
    unknown = set(completed) - set(active_codes)
    if unknown:
        raise ValueError(
            f"Relationship discovery references unknown focal codes: {sorted(unknown)}"
        )
    proposed_count = 0
    not_supported_count = 0
    for code_id, screen in completed.items():
        candidate_set = project_focal_relationship_candidate_set(state, code_id)
        validate_focal_relationship_screen(candidate_set, screen)
        proposed_count += len(screen.proposed_relationships)
        not_supported_count += len(screen.not_supported_code_ids)
    active_count = len(active_codes)
    directed_count = active_count * max(0, active_count - 1)
    completed_directed = len(completed) * max(0, active_count - 1)
    return RelationshipDiscoveryRead(
        active_code_count=active_count,
        unordered_pair_count=active_count * max(0, active_count - 1) // 2,
        directed_check_count=directed_count,
        completed_focal_code_count=len(completed),
        completed_directed_check_count=completed_directed,
        proposed_directed_relationship_count=proposed_count,
        terminal_not_supported_count=not_supported_count,
        complete=len(completed) == active_count,
        codes_without_completed_screen=[
            code_id for code_id in active_codes if code_id not in completed
        ],
    )
