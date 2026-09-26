"""Typed semantic evidence audits for already-proposed code relationships.

The LLM owns only the disposition of passages relative to one frozen
relationship. Deterministic code owns the complete endpoint candidate universe,
source custody, identity validation, unrelated remainder, and all counts.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.proposition_evidence_audit import EvidenceCandidate
from qc_clean.schemas.domain import CodeApplication, CodeRelationship, ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


RelationshipEvidenceDisposition = Literal[
    "supporting", "qualifying", "contradictory", "unrelated"
]


class RelationshipCandidateSet(_StrictModel):
    relationship_id: str
    source_code_id: str
    source_code_name: str
    target_code_id: str
    target_code_name: str
    relationship_type: str
    evidence_summaries: list[str]
    conditions: list[str]
    consequences: list[str]
    passages: list[EvidenceCandidate]
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class RelationshipAuditProposal(_StrictModel):
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_complete: Literal[True]
    supporting_passage_ids: list[str] = Field(default_factory=list)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_unique_dispositions(self) -> "RelationshipAuditProposal":
        for values in (
            self.supporting_passage_ids,
            self.qualifying_passage_ids,
            self.contradictory_passage_ids,
        ):
            if len(values) != len(set(values)):
                raise ValueError("Relationship evidence disposition contains duplicate IDs")
        return self


class RelationshipEvidenceAudit(_StrictModel):
    relationship_id: str
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    supporting_passage_ids: list[str] = Field(default_factory=list)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)


class RelationshipAuditPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    relationship_audits: list[RelationshipEvidenceAudit] = Field(default_factory=list)

    @model_validator(mode="after")
    def require_unique_relationships(self) -> "RelationshipAuditPackage":
        ids = [item.relationship_id for item in self.relationship_audits]
        if len(ids) != len(set(ids)):
            raise ValueError("Relationship audit package contains duplicate relationships")
        return self


class RelationshipDispositionRead(_StrictModel):
    disposition: RelationshipEvidenceDisposition
    passages: list[EvidenceCandidate]
    passage_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class RelationshipEvidenceAuditRead(_StrictModel):
    relationship_id: str
    source_code_id: str
    source_code_name: str
    target_code_id: str
    target_code_name: str
    relationship_type: str
    relationship_label: str = ""
    direction: Literal["left_to_right", "right_to_left", "symmetric"] | None = None
    analytic_role: str | None = None
    research_question_indices: list[int] = Field(default_factory=list)
    selection_reason: str = ""
    selection_logical_call_id: str | None = None
    audit_logical_call_id: str | None = None
    evidence_summaries: list[str]
    conditions: list[str]
    consequences: list[str]
    candidate_application_count: int = Field(ge=0)
    candidate_passage_count: int = Field(ge=0)
    candidate_document_count: int = Field(ge=0)
    supporting_passage_count: int = Field(ge=0)
    supporting_document_count: int = Field(ge=0)
    selected_supporting_passages: list[EvidenceCandidate]
    dispositions: list[RelationshipDispositionRead]


class RelationshipEvidenceAuditPackageRead(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str
    model_name: str
    reasoning_effort: str
    trace_id: str
    relationships: list[RelationshipEvidenceAuditRead]


def _canonical_digest(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _passage_id(application: CodeApplication) -> str:
    if application.start_char is None or application.end_char is None:
        raise ValueError(
            f"Relationship candidate application {application.id!r} lacks an exact interval"
        )
    if not application.quote_hash:
        raise ValueError(
            f"Relationship candidate application {application.id!r} lacks a quote hash"
        )
    return "passage:" + _canonical_digest(
        {
            "document_id": application.doc_id,
            "start_char": application.start_char,
            "end_char": application.end_char,
            "quote_hash": application.quote_hash,
        }
    )


def _validate_source_application(
    state: ProjectState, application: CodeApplication
) -> None:
    document = state.corpus.get_document(application.doc_id)
    if document is None:
        raise ValueError(
            f"Relationship candidate references unknown document {application.doc_id!r}"
        )
    if application.start_char is None or application.end_char is None:
        raise ValueError(
            f"Relationship candidate application {application.id!r} lacks an exact interval"
        )
    if document.content[application.start_char : application.end_char] != application.quote_text:
        raise ValueError(
            f"Relationship candidate source text drifted for {application.id!r}"
        )
    expected_hash = hashlib.sha256(application.quote_text.encode("utf-8")).hexdigest()
    if application.quote_hash != expected_hash:
        raise ValueError(
            f"Relationship candidate quote hash drifted for {application.id!r}"
        )


def project_relationship_candidate_set(
    state: ProjectState, relationship: CodeRelationship
) -> RelationshipCandidateSet:
    """Build the exact deduplicated union of both endpoint-code passage pools."""
    codes = {code.id: code for code in state.codebook.codes if not code.deprecated}
    source_code = codes.get(relationship.source_code_id)
    target_code = codes.get(relationship.target_code_id)
    if source_code is None or target_code is None:
        raise ValueError(
            f"Relationship {relationship.id!r} references an unavailable endpoint code"
        )
    endpoint_ids = {relationship.source_code_id, relationship.target_code_id}
    grouped: dict[str, list[CodeApplication]] = defaultdict(list)
    for application in state.code_applications:
        if application.code_id in endpoint_ids:
            _validate_source_application(state, application)
            grouped[_passage_id(application)].append(application)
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
                f"Relationship candidate passage identity collision for {passage_id!r}"
            )
        document = state.corpus.get_document(first.doc_id)
        if document is None:  # guarded above; retained for type narrowing
            raise ValueError(f"Unknown relationship candidate document {first.doc_id!r}")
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
                code_ids=sorted({item.code_id for item in applications}),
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
            "relationship": {
                "id": relationship.id,
                "source_code_id": relationship.source_code_id,
                "target_code_id": relationship.target_code_id,
                "relationship_type": relationship.relationship_type,
                "evidence": relationship.evidence,
                "conditions": relationship.conditions,
                "consequences": relationship.consequences,
            },
            "passages": [
                {
                    "passage_id": passage.passage_id,
                    "application_ids": passage.application_ids,
                    "code_ids": passage.code_ids,
                    "quote_hash": passage.quote_hash,
                }
                for passage in passages
            ],
        }
    )
    return RelationshipCandidateSet(
        relationship_id=relationship.id,
        source_code_id=relationship.source_code_id,
        source_code_name=source_code.name,
        target_code_id=relationship.target_code_id,
        target_code_name=target_code.name,
        relationship_type=relationship.relationship_type,
        evidence_summaries=list(relationship.evidence),
        conditions=list(relationship.conditions),
        consequences=list(relationship.consequences),
        passages=passages,
        candidate_set_sha256=digest,
    )


def validate_relationship_audit_proposal(
    candidate_set: RelationshipCandidateSet,
    proposal: RelationshipAuditProposal,
) -> RelationshipEvidenceAudit:
    if proposal.candidate_set_sha256 != candidate_set.candidate_set_sha256:
        raise ValueError("Relationship audit candidate-set digest does not match")
    available = {item.passage_id for item in candidate_set.passages}
    referenced = {
        *proposal.supporting_passage_ids,
        *proposal.qualifying_passage_ids,
        *proposal.contradictory_passage_ids,
    }
    unknown = referenced - available
    if unknown:
        raise ValueError(
            f"Relationship audit references unknown passage IDs: {sorted(unknown)}"
        )
    return RelationshipEvidenceAudit(
        relationship_id=candidate_set.relationship_id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        supporting_passage_ids=proposal.supporting_passage_ids,
        qualifying_passage_ids=proposal.qualifying_passage_ids,
        contradictory_passage_ids=proposal.contradictory_passage_ids,
    )


def project_relationship_evidence_audit(
    state: ProjectState,
    package: RelationshipAuditPackage,
    *,
    relationships: list[CodeRelationship] | None = None,
) -> RelationshipEvidenceAuditPackageRead:
    """Validate source custody and compute the public relationship audit projection."""
    projected_relationships = (
        state.code_relationships if relationships is None else relationships
    )
    expected_ids = [item.id for item in projected_relationships]
    supplied_ids = [item.relationship_id for item in package.relationship_audits]
    if supplied_ids != expected_ids:
        raise ValueError(
            "Relationship audit package must cover exactly the project relationships in order"
        )
    audit_by_id = {
        item.relationship_id: item for item in package.relationship_audits
    }
    rows: list[RelationshipEvidenceAuditRead] = []
    for relationship in projected_relationships:
        candidate_set = project_relationship_candidate_set(state, relationship)
        audit = audit_by_id[relationship.id]
        if audit.candidate_set_sha256 != candidate_set.candidate_set_sha256:
            raise ValueError(
                f"Relationship audit candidate universe drifted for {relationship.id!r}"
            )
        passages = {item.passage_id: item for item in candidate_set.passages}
        ids_by_disposition: dict[str, list[str]] = {
            "supporting": audit.supporting_passage_ids,
            "qualifying": audit.qualifying_passage_ids,
            "contradictory": audit.contradictory_passage_ids,
        }
        referenced = {
            item for values in ids_by_disposition.values() for item in values
        }
        unknown = referenced - set(passages)
        if unknown:
            raise ValueError(
                f"Relationship audit references unknown passage IDs: {sorted(unknown)}"
            )
        ids_by_disposition["unrelated"] = sorted(set(passages) - referenced)
        disposition_rows = []
        for disposition in (
            "supporting",
            "qualifying",
            "contradictory",
            "unrelated",
        ):
            disposition_passages = [
                passages[passage_id]
                for passage_id in ids_by_disposition[disposition]
            ]
            disposition_rows.append(
                RelationshipDispositionRead(
                    disposition=disposition,
                    passages=disposition_passages,
                    passage_count=len(disposition_passages),
                    document_count=len(
                        {item.document_id for item in disposition_passages}
                    ),
                )
            )
        supporting_passages = [
            passages[passage_id] for passage_id in audit.supporting_passage_ids
        ]
        rows.append(
            RelationshipEvidenceAuditRead(
                relationship_id=relationship.id,
                source_code_id=candidate_set.source_code_id,
                source_code_name=candidate_set.source_code_name,
                target_code_id=candidate_set.target_code_id,
                target_code_name=candidate_set.target_code_name,
                relationship_type=candidate_set.relationship_type,
                evidence_summaries=candidate_set.evidence_summaries,
                conditions=candidate_set.conditions,
                consequences=candidate_set.consequences,
                candidate_application_count=sum(
                    len(item.application_ids) for item in candidate_set.passages
                ),
                candidate_passage_count=len(candidate_set.passages),
                candidate_document_count=len(
                    {item.document_id for item in candidate_set.passages}
                ),
                supporting_passage_count=len(supporting_passages),
                supporting_document_count=len(
                    {item.document_id for item in supporting_passages}
                ),
                selected_supporting_passages=supporting_passages[:3],
                dispositions=disposition_rows,
            )
        )
    return RelationshipEvidenceAuditPackageRead(
        source_state_sha256=package.source_state_sha256,
        model_name=package.model_name,
        reasoning_effort=package.reasoning_effort,
        trace_id=package.trace_id,
        relationships=rows,
    )
