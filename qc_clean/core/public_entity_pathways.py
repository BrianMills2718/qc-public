"""Source-linked entity pathways for the public qualitative-analysis demo."""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EntityPathwayNode(_StrictModel):
    entity_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    name: str = Field(min_length=1, max_length=100)
    entity_type: Literal[
        "actor",
        "institution",
        "infrastructure",
        "research_object",
        "practice",
        "constraint",
    ]
    description: str = Field(min_length=1, max_length=300)


class EntityPathwayProposal(_StrictModel):
    pathway_id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    source_id: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    relationship_type: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    proposition: str = Field(min_length=1, max_length=300)
    evidence_application_ids: list[str] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def validate_pathway(self) -> "EntityPathwayProposal":
        if self.source_id == self.target_id:
            raise ValueError("Entity pathway endpoints must differ")
        if len(self.evidence_application_ids) != len(
            set(self.evidence_application_ids)
        ):
            raise ValueError("Entity pathway evidence IDs must be unique")
        return self


class EntityPathwayProposalSet(_StrictModel):
    nodes: list[EntityPathwayNode] = Field(min_length=8, max_length=30)
    pathways: list[EntityPathwayProposal] = Field(min_length=8, max_length=40)

    @model_validator(mode="after")
    def validate_graph(self) -> "EntityPathwayProposalSet":
        node_ids = [node.entity_id for node in self.nodes]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("Entity pathway nodes must be unique")
        pathway_ids = [pathway.pathway_id for pathway in self.pathways]
        if len(pathway_ids) != len(set(pathway_ids)):
            raise ValueError("Entity pathways must be unique")
        known = set(node_ids)
        for pathway in self.pathways:
            if pathway.source_id not in known or pathway.target_id not in known:
                raise ValueError(
                    f"Entity pathway {pathway.pathway_id} has an unknown endpoint"
                )
        connected = {
            endpoint
            for pathway in self.pathways
            for endpoint in (pathway.source_id, pathway.target_id)
        }
        if connected != known:
            raise ValueError("Every entity-pathway node must be connected")
        return self


class PublicEntityPathwayPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_case_profiles_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    proposal: EntityPathwayProposalSet


class EntityPathwayEvidenceRead(_StrictModel):
    application_id: str
    document_id: str
    document_name: str
    speaker: str | None
    quote_text: str


class EntityPathwayRead(_StrictModel):
    pathway_id: str
    source_id: str
    target_id: str
    relationship_type: str
    proposition: str
    evidence: list[EntityPathwayEvidenceRead]
    document_count: int = Field(ge=1)


class PublicEntityPathwaysRead(_StrictModel):
    schema_version: Literal[1] = 1
    model_name: str
    reasoning_effort: str
    nodes: list[EntityPathwayNode]
    pathways: list[EntityPathwayRead]


def canonical_sha256(value: object) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(payload).hexdigest()


def project_public_entity_pathways(
    state: ProjectState,
    package: PublicEntityPathwayPackage,
    *,
    source_state_sha256: str,
    case_profiles_sha256: str,
) -> PublicEntityPathwaysRead:
    """Resolve every model-selected evidence ID to exact installed source text."""
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("Entity pathways source state drifted")
    if package.source_case_profiles_sha256 != case_profiles_sha256:
        raise ValueError("Entity pathways case profiles drifted")
    goal = state.last_run_analytic_goal
    if goal is None or package.analytic_goal_sha256 != goal.goal_sha256:
        raise ValueError("Entity pathways analytic goal drifted")
    applications = {item.id: item for item in state.code_applications}
    documents = {item.id: item for item in state.corpus.documents}
    pathways: list[EntityPathwayRead] = []
    for pathway in package.proposal.pathways:
        evidence: list[EntityPathwayEvidenceRead] = []
        for application_id in pathway.evidence_application_ids:
            application = applications.get(application_id)
            if application is None:
                raise ValueError(
                    f"Entity pathway {pathway.pathway_id} cites unknown evidence "
                    f"{application_id}"
                )
            document = documents[application.doc_id]
            if (
                application.start_char is None
                or application.end_char is None
                or document.content[
                    application.start_char : application.end_char
                ] != application.quote_text
            ):
                raise ValueError(
                    f"Entity pathway {pathway.pathway_id} evidence is not source-bound"
                )
            evidence.append(
                EntityPathwayEvidenceRead(
                    application_id=application.id,
                    document_id=document.id,
                    document_name=document.name,
                    speaker=application.speaker,
                    quote_text=application.quote_text,
                )
            )
        pathways.append(
            EntityPathwayRead(
                pathway_id=pathway.pathway_id,
                source_id=pathway.source_id,
                target_id=pathway.target_id,
                relationship_type=pathway.relationship_type,
                proposition=pathway.proposition,
                evidence=evidence,
                document_count=len({item.document_id for item in evidence}),
            )
        )
    return PublicEntityPathwaysRead(
        model_name=package.model_name,
        reasoning_effort=package.reasoning_effort,
        nodes=package.proposal.nodes,
        pathways=pathways,
    )
