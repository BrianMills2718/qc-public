"""Grounded-theory development contracts.

These are the durable typed objects a grounded-theory run produces: incidents,
constant comparisons, categories with properties and dimensions, theoretical
memos, one integrating core process, typed relationships, and scoped
propositions, wrapped in a package that binds them to the exact source units
they were developed from.

They live here rather than in `qc_clean/core` so `ProjectState` can hold a
developed theory. `domain.py` may import only from this subtree, while the
projection and production code in `qc_clean/core` imports these and adds the
functions. The three status aliases below are defined here for the same reason:
`theory_quality_audit` re-exports them rather than owning them.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

TheoryFitStatus = Literal["well_supported", "qualified", "contested", "insufficient"]
TheoryWorkabilityStatus = Literal[
    "complete_explanatory_proposition",
    "missing_condition",
    "missing_process_or_response",
    "missing_consequence",
    "descriptive_only",
]
TheoryRevisionAction = Literal[
    "retain", "narrow", "split", "replace", "needs_more_evidence"
]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class GroundedTheoryDevelopmentRun(_StrictModel):
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    structural_repairs: list[str] = Field(default_factory=list)
    semantic_repairs: list[str] = Field(default_factory=list)


class GroundedTheoryCategoryChange(_StrictModel):
    category_name: str = Field(min_length=1, max_length=140)
    change_type: Literal["introduced", "refined", "retained", "merged", "split"]
    change_summary: str = Field(min_length=1, max_length=700)
    analytic_consequence: str = Field(min_length=1, max_length=700)
    source_unit_ids: list[str] = Field(min_length=1, max_length=10)


class GroundedTheoryIterationRecord(_StrictModel):
    iteration_number: int = Field(ge=1)
    document_ids_added: list[str] = Field(min_length=1, max_length=5)
    document_ids_after_iteration: list[str] = Field(min_length=2)
    batch_incidents: list["GroundedTheoryIncident"] = Field(default_factory=list)
    incident_consolidation_memo: str | None = Field(default=None, max_length=1200)
    category_changes: list[GroundedTheoryCategoryChange] = Field(min_length=1, max_length=10)
    comparison_memo: str = Field(min_length=1, max_length=1200)
    remaining_uncertainty: str = Field(min_length=1, max_length=800)
    run: GroundedTheoryDevelopmentRun


class GroundedTheoryCategoryAdequacy(_StrictModel):
    category_index: int = Field(ge=1)
    status: Literal["well_developed", "provisionally_developed", "thin"]
    assessment: str = Field(min_length=1, max_length=900)
    variation_accounted_for: list[str] = Field(min_length=1, max_length=8)
    unresolved_gaps: list[str] = Field(default_factory=list, max_length=8)
    basis_source_unit_ids: list[str] = Field(min_length=2, max_length=12)


class GroundedTheorySamplingQuestion(_StrictModel):
    question: str = Field(min_length=1, max_length=600)
    category_indexes: list[int] = Field(min_length=1, max_length=4)
    evidence_gap: str = Field(min_length=1, max_length=700)
    suggested_next_cases_or_data: str = Field(min_length=1, max_length=700)


class GroundedTheoryIncident(_StrictModel):
    open_code: str = Field(min_length=1, max_length=120)
    meaning: str = Field(min_length=1, max_length=500)
    action_or_process: str = Field(min_length=1, max_length=500)
    properties: list[str] = Field(min_length=1, max_length=6)
    dimensions: list[str] = Field(min_length=1, max_length=6)
    source_unit_ids: list[str] = Field(min_length=1, max_length=16)


class GroundedTheoryComparison(_StrictModel):
    incident_indexes: list[int] = Field(min_length=2, max_length=4)
    comparison_type: Literal[
        "similarity", "difference", "condition", "variation", "negative_case"
    ]
    observation: str = Field(min_length=1, max_length=700)
    analytic_consequence: str = Field(min_length=1, max_length=700)


class GroundedTheoryCategory(_StrictModel):
    name: str = Field(min_length=1, max_length=140)
    definition: str = Field(min_length=1, max_length=700)
    explanatory_role: str = Field(min_length=1, max_length=700)
    properties: list[str] = Field(min_length=1, max_length=8)
    dimensions: list[str] = Field(min_length=1, max_length=8)
    incident_indexes: list[int] = Field(min_length=2, max_length=12)


class GroundedTheoryDevelopmentMemo(_StrictModel):
    title: str = Field(min_length=1, max_length=140)
    comparison_indexes: list[int] = Field(min_length=1, max_length=6)
    category_indexes: list[int] = Field(min_length=1, max_length=5)
    observation: str = Field(min_length=1, max_length=800)
    analytic_decision: str = Field(min_length=1, max_length=800)
    uncertainty: str = Field(min_length=1, max_length=600)
    source_unit_ids: list[str] = Field(min_length=2, max_length=10)


class GroundedTheoryCoreProcess(_StrictModel):
    name: str = Field(min_length=1, max_length=180)
    explanation: str = Field(min_length=1, max_length=900)
    category_indexes: list[int] = Field(min_length=2, max_length=7)
    conditions: list[str] = Field(min_length=1, max_length=6)
    actions_or_responses: list[str] = Field(min_length=1, max_length=6)
    consequences: list[str] = Field(min_length=1, max_length=6)
    source_unit_ids: list[str] = Field(min_length=3, max_length=12)


class GroundedTheoryDevelopmentRelationship(_StrictModel):
    source_category_index: int = Field(ge=1)
    relationship_type: Literal[
        "condition", "enables", "constrains", "response", "consequence", "variation"
    ]
    target_category_index: int = Field(ge=1)
    explanation: str = Field(min_length=1, max_length=700)
    source_unit_ids: list[str] = Field(min_length=2, max_length=8)


class GroundedTheoryDevelopmentProposition(_StrictModel):
    statement: str = Field(min_length=1, max_length=900)
    category_indexes: list[int] = Field(min_length=2, max_length=6)
    supporting_source_unit_ids: list[str] = Field(min_length=2, max_length=24)
    qualifying_source_unit_ids: list[str] = Field(default_factory=list, max_length=16)


class GroundedTheoryDevelopmentChallenge(_StrictModel):
    source_unit_id: str = Field(min_length=1)
    disposition: Literal["qualifying", "contradictory"]


class GroundedTheoryDevelopmentChallengeAttempt(_StrictModel):
    source_unit_id: str = Field(min_length=1)
    disposition: Literal["qualifying", "contradictory", "not_challenging"]
    rationale: str = Field(min_length=1, max_length=500)


class GroundedTheoryDevelopmentPropositionAppraisal(_StrictModel):
    proposition_index: int = Field(ge=1)
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_complete: Literal[True]
    supporting_source_unit_ids: list[str] = Field(min_length=1)
    challenging_evidence: list[GroundedTheoryDevelopmentChallenge] = Field(
        default_factory=list
    )
    challenge_search_scope: Literal["all_participant_source_units"] | None = None
    challenge_search_source_unit_count: int | None = Field(default=None, ge=1)
    challenge_search_document_count: int | None = Field(default=None, ge=1)
    strongest_challenge_attempts: list[GroundedTheoryDevelopmentChallengeAttempt] = Field(
        default_factory=list, max_length=8
    )
    fit_status: TheoryFitStatus
    fit_rationale: str = Field(min_length=1, max_length=800)
    stated_condition: str | None = Field(default=None, max_length=500)
    stated_process_or_response: str | None = Field(default=None, max_length=500)
    stated_consequence: str | None = Field(default=None, max_length=500)
    workability_status: TheoryWorkabilityStatus
    variation_summary: str = Field(min_length=1, max_length=900)
    revision_action: TheoryRevisionAction
    revision_rationale: str = Field(min_length=1, max_length=800)
    revised_statements: list[str] = Field(min_length=1, max_length=2)
    change_summary: str = Field(min_length=1, max_length=700)
    retained_logic: str = Field(min_length=1, max_length=700)
    added_scope_conditions: list[str] = Field(default_factory=list, max_length=6)

    @model_validator(mode="after")
    def validate_semantic_shape(self) -> "GroundedTheoryDevelopmentPropositionAppraisal":
        if len(self.supporting_source_unit_ids) != len(
            set(self.supporting_source_unit_ids)
        ):
            raise ValueError("GT appraisal contains duplicate supporting source units")
        challenges: dict[str, str] = {}
        for item in self.challenging_evidence:
            prior = challenges.get(item.source_unit_id)
            if prior is not None:
                if prior != item.disposition:
                    raise ValueError(
                        "A GT appraisal source unit cannot be both qualifying and contradictory"
                    )
                raise ValueError("GT appraisal contains a duplicate challenging source unit")
            challenges[item.source_unit_id] = item.disposition
        attempts: dict[str, str] = {}
        for item in self.strongest_challenge_attempts:
            if item.source_unit_id in attempts:
                raise ValueError("GT appraisal contains a duplicate challenge attempt")
            attempts[item.source_unit_id] = item.disposition
        if self.challenge_search_scope is not None:
            if not self.strongest_challenge_attempts:
                raise ValueError(
                    "A corpus-wide GT challenge search must retain its strongest attempts"
                )
            if not self.challenge_search_source_unit_count or not self.challenge_search_document_count:
                raise ValueError(
                    "A corpus-wide GT challenge search requires its reviewed scope counts"
                )
            classified_attempts = {
                unit_id: disposition
                for unit_id, disposition in attempts.items()
                if disposition in {"qualifying", "contradictory"}
            }
            if any(
                challenges.get(unit_id) != disposition
                for unit_id, disposition in classified_attempts.items()
            ):
                raise ValueError(
                    "Qualifying and contradictory challenge attempts must appear in challenging evidence"
                )
        if self.workability_status == "complete_explanatory_proposition" and not all(
            (
                self.stated_condition,
                self.stated_process_or_response,
                self.stated_consequence,
            )
        ):
            raise ValueError(
                "A complete explanatory proposition requires condition, process/response, and consequence"
            )
        if self.revision_action == "split" and len(self.revised_statements) != 2:
            raise ValueError("A split GT proposition requires exactly two revised statements")
        if self.revision_action != "split" and len(self.revised_statements) != 1:
            raise ValueError("Only a split GT proposition may produce two revised statements")
        return self


class GroundedTheoryDevelopmentAppraisal(_StrictModel):
    run: GroundedTheoryDevelopmentRun
    proposition_appraisals: list[GroundedTheoryDevelopmentPropositionAppraisal] = Field(
        min_length=1
    )

    @model_validator(mode="after")
    def validate_unique_propositions(self) -> "GroundedTheoryDevelopmentAppraisal":
        indexes = [item.proposition_index for item in self.proposition_appraisals]
        if len(indexes) != len(set(indexes)):
            raise ValueError("GT appraisal contains duplicate proposition indexes")
        return self


class GroundedTheoryDevelopmentProposal(_StrictModel):
    incidents: list[GroundedTheoryIncident] = Field(min_length=8, max_length=24)
    comparisons: list[GroundedTheoryComparison] = Field(min_length=4, max_length=12)
    categories: list[GroundedTheoryCategory] = Field(min_length=3, max_length=8)
    memos: list[GroundedTheoryDevelopmentMemo] = Field(min_length=2, max_length=5)
    core_process: GroundedTheoryCoreProcess
    relationships: list[GroundedTheoryDevelopmentRelationship] = Field(
        min_length=3, max_length=12
    )
    propositions: list[GroundedTheoryDevelopmentProposition] = Field(
        min_length=2, max_length=8
    )

    @model_validator(mode="after")
    def validate_index_references(self) -> "GroundedTheoryDevelopmentProposal":
        incident_count = len(self.incidents)
        category_count = len(self.categories)
        comparison_count = len(self.comparisons)
        incident_refs = [
            *(index for item in self.comparisons for index in item.incident_indexes),
            *(index for item in self.categories for index in item.incident_indexes),
        ]
        category_refs = [
            *self.core_process.category_indexes,
            *(index for item in self.memos for index in item.category_indexes),
            *(item.source_category_index for item in self.relationships),
            *(item.target_category_index for item in self.relationships),
            *(index for item in self.propositions for index in item.category_indexes),
        ]
        comparison_refs = [index for item in self.memos for index in item.comparison_indexes]
        invalid_incidents = sorted(
            {index for index in incident_refs if index < 1 or index > incident_count}
        )
        invalid_categories = sorted(
            {index for index in category_refs if index < 1 or index > category_count}
        )
        invalid_comparisons = sorted(
            {index for index in comparison_refs if index < 1 or index > comparison_count}
        )
        if invalid_incidents:
            raise ValueError(f"GT development cites invalid incident indexes: {invalid_incidents}")
        if invalid_categories:
            raise ValueError(f"GT development cites invalid category indexes: {invalid_categories}")
        if invalid_comparisons:
            raise ValueError(
                f"GT development cites invalid comparison indexes: {invalid_comparisons}"
            )
        if any(
            item.source_category_index == item.target_category_index
            for item in self.relationships
        ):
            raise ValueError("GT development relationship endpoints must differ")
        return self


class GroundedTheoryNarrativeFinding(_StrictModel):
    heading: str = Field(min_length=1, max_length=160)
    narrative: str = Field(min_length=1, max_length=1800)
    proposition_indexes: list[int] = Field(min_length=1, max_length=4)
    category_indexes: list[int] = Field(min_length=1, max_length=5)
    source_unit_ids: list[str] = Field(min_length=2, max_length=12)


class GroundedTheoryNarrativeReport(_StrictModel):
    title: str = Field(min_length=1, max_length=180)
    executive_summary: str = Field(min_length=1, max_length=1800)
    methods_summary: str = Field(min_length=1, max_length=1800)
    findings: list[GroundedTheoryNarrativeFinding] = Field(min_length=3, max_length=5)
    integrative_discussion: str = Field(min_length=1, max_length=1800)
    limitations: list[str] = Field(min_length=1, max_length=8)


class GroundedTheoryDevelopmentPackage(_StrictModel):
    schema_version: Literal[1, 2, 3] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_units_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    document_ids_in_order: list[str] = Field(min_length=2)
    run: GroundedTheoryDevelopmentRun
    proposal: GroundedTheoryDevelopmentProposal
    appraisal: GroundedTheoryDevelopmentAppraisal | None = None
    iteration_history: list[GroundedTheoryIterationRecord] = Field(default_factory=list)
    category_adequacy: list[GroundedTheoryCategoryAdequacy] = Field(default_factory=list)
    fixed_corpus_assessment: str | None = Field(default=None, max_length=1400)
    theoretical_sampling_questions: list[GroundedTheorySamplingQuestion] = Field(
        default_factory=list
    )
    narrative_report: GroundedTheoryNarrativeReport | None = None

    @model_validator(mode="after")
    def validate_schema_contents(self) -> "GroundedTheoryDevelopmentPackage":
        if self.schema_version in {2, 3} and self.appraisal is None:
            raise ValueError(f"GT development schema v{self.schema_version} requires an appraisal")
        if self.schema_version == 1 and self.appraisal is not None:
            raise ValueError("GT development schema v1 cannot contain an appraisal")
        expansion_fields_present = bool(
            self.iteration_history
            or self.category_adequacy
            or self.fixed_corpus_assessment
            or self.theoretical_sampling_questions
            or self.narrative_report
        )
        if self.schema_version in {1, 2} and expansion_fields_present:
            raise ValueError("Only GT development schema v3 may contain full-corpus fields")
        if self.schema_version == 3:
            if len(self.iteration_history) < 2:
                raise ValueError("Full-corpus GT development requires multiple iterations")
            if not self.category_adequacy:
                raise ValueError("Full-corpus GT development requires category adequacy")
            if not self.fixed_corpus_assessment:
                raise ValueError("Full-corpus GT development requires a fixed-corpus assessment")
            if not self.theoretical_sampling_questions:
                raise ValueError("Full-corpus GT development requires theoretical-sampling questions")
            if not self.narrative_report:
                raise ValueError("Full-corpus GT development requires a narrative report")
            category_count = len(self.proposal.categories)
            adequacy_indexes = [item.category_index for item in self.category_adequacy]
            if sorted(adequacy_indexes) != list(range(1, category_count + 1)):
                raise ValueError("Category adequacy must cover every final category exactly once")
            sampling_indexes = [
                index
                for item in self.theoretical_sampling_questions
                for index in item.category_indexes
            ]
            invalid_sampling = sorted(
                {
                    index
                    for index in sampling_indexes
                    if index < 1 or index > category_count
                }
            )
            if invalid_sampling:
                raise ValueError(
                    f"Theoretical-sampling questions cite invalid categories: {invalid_sampling}"
                )
            iteration_numbers = [item.iteration_number for item in self.iteration_history]
            if iteration_numbers != list(range(1, len(self.iteration_history) + 1)):
                raise ValueError("GT development iteration numbers must be contiguous")
            accumulated: list[str] = []
            for item in self.iteration_history:
                if not item.batch_incidents or not item.incident_consolidation_memo:
                    raise ValueError(
                        "Every full-corpus GT iteration requires pre-consolidation incidents "
                        "and a consolidation decision"
                    )
                accumulated.extend(item.document_ids_added)
                if item.document_ids_after_iteration != accumulated:
                    raise ValueError("GT development iteration document lineage drifted")
            if accumulated != self.document_ids_in_order:
                raise ValueError("GT development iteration history must cover the declared corpus")
            proposition_count = len(self.proposal.propositions)
            for finding in self.narrative_report.findings:
                invalid_propositions = [
                    index
                    for index in finding.proposition_indexes
                    if index < 1 or index > proposition_count
                ]
                invalid_categories = [
                    index
                    for index in finding.category_indexes
                    if index < 1 or index > category_count
                ]
                if invalid_propositions or invalid_categories:
                    raise ValueError("GT narrative report contains invalid analytic indexes")
        return self

