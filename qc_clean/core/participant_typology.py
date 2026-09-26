"""Evidence-bound participant types and cross-type analytic contrasts."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParticipantGroupMember(_StrictModel):
    document_id: str = Field(min_length=1)
    evidence_application_ids: list[str] = Field(min_length=1, max_length=6)


class ParticipantGroup(_StrictModel):
    group_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    label: str = Field(min_length=1, max_length=90)
    description: str = Field(min_length=1, max_length=300)
    members: list[ParticipantGroupMember] = Field(min_length=2)


class ParticipantTypeDimension(_StrictModel):
    dimension_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    label: str = Field(min_length=1, max_length=90)
    description: str = Field(min_length=1, max_length=300)
    groups: list[ParticipantGroup] = Field(min_length=2, max_length=5)


class ParticipantContrast(_StrictModel):
    contrast_id: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]*$")
    title: str = Field(min_length=1, max_length=120)
    statement: str = Field(min_length=1, max_length=650)
    dimension_id: str = Field(min_length=1)
    group_ids: list[str] = Field(min_length=2, max_length=4)
    supporting_application_ids: list[str] = Field(min_length=2, max_length=16)
    qualifying_application_ids: list[str] = Field(default_factory=list, max_length=10)


class ParticipantPositionMember(_StrictModel):
    document_id: str = Field(
        min_length=1,
        description="Exact source-document identity for the case assignment.",
    )
    position_statement: str = Field(
        min_length=1,
        max_length=500,
        description="Bounded statement of this case's evidenced position.",
    )
    evidence_application_ids: list[str] = Field(
        min_length=1,
        max_length=8,
        description="Exact source-bound code-application identities supporting the assignment.",
    )

    @model_validator(mode="after")
    def require_unique_evidence(self) -> "ParticipantPositionMember":
        if len(self.evidence_application_ids) != len(
            set(self.evidence_application_ids)
        ):
            raise ValueError("Participant position evidence IDs must be unique")
        return self


class ParticipantPosition(_StrictModel):
    position_id: str = Field(
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
        description="Stable semantic alias unique across the proposal.",
    )
    label: str = Field(
        min_length=1,
        max_length=90,
        description="Concise human-readable name for the position.",
    )
    description: str = Field(
        min_length=1,
        max_length=350,
        description="What distinguishes this position from the alternatives.",
    )
    members: list[ParticipantPositionMember] = Field(
        min_length=1,
        description="Cases with direct source evidence for this position.",
    )


class ParticipantPositionExclusion(_StrictModel):
    document_id: str = Field(
        min_length=1,
        description="Code-relevant case intentionally left outside the positions.",
    )
    reason: str = Field(
        min_length=1,
        max_length=260,
        description="Why the available material does not answer the exact map question.",
    )


class ParticipantPositionMap(_StrictModel):
    map_id: str = Field(
        pattern=r"^[a-z0-9][a-z0-9_-]*$",
        description="Stable semantic alias unique across the proposal.",
    )
    question: str = Field(
        min_length=1,
        max_length=220,
        description="Substantive analytic question answered by the position alternatives.",
    )
    code_ids: list[str] = Field(
        min_length=1,
        max_length=8,
        description="Existing analytic codes that define the map's candidate evidence pool.",
    )
    positions: list[ParticipantPosition] = Field(
        min_length=2,
        max_length=7,
        description="Substantively distinct evidenced answers to the map question.",
    )
    excluded_cases: list[ParticipantPositionExclusion] = Field(
        default_factory=list,
        description="Code-relevant cases reviewed but not semantically assignable.",
    )


class ParticipantPositionMapsProposal(_StrictModel):
    position_maps: list[ParticipantPositionMap] = Field(
        min_length=2,
        max_length=4,
        description="A compact set of consequential, source-bound position comparisons.",
    )


class ParticipantPositionCompletionAssignment(_StrictModel):
    position_id: str = Field(min_length=1)
    position_statement: str = Field(min_length=1, max_length=500)
    evidence_application_ids: list[str] = Field(min_length=1, max_length=8)


class ParticipantPositionAssignDecision(_StrictModel):
    kind: Literal["assign"]
    document_id: str = Field(min_length=1)
    assignments: list[ParticipantPositionCompletionAssignment] = Field(
        min_length=1,
        max_length=2,
    )


class ParticipantPositionExcludeDecision(_StrictModel):
    kind: Literal["exclude"]
    document_id: str = Field(min_length=1)
    reason: str = Field(min_length=1, max_length=260)


ParticipantPositionCompletionDecision = Annotated[
    ParticipantPositionAssignDecision | ParticipantPositionExcludeDecision,
    Field(discriminator="kind"),
]


class ParticipantPositionMapCompletion(_StrictModel):
    map_id: str = Field(min_length=1)
    decisions: list[ParticipantPositionCompletionDecision] = Field(min_length=1)


class ParticipantPositionMapsCompletionProposal(_StrictModel):
    completions: list[ParticipantPositionMapCompletion] = Field(min_length=1)


class ParticipantTypologyProposal(_StrictModel):
    dimensions: list[ParticipantTypeDimension] = Field(min_length=1, max_length=4)
    contrasts: list[ParticipantContrast] = Field(min_length=2, max_length=10)
    position_maps: list[ParticipantPositionMap] = Field(
        default_factory=list,
        max_length=4,
    )

    @model_validator(mode="after")
    def require_unique_ids(self) -> "ParticipantTypologyProposal":
        dimension_ids = [item.dimension_id for item in self.dimensions]
        if len(dimension_ids) != len(set(dimension_ids)):
            raise ValueError("Participant-type dimension IDs must be unique")
        group_ids = [
            group.group_id for dimension in self.dimensions for group in dimension.groups
        ]
        if len(group_ids) != len(set(group_ids)):
            raise ValueError("Participant-type group IDs must be globally unique")
        contrast_ids = [item.contrast_id for item in self.contrasts]
        if len(contrast_ids) != len(set(contrast_ids)):
            raise ValueError("Participant contrast IDs must be unique")
        map_ids = [item.map_id for item in self.position_maps]
        if len(map_ids) != len(set(map_ids)):
            raise ValueError("Participant position-map IDs must be unique")
        position_ids = [
            position.position_id
            for item in self.position_maps
            for position in item.positions
        ]
        if len(position_ids) != len(set(position_ids)):
            raise ValueError("Participant position IDs must be globally unique")
        return self


class ParticipantTypologyPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_case_profiles_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    position_map_model_name: str | None = None
    position_map_reasoning_effort: str | None = None
    position_map_trace_id: str | None = None
    position_map_logical_call_id: str | None = None
    position_map_prompt_revision: str | None = None
    position_map_coverage_mode: Literal[
        "selected_cases", "complete_terminal"
    ] | None = None
    proposal: ParticipantTypologyProposal

    @model_validator(mode="after")
    def require_position_map_provenance(self) -> "ParticipantTypologyPackage":
        provenance = (
            self.position_map_model_name,
            self.position_map_reasoning_effort,
            self.position_map_trace_id,
            self.position_map_logical_call_id,
            self.position_map_prompt_revision,
            self.position_map_coverage_mode,
        )
        if self.proposal.position_maps and any(item is None for item in provenance):
            raise ValueError("Participant position maps require complete generation provenance")
        if not self.proposal.position_maps and any(item is not None for item in provenance):
            raise ValueError("Participant position-map provenance requires position maps")
        return self


class ParticipantEvidenceRead(_StrictModel):
    application_id: str
    document_id: str
    document_name: str
    code_id: str
    code_name: str
    quote_text: str
    speaker: str | None


class ParticipantGroupMemberRead(_StrictModel):
    document_id: str
    document_name: str
    evidence: list[ParticipantEvidenceRead]


class ParticipantGroupRead(_StrictModel):
    group_id: str
    label: str
    description: str
    members: list[ParticipantGroupMemberRead]


class ParticipantTypeDimensionRead(_StrictModel):
    dimension_id: str
    label: str
    description: str
    groups: list[ParticipantGroupRead]


class ParticipantContrastRead(_StrictModel):
    contrast_id: str
    title: str
    statement: str
    dimension_id: str
    group_ids: list[str]
    codes: list[tuple[str, str]]
    supporting_evidence: list[ParticipantEvidenceRead]
    qualifying_evidence: list[ParticipantEvidenceRead]


class ParticipantPositionMemberRead(_StrictModel):
    document_id: str
    document_name: str
    position_statement: str
    participant_groups: list[tuple[str, str]]
    evidence: list[ParticipantEvidenceRead]


class ParticipantPositionRead(_StrictModel):
    position_id: str
    label: str
    description: str
    members: list[ParticipantPositionMemberRead]


class ParticipantPositionMapRead(_StrictModel):
    map_id: str
    question: str
    codes: list[tuple[str, str]]
    positions: list[ParticipantPositionRead]
    overlapping_document_ids: list[str]
    eligible_document_count: int
    excluded_document_count: int
    unclassified_document_ids: list[str]


class ParticipantTypologyRead(_StrictModel):
    schema_version: Literal[1] = 1
    model_name: str
    reasoning_effort: str
    position_map_coverage_mode: Literal["selected_cases", "complete_terminal"]
    dimensions: list[ParticipantTypeDimensionRead]
    contrasts: list[ParticipantContrastRead]
    position_maps: list[ParticipantPositionMapRead]


def project_participant_typology(
    state: ProjectState,
    package: ParticipantTypologyPackage,
    *,
    source_state_sha256: str,
    case_profiles_sha256: str,
) -> ParticipantTypologyRead:
    """Validate semantic selections and resolve every reference to source evidence."""
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("Participant typology source state drifted")
    if package.source_case_profiles_sha256 != case_profiles_sha256:
        raise ValueError("Participant typology case-profile custody drifted")
    goal = state.last_run_analytic_goal
    if goal is None or package.analytic_goal_sha256 != goal.goal_sha256:
        raise ValueError("Participant typology analytic goal drifted")

    documents = {item.id: item for item in state.corpus.documents}
    codes = {
        item.id: item for item in state.codebook.codes if not item.deprecated
    }
    applications = {item.id: item for item in state.code_applications}

    def resolve(application_id: str, *, document_id: str | None = None) -> ParticipantEvidenceRead:
        application = applications.get(application_id)
        if application is None:
            raise ValueError(f"Participant typology cites unknown evidence {application_id}")
        if document_id is not None and application.doc_id != document_id:
            raise ValueError(
                f"Participant membership evidence {application_id} belongs to another case"
            )
        document = documents.get(application.doc_id)
        code = codes.get(application.code_id)
        if document is None or code is None:
            raise ValueError(f"Participant evidence {application_id} has stale identities")
        if (
            application.start_char is None
            or application.end_char is None
            or document.content[application.start_char : application.end_char]
            != application.quote_text
        ):
            raise ValueError(f"Participant evidence {application_id} is not source-bound")
        return ParticipantEvidenceRead(
            application_id=application.id,
            document_id=document.id,
            document_name=document.name,
            code_id=code.id,
            code_name=code.name,
            quote_text=application.quote_text,
            speaker=application.speaker,
        )

    dimensions: list[ParticipantTypeDimensionRead] = []
    groups_by_dimension: dict[str, set[str]] = {}
    group_documents: dict[str, set[str]] = {}
    for dimension in package.proposal.dimensions:
        groups = []
        groups_by_dimension[dimension.dimension_id] = {
            group.group_id for group in dimension.groups
        }
        for group in dimension.groups:
            seen_documents: set[str] = set()
            members = []
            for member in group.members:
                if member.document_id not in documents:
                    raise ValueError(
                        f"Participant group {group.group_id} cites an unknown case"
                    )
                if member.document_id in seen_documents:
                    raise ValueError(
                        f"Participant group {group.group_id} repeats a case"
                    )
                seen_documents.add(member.document_id)
                members.append(
                    ParticipantGroupMemberRead(
                        document_id=member.document_id,
                        document_name=documents[member.document_id].name,
                        evidence=[
                            resolve(item, document_id=member.document_id)
                            for item in member.evidence_application_ids
                        ],
                    )
                )
            group_documents[group.group_id] = seen_documents
            groups.append(
                ParticipantGroupRead(
                    group_id=group.group_id,
                    label=group.label,
                    description=group.description,
                    members=members,
                )
            )
        dimensions.append(
            ParticipantTypeDimensionRead(
                dimension_id=dimension.dimension_id,
                label=dimension.label,
                description=dimension.description,
                groups=groups,
            )
        )

    contrasts = []
    for contrast in package.proposal.contrasts:
        available_groups = groups_by_dimension.get(contrast.dimension_id)
        if available_groups is None or not set(contrast.group_ids).issubset(available_groups):
            raise ValueError(f"Participant contrast {contrast.contrast_id} has stale groups")
        if len(contrast.group_ids) != len(set(contrast.group_ids)):
            raise ValueError(f"Participant contrast {contrast.contrast_id} repeats a group")
        eligible_documents = set().union(
            *(group_documents[group_id] for group_id in contrast.group_ids)
        )
        support = [resolve(item) for item in contrast.supporting_application_ids]
        qualification = [resolve(item) for item in contrast.qualifying_application_ids]
        if any(item.document_id not in eligible_documents for item in support):
            raise ValueError(
                f"Participant contrast {contrast.contrast_id} cites evidence outside its groups"
            )
        code_ids = list(
            dict.fromkeys(item.code_id for item in support + qualification)
        )
        contrasts.append(
            ParticipantContrastRead(
                contrast_id=contrast.contrast_id,
                title=contrast.title,
                statement=contrast.statement,
                dimension_id=contrast.dimension_id,
                group_ids=contrast.group_ids,
                codes=[(code_id, codes[code_id].name) for code_id in code_ids],
                supporting_evidence=support,
                qualifying_evidence=qualification,
            )
        )

    group_labels_by_document: dict[str, list[tuple[str, str]]] = {}
    for dimension in dimensions:
        for group in dimension.groups:
            for member in group.members:
                group_labels_by_document.setdefault(member.document_id, []).append(
                    (dimension.label, group.label)
                )

    position_maps = []
    for position_map in package.proposal.position_maps:
        if len(position_map.code_ids) != len(set(position_map.code_ids)):
            raise ValueError(f"Participant position map {position_map.map_id} repeats a code")
        unknown_codes = set(position_map.code_ids) - set(codes)
        if unknown_codes:
            raise ValueError(
                f"Participant position map {position_map.map_id} cites unknown codes"
            )
        eligible_documents = {
            application.doc_id
            for application in applications.values()
            if application.code_id in position_map.code_ids
        }
        document_occurrences: dict[str, int] = {}
        positions = []
        for position in position_map.positions:
            seen_documents: set[str] = set()
            members = []
            for member in position.members:
                if member.document_id not in documents:
                    raise ValueError(
                        f"Participant position {position.position_id} cites an unknown case"
                    )
                if member.document_id in seen_documents:
                    raise ValueError(
                        f"Participant position {position.position_id} repeats a case"
                    )
                seen_documents.add(member.document_id)
                document_occurrences[member.document_id] = (
                    document_occurrences.get(member.document_id, 0) + 1
                )
                members.append(
                    ParticipantPositionMemberRead(
                        document_id=member.document_id,
                        document_name=documents[member.document_id].name,
                        position_statement=member.position_statement,
                        participant_groups=group_labels_by_document.get(
                            member.document_id, []
                        ),
                        evidence=[
                            resolve(item, document_id=member.document_id)
                            for item in member.evidence_application_ids
                        ],
                    )
                )
            positions.append(
                ParticipantPositionRead(
                    position_id=position.position_id,
                    label=position.label,
                    description=position.description,
                    members=members,
                )
            )
        excluded_document_ids = [
            item.document_id for item in position_map.excluded_cases
        ]
        if len(excluded_document_ids) != len(set(excluded_document_ids)):
            raise ValueError(
                f"Participant position map {position_map.map_id} repeats an exclusion"
            )
        unknown_exclusions = set(excluded_document_ids) - set(documents)
        if unknown_exclusions:
            raise ValueError(
                f"Participant position map {position_map.map_id} excludes unknown cases"
            )
        assigned_documents = set(document_occurrences)
        if assigned_documents & set(excluded_document_ids):
            raise ValueError(
                f"Participant position map {position_map.map_id} both assigns and excludes a case"
            )
        eligible_documents |= assigned_documents
        terminal_documents = assigned_documents | set(excluded_document_ids)
        if not terminal_documents.issubset(eligible_documents):
            raise ValueError(
                f"Participant position map {position_map.map_id} includes a case "
                "outside its code-relevant candidate pool"
            )
        unclassified_document_ids = sorted(eligible_documents - terminal_documents)
        if (
            package.position_map_coverage_mode == "complete_terminal"
            and unclassified_document_ids
        ):
            raise ValueError(
                f"Complete participant position map {position_map.map_id} leaves "
                "code-relevant cases unclassified"
            )
        position_maps.append(
            ParticipantPositionMapRead(
                map_id=position_map.map_id,
                question=position_map.question,
                codes=[
                    (code_id, codes[code_id].name) for code_id in position_map.code_ids
                ],
                positions=positions,
                overlapping_document_ids=sorted(
                    document_id
                    for document_id, count in document_occurrences.items()
                    if count > 1
                ),
                eligible_document_count=len(eligible_documents),
                excluded_document_count=len(excluded_document_ids),
                unclassified_document_ids=unclassified_document_ids,
            )
        )

    return ParticipantTypologyRead(
        model_name=package.model_name,
        reasoning_effort=package.reasoning_effort,
        position_map_coverage_mode=package.position_map_coverage_mode,
        dimensions=dimensions,
        contrasts=contrasts,
        position_maps=position_maps,
    )
