"""Source-bound concept boundaries, case trajectories, and mechanism chains."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalyticDepthRun(_StrictModel):
    task: Literal["concept_boundaries", "trajectories", "mechanism_chains"]
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)


class ConceptBoundaryFacet(_StrictModel):
    facet_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    kind: Literal["included_meaning", "distinguished_neighbor", "condition", "disagreement"]
    label: str = Field(min_length=1, max_length=100)
    statement: str = Field(min_length=1, max_length=600)
    document_ids: list[str] = Field(min_length=1)
    evidence_application_ids: list[str] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def unique_references(self) -> "ConceptBoundaryFacet":
        if len(self.document_ids) != len(set(self.document_ids)):
            raise ValueError("Concept-boundary document IDs must be unique")
        if len(self.evidence_application_ids) != len(
            set(self.evidence_application_ids)
        ):
            raise ValueError("Concept-boundary evidence IDs must be unique")
        return self


class ConceptBoundary(_StrictModel):
    boundary_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    concept: str = Field(min_length=1, max_length=120)
    analytic_question: str = Field(min_length=1, max_length=260)
    synthesis: str = Field(min_length=1, max_length=800)
    facets: list[ConceptBoundaryFacet] = Field(min_length=3, max_length=12)


class TrajectoryStage(_StrictModel):
    phase: Literal[
        "prior_state",
        "trigger",
        "change",
        "current_practice",
        "remaining_barrier",
    ]
    statement: str = Field(min_length=1, max_length=500)
    evidence_application_ids: list[str] = Field(min_length=1, max_length=8)


class ParticipantTrajectory(_StrictModel):
    trajectory_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    document_id: str = Field(min_length=1)
    title: str = Field(min_length=1, max_length=140)
    synthesis: str = Field(min_length=1, max_length=700)
    stages: list[TrajectoryStage] = Field(min_length=3, max_length=5)

    @model_validator(mode="after")
    def ordered_unique_phases(self) -> "ParticipantTrajectory":
        order = {
            "prior_state": 0,
            "trigger": 1,
            "change": 2,
            "current_practice": 3,
            "remaining_barrier": 4,
        }
        phases = [item.phase for item in self.stages]
        if len(phases) != len(set(phases)):
            raise ValueError("Trajectory phases must be unique")
        if phases != sorted(phases, key=order.__getitem__):
            raise ValueError("Trajectory phases must follow analytic sequence")
        return self


class MechanismChain(_StrictModel):
    chain_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1, max_length=140)
    analytic_question: str = Field(min_length=1, max_length=260)
    context: str = Field(min_length=1, max_length=500)
    resource_or_condition: str = Field(min_length=1, max_length=500)
    reasoning_or_mechanism: str = Field(min_length=1, max_length=500)
    response: str = Field(min_length=1, max_length=500)
    outcome: str = Field(min_length=1, max_length=500)
    scope_conditions: list[str] = Field(min_length=1, max_length=6)
    document_ids: list[str] = Field(min_length=1)
    supporting_application_ids: list[str] = Field(min_length=2, max_length=20)
    qualifying_application_ids: list[str] = Field(default_factory=list, max_length=12)
    contradictory_application_ids: list[str] = Field(
        default_factory=list,
        max_length=12,
    )

    @model_validator(mode="after")
    def unique_references(self) -> "MechanismChain":
        if len(self.document_ids) != len(set(self.document_ids)):
            raise ValueError("Mechanism-chain document IDs must be unique")
        evidence = (
            self.supporting_application_ids
            + self.qualifying_application_ids
            + self.contradictory_application_ids
        )
        if len(evidence) != len(set(evidence)):
            raise ValueError("Mechanism-chain evidence sets must not overlap")
        return self


class AnalyticDepthProposal(_StrictModel):
    concept_boundaries: list[ConceptBoundary] = Field(default_factory=list, max_length=5)
    trajectories: list[ParticipantTrajectory] = Field(default_factory=list, max_length=16)
    mechanism_chains: list[MechanismChain] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def unique_ids(self) -> "AnalyticDepthProposal":
        identifiers = [
            *(item.boundary_id for item in self.concept_boundaries),
            *(item.trajectory_id for item in self.trajectories),
            *(item.chain_id for item in self.mechanism_chains),
        ]
        if len(identifiers) != len(set(identifiers)):
            raise ValueError("Analytic-depth IDs must be globally unique")
        return self


class ConceptBoundaryProposal(_StrictModel):
    concept_boundaries: list[ConceptBoundary] = Field(min_length=1, max_length=5)


class TrajectoryProposal(_StrictModel):
    trajectories: list[ParticipantTrajectory] = Field(min_length=3, max_length=16)


class MechanismChainProposal(_StrictModel):
    mechanism_chains: list[MechanismChain] = Field(min_length=3, max_length=10)


class AnalyticDepthPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_case_profiles_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    runs: list[AnalyticDepthRun] = Field(min_length=1, max_length=3)
    proposal: AnalyticDepthProposal

    @model_validator(mode="after")
    def runs_match_outputs(self) -> "AnalyticDepthPackage":
        tasks = [item.task for item in self.runs]
        if len(tasks) != len(set(tasks)):
            raise ValueError("Analytic-depth run tasks must be unique")
        expected = {
            task
            for task, values in (
                ("concept_boundaries", self.proposal.concept_boundaries),
                ("trajectories", self.proposal.trajectories),
                ("mechanism_chains", self.proposal.mechanism_chains),
            )
            if values
        }
        if set(tasks) != expected:
            raise ValueError("Analytic-depth run provenance does not match installed outputs")
        return self


class AnalyticDepthEvidenceRead(_StrictModel):
    application_id: str
    document_id: str
    document_name: str
    code_id: str
    code_name: str
    quote_text: str
    speaker: str | None


class ConceptBoundaryFacetRead(_StrictModel):
    facet_id: str
    kind: str
    label: str
    statement: str
    evidence: list[AnalyticDepthEvidenceRead]


class ConceptBoundaryRead(_StrictModel):
    boundary_id: str
    concept: str
    analytic_question: str
    synthesis: str
    facets: list[ConceptBoundaryFacetRead]


class TrajectoryStageRead(_StrictModel):
    phase: str
    statement: str
    evidence: list[AnalyticDepthEvidenceRead]


class ParticipantTrajectoryRead(_StrictModel):
    trajectory_id: str
    document_id: str
    document_name: str
    title: str
    synthesis: str
    stages: list[TrajectoryStageRead]


class MechanismChainRead(_StrictModel):
    chain_id: str
    title: str
    analytic_question: str
    context: str
    resource_or_condition: str
    reasoning_or_mechanism: str
    response: str
    outcome: str
    scope_conditions: list[str]
    supporting_evidence: list[AnalyticDepthEvidenceRead]
    qualifying_evidence: list[AnalyticDepthEvidenceRead]
    contradictory_evidence: list[AnalyticDepthEvidenceRead]


class AnalyticDepthRead(_StrictModel):
    schema_version: Literal[1] = 1
    runs: list[AnalyticDepthRun]
    concept_boundaries: list[ConceptBoundaryRead]
    trajectories: list[ParticipantTrajectoryRead]
    mechanism_chains: list[MechanismChainRead]


def project_analytic_depth(
    state: ProjectState,
    package: AnalyticDepthPackage,
    *,
    source_state_sha256: str,
    case_profiles_sha256: str,
) -> AnalyticDepthRead:
    """Resolve every semantic object to exact, same-corpus source evidence."""
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("Analytic-depth source state drifted")
    if package.source_case_profiles_sha256 != case_profiles_sha256:
        raise ValueError("Analytic-depth case-profile custody drifted")
    goal = state.last_run_analytic_goal
    if goal is None or package.analytic_goal_sha256 != goal.goal_sha256:
        raise ValueError("Analytic-depth goal drifted")
    documents = {item.id: item for item in state.corpus.documents}
    codes = {item.id: item for item in state.codebook.codes if not item.deprecated}
    applications = {item.id: item for item in state.code_applications}

    def resolve(
        application_ids: list[str],
        *,
        allowed_documents: set[str] | None = None,
    ) -> list[AnalyticDepthEvidenceRead]:
        resolved = []
        for application_id in application_ids:
            application = applications.get(application_id)
            if application is None:
                raise ValueError(f"Analytic depth cites unknown evidence {application_id}")
            if allowed_documents is not None and application.doc_id not in allowed_documents:
                raise ValueError("Analytic-depth evidence belongs to an undeclared case")
            document = documents.get(application.doc_id)
            code = codes.get(application.code_id)
            if document is None or code is None:
                raise ValueError("Analytic-depth evidence has stale source identities")
            resolved.append(
                AnalyticDepthEvidenceRead(
                    application_id=application.id,
                    document_id=document.id,
                    document_name=document.name,
                    code_id=code.id,
                    code_name=code.name,
                    quote_text=application.quote_text,
                    speaker=application.speaker,
                )
            )
        return resolved

    boundaries = []
    for boundary in package.proposal.concept_boundaries:
        facets = []
        for facet in boundary.facets:
            evidence = resolve(
                facet.evidence_application_ids,
                allowed_documents=set(facet.document_ids),
            )
            if {item.document_id for item in evidence} != set(facet.document_ids):
                raise ValueError("Concept-boundary documents do not match its evidence")
            facets.append(
                ConceptBoundaryFacetRead(
                    facet_id=facet.facet_id,
                    kind=facet.kind,
                    label=facet.label,
                    statement=facet.statement,
                    evidence=evidence,
                )
            )
        boundaries.append(
            ConceptBoundaryRead(
                boundary_id=boundary.boundary_id,
                concept=boundary.concept,
                analytic_question=boundary.analytic_question,
                synthesis=boundary.synthesis,
                facets=facets,
            )
        )

    trajectories = []
    for trajectory in package.proposal.trajectories:
        if trajectory.document_id not in documents:
            raise ValueError("Trajectory cites an unknown case")
        trajectories.append(
            ParticipantTrajectoryRead(
                trajectory_id=trajectory.trajectory_id,
                document_id=trajectory.document_id,
                document_name=documents[trajectory.document_id].name,
                title=trajectory.title,
                synthesis=trajectory.synthesis,
                stages=[
                    TrajectoryStageRead(
                        phase=stage.phase,
                        statement=stage.statement,
                        evidence=resolve(
                            stage.evidence_application_ids,
                            allowed_documents={trajectory.document_id},
                        ),
                    )
                    for stage in trajectory.stages
                ],
            )
        )

    mechanisms = []
    for chain in package.proposal.mechanism_chains:
        allowed = set(chain.document_ids)
        evidence_sets = [
            resolve(chain.supporting_application_ids, allowed_documents=allowed),
            resolve(chain.qualifying_application_ids, allowed_documents=allowed),
            resolve(chain.contradictory_application_ids, allowed_documents=allowed),
        ]
        if {
            item.document_id for evidence in evidence_sets for item in evidence
        } != allowed:
            raise ValueError("Mechanism-chain documents do not match its evidence")
        mechanisms.append(
            MechanismChainRead(
                chain_id=chain.chain_id,
                title=chain.title,
                analytic_question=chain.analytic_question,
                context=chain.context,
                resource_or_condition=chain.resource_or_condition,
                reasoning_or_mechanism=chain.reasoning_or_mechanism,
                response=chain.response,
                outcome=chain.outcome,
                scope_conditions=chain.scope_conditions,
                supporting_evidence=evidence_sets[0],
                qualifying_evidence=evidence_sets[1],
                contradictory_evidence=evidence_sets[2],
            )
        )

    return AnalyticDepthRead(
        runs=package.runs,
        concept_boundaries=boundaries,
        trajectories=trajectories,
        mechanism_chains=mechanisms,
    )
