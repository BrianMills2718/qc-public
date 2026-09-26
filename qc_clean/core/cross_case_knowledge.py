"""Reusable cross-case projection over source-bound case positions and relationships."""

from __future__ import annotations

from collections import defaultdict
from typing import Literal
from urllib.parse import quote

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.case_profiles import CaseProfilesRead
from qc_clean.core.relationship_evidence_audit import (
    RelationshipEvidenceAuditPackageRead,
    RelationshipEvidenceAuditRead,
)
from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class KnowledgeCodeRef(_StrictModel):
    code_id: str
    code_name: str


class CrossCasePositionRead(_StrictModel):
    assertion_id: str
    document_id: str
    document_name: str
    text: str
    codes: list[KnowledgeCodeRef] = Field(min_length=1)
    evidence_count: int = Field(ge=1)
    profile_href: str


class KnowledgeCodeSummary(_StrictModel):
    code_id: str
    code_name: str
    position_count: int = Field(ge=0)
    case_count: int = Field(ge=0)


class CrossCaseKnowledgeRead(_StrictModel):
    schema_version: Literal[1] = 1
    position_count: int = Field(ge=0)
    case_count: int = Field(ge=1)
    code_count: int = Field(ge=1)
    relationship_audit_model_name: str
    relationship_audit_reasoning_effort: str
    positions: list[CrossCasePositionRead]
    codes: list[KnowledgeCodeSummary]
    relationships: list[RelationshipEvidenceAuditRead]


class AnalyticGraphNodeRead(_StrictModel):
    node_id: str
    label: str
    position_count: int = Field(ge=0)
    case_count: int = Field(ge=0)
    code_href: str


class AnalyticGraphDispositionRead(_StrictModel):
    disposition: Literal["supporting", "qualifying", "contradictory", "unrelated"]
    passage_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class AnalyticGraphEdgeRead(_StrictModel):
    edge_id: str
    source_id: str
    target_id: str
    relationship_type: str
    relationship_label: str
    proposition: str = ""
    analytic_role: str | None = None
    research_question_indices: list[int] = Field(default_factory=list)
    selection_reason: str = ""
    evidence_summaries: list[str]
    conditions: list[str]
    consequences: list[str]
    candidate_passage_count: int = Field(ge=0)
    candidate_document_count: int = Field(ge=0)
    supporting_passage_count: int = Field(ge=0)
    supporting_document_count: int = Field(ge=0)
    dispositions: list[AnalyticGraphDispositionRead]
    audit_href: str


class AnalyticRelationshipGraphRead(_StrictModel):
    schema_version: Literal[1] = 1
    node_count: int = Field(ge=0)
    edge_count: int = Field(ge=0)
    component_count: int = Field(ge=0)
    canvas_node_limit: int = Field(ge=1)
    canvas_edge_limit: int = Field(ge=1)
    canvas_renderable: bool
    nodes: list[AnalyticGraphNodeRead]
    edges: list[AnalyticGraphEdgeRead]


ANALYTIC_GRAPH_NODE_LIMIT = 40
ANALYTIC_GRAPH_EDGE_LIMIT = 60


def _relationship_label(value: str) -> str:
    return value.replace("_", " ").strip().capitalize()


def _component_count(node_ids: set[str], edges: list[AnalyticGraphEdgeRead]) -> int:
    neighbors: dict[str, set[str]] = {node_id: set() for node_id in node_ids}
    for edge in edges:
        neighbors[edge.source_id].add(edge.target_id)
        neighbors[edge.target_id].add(edge.source_id)
    remaining = set(node_ids)
    count = 0
    while remaining:
        count += 1
        pending = [remaining.pop()]
        while pending:
            current = pending.pop()
            unseen = neighbors[current] & remaining
            remaining.difference_update(unseen)
            pending.extend(unseen)
    return count


def project_analytic_relationship_graph(
    knowledge: CrossCaseKnowledgeRead,
) -> AnalyticRelationshipGraphRead:
    """Project the audited code-relationship topology for browser inspection."""
    code_index = {item.code_id: item for item in knowledge.codes}
    if len(code_index) != len(knowledge.codes):
        raise ValueError("Analytic relationship graph contains duplicated code identity")
    relationship_ids = [item.relationship_id for item in knowledge.relationships]
    if len(relationship_ids) != len(set(relationship_ids)):
        raise ValueError("Analytic relationship graph contains duplicated relationship identity")
    linked_code_ids: set[str] = set()
    edges: list[AnalyticGraphEdgeRead] = []
    for relationship in knowledge.relationships:
        disposition_names = [item.disposition for item in relationship.dispositions]
        if set(disposition_names) != {
            "supporting",
            "qualifying",
            "contradictory",
            "unrelated",
        } or len(disposition_names) != 4:
            raise ValueError(
                f"Analytic relationship {relationship.relationship_id!r} has an "
                "incomplete or duplicated evidence disposition"
            )
        for endpoint in (
            relationship.source_code_id,
            relationship.target_code_id,
        ):
            if endpoint not in code_index:
                raise ValueError(
                    f"Analytic relationship {relationship.relationship_id!r} references "
                    f"unknown code {endpoint!r}"
                )
            linked_code_ids.add(endpoint)
        edges.append(
            AnalyticGraphEdgeRead(
                edge_id=relationship.relationship_id,
                source_id=relationship.source_code_id,
                target_id=relationship.target_code_id,
                relationship_type=relationship.relationship_type,
                relationship_label=_relationship_label(relationship.relationship_type),
                proposition=(
                    relationship.relationship_label
                    or (
                        f"{relationship.source_code_name} "
                        f"{_relationship_label(relationship.relationship_type).lower()} "
                        f"{relationship.target_code_name}"
                    )
                ),
                analytic_role=relationship.analytic_role,
                research_question_indices=relationship.research_question_indices,
                selection_reason=relationship.selection_reason,
                evidence_summaries=relationship.evidence_summaries,
                conditions=relationship.conditions,
                consequences=relationship.consequences,
                candidate_passage_count=relationship.candidate_passage_count,
                candidate_document_count=relationship.candidate_document_count,
                supporting_passage_count=relationship.supporting_passage_count,
                supporting_document_count=relationship.supporting_document_count,
                dispositions=[
                    AnalyticGraphDispositionRead(
                        disposition=item.disposition,
                        passage_count=item.passage_count,
                        document_count=item.document_count,
                    )
                    for item in relationship.dispositions
                ],
                audit_href=(
                    "/public/example/relationships/"
                    + quote(relationship.relationship_id, safe="")
                ),
            )
        )
    nodes = [
        AnalyticGraphNodeRead(
            node_id=code_id,
            label=code_index[code_id].code_name,
            position_count=code_index[code_id].position_count,
            case_count=code_index[code_id].case_count,
            code_href="/public/example/codes/" + quote(code_id, safe=""),
        )
        for code_id in linked_code_ids
    ]
    nodes.sort(key=lambda item: item.label.casefold())
    edges.sort(key=lambda item: item.edge_id)
    component_count = _component_count(linked_code_ids, edges)
    return AnalyticRelationshipGraphRead(
        node_count=len(nodes),
        edge_count=len(edges),
        component_count=component_count,
        canvas_node_limit=ANALYTIC_GRAPH_NODE_LIMIT,
        canvas_edge_limit=ANALYTIC_GRAPH_EDGE_LIMIT,
        canvas_renderable=(
            len(nodes) <= ANALYTIC_GRAPH_NODE_LIMIT
            and len(edges) <= ANALYTIC_GRAPH_EDGE_LIMIT
        ),
        nodes=nodes,
        edges=edges,
    )


def project_cross_case_knowledge(
    state: ProjectState,
    profiles: CaseProfilesRead,
    relationship_audit: RelationshipEvidenceAuditPackageRead,
) -> CrossCaseKnowledgeRead:
    """Project each case position once, then derive code/case indexes and counts."""
    documents = {item.id: item for item in state.corpus.documents}
    active_codes = {
        item.id: item.name for item in state.codebook.codes if not item.deprecated
    }
    if not documents or not active_codes:
        raise ValueError("Cross-case knowledge requires documents and active codes")
    position_ids: set[str] = set()
    positions: list[CrossCasePositionRead] = []
    code_position_ids: dict[str, set[str]] = defaultdict(set)
    code_document_ids: dict[str, set[str]] = defaultdict(set)
    for profile in profiles.profiles:
        if profile.document_id not in documents:
            raise ValueError(
                f"Cross-case profile references unknown document {profile.document_id!r}"
            )
        for assertion in profile.positions:
            if assertion.assertion_id in position_ids:
                raise ValueError(
                    f"Cross-case position identity is duplicated: {assertion.assertion_id!r}"
                )
            position_ids.add(assertion.assertion_id)
            code_refs = []
            for code_id, code_name in assertion.codes:
                if active_codes.get(code_id) != code_name:
                    raise ValueError(
                        f"Cross-case position {assertion.assertion_id!r} has a drifted code"
                    )
                code_refs.append(KnowledgeCodeRef(code_id=code_id, code_name=code_name))
                code_position_ids[code_id].add(assertion.assertion_id)
                code_document_ids[code_id].add(profile.document_id)
            if not code_refs:
                raise ValueError(
                    f"Cross-case position {assertion.assertion_id!r} has no code identity"
                )
            positions.append(
                CrossCasePositionRead(
                    assertion_id=assertion.assertion_id,
                    document_id=profile.document_id,
                    document_name=profile.document_name,
                    text=assertion.text,
                    codes=code_refs,
                    evidence_count=len(assertion.evidence),
                    profile_href=(
                        "/public/example/cases/"
                        + quote(profile.document_id, safe="")
                        + "#"
                        + quote(assertion.assertion_id, safe=":")
                    ),
                )
            )
    expected_position_count = sum(len(item.positions) for item in profiles.profiles)
    if len(positions) != expected_position_count:
        raise ValueError("Cross-case projection did not preserve every position exactly once")
    codes = [
        KnowledgeCodeSummary(
            code_id=code_id,
            code_name=code_name,
            position_count=len(code_position_ids[code_id]),
            case_count=len(code_document_ids[code_id]),
        )
        for code_id, code_name in active_codes.items()
    ]
    codes.sort(key=lambda item: (-item.position_count, item.code_name.casefold()))
    positions.sort(key=lambda item: (item.document_name.casefold(), item.assertion_id))
    return CrossCaseKnowledgeRead(
        position_count=len(positions),
        case_count=len(profiles.profiles),
        code_count=len(codes),
        relationship_audit_model_name=relationship_audit.model_name,
        relationship_audit_reasoning_effort=relationship_audit.reasoning_effort,
        positions=positions,
        codes=codes,
        relationships=relationship_audit.relationships,
    )
