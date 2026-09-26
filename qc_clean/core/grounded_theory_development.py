"""Source-steppable grounded-theory development for a bounded real corpus."""

from __future__ import annotations

import hashlib
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import ProjectState, Segment
from qc_clean.core.theory_quality_audit import (
    TheoryFitStatus,
    TheoryRevisionAction,
    TheoryWorkabilityStatus,
)


# The development contracts moved to qc_clean/schemas/grounded_theory.py so
# ProjectState can hold a developed theory; domain.py may import only from
# that subtree. Re-exported here so existing callers are unaffected.
from qc_clean.schemas.grounded_theory import (  # noqa: F401
    GroundedTheoryCategory,
    GroundedTheoryCategoryAdequacy,
    GroundedTheoryCategoryChange,
    GroundedTheoryComparison,
    GroundedTheoryCoreProcess,
    GroundedTheoryDevelopmentAppraisal,
    GroundedTheoryDevelopmentChallenge,
    GroundedTheoryDevelopmentChallengeAttempt,
    GroundedTheoryDevelopmentMemo,
    GroundedTheoryDevelopmentPackage,
    GroundedTheoryDevelopmentProposal,
    GroundedTheoryDevelopmentProposition,
    GroundedTheoryDevelopmentPropositionAppraisal,
    GroundedTheoryDevelopmentRelationship,
    GroundedTheoryDevelopmentRun,
    GroundedTheoryIncident,
    GroundedTheoryIterationRecord,
    GroundedTheoryNarrativeFinding,
    GroundedTheoryNarrativeReport,
    GroundedTheorySamplingQuestion,
    _StrictModel,
)



class GroundedTheorySourceUnitRead(_StrictModel):
    source_unit_id: str
    document_id: str
    document_name: str
    speaker: str | None
    start_char: int
    end_char: int
    text: str


class GroundedTheoryIncidentRead(_StrictModel):
    incident_id: str
    open_code: str
    meaning: str
    action_or_process: str
    properties: list[str]
    dimensions: list[str]
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryComparisonRead(_StrictModel):
    comparison_id: str
    incident_ids: list[str]
    comparison_type: str
    observation: str
    analytic_consequence: str


class GroundedTheoryCategoryRead(_StrictModel):
    category_id: str
    name: str
    definition: str
    explanatory_role: str
    properties: list[str]
    dimensions: list[str]
    incident_ids: list[str]
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryMemoRead(_StrictModel):
    memo_id: str
    title: str
    comparison_ids: list[str]
    category_ids: list[str]
    observation: str
    analytic_decision: str
    uncertainty: str
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryRelationshipRead(_StrictModel):
    relationship_id: str
    source_category: str
    relationship_type: str
    target_category: str
    explanation: str
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryPropositionRead(_StrictModel):
    proposition_id: str
    statement: str
    category_names: list[str]
    supporting_evidence: list[GroundedTheorySourceUnitRead]
    qualifying_evidence: list[GroundedTheorySourceUnitRead]
    appraisal: "GroundedTheoryPropositionAppraisalRead | None" = None


class GroundedTheoryDispositionRead(_StrictModel):
    disposition: Literal["supporting", "qualifying", "contradictory", "unrelated"]
    evidence: list[GroundedTheorySourceUnitRead]
    source_unit_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class GroundedTheoryPropositionAppraisalRead(_StrictModel):
    candidate_set_sha256: str
    candidate_source_unit_ids: list[str]
    candidate_source_unit_count: int = Field(ge=1)
    candidate_document_count: int = Field(ge=1)
    dispositions: list[GroundedTheoryDispositionRead]
    fit_status: TheoryFitStatus
    fit_rationale: str
    stated_condition: str | None
    stated_process_or_response: str | None
    stated_consequence: str | None
    workability_status: TheoryWorkabilityStatus
    variation_summary: str
    revision_action: TheoryRevisionAction
    revision_rationale: str
    original_statement: str
    revised_statements: list[str]
    change_summary: str
    retained_logic: str
    added_scope_conditions: list[str]
    challenge_search_scope: str | None = None
    challenge_search_source_unit_count: int | None = None
    challenge_search_document_count: int | None = None
    strongest_challenge_attempts: list["GroundedTheoryChallengeAttemptRead"] = Field(
        default_factory=list
    )
    run: GroundedTheoryDevelopmentRun


class GroundedTheoryChallengeAttemptRead(_StrictModel):
    disposition: str
    rationale: str
    evidence: GroundedTheorySourceUnitRead


class GroundedTheoryCoreProcessRead(_StrictModel):
    name: str
    explanation: str
    category_names: list[str]
    conditions: list[str]
    actions_or_responses: list[str]
    consequences: list[str]
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryCategoryChangeRead(_StrictModel):
    category_name: str
    change_type: str
    change_summary: str
    analytic_consequence: str
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryIterationRead(_StrictModel):
    iteration_number: int
    document_names_added: list[str]
    document_count_after_iteration: int
    batch_incidents: list[GroundedTheoryIncidentRead] = Field(default_factory=list)
    incident_consolidation_memo: str | None = None
    category_changes: list[GroundedTheoryCategoryChangeRead]
    comparison_memo: str
    remaining_uncertainty: str
    run: GroundedTheoryDevelopmentRun


class GroundedTheoryCategoryAdequacyRead(_StrictModel):
    category_name: str
    status: str
    assessment: str
    variation_accounted_for: list[str]
    unresolved_gaps: list[str]
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheorySamplingQuestionRead(_StrictModel):
    question: str
    category_names: list[str]
    evidence_gap: str
    suggested_next_cases_or_data: str


class GroundedTheoryNarrativeFindingRead(_StrictModel):
    heading: str
    narrative: str
    proposition_ids: list[str]
    category_ids: list[str]
    evidence: list[GroundedTheorySourceUnitRead]


class GroundedTheoryNarrativeReportRead(_StrictModel):
    title: str
    executive_summary: str
    methods_summary: str
    findings: list[GroundedTheoryNarrativeFindingRead]
    integrative_discussion: str
    limitations: list[str]


class GroundedTheoryDevelopmentRead(_StrictModel):
    schema_version: Literal[1, 2, 3] = 1
    method_status: Literal[
        "five_interview_integrated_gt_prototype", "full_corpus_iterative_gt_development"
    ] = "five_interview_integrated_gt_prototype"
    run: GroundedTheoryDevelopmentRun
    document_names_in_order: list[str]
    incidents: list[GroundedTheoryIncidentRead]
    comparisons: list[GroundedTheoryComparisonRead]
    categories: list[GroundedTheoryCategoryRead]
    memos: list[GroundedTheoryMemoRead]
    core_process: GroundedTheoryCoreProcessRead
    relationships: list[GroundedTheoryRelationshipRead]
    propositions: list[GroundedTheoryPropositionRead]
    iteration_history: list[GroundedTheoryIterationRead] = Field(default_factory=list)
    category_adequacy: list[GroundedTheoryCategoryAdequacyRead] = Field(
        default_factory=list
    )
    fixed_corpus_assessment: str | None = None
    theoretical_sampling_questions: list[GroundedTheorySamplingQuestionRead] = Field(
        default_factory=list
    )
    narrative_report: GroundedTheoryNarrativeReportRead | None = None


TheoryInferentialIntent = Literal[
    "descriptive",
    "interpretive",
    "constitutive",
    "processual",
    "configurational",
    "causal_hypothesis",
    "normative",
    "taxonomic_compositional",
    "statistical_association",
]


class GroundedTheoryEffectivePropositionAnnotation(_StrictModel):
    effective_id: str = Field(pattern=r"^P[1-6](?:[ab])?$")
    source_proposition_index: int = Field(ge=1, le=6)
    revised_statement_index: int = Field(ge=1, le=2)
    authoritative_statement: str = Field(min_length=1, max_length=900)
    inferential_intent: TheoryInferentialIntent
    stated_condition: str = Field(min_length=1, max_length=600)
    stated_process_or_response: str = Field(min_length=1, max_length=600)
    stated_consequence: str = Field(min_length=1, max_length=600)
    boundary_conditions: list[str] = Field(default_factory=list, max_length=8)
    assessment_summary: str = Field(min_length=1, max_length=900)


class GroundedTheorySplitEvidenceItem(_StrictModel):
    source_unit_id: str = Field(min_length=1)
    addressing_status: Literal["addressing", "non_addressing", "uncertain"]
    stances: list[Literal["supporting", "qualifying", "contradictory"]] = Field(
        default_factory=list, max_length=3
    )
    rationale: str = Field(min_length=1, max_length=500)

    @model_validator(mode="after")
    def validate_addressing_and_stances(self) -> "GroundedTheorySplitEvidenceItem":
        if len(self.stances) != len(set(self.stances)):
            raise ValueError("A split-proposition evidence item contains duplicate stances")
        if self.addressing_status == "non_addressing" and self.stances:
            raise ValueError("Non-addressing evidence cannot carry an evidential stance")
        if self.addressing_status == "addressing" and not self.stances:
            raise ValueError("Addressing evidence requires at least one evidential stance")
        return self


class GroundedTheorySplitEvidenceAssessment(_StrictModel):
    effective_id: Literal["P4a", "P4b"]
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    evidence_items: list[GroundedTheorySplitEvidenceItem] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_source_units(self) -> "GroundedTheorySplitEvidenceAssessment":
        source_ids = [item.source_unit_id for item in self.evidence_items]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("A split-proposition assessment contains duplicate source units")
        return self


class GroundedTheoryQuantitativeFollowUp(_StrictModel):
    verdict: Literal["conceptual_follow_up_only"]
    explanation: str = Field(min_length=1, max_length=1200)
    candidate_constructs: list[str] = Field(min_length=2, max_length=8)
    candidate_relationships: list[str] = Field(min_length=1, max_length=8)
    requirements_before_estimation: list[str] = Field(min_length=3, max_length=10)
    prohibited_inference: str = Field(min_length=1, max_length=700)


class GroundedTheoryTheoryViewPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_grounded_theory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    run: GroundedTheoryDevelopmentRun
    theory_summary: str = Field(min_length=1, max_length=1800)
    effective_propositions: list[GroundedTheoryEffectivePropositionAnnotation] = Field(
        min_length=7, max_length=7
    )
    split_evidence_assessments: list[GroundedTheorySplitEvidenceAssessment] = Field(
        min_length=2, max_length=2
    )
    quantitative_follow_up: GroundedTheoryQuantitativeFollowUp

    @model_validator(mode="after")
    def validate_complete_effective_view(self) -> "GroundedTheoryTheoryViewPackage":
        effective_ids = [item.effective_id for item in self.effective_propositions]
        expected = ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6"]
        if effective_ids != expected:
            raise ValueError(f"Effective propositions must appear in order: {expected}")
        split_ids = [item.effective_id for item in self.split_evidence_assessments]
        if split_ids != ["P4a", "P4b"]:
            raise ValueError("Split evidence assessments must appear as P4a then P4b")
        return self


class GroundedTheoryEffectiveEvidenceRead(_StrictModel):
    addressing_status: Literal["addressing", "non_addressing", "uncertain"]
    stances: list[Literal["supporting", "qualifying", "contradictory"]]
    rationale: str
    evidence: GroundedTheorySourceUnitRead


class GroundedTheoryEffectivePropositionRead(_StrictModel):
    effective_id: str
    source_proposition_id: str
    source_proposition_index: int
    revised_statement_index: int
    original_statement: str
    authoritative_statement: str
    inferential_intent: TheoryInferentialIntent
    stated_condition: str
    stated_process_or_response: str
    stated_consequence: str
    boundary_conditions: list[str]
    assessment_summary: str
    revision_action: TheoryRevisionAction
    category_names: list[str]
    relationship_ids: list[str]
    candidate_set_sha256: str
    candidate_source_unit_count: int
    candidate_document_count: int
    challenge_search_source_unit_count: int | None
    challenge_search_document_count: int | None
    evidence_assessments: list[GroundedTheoryEffectiveEvidenceRead]


class GroundedTheoryTheoryViewRead(_StrictModel):
    source_grounded_theory_sha256: str
    theory_name: str
    theory_explanation: str
    theory_summary: str
    run: GroundedTheoryDevelopmentRun
    effective_propositions: list[GroundedTheoryEffectivePropositionRead]
    quantitative_follow_up: GroundedTheoryQuantitativeFollowUp


TheoryRelationType = Literal[
    "constitutive",
    "causal",
    "associational",
    "functional_enablement",
    "definitional",
    "normative",
    "processual",
]
TheoryTemporalForm = Literal["atemporal", "ordered_sequence", "transition", "feedback"]
TheoryConfigurationalForm = Literal[
    "none",
    "descriptive_bundle",
    "conjunction",
    "alternative",
    "threshold",
]
TheoryPolarity = Literal["positive", "negative", "absent", "unresolved", "disputed"]
TheoryModality = Literal[
    "unspecified",
    "possible",
    "typical",
    "probabilistic",
    "necessary",
    "sufficient",
    "default",
    "prohibited",
    "obligatory",
]
TheoryGroupForce = Literal[
    "scope_bundle",
    "inclusive_alternative",
    "possible_sequence",
]
TheoryGroupInferencePolicy = Literal[
    "descriptive_only",
    "set_level_only",
    "ordered_transition_only",
]
TheoryComponentEvidenceStatus = Literal[
    "proposition_level_inherited",
    "component_adjudicated",
    "structural_only",
]
TheoryMeaningUnitDisposition = Literal[
    "represented",
    "prose_only",
    "redundant",
    "unresolved",
    "excluded_from_projection",
]
TheoryEpistemicStatus = Literal[
    "observed_pattern",
    "analytic_interpretation",
    "mechanism_hypothesis",
    "causal_hypothesis",
    "tested_claim",
    "disputed_claim",
]
TheoryCategoryBindingType = Literal[
    "role_bound",
    "qualifier_bound",
    "tag_only",
    "ancillary",
    "unresolved",
]
TheoryBindingCoverage = Literal["whole", "partial"]


class GroundedTheoryComponentScopeRead(_StrictModel):
    claim_status: Literal["within_candidate_account"] | None = None
    actor: str | None = None
    unit: str | None = None
    level: str | None = None
    population: str | None = None
    setting: str | None = None
    time: str | None = None


class GroundedTheoryConceptFeatureRefRead(_StrictModel):
    concept_id: str
    feature_kind: Literal["property", "dimension"]
    feature_id: str
    label: str


class _GroundedTheoryPropositionComponentBase(_StrictModel):
    component_id: str
    proposition_version_id: str
    parent_component_ref: str | None
    role_in_parent: str | None
    evidence_status: TheoryComponentEvidenceStatus = "proposition_level_inherited"


class GroundedTheoryRelationComponentRead(_GroundedTheoryPropositionComponentBase):
    component_type: Literal["relation"]
    predicate: str
    relation_type: TheoryRelationType
    temporal_form: TheoryTemporalForm
    configurational_form: TheoryConfigurationalForm
    epistemic_status: TheoryEpistemicStatus
    polarity: TheoryPolarity
    modality: TheoryModality
    scope: GroundedTheoryComponentScopeRead
    child_component_refs: list[str] = Field(min_length=2)


class GroundedTheoryReferenceComponentRead(_GroundedTheoryPropositionComponentBase):
    component_type: Literal["reference"]
    ref_kind: Literal[
        "concept",
        "entity",
        "event",
        "state",
        "process",
        "relation_instance",
        "proposition",
        "configuration",
    ]
    referent_ref: str
    label: str


class GroundedTheoryGroupComponentRead(_GroundedTheoryPropositionComponentBase):
    component_type: Literal["group"]
    operator: Literal["descriptive_bundle", "any_of", "sequence"]
    group_force: TheoryGroupForce
    minimum_satisfied: int | None = Field(default=None, ge=1)
    ordered: bool
    inference_policy: TheoryGroupInferencePolicy
    transition_origin_ref: str | None = None
    permitted_destination_refs: list[str] = Field(default_factory=list)
    intermediate_members_optional: bool | None = None
    member_component_refs: list[str] = Field(min_length=2)


class GroundedTheoryQualifierComponentRead(_GroundedTheoryPropositionComponentBase):
    component_type: Literal["qualifier"]
    qualifier_kind: Literal["condition", "exception", "moderator", "scope", "temporal"]
    target_component_ref: str
    label: str
    effect: str


GroundedTheoryPropositionComponentRead = Annotated[
    GroundedTheoryRelationComponentRead
    | GroundedTheoryReferenceComponentRead
    | GroundedTheoryGroupComponentRead
    | GroundedTheoryQualifierComponentRead,
    Field(discriminator="component_type"),
]


class GroundedTheoryMeaningUnitRead(_StrictModel):
    meaning_unit_id: str
    proposition_version_id: str
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    wording_span: str
    materiality: Literal["material", "contextual"]
    disposition: TheoryMeaningUnitDisposition
    component_refs: list[str] = Field(default_factory=list)
    rationale: str


class GroundedTheoryPredicateRoleSignatureRead(_StrictModel):
    role: str
    min_count: int = Field(ge=0)
    max_count: int = Field(ge=1)
    allowed_component_types: list[Literal["relation", "reference", "group"]] = Field(
        min_length=1
    )
    allowed_reference_kinds: list[
        Literal[
            "concept",
            "entity",
            "event",
            "state",
            "process",
            "relation_instance",
            "proposition",
            "configuration",
        ]
    ] = Field(default_factory=list)


class GroundedTheoryPredicateSignatureRead(_StrictModel):
    predicate: str
    relation_type: TheoryRelationType
    allowed_temporal_forms: list[TheoryTemporalForm] = Field(min_length=1)
    allowed_configurational_forms: list[TheoryConfigurationalForm] = Field(min_length=1)
    roles: list[GroundedTheoryPredicateRoleSignatureRead] = Field(min_length=1)
    scope_inheritance_rule: Literal["root_declares_scope", "inherits_parent_scope"]
    distributive_inference: Literal["prohibited", "explicit_only", "permitted"]
    semantic_boundary: str


class GroundedTheoryCategoryBindingRead(_StrictModel):
    category_id: str
    category_name: str
    binding_type: TheoryCategoryBindingType
    binding_coverage: TheoryBindingCoverage
    component_id: str | None
    concept_feature_ref: GroundedTheoryConceptFeatureRefRead | None = None
    role: str
    rationale: str
    evidence_source_unit_ids: list[str] = Field(default_factory=list)


class GroundedTheoryProjectionDecisionRead(_StrictModel):
    semantic_compatibility: Literal["preserve", "transform", "refuse"]
    preserve: str
    transform: str
    meaning_at_risk: str
    aggregation_loss: str
    configurational_loss: str
    non_sem_projection_preferred: bool
    verdict: str


class GroundedTheoryTheoryModelPropositionRead(_StrictModel):
    proposition_version_id: str
    effective_id: str
    source_proposition_id: str
    authoritative_statement: str
    relation_type: TheoryRelationType
    temporal_form: TheoryTemporalForm
    configurational_form: TheoryConfigurationalForm
    epistemic_status: TheoryEpistemicStatus
    semantic_family: str
    modality: TheoryModality
    root_component_id: str
    components: list[GroundedTheoryPropositionComponentRead] = Field(min_length=3)
    meaning_units: list[GroundedTheoryMeaningUnitRead] = Field(min_length=1)
    category_bindings: list[GroundedTheoryCategoryBindingRead] = Field(min_length=2)
    revision_action: TheoryRevisionAction
    candidate_set_sha256: str
    candidate_source_unit_count: int = Field(ge=1)
    candidate_document_count: int = Field(ge=1)
    supporting_count: int = Field(ge=0)
    qualifying_count: int = Field(ge=0)
    contradictory_count: int = Field(ge=0)
    projection: GroundedTheoryProjectionDecisionRead

    @model_validator(mode="after")
    def validate_component_contract(self) -> "GroundedTheoryTheoryModelPropositionRead":
        component_ids = [item.component_id for item in self.components]
        if len(component_ids) != len(set(component_ids)):
            raise ValueError(f"Theory proposition {self.effective_id} has duplicate component IDs")
        components = {item.component_id: item for item in self.components}
        root = components.get(self.root_component_id)
        if not isinstance(root, GroundedTheoryRelationComponentRead):
            raise ValueError(f"Theory proposition {self.effective_id} requires a relation root")
        if root.parent_component_ref is not None:
            raise ValueError(f"Theory proposition {self.effective_id} root cannot have a parent")
        if (
            root.relation_type != self.relation_type
            or root.temporal_form != self.temporal_form
            or root.configurational_form != self.configurational_form
            or root.epistemic_status != self.epistemic_status
            or root.modality != self.modality
        ):
            raise ValueError(
                f"Theory proposition {self.effective_id} root semantics drifted from the proposition"
            )
        structural_parents: dict[str, list[str]] = {
            component_id: [] for component_id in component_ids
        }
        for item in self.components:
            if item.proposition_version_id != self.proposition_version_id:
                raise ValueError(f"Theory proposition {self.effective_id} component version drifted")
            if item.parent_component_ref is not None and item.parent_component_ref not in components:
                raise ValueError(f"Theory proposition {self.effective_id} component parent is missing")
            refs: list[str] = []
            if isinstance(item, GroundedTheoryRelationComponentRead):
                refs = item.child_component_refs
            elif isinstance(item, GroundedTheoryGroupComponentRead):
                refs = item.member_component_refs
            elif isinstance(item, GroundedTheoryQualifierComponentRead):
                refs = [item.target_component_ref]
            if any(ref not in components for ref in refs):
                raise ValueError(f"Theory proposition {self.effective_id} component reference is missing")
            structural_refs: list[str] = []
            if isinstance(item, GroundedTheoryRelationComponentRead):
                structural_refs = item.child_component_refs
            elif isinstance(item, GroundedTheoryGroupComponentRead):
                structural_refs = item.member_component_refs
            if len(structural_refs) != len(set(structural_refs)):
                raise ValueError(
                    f"Theory proposition {self.effective_id} repeats a structural component reference"
                )
            for ref in structural_refs:
                structural_parents[ref].append(item.component_id)
            if isinstance(item, GroundedTheoryRelationComponentRead):
                if item.relation_type == "processual" and item.temporal_form == "atemporal":
                    raise ValueError(
                        f"Theory proposition {self.effective_id} processual relation requires "
                        "an ordered, transitional, or feedback temporal form"
                    )
            elif isinstance(item, GroundedTheoryGroupComponentRead):
                member_count = len(item.member_component_refs)
                valid_group = (
                    item.group_force == "scope_bundle"
                    and item.operator == "descriptive_bundle"
                    and item.minimum_satisfied is None
                    and not item.ordered
                    and item.inference_policy == "descriptive_only"
                    and item.transition_origin_ref is None
                    and not item.permitted_destination_refs
                    and item.intermediate_members_optional is None
                ) or (
                    item.group_force == "inclusive_alternative"
                    and item.operator == "any_of"
                    and item.minimum_satisfied == 1
                    and not item.ordered
                    and item.inference_policy == "set_level_only"
                    and item.transition_origin_ref is None
                    and not item.permitted_destination_refs
                    and item.intermediate_members_optional is None
                ) or (
                    item.group_force == "possible_sequence"
                    and item.operator == "sequence"
                    and item.minimum_satisfied is not None
                    and item.minimum_satisfied >= 2
                    and item.ordered
                    and item.inference_policy == "ordered_transition_only"
                    and item.transition_origin_ref in item.member_component_refs
                    and bool(item.permitted_destination_refs)
                    and set(item.permitted_destination_refs).issubset(
                        item.member_component_refs
                    )
                    and item.transition_origin_ref not in item.permitted_destination_refs
                    and item.intermediate_members_optional is not None
                )
                if not valid_group:
                    raise ValueError(
                        f"Theory proposition {self.effective_id} group force, cardinality, "
                        "operator, and order are inconsistent"
                    )
        for item in self.components:
            if item.component_id == self.root_component_id:
                if structural_parents[item.component_id]:
                    raise ValueError(
                        f"Theory proposition {self.effective_id} root cannot be a structural child"
                    )
                continue
            if item.parent_component_ref is None:
                raise ValueError(
                    f"Theory proposition {self.effective_id} contains an orphan component"
                )
            if structural_parents[item.component_id] != [item.parent_component_ref]:
                raise ValueError(
                    f"Theory proposition {self.effective_id} component hierarchy is inconsistent"
                )
        for binding in self.category_bindings:
            if binding.binding_type in {"role_bound", "qualifier_bound"}:
                if binding.component_id not in components:
                    raise ValueError(
                        f"Theory proposition {self.effective_id} semantic category binding "
                        "requires a valid component"
                    )
            elif binding.component_id is not None and binding.component_id not in components:
                raise ValueError(f"Theory proposition {self.effective_id} category binding is stale")
            if binding.binding_coverage == "partial":
                if binding.concept_feature_ref is None:
                    raise ValueError(
                        f"Theory proposition {self.effective_id} partial category binding "
                        "requires an exact concept feature"
                    )
                if binding.concept_feature_ref.concept_id != binding.category_id:
                    raise ValueError(
                        f"Theory proposition {self.effective_id} category feature identity drifted"
                    )
            elif binding.concept_feature_ref is not None:
                raise ValueError(
                    f"Theory proposition {self.effective_id} whole category binding cannot "
                    "silently narrow to one feature"
                )
        coverage_cursor = 0
        for unit in self.meaning_units:
            if unit.proposition_version_id != self.proposition_version_id:
                raise ValueError(
                    f"Theory proposition {self.effective_id} meaning-unit version drifted"
                )
            if unit.start != coverage_cursor or unit.end <= unit.start:
                raise ValueError(
                    f"Theory proposition {self.effective_id} meaning units must form one "
                    "contiguous partition"
                )
            if self.authoritative_statement[unit.start : unit.end] != unit.wording_span:
                raise ValueError(
                    f"Theory proposition {self.effective_id} meaning-unit wording drifted"
                )
            if any(ref not in components for ref in unit.component_refs):
                raise ValueError(
                    f"Theory proposition {self.effective_id} meaning unit references a "
                    "missing component"
                )
            if unit.disposition in {"represented", "redundant"} and not unit.component_refs:
                raise ValueError(
                    f"Theory proposition {self.effective_id} represented meaning unit "
                    "requires a component"
                )
            if unit.disposition in {
                "prose_only",
                "unresolved",
                "excluded_from_projection",
            } and unit.component_refs:
                raise ValueError(
                    f"Theory proposition {self.effective_id} unrepresented meaning unit "
                    "cannot imply structural coverage"
                )
            coverage_cursor = unit.end
        if coverage_cursor != len(self.authoritative_statement):
            raise ValueError(
                f"Theory proposition {self.effective_id} meaning units do not exhaust the "
                "authoritative wording"
            )
        return self


class GroundedTheoryTheoryConceptRead(_StrictModel):
    concept_id: str
    label: str
    definition: str


class GroundedTheoryReadinessDimensionRead(_StrictModel):
    dimension: str
    status: str
    rationale: str


class GroundedTheoryCandidateConstructRead(_StrictModel):
    construct_id: str
    label: str
    meaning: str
    candidate_form: str
    measurement_status: str


class GroundedTheoryCandidatePathRead(_StrictModel):
    source_construct_id: str
    target_construct_id: str
    label: str
    qualitative_basis: str
    transformation_or_assumption: str


class GroundedTheoryGeneratedHypothesisRead(_StrictModel):
    hypothesis_id: str
    source_construct_id: str
    target_construct_id: str
    wording: str
    derivation_basis: str
    evidence_status: Literal["not_established_by_qualitative_proposition"]
    required_next_evidence: str


class GroundedTheoryTestMethodRead(_StrictModel):
    method_id: Literal["process_tracing", "longitudinal_multilevel_model"]
    label: str
    method_fit: str
    observation_unit: str
    test_target: str
    design: str
    required_new_data: list[str] = Field(min_length=2)
    observable_implications: list[str] = Field(min_length=2)
    rival_explanations: list[str] = Field(min_length=2)
    assumptions: list[str] = Field(min_length=2)
    current_qualitative_evidence_role: str
    status: Literal["candidate_design"] = "candidate_design"


class GroundedTheoryProcessTracingCaseNarrativeRead(_StrictModel):
    case_id: str
    label: str
    role: Literal["retrospective_process_candidate", "contrasting_case"]
    comparison_role: Literal["partial_pathway_instance", "contrasting_outcome"]
    condition_or_context: str
    reported_process: str
    reported_outcome: str
    evidence: list[GroundedTheorySourceUnitRead] = Field(min_length=1, max_length=3)
    observed_sequence: list[str] = Field(min_length=2, max_length=6)
    permitted_use: str
    missing_for_process_tracing: list[str] = Field(min_length=2, max_length=6)

    @model_validator(mode="after")
    def validate_distinct_evidence(self) -> "GroundedTheoryProcessTracingCaseNarrativeRead":
        source_ids = [item.source_unit_id for item in self.evidence]
        if len(source_ids) != len(set(source_ids)):
            raise ValueError("A P5 case narrative contains duplicate source units")
        if len({item.document_id for item in self.evidence}) != 1:
            raise ValueError("A P5 case narrative must remain within one interview")
        expected_comparison_role = (
            "partial_pathway_instance"
            if self.role == "retrospective_process_candidate"
            else "contrasting_outcome"
        )
        if self.comparison_role != expected_comparison_role:
            raise ValueError("A P5 case narrative has an inconsistent comparison role")
        return self


class GroundedTheoryProcessTracingSourceFitnessRead(_StrictModel):
    disposition: Literal["exploratory_appraisal_supported"]
    source_exposure: Literal["same_corpus_generated_p5"]
    independent_test_supported: Literal[False] = False
    process_tracing_execution_supported: Literal[False] = False
    rationale: str
    candidate_case_narratives: list[GroundedTheoryProcessTracingCaseNarrativeRead] = Field(
        min_length=3, max_length=3
    )
    evidence_acquisition_agenda: list[str] = Field(min_length=3, max_length=8)
    permitted_output: str
    prohibited_claim: str

    @model_validator(mode="after")
    def validate_case_roles_and_identity(self) -> "GroundedTheoryProcessTracingSourceFitnessRead":
        case_ids = [item.case_id for item in self.candidate_case_narratives]
        if len(case_ids) != len(set(case_ids)):
            raise ValueError("P5 source fitness contains duplicate case IDs")
        roles = [item.role for item in self.candidate_case_narratives]
        if roles.count("retrospective_process_candidate") != 2 or roles.count(
            "contrasting_case"
        ) != 1:
            raise ValueError("P5 source fitness requires two process candidates and one contrast")
        return self


class GroundedTheoryTestingComparisonRead(_StrictModel):
    proposition_id: Literal["P5"]
    proposition_version_id: Literal["p5-v1"]
    question: str
    why_this_proposition: str
    method_designs: list[GroundedTheoryTestMethodRead] = Field(
        min_length=2, max_length=2
    )
    process_tracing_source_fitness: GroundedTheoryProcessTracingSourceFitnessRead
    recommended_first_design: Literal["process_tracing"]
    recommendation_rationale: str
    shared_non_claim: str

    @model_validator(mode="after")
    def validate_distinct_methods(self) -> "GroundedTheoryTestingComparisonRead":
        method_ids = [item.method_id for item in self.method_designs]
        if method_ids != ["process_tracing", "longitudinal_multilevel_model"]:
            raise ValueError(
                "P5 theory-testing methods must compare process tracing with a "
                "longitudinal multilevel model"
            )
        return self


class GroundedTheoryQuantitativeSpecificationRead(_StrictModel):
    verdict: Literal["conceptual_follow_up_only"]
    observation_unit: str
    readiness_dimensions: list[GroundedTheoryReadinessDimensionRead]
    candidate_constructs: list[GroundedTheoryCandidateConstructRead]
    candidate_paths: list[GroundedTheoryCandidatePathRead]
    hypothesis_generation_register: list[GroundedTheoryGeneratedHypothesisRead]
    required_data: list[str]
    prohibited_inference: str


class GroundedTheoryTheoryModelRead(_StrictModel):
    schema_version: Literal[3] = 3
    theory_version_id: Literal["open-science-theory-v1"]
    source_grounded_theory_sha256: str
    authority_policy: Literal["reviewed_prose_is_authoritative"]
    method_profile: Literal["fixed_corpus_grounded_theory_candidate"]
    name: str
    explanation: str
    concepts: list[GroundedTheoryTheoryConceptRead]
    predicate_signatures: list[GroundedTheoryPredicateSignatureRead]
    propositions: list[GroundedTheoryTheoryModelPropositionRead] = Field(
        min_length=7, max_length=7
    )
    theory_testing_comparison: GroundedTheoryTestingComparisonRead
    quantitative_specification: GroundedTheoryQuantitativeSpecificationRead

    @model_validator(mode="after")
    def validate_fixture_semantic_negative_controls(self) -> "GroundedTheoryTheoryModelRead":
        signatures = {item.predicate: item for item in self.predicate_signatures}
        if len(signatures) != len(self.predicate_signatures):
            raise ValueError("Theory model contains duplicate predicate signatures")
        testing_target = next(
            (
                item
                for item in self.propositions
                if item.effective_id == self.theory_testing_comparison.proposition_id
            ),
            None,
        )
        if (
            testing_target is None
            or testing_target.proposition_version_id
            != self.theory_testing_comparison.proposition_version_id
        ):
            raise ValueError("Theory-testing comparison target is stale")
        for proposition in self.propositions:
            components = {item.component_id: item for item in proposition.components}
            for relation in (
                item
                for item in proposition.components
                if isinstance(item, GroundedTheoryRelationComponentRead)
            ):
                signature = signatures.get(relation.predicate)
                if signature is None:
                    raise ValueError(
                        f"Theory predicate {relation.predicate} lacks an enforced signature"
                    )
                if (
                    signature.relation_type != relation.relation_type
                    or relation.temporal_form not in signature.allowed_temporal_forms
                    or relation.configurational_form
                    not in signature.allowed_configurational_forms
                ):
                    raise ValueError(
                        f"Theory predicate {relation.predicate} violates its semantic signature"
                    )
                if signature.scope_inheritance_rule == "root_declares_scope":
                    if relation.parent_component_ref is not None:
                        raise ValueError(
                            f"Theory predicate {relation.predicate} must be a scoped root relation"
                        )
                else:
                    parent = components.get(relation.parent_component_ref or "")
                    if (
                        not isinstance(parent, GroundedTheoryRelationComponentRead)
                        or relation.scope != parent.scope
                    ):
                        raise ValueError(
                            f"Theory predicate {relation.predicate} must inherit its parent scope"
                        )
                semantic_children = [
                    components[ref]
                    for ref in relation.child_component_refs
                    if not isinstance(components[ref], GroundedTheoryQualifierComponentRead)
                ]
                role_signatures = {item.role: item for item in signature.roles}
                if len(role_signatures) != len(signature.roles):
                    raise ValueError(
                        f"Theory predicate {relation.predicate} repeats a role signature"
                    )
                child_roles = {item.role_in_parent for item in semantic_children}
                if None in child_roles or not child_roles.issubset(role_signatures):
                    raise ValueError(
                        f"Theory predicate {relation.predicate} contains an undeclared role"
                    )
                for role, role_signature in role_signatures.items():
                    role_children = [
                        item for item in semantic_children if item.role_in_parent == role
                    ]
                    if not role_signature.min_count <= len(role_children) <= role_signature.max_count:
                        raise ValueError(
                            f"Theory predicate {relation.predicate} violates {role} cardinality"
                        )
                    for child in role_children:
                        if child.component_type not in role_signature.allowed_component_types:
                            raise ValueError(
                                f"Theory predicate {relation.predicate} binds {role} to an "
                                "invalid component type"
                            )
                        if (
                            isinstance(child, GroundedTheoryReferenceComponentRead)
                            and child.ref_kind not in role_signature.allowed_reference_kinds
                        ):
                            raise ValueError(
                                f"Theory predicate {relation.predicate} binds {role} to an "
                                "invalid reference kind"
                            )
        by_id = {item.effective_id: item for item in self.propositions}
        if set(by_id) != {"P1", "P2", "P3", "P4a", "P4b", "P5", "P6"}:
            raise ValueError("Theory fixture requires the seven accepted effective propositions")
        p1 = by_id["P1"]
        if p1.relation_type != "constitutive":
            raise ValueError("P1 must remain constitutive rather than causal or associational")
        p3 = by_id["P3"]
        if p3.temporal_form != "ordered_sequence" or not any(
            isinstance(item, GroundedTheoryGroupComponentRead)
            and item.operator == "sequence"
            and item.group_force == "possible_sequence"
            and item.minimum_satisfied == 2
            and item.ordered
            for item in p3.components
        ):
            raise ValueError("P3 must preserve its possible ordered pathway")
        p3_components = {item.component_id: item for item in p3.components}
        if not any(
            "attendance, endorsement, or consumption alone" in unit.wording_span
            and unit.component_refs == ["p3-qualifier-3"]
            and isinstance(
                p3_components.get("p3-qualifier-3"),
                GroundedTheoryQualifierComponentRead,
            )
            for unit in p3.meaning_units
        ):
            raise ValueError("P3 must represent its explicit non-progression boundary")
        p5 = by_id["P5"]
        if not any(
            isinstance(item, GroundedTheoryRelationComponentRead)
            and item.parent_component_ref == p5.root_component_id
            and item.role_in_parent == "mechanism"
            for item in p5.components
        ):
            raise ValueError("P5 must preserve deliberation as a nested mechanism relation")
        p6 = by_id["P6"]
        if p6.configurational_form != "descriptive_bundle" or not any(
            isinstance(item, GroundedTheoryGroupComponentRead)
            and item.operator == "descriptive_bundle"
            and item.group_force == "scope_bundle"
            for item in p6.components
        ):
            raise ValueError("P6 must preserve its descriptive access bundle")
        p6_components = {item.component_id: item for item in p6.components}
        if not any(
            "access alone does not ensure" in unit.wording_span
            and unit.component_refs == ["p6-qualifier-3"]
            and isinstance(
                p6_components.get("p6-qualifier-3"),
                GroundedTheoryQualifierComponentRead,
            )
            for unit in p6.meaning_units
        ):
            raise ValueError("P6 must represent its explicit insufficiency boundary")
        c2 = next(
            (
                binding
                for binding in p6.category_bindings
                if binding.category_name == "Terminological and audience boundary work"
            ),
            None,
        )
        if (
            c2 is None
            or c2.binding_type != "qualifier_bound"
            or c2.binding_coverage != "partial"
            or c2.component_id is None
            or c2.concept_feature_ref is None
            or c2.concept_feature_ref.feature_id != "audience-specific-presentation"
        ):
            raise ValueError("C2 must be partially feature-bound within P6")
        return self


TheoryGraphNodeType = Literal["theory", "proposition", "component", "category"]
TheoryCategoryIntegrationStatus = Literal[
    "semantic_and_relationship",
    "semantic_only",
    "partial_semantic_and_relationship",
    "partial_semantic_only",
    "tag_only",
    "ancillary",
    "unresolved",
    "relationship_only",
    "unconnected",
]
TheoryGraphEdgeType = Literal[
    "theory_proposition",
    "proposition_component",
    "component_structure",
    "category_binding",
    "category_relationship",
]


class GroundedTheoryTheoryGraphNode(_StrictModel):
    node_id: str
    node_type: TheoryGraphNodeType
    label: str
    detail: str
    href: str
    proposition_id: str | None = None
    inferential_intent: TheoryInferentialIntent | None = None
    relation_type: TheoryRelationType | None = None
    temporal_form: TheoryTemporalForm | None = None
    configurational_form: TheoryConfigurationalForm | None = None
    epistemic_status: TheoryEpistemicStatus | None = None
    polarity: TheoryPolarity | None = None
    modality: TheoryModality | None = None
    scope: GroundedTheoryComponentScopeRead | None = None
    component_id: str | None = None
    component_type: Literal["relation", "reference", "group", "qualifier"] | None = None
    role: str | None = None
    referent_ref: str | None = None
    group_force: TheoryGroupForce | None = None
    minimum_satisfied: int | None = None
    ordered: bool | None = None
    inference_policy: TheoryGroupInferencePolicy | None = None
    transition_origin_ref: str | None = None
    permitted_destination_refs: list[str] = Field(default_factory=list)
    intermediate_members_optional: bool | None = None
    evidence_status: TheoryComponentEvidenceStatus | None = None
    boundary_conditions: list[str] = Field(default_factory=list)
    category_names: list[str] = Field(default_factory=list)
    supporting_count: int = Field(default=0, ge=0)
    qualifying_count: int = Field(default=0, ge=0)
    contradictory_count: int = Field(default=0, ge=0)
    other_reviewed_count: int = Field(default=0, ge=0)
    uncertain_count: int = Field(default=0, ge=0)
    explanatory_role: str | None = None
    integration_status: TheoryCategoryIntegrationStatus | None = None
    connected_proposition_ids: list[str] = Field(default_factory=list)
    semantic_binding_types: list[TheoryCategoryBindingType] = Field(default_factory=list)
    semantic_binding_coverages: list[TheoryBindingCoverage] = Field(default_factory=list)
    typed_relationship_ids: list[str] = Field(default_factory=list)


class GroundedTheoryTheoryGraphEdge(_StrictModel):
    edge_id: str
    source_id: str
    target_id: str
    edge_type: TheoryGraphEdgeType
    directed: bool
    label: str
    detail: str
    href: str
    proposition_id: str | None = None
    component_id: str | None = None
    binding_type: TheoryCategoryBindingType | None = None
    binding_coverage: TheoryBindingCoverage | None = None
    binding_role: str | None = None
    concept_feature_id: str | None = None
    relationship_id: str | None = None
    evidence_count: int = Field(default=0, ge=0)
    document_count: int = Field(default=0, ge=0)


class GroundedTheoryTheoryGraphRead(_StrictModel):
    source_grounded_theory_sha256: str
    nodes: list[GroundedTheoryTheoryGraphNode]
    edges: list[GroundedTheoryTheoryGraphEdge]

    @model_validator(mode="after")
    def validate_graph_identity(self) -> "GroundedTheoryTheoryGraphRead":
        node_ids = [item.node_id for item in self.nodes]
        edge_ids = [item.edge_id for item in self.edges]
        if len(node_ids) != len(set(node_ids)):
            raise ValueError("Theory graph contains duplicate node IDs")
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("Theory graph contains duplicate edge IDs")
        known_nodes = set(node_ids)
        invalid_edges = [
            item.edge_id
            for item in self.edges
            if item.source_id not in known_nodes or item.target_id not in known_nodes
        ]
        if invalid_edges:
            raise ValueError(f"Theory graph edges reference unknown nodes: {invalid_edges}")
        for node in (item for item in self.nodes if item.node_type == "category"):
            proposition_ids = sorted(
                {
                    edge.proposition_id
                    for edge in self.edges
                    if edge.edge_type == "category_binding"
                    and node.node_id in {edge.source_id, edge.target_id}
                    and edge.proposition_id is not None
                }
            )
            binding_types = sorted(
                {
                    edge.binding_type
                    for edge in self.edges
                    if edge.edge_type == "category_binding"
                    and node.node_id in {edge.source_id, edge.target_id}
                    and edge.binding_type is not None
                }
            )
            binding_coverages = sorted(
                {
                    edge.binding_coverage
                    for edge in self.edges
                    if edge.edge_type == "category_binding"
                    and node.node_id in {edge.source_id, edge.target_id}
                    and edge.binding_coverage is not None
                }
            )
            relationship_ids = sorted(
                {
                    edge.relationship_id
                    for edge in self.edges
                    if edge.edge_type == "category_relationship"
                    and node.node_id in {edge.source_id, edge.target_id}
                    and edge.relationship_id is not None
                }
            )
            expected_status: TheoryCategoryIntegrationStatus
            semantic = bool({"role_bound", "qualifier_bound"} & set(binding_types))
            only_partial = semantic and set(binding_coverages) == {"partial"}
            if only_partial and relationship_ids:
                expected_status = "partial_semantic_and_relationship"
            elif only_partial:
                expected_status = "partial_semantic_only"
            elif semantic and relationship_ids:
                expected_status = "semantic_and_relationship"
            elif semantic:
                expected_status = "semantic_only"
            elif "unresolved" in binding_types:
                expected_status = "unresolved"
            elif "tag_only" in binding_types:
                expected_status = "tag_only"
            elif "ancillary" in binding_types:
                expected_status = "ancillary"
            elif relationship_ids:
                expected_status = "relationship_only"
            else:
                expected_status = "unconnected"
            if node.connected_proposition_ids != proposition_ids:
                raise ValueError(f"Theory category {node.node_id} proposition integration is stale")
            if node.semantic_binding_types != binding_types:
                raise ValueError(f"Theory category {node.node_id} semantic bindings are stale")
            if node.semantic_binding_coverages != binding_coverages:
                raise ValueError(f"Theory category {node.node_id} semantic coverage is stale")
            if node.typed_relationship_ids != relationship_ids:
                raise ValueError(f"Theory category {node.node_id} relationship integration is stale")
            if node.integration_status != expected_status:
                raise ValueError(f"Theory category {node.node_id} integration status is stale")
        return self


def theory_inferential_label(intent: TheoryInferentialIntent) -> str:
    """Return a human label without collapsing constitutive and causal claims."""
    labels = {
        "descriptive": "Descriptive pattern",
        "interpretive": "Interpretive claim",
        "constitutive": "Constitutive claim",
        "processual": "Process explanation",
        "configurational": "Configurational claim",
        "causal_hypothesis": "Causal hypothesis",
        "normative": "Normative claim",
        "taxonomic_compositional": "Taxonomic or compositional claim",
        "statistical_association": "Statistical association",
    }
    return labels[intent]


def _build_p5_process_tracing_source_fitness(
    proposition: GroundedTheoryEffectivePropositionRead,
) -> GroundedTheoryProcessTracingSourceFitnessRead:
    """Resolve the bounded P5 source-fitness readout from exact reviewed evidence."""
    evidence_by_id = {
        item.evidence.source_unit_id: item.evidence
        for item in proposition.evidence_assessments
    }

    def resolve(*source_unit_ids: str) -> list[GroundedTheorySourceUnitRead]:
        missing = [item for item in source_unit_ids if item not in evidence_by_id]
        if missing:
            raise ValueError(f"P5 source-fitness evidence is stale: {missing}")
        return [evidence_by_id[item] for item in source_unit_ids]

    return GroundedTheoryProcessTracingSourceFitnessRead(
        disposition="exploratory_appraisal_supported",
        source_exposure="same_corpus_generated_p5",
        rationale=(
            "The interviews contain two partial retrospective disclosure-decision "
            "narratives and one useful contrast. They can support an exploratory "
            "appraisal of P5, but the same corpus generated P5 and lacks the "
            "contemporaneous, corroborated case record required for an independent "
            "process-tracing test."
        ),
        candidate_case_narratives=[
            GroundedTheoryProcessTracingCaseNarrativeRead(
                case_id="a18-required-archive-minimum-compliance",
                label="Required project archive and minimum-compliance decision",
                role="retrospective_process_candidate",
                comparison_role="partial_pathway_instance",
                condition_or_context=(
                    "Archiving was required, responsibility was assigned to one "
                    "researcher, and incomplete materials had accumulated."
                ),
                reported_process=(
                    "An estimated days or week of curation competed with publication "
                    "pressure; requirements and support could alter the response."
                ),
                reported_outcome=(
                    "The participant reports that the burden sometimes tipped the "
                    "decision toward doing less or minimum-compliance work."
                ),
                evidence=resolve(
                    "segment-c3184943e914d3a9506076b3caf8c2dd",
                    "segment-df50d4d5a6310aaaee31c7adf8022286",
                ),
                observed_sequence=[
                    "A project required archiving and assigned the work to one researcher.",
                    "Incomplete materials accumulated and complete curation was estimated to require days or about a week.",
                    "Publication pressure competed with the additional archiving work.",
                    "The participant reports that this sometimes tipped the decision toward doing less, while requirements and support could change the response.",
                ],
                permitted_use=(
                    "Inspect a retrospective account that partially instantiates the "
                    "burden → deliberation → minimum-compliance pathway."
                ),
                missing_for_process_tracing=[
                    "Timestamped repository or archive history for the named project.",
                    "Contemporaneous correspondence or decision records showing the options considered.",
                    "Corroboration of the final disclosure outcome and competing demands.",
                ],
            ),
            GroundedTheoryProcessTracingCaseNarrativeRead(
                case_id="a23-one-year-osf-delay",
                label="One-year OSF deposit delay",
                role="retrospective_process_candidate",
                comparison_role="partial_pathway_instance",
                condition_or_context=(
                    "The participant intended to share through OSF but still had to "
                    "clean scripts and data and check anonymization."
                ),
                reported_process=(
                    "Individualized preparation made deposit harder and slower than "
                    "the participant had intended."
                ),
                reported_outcome=(
                    "The participant reports depositing the data one year after the "
                    "publication."
                ),
                evidence=resolve("segment-1a04c0a8390558804598dd1684655796"),
                observed_sequence=[
                    "The participant intended to share data and created an OSF repository.",
                    "Cleaning scripts and data and checking anonymization made deposit harder than intended.",
                    "The data were deposited one year after the publication despite the earlier intention.",
                ],
                permitted_use=(
                    "Inspect a bounded retrospective account of intended disclosure, "
                    "individualized preparation work, delay, and eventual deposit."
                ),
                missing_for_process_tracing=[
                    "The repository's timestamped creation and deposit history.",
                    "A decision timeline separating anonymization work from other possible causes of delay.",
                    "Contemporaneous records or a focused follow-up interview about that project.",
                ],
            ),
            GroundedTheoryProcessTracingCaseNarrativeRead(
                case_id="a21-early-sharing-contrast",
                label="Early sharing despite recognized work and risk",
                role="contrasting_case",
                comparison_role="contrasting_outcome",
                condition_or_context=(
                    "The participant recognizes documentation work, criticism, and "
                    "priority risk and reports no journal requirement to share."
                ),
                reported_process=(
                    "The participant reports a routine of sharing at submission; the "
                    "interview does not identify a specific project-level deliberation."
                ),
                reported_outcome=(
                    "The participant reports routinely sharing data at manuscript "
                    "submission despite the recognized burdens."
                ),
                evidence=resolve(
                    "segment-9043d15f0b8ede30e3fc993ce4a2ac89",
                    "segment-07cca01624610bc7929b468a6833186e",
                ),
                observed_sequence=[
                    "The participant recognizes documentation work, criticism, and priority risk as reasons researchers may hesitate.",
                    "The same participant reports routinely sharing data at manuscript submission without a journal requirement.",
                ],
                permitted_use=(
                    "Challenge any deterministic reading of P5 and ask what routines, "
                    "support, or dispositions allow disclosure despite recognized burdens."
                ),
                missing_for_process_tracing=[
                    "Evidence that the reported burdens were present in the same specific disclosure decision.",
                    "A bounded project timeline and records of the participant's actual deliberation.",
                    "Information about support, routines, and other conditions that may explain the contrast.",
                ],
            ),
        ],
        evidence_acquisition_agenda=[
            "Select one named research project's disclosure decision with a bounded outcome and time window.",
            "Obtain contemporaneous repository history, project correspondence, governance records, and decision documents.",
            "Conduct a focused interview about that specific decision rather than general Open Science attitudes.",
            "Collect evidence capable of distinguishing burden/risk deliberation from legal constraints, external rules, and stable researcher preference.",
            "Reserve or collect evidence not used to generate P5 before making an independent-confirmation claim.",
        ],
        permitted_output=(
            "An exploratory within-corpus appraisal showing partial process narratives, "
            "variation, rival possibilities, and exact next-evidence requirements."
        ),
        prohibited_claim=(
            "The Open Science interviews independently confirm P5 or complete a "
            "process-tracing test of its mechanism."
        ),
    )


def project_grounded_theory_theory_model(
    development: GroundedTheoryDevelopmentRead,
    theory_view: GroundedTheoryTheoryViewRead,
) -> GroundedTheoryTheoryModelRead:
    """Compile the accepted Open Science artifacts into the approved theory fixture."""
    expected_ids = ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6"]
    if development.method_status != "full_corpus_iterative_gt_development":
        raise ValueError("The theory model requires the full-corpus artifact")
    if [item.effective_id for item in theory_view.effective_propositions] != expected_ids:
        raise ValueError("The theory model requires the seven effective propositions")
    p5_source_fitness = _build_p5_process_tracing_source_fitness(
        next(item for item in theory_view.effective_propositions if item.effective_id == "P5")
    )

    relation = GroundedTheoryRelationComponentRead
    reference = GroundedTheoryReferenceComponentRead
    group = GroundedTheoryGroupComponentRead
    qualifier = GroundedTheoryQualifierComponentRead
    specs = {
        "P1": (
            "constitutive", "atemporal", "none", "analytic_interpretation",
            "constitutes", "constitutive", "unspecified",
            [
                ("constituting_arrangement", "configuration", "Linked, versioned, documented, findable research record"),
                ("constituted_phenomenon", "state", "Reviewable openness"),
                ("evaluative_function", "process", "Others can find and assess what was done"),
            ], [],
            ("refuse", "The constitutive meaning of an interpretable record.", "A separately justified formative description of record quality.", "The meaning of openness if constitution is rendered as causal influence.", "Aggregating record features into a score removes the account of what reviewable openness consists in.", "The linked record configuration is lost if its parts become independent predictors.", True, "No direct SEM path."),
        ),
        "P2": (
            "functional_enablement", "atemporal", "none", "analytic_interpretation",
            "described_as_supporting", "functional_enablement", "probabilistic",
            [
                ("condition", "configuration", "Claim-adequate, situated, permissible disclosure"),
                ("strategy", "process", "Provide useful permissible materials and document restrictions"),
                ("consequence", "process", "Evaluation and replication"),
            ], [],
            ("transform", "Claim adequacy, permissions, documentation, evaluation, and replication.", "A candidate association after constructs and outcomes are independently defined.", "Ethical and evidence-specific calibration when aggregated.", "A single disclosure score would hide primary, partial, derived, and mediated alternatives.", "The proposition is conditional rather than a sufficient configuration.", False, "Concept candidate only."),
        ),
        "P3": (
            "processual", "ordered_sequence", "none", "analytic_interpretation",
            "supports_movement", "temporal_processual", "possible",
            [
                ("enabling_context", "configuration", "Practical models, direct exchange, and accessible support"),
            ],
            [("pathway", "sequence", "possible_sequence", 2, True, ["awareness", "trying_or_using", "contribution_or_teaching"])],
            ("transform", "Ordered movement and situated support.", "A longitudinal state-transition or mediation hypothesis.", "Nonlinear and actor-specific trajectories.", "Averaging stage membership removes within-person movement.", "Skipping, reversal, and non-progression cannot be reduced to a single linear score.", True, "Defer pending temporal design."),
        ),
        "P4a": (
            "associational", "atemporal", "none", "analytic_interpretation",
            "described_as_more_practicable", "associational", "typical",
            [
                ("condition", "configuration", "Requirements accompanied by appropriate support"),
                ("experiencer", "entity", "Researchers"),
                ("experienced_response", "state", "Requirements are described as more practicable"),
                ("comparator", "configuration", "Comparable requirements without appropriate support"),
            ], [],
            ("transform", "Support dimensions and perceived practicability.", "Support adequacy associated with perceived practicability.", "Institutional and career-context detail.", "A single support score may erase non-interchangeable legal, technical, financial, and career dimensions.", "No conjunctive sufficiency is asserted.", False, "Candidate association; no causal warrant."),
        ),
        "P4b": (
            "associational", "atemporal", "alternative", "analytic_interpretation",
            "described_as_associated_with", "associational", "possible",
            [
                ("experiencer", "entity", "Researchers"),
            ],
            [
                ("condition", "any_of", "inclusive_alternative", 1, False, ["accessible_route_absent", "practical_support_absent", "recognition_absent"]),
                ("experienced_response", "any_of", "inclusive_alternative", 1, False, ["additional_labour", "demotivation", "unequal_participation_risk"]),
            ],
            ("transform", "Support deficiencies and distinct response risks.", "A deficiency configuration associated with separately defined outcomes.", "Configurational alternatives if forced into one inverse-support score.", "Aggregating deficiency types hides which route generated which experienced response.", "Alternative deficiencies must remain alternatives rather than independent additive causes.", True, "Candidate association; compare a configurational model."),
        ),
        "P5": (
            "processual", "transition", "alternative", "mechanism_hypothesis",
            "shapes_deliberation_toward", "interpretive_processual", "possible",
            [], [],
            ("transform", "Deliberation under individualized labour and risk.", "Burden and risk associated with restrictive disclosure strategy.", "Timing, prudent restriction, and case heterogeneity.", "A burden score erases the distinction between governance labour, priority risk, and scrutiny exposure.", "Delayed, restricted, and minimum-compliance responses are alternatives, not one homogeneous outcome.", True, "Candidate structural hypothesis after design work."),
        ),
        "P6": (
            "functional_enablement", "atemporal", "descriptive_bundle", "analytic_interpretation",
            "may_enable", "functional_enablement", "possible",
            [
                ("process", "process", "Circulation for use, adaptation, and extension"),
                ("outcome", "state", "Research, educational, and public learning"),
            ],
            [("condition", "descriptive_bundle", "scope_bundle", None, False, ["attributable", "findable", "intelligible", "audience_usable"])],
            ("transform", "Conditions for usable and attributable circulation.", "Output usability associated with distinct reuse and learning outcomes.", "Audience, level, and equity distinctions.", "Combining research, education, public learning, reuse, and extension hides distinct units and audiences.", "The descriptive access bundle cannot be treated as four independent additive causes.", True, "Candidate multilevel outcome model."),
        ),
    }

    category_id_by_name = {item.name: item.category_id for item in development.categories}

    scope_specs = {
        "P1": GroundedTheoryComponentScopeRead(
            claim_status="within_candidate_account",
            unit="research record",
            level="research project",
            population="participants in the declared interview corpus",
            setting="Open Science practice in linguistics",
        ),
        "P2": GroundedTheoryComponentScopeRead(
            actor="researcher",
            unit="disclosure decision",
            level="research project",
            setting="evaluation or replication of a research claim",
        ),
        "P3": GroundedTheoryComponentScopeRead(
            actor="researcher",
            unit="participation pathway",
            level="individual",
            time="movement from awareness toward contribution",
        ),
        "P4a": GroundedTheoryComponentScopeRead(
            actor="researcher",
            unit="supported disclosure requirement",
            level="research project",
        ),
        "P4b": GroundedTheoryComponentScopeRead(
            actor="researcher",
            unit="unsupported disclosure requirement",
            level="research project",
        ),
        "P5": GroundedTheoryComponentScopeRead(
            actor="researcher",
            unit="disclosure decision",
            level="research project",
            time="deliberation before or during disclosure",
        ),
        "P6": GroundedTheoryComponentScopeRead(
            actor="intended audience",
            unit="research or educational output",
            level="research, educational, or public use",
        ),
    }

    def role_signature(
        role: str,
        component_types: list[Literal["relation", "reference", "group"]],
        reference_kinds: list[
            Literal[
                "concept",
                "entity",
                "event",
                "state",
                "process",
                "relation_instance",
                "proposition",
                "configuration",
            ]
        ]
        | None = None,
    ) -> GroundedTheoryPredicateRoleSignatureRead:
        return GroundedTheoryPredicateRoleSignatureRead(
            role=role,
            min_count=1,
            max_count=1,
            allowed_component_types=component_types,
            allowed_reference_kinds=reference_kinds or [],
        )

    predicate_signatures = [
        GroundedTheoryPredicateSignatureRead(
            predicate="constitutes",
            relation_type="constitutive",
            allowed_temporal_forms=["atemporal"],
            allowed_configurational_forms=["none"],
            roles=[
                role_signature("constituting_arrangement", ["reference"], ["configuration"]),
                role_signature("constituted_phenomenon", ["reference"], ["state"]),
                role_signature("evaluative_function", ["reference"], ["process"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="prohibited",
            semantic_boundary="Defines what reviewable openness consists in; it is not a causal path.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="described_as_supporting",
            relation_type="functional_enablement",
            allowed_temporal_forms=["atemporal"],
            allowed_configurational_forms=["none"],
            roles=[
                role_signature("condition", ["reference"], ["configuration"]),
                role_signature("strategy", ["reference"], ["process"]),
                role_signature("consequence", ["reference"], ["process"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="prohibited",
            semantic_boundary="Describes an affordance for evaluation, not an identified probability change.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="supports_movement",
            relation_type="processual",
            allowed_temporal_forms=["ordered_sequence"],
            allowed_configurational_forms=["none"],
            roles=[
                role_signature("enabling_context", ["reference"], ["configuration"]),
                role_signature("pathway", ["group"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="prohibited",
            semantic_boundary="Permits movement across ordered states without requiring every stage or inevitable progression.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="described_as_more_practicable",
            relation_type="associational",
            allowed_temporal_forms=["atemporal"],
            allowed_configurational_forms=["none"],
            roles=[
                role_signature("condition", ["reference"], ["configuration"]),
                role_signature("experiencer", ["reference"], ["entity"]),
                role_signature("experienced_response", ["reference"], ["state"]),
                role_signature("comparator", ["reference"], ["configuration"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="prohibited",
            semantic_boundary="The comparison is with otherwise comparable requirements lacking appropriate support.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="described_as_associated_with",
            relation_type="associational",
            allowed_temporal_forms=["atemporal"],
            allowed_configurational_forms=["alternative"],
            roles=[
                role_signature("condition", ["group"]),
                role_signature("experiencer", ["reference"], ["entity"]),
                role_signature("experienced_response", ["group"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="explicit_only",
            semantic_boundary="Relates two sets without asserting every deficiency-response pairing.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="shapes_deliberation_toward",
            relation_type="processual",
            allowed_temporal_forms=["transition"],
            allowed_configurational_forms=["alternative"],
            roles=[
                role_signature("condition", ["reference"], ["configuration"]),
                role_signature("mechanism", ["relation"]),
                role_signature("strategy", ["group"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="explicit_only",
            semantic_boundary="Burdens condition a deliberative process; they do not directly cause every strategy.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="weighs_in_disclosure_decision",
            relation_type="processual",
            allowed_temporal_forms=["transition"],
            allowed_configurational_forms=["none"],
            roles=[
                role_signature("actor", ["reference"], ["entity"]),
                role_signature("considerations", ["reference"], ["configuration"]),
            ],
            scope_inheritance_rule="inherits_parent_scope",
            distributive_inference="prohibited",
            semantic_boundary="Represents deliberative weighing, not an estimated mediator.",
        ),
        GroundedTheoryPredicateSignatureRead(
            predicate="may_enable",
            relation_type="functional_enablement",
            allowed_temporal_forms=["atemporal"],
            allowed_configurational_forms=["descriptive_bundle"],
            roles=[
                role_signature("condition", ["group"]),
                role_signature("process", ["reference"], ["process"]),
                role_signature("outcome", ["reference"], ["state"]),
            ],
            scope_inheritance_rule="root_declares_scope",
            distributive_inference="prohibited",
            semantic_boundary="The bundle characterizes usable access; it is not a necessary, sufficient, or causal conjunction.",
        ),
    ]

    meaning_unit_specs: dict[
        str, list[tuple[str, list[str], str]]
    ] = {
        "P1": [
            (
                "When openness is organized as a linked, discoverable, and interpretable research record rather than as free publication or an isolated deposit,",
                ["p1-root", "p1-constituting-arrangement", "p1-constituted-phenomenon"],
                "Represents the constitutive arrangement and contrast with mere deposit.",
            ),
            (
                " participants include files, identifiable versions, connections, and decision documentation needed to find and assess what was done.",
                ["p1-constituting-arrangement", "p1-evaluative-function"],
                "Represents the material record and its evaluative function.",
            ),
        ],
        "P2": [
            (
                "Disclosure is more likely to support evaluation and replication",
                ["p2-root", "p2-consequence"],
                "Represents functional support without causal identification.",
            ),
            (
                " when it is claim-adequate and situated:",
                ["p2-condition"],
                "Represents the claim-relative condition.",
            ),
            (
                " researchers provide the most useful permissible primary, partial, derived, or mediated materials and document restrictions and relevant decisions.",
                ["p2-strategy", "p2-qualifier-1", "p2-qualifier-2"],
                "Represents calibrated disclosure, documentation, and its restrictions.",
            ),
        ],
        "P3": [
            (
                "Situated exposure can support movement from awareness toward contribution",
                ["p3-root", "p3-pathway-group"],
                "Represents movement across at least two ordered states.",
            ),
            (
                " when it supplies practical models, direct exchange, and accessible support,",
                ["p3-enabling-context", "p3-qualifier-1"],
                "Represents the practical enabling context.",
            ),
            (
                " but attendance, endorsement, or consumption alone does not establish routine contribution.",
                ["p3-qualifier-3"],
                "Represents the explicit non-progression boundary.",
            ),
        ],
        "P4a": [
            (
                "When disclosure requirements are accompanied by financial, technical, legal, discoverability, and career support,",
                ["p4a-condition", "p4a-qualifier-1"],
                "Represents the supported-requirement condition.",
            ),
            (
                " researchers describe them as more practicable.",
                ["p4a-root", "p4a-experiencer", "p4a-experienced-response", "p4a-comparator"],
                "Represents the comparative judgment and its explicit reference condition.",
            ),
        ],
        "P4b": [
            (
                "When requirements are imposed without accessible routes, support, or recognition,",
                ["p4b-condition-group"],
                "Represents alternative support deficiencies as a set.",
            ),
            (
                " researchers describe additional labour, demotivation, and unequal participation risks.",
                ["p4b-root", "p4b-experiencer", "p4b-experienced-response-group"],
                "Represents heterogeneous response risks without a deficiency-response cross-product.",
            ),
        ],
        "P5": [
            (
                "Where cleaning, anonymization, repository curation, permissions, priority concerns, criticism, and publication pressure remain individualized,",
                ["p5-condition", "p5-deliberation"],
                "Represents individualized burdens entering deliberation.",
            ),
            (
                " researchers may favor delayed, restricted, or minimum-compliance disclosure",
                ["p5-root", "p5-deliberation", "p5-strategy-group"],
                "Represents the deliberative mechanism and alternative strategies.",
            ),
            (
                " even while valuing openness.",
                ["p5-qualifier-3"],
                "Represents the value-response tension rather than assuming opposition to openness.",
            ),
        ],
        "P6": [
            (
                "Open access can broaden reciprocal research, educational, and public learning when outputs are attributable, findable, intelligible, and usable by intended audiences;",
                ["p6-root", "p6-process", "p6-outcome", "p6-condition-group"],
                "Represents a descriptive bundle supporting usable circulation and learning.",
            ),
            (
                " access alone does not ensure equitable reach or collaborative extension.",
                ["p6-qualifier-3"],
                "Represents the mandatory insufficiency boundary.",
            ),
        ],
    }

    def build_meaning_units(
        effective_id: str,
        authoritative_statement: str,
    ) -> list[GroundedTheoryMeaningUnitRead]:
        cursor = 0
        units: list[GroundedTheoryMeaningUnitRead] = []
        for index, (wording_span, component_refs, rationale) in enumerate(
            meaning_unit_specs[effective_id], start=1
        ):
            end = cursor + len(wording_span)
            units.append(
                GroundedTheoryMeaningUnitRead(
                    meaning_unit_id=f"{effective_id.lower()}-meaning-{index}",
                    proposition_version_id=f"{effective_id.lower()}-v1",
                    start=cursor,
                    end=end,
                    wording_span=wording_span,
                    materiality="material",
                    disposition="represented",
                    component_refs=component_refs,
                    rationale=rationale,
                )
            )
            cursor = end
        if cursor != len(authoritative_statement):
            raise ValueError(
                f"Theory proposition {effective_id} meaning-unit fixture does not exhaust "
                "the authoritative wording"
            )
        return units

    def build_components(
        effective_id: str,
        relation_type: TheoryRelationType,
        temporal_form: TheoryTemporalForm,
        configurational_form: TheoryConfigurationalForm,
        epistemic_status: TheoryEpistemicStatus,
        predicate: str,
        modality: TheoryModality,
        role_specs: list[tuple[str, str, str]],
        group_specs: list[
            tuple[str, str, TheoryGroupForce, int | None, bool, list[str]]
        ],
        boundary_conditions: list[str],
    ) -> tuple[str, list[GroundedTheoryPropositionComponentRead]]:
        prefix = effective_id.lower()
        version_id = f"{prefix}-v1"
        root_id = f"{prefix}-root"
        components: list[GroundedTheoryPropositionComponentRead] = []
        child_ids: list[str] = []
        for role_name, ref_kind, label in role_specs:
            component_id = f"{prefix}-{role_name.replace('_', '-')}"
            child_ids.append(component_id)
            components.append(
                reference(
                    component_type="reference",
                    component_id=component_id,
                    proposition_version_id=version_id,
                    parent_component_ref=root_id,
                    role_in_parent=role_name,
                    ref_kind=ref_kind,
                    referent_ref=f"{version_id}:{role_name}",
                    label=label,
                )
            )
        for role_name, operator, group_force, minimum_satisfied, ordered, members in group_specs:
            group_id = f"{prefix}-{role_name.replace('_', '-')}-group"
            member_ids = [f"{group_id}-{member.replace('_', '-')}" for member in members]
            child_ids.append(group_id)
            components.append(
                group(
                    component_type="group",
                    component_id=group_id,
                    proposition_version_id=version_id,
                    parent_component_ref=root_id,
                    role_in_parent=role_name,
                    operator=operator,
                    group_force=group_force,
                    minimum_satisfied=minimum_satisfied,
                    ordered=ordered,
                    inference_policy=(
                        "descriptive_only"
                        if group_force == "scope_bundle"
                        else "set_level_only"
                        if group_force == "inclusive_alternative"
                        else "ordered_transition_only"
                    ),
                    transition_origin_ref=(
                        member_ids[0] if group_force == "possible_sequence" else None
                    ),
                    permitted_destination_refs=(
                        member_ids[1:] if group_force == "possible_sequence" else []
                    ),
                    intermediate_members_optional=(
                        True if group_force == "possible_sequence" else None
                    ),
                    evidence_status="structural_only",
                    member_component_refs=member_ids,
                )
            )
            components.extend(
                reference(
                    component_type="reference",
                    component_id=member_id,
                    proposition_version_id=version_id,
                    parent_component_ref=group_id,
                    role_in_parent="member",
                    ref_kind="state",
                    referent_ref=f"{version_id}:{role_name}:{member}",
                    label=member.replace("_", " "),
                )
                for member_id, member in zip(member_ids, members, strict=True)
            )
        for index, label in enumerate(boundary_conditions, start=1):
            component_id = f"{prefix}-qualifier-{index}"
            child_ids.append(component_id)
            components.append(
                qualifier(
                    component_type="qualifier",
                    component_id=component_id,
                    proposition_version_id=version_id,
                    parent_component_ref=root_id,
                    role_in_parent="qualifier",
                    qualifier_kind="scope",
                    target_component_ref=root_id,
                    label=label,
                    effect="bounds_scope",
                )
            )
        components.insert(
            0,
            relation(
                component_type="relation",
                component_id=root_id,
                proposition_version_id=version_id,
                parent_component_ref=None,
                role_in_parent=None,
                predicate=predicate,
                relation_type=relation_type,
                temporal_form=temporal_form,
                configurational_form=configurational_form,
                epistemic_status=epistemic_status,
                polarity="positive",
                modality=modality,
                scope=scope_specs[effective_id],
                child_component_refs=child_ids,
            ),
        )
        return root_id, components

    def build_p5_components(boundaries: list[str]) -> tuple[str, list[GroundedTheoryPropositionComponentRead]]:
        root_id, components = build_components(
            "P5", "processual", "transition", "alternative", "mechanism_hypothesis",
            "shapes_deliberation_toward", "possible",
            [
                ("condition", "configuration", "Individualized governance, curation, priority, credit, and scrutiny burdens"),
            ], [
                (
                    "strategy",
                    "any_of",
                    "inclusive_alternative",
                    1,
                    False,
                    ["delayed_disclosure", "restricted_disclosure", "minimum_compliance"],
                )
            ], boundaries,
        )
        root = next(item for item in components if item.component_id == root_id)
        assert isinstance(root, GroundedTheoryRelationComponentRead)
        mechanism_id = "p5-deliberation"
        actor_id = "p5-deliberation-actor"
        considerations_id = "p5-deliberation-considerations"
        root.child_component_refs.insert(1, mechanism_id)
        components.extend(
            [
                relation(
                    component_type="relation",
                    component_id=mechanism_id,
                    proposition_version_id="p5-v1",
                    parent_component_ref=root_id,
                    role_in_parent="mechanism",
                    predicate="weighs_in_disclosure_decision",
                    relation_type="processual",
                    temporal_form="transition",
                    configurational_form="none",
                    epistemic_status="mechanism_hypothesis",
                    polarity="positive",
                    modality="possible",
                    scope=scope_specs["P5"],
                    child_component_refs=[actor_id, considerations_id],
                ),
                reference(
                    component_type="reference",
                    component_id=actor_id,
                    proposition_version_id="p5-v1",
                    parent_component_ref=mechanism_id,
                    role_in_parent="actor",
                    ref_kind="entity",
                    referent_ref="p5-v1:mechanism:actor",
                    label="Researchers",
                ),
                reference(
                    component_type="reference",
                    component_id=considerations_id,
                    proposition_version_id="p5-v1",
                    parent_component_ref=mechanism_id,
                    role_in_parent="considerations",
                    ref_kind="configuration",
                    referent_ref="p5-v1:mechanism:considerations",
                    label="Labour, risk, timing, and exposure",
                ),
            ]
        )
        return root_id, components

    binding_specs: dict[str, list[tuple[str, TheoryCategoryBindingType, str | None, str, str, list[str]]]] = {
        "P1": [
            ("Traceable, linked, discoverable, and interpretable research record", "role_bound", "p1-constituting-arrangement", "constituting arrangement", "This category supplies the arrangement that constitutes reviewable openness.", []),
            ("Corrective, replicative, and reflexive reviewability", "role_bound", "p1-evaluative-function", "evaluative function", "This category supplies the find-and-assess function of the constitutive account.", []),
        ],
        "P2": [
            ("Conditional and claim-adequate disclosure", "role_bound", "p2-condition", "condition", "This category defines the situated and permissible disclosure condition.", []),
            ("Corrective, replicative, and reflexive reviewability", "role_bound", "p2-consequence", "consequence", "This category supplies the evaluation and replication consequence.", []),
        ],
        "P3": [
            ("Situated capability and participation pathways", "role_bound", "p3-pathway-group", "pathway", "This category supplies the possible awareness-to-contribution pathway.", []),
            ("Traceable, linked, discoverable, and interpretable research record", "ancillary", None, "later practice context", "The source synthesis associates this category with P3, but the reviewed proposition does not assign it a distinct internal role.", []),
        ],
        "P4a": [
            ("Supported, equitable, and incentive-aligned accountability", "role_bound", "p4a-condition", "condition", "This category supplies the appropriately supported requirement condition.", []),
            ("Labour, governance, priority, credit, and scrutiny negotiation", "tag_only", None, "source-category association", "The source proposition cites this category, but its distinct role is not explicit in the reviewed P4a wording.", []),
            ("Attributed reuse, translation, and collaborative extension", "tag_only", None, "source-category association", "The source proposition cites this category, but its distinct role is not explicit in the reviewed P4a wording.", []),
        ],
        "P4b": [
            ("Supported, equitable, and incentive-aligned accountability", "role_bound", "p4b-condition-group", "support-deficiency condition", "This category supplies absent support and recognition conditions.", []),
            ("Labour, governance, priority, credit, and scrutiny negotiation", "role_bound", "p4b-experienced-response-group", "experienced response", "This category supplies the labour and risk response family without asserting every member pairing.", []),
            ("Attributed reuse, translation, and collaborative extension", "role_bound", "p4b-condition-group", "route-access condition", "This category supplies the accessible-route dimension of the deficiency configuration.", []),
        ],
        "P5": [
            ("Labour, governance, priority, credit, and scrutiny negotiation", "role_bound", "p5-deliberation", "mechanism", "This category supplies the nested deliberative process and its burden conditions.", []),
            ("Conditional and claim-adequate disclosure", "role_bound", "p5-strategy-group", "strategy", "This category supplies the delayed, restricted, or minimum-compliance response alternatives.", []),
        ],
        "P6": [
            ("Attributed reuse, translation, and collaborative extension", "role_bound", "p6-process", "process and outcome", "This category supplies circulation, reuse, extension, and learning.", []),
            ("Terminological and audience boundary work", "qualifier_bound", "p6-condition-group-intelligible", "audience intelligibility qualifier", "The audience-presentation property of this category specifies how access becomes intelligible and usable; the broader terminology category is not asserted as a cause of reuse.", ["segment-7a12a6129b8630d0d721705232f6ab6d", "segment-c477e30b33064078f093ece511833687"]),
            ("Traceable, linked, discoverable, and interpretable research record", "role_bound", "p6-condition-group", "descriptive access bundle", "This category supplies findability and interpretable-record parts of the descriptive access bundle.", []),
        ],
    }

    propositions = []
    for item in theory_view.effective_propositions:
        (
            relation_type, temporal_form, configurational_form, epistemic_status,
            predicate, semantic_family, modality, role_specs, group_specs, projection,
        ) = specs[item.effective_id]
        assessments = item.evidence_assessments
        boundaries = list(item.boundary_conditions)
        required_boundary = {
            "P3": "Attendance, endorsement, or consumption alone does not establish routine contribution.",
            "P5": "Researchers may still value openness while choosing a restrictive disclosure strategy.",
            "P6": "Access alone does not ensure equitable reach or collaborative extension.",
        }.get(item.effective_id)
        if required_boundary is not None and required_boundary not in boundaries:
            boundaries.append(required_boundary)
        if item.effective_id == "P5":
            root_component_id, components = build_p5_components(boundaries)
        else:
            root_component_id, components = build_components(
                item.effective_id,
                relation_type,
                temporal_form,
                configurational_form,
                epistemic_status,
                predicate,
                modality,
                role_specs,
                group_specs,
                boundaries,
            )
        if item.effective_id == "P6":
            intelligible = next(
                component
                for component in components
                if component.component_id == "p6-condition-group-intelligible"
            )
            intelligible.evidence_status = "component_adjudicated"
        category_bindings = [
            GroundedTheoryCategoryBindingRead(
                category_id=category_id_by_name[name],
                category_name=name,
                binding_type=binding_type,
                binding_coverage=(
                    "partial"
                    if name == "Terminological and audience boundary work"
                    else "whole"
                ),
                component_id=component_id,
                concept_feature_ref=(
                    GroundedTheoryConceptFeatureRefRead(
                        concept_id=category_id_by_name[name],
                        feature_kind="property",
                        feature_id="audience-specific-presentation",
                        label="Audience-specific presentation",
                    )
                    if name == "Terminological and audience boundary work"
                    else None
                ),
                role=role_name,
                rationale=rationale,
                evidence_source_unit_ids=evidence_ids,
            )
            for name, binding_type, component_id, role_name, rationale, evidence_ids
            in binding_specs[item.effective_id]
        ]
        propositions.append(
            GroundedTheoryTheoryModelPropositionRead(
                proposition_version_id=f"{item.effective_id.lower()}-v1",
                effective_id=item.effective_id,
                source_proposition_id=item.source_proposition_id,
                authoritative_statement=item.authoritative_statement,
                relation_type=relation_type,
                temporal_form=temporal_form,
                configurational_form=configurational_form,
                epistemic_status=epistemic_status,
                semantic_family=semantic_family,
                modality=modality,
                root_component_id=root_component_id,
                components=components,
                meaning_units=build_meaning_units(
                    item.effective_id, item.authoritative_statement
                ),
                category_bindings=category_bindings,
                revision_action=item.revision_action,
                candidate_set_sha256=item.candidate_set_sha256,
                candidate_source_unit_count=item.candidate_source_unit_count,
                candidate_document_count=item.candidate_document_count,
                supporting_count=sum("supporting" in row.stances for row in assessments),
                qualifying_count=sum("qualifying" in row.stances for row in assessments),
                contradictory_count=sum("contradictory" in row.stances for row in assessments),
                projection=GroundedTheoryProjectionDecisionRead(
                    semantic_compatibility=projection[0], preserve=projection[1],
                    transform=projection[2], meaning_at_risk=projection[3],
                    aggregation_loss=projection[4], configurational_loss=projection[5],
                    non_sem_projection_preferred=projection[6], verdict=projection[7],
                ),
            )
        )

    construct_specs = [
        ("support-adequacy", "Support adequacy", "Project-appropriate financial, technical, legal, workflow, and career support.", "Formative composite or profile", "Dimensions may not be interchangeable."),
        ("support-deficiency", "Support deficiency", "Inaccessible routes, absent practical support, or missing recognition.", "Configurational profile", "Not the automatic numerical inverse of support adequacy."),
        ("governance-complexity", "Governance complexity", "Consent, privacy, copyright, identifiability, and permissions burden.", "Contextual composite", "Formative or contextual candidate."),
        ("disclosure-burden", "Individualized disclosure burden", "Labour and uncertainty borne for preparation, curation, and permissions.", "Composite or latent perception", "Measurement direction unresolved."),
        ("perceived-practicability", "Perceived practicability", "Judgment that disclosure requirements can be met in a project.", "Reflective candidate or direct rating", "Needs content validation."),
        ("demotivation-participation-risk", "Demotivation and unequal-participation risk", "Motivational and participation consequences of unsupported requirements.", "Separate outcomes or justified higher-order construct", "Must not be merged automatically with burden."),
        ("priority-scrutiny-risk", "Priority and scrutiny risk", "Concern about priority, criticism, appropriation, credit, or career exposure.", "Contextual profile or perception construct", "Source and level must remain explicit."),
        ("disclosure-strategy", "Disclosure strategy", "Full, partial, delayed, restricted, or minimum-compliance response.", "Categorical state or latent class", "Not a default continuous score."),
        ("interpretable-record-quality", "Interpretable-record quality", "Findability, versioning, links, documentation, and decision trails.", "Formative composite", "Must not be treated as P1's causal effect."),
        ("reuse-learning-outcome", "Reuse and learning outcomes", "Inspection, correction, reuse, teaching, translation, or extension.", "Separate outcome family", "Too broad for one latent variable without splitting."),
    ]
    path_specs = [
        ("support-adequacy", "perceived-practicability", "candidate association", "P4a", "Transforms an interpretive description into an association."),
        ("support-deficiency", "disclosure-burden", "candidate association", "P4b", "Separates burden from P4b's other response families."),
        ("support-deficiency", "demotivation-participation-risk", "candidate association", "P4b", "Requires separate motivational and participation measures."),
        ("governance-complexity", "disclosure-burden", "candidate association", "P5 and its boundaries", "Transforms a conditional deliberative process into an association."),
        ("priority-scrutiny-risk", "disclosure-strategy", "candidate association", "P5", "Requires temporal ordering and separation of prudent restriction."),
        ("disclosure-burden", "disclosure-strategy", "candidate structural hypothesis", "P5", "Causal interpretation requires a stronger design."),
    ]
    readiness_specs = [
        ("Semantic compatibility", "Partial transformation required", "P1 cannot become a causal path; other propositions can motivate bounded hypotheses."),
        ("Construct translation", "Candidate only", "Definitions exist, but quantitative boundaries and aggregation losses remain unresolved."),
        ("Measurement adequacy", "Not ready", "No validated indicators, scoring model, or invariance plan exists."),
        ("Data and design adequacy", "Not ready", "The interviews are theory-generating evidence, not quantitative observations."),
        ("Aggregation loss", "Material for P1, P3, P4b, P5, and P6", "Variable aggregation would erase constitutive, temporal, configurational, process, or multilevel meaning."),
        ("Configurational loss", "Material for P4b and P6", "Alternative deficiencies and descriptive access bundles must not become independent additive predictors."),
        ("Statistical estimability", "Not assessed", "No final measurement model, sample, or identification analysis exists."),
        ("Inferential warrant", "Interpretive and conceptual", "The evidence supports candidate explanations, not causal coefficients."),
    ]
    return GroundedTheoryTheoryModelRead(
        theory_version_id="open-science-theory-v1",
        source_grounded_theory_sha256=theory_view.source_grounded_theory_sha256,
        authority_policy="reviewed_prose_is_authoritative",
        method_profile="fixed_corpus_grounded_theory_candidate",
        name=theory_view.theory_name,
        explanation=theory_view.theory_summary,
        concepts=[GroundedTheoryTheoryConceptRead(concept_id=row.category_id, label=row.name, definition=row.definition) for row in development.categories],
        predicate_signatures=predicate_signatures,
        propositions=propositions,
        theory_testing_comparison=GroundedTheoryTestingComparisonRead(
            proposition_id="P5",
            proposition_version_id="p5-v1",
            question=(
                "When and through what decision process do individualized disclosure "
                "burdens and risks lead researchers toward delayed, restricted, or "
                "minimum-compliance disclosure?"
            ),
            why_this_proposition=(
                "P5 contains a condition, an explicit deliberative process, alternative "
                "strategies, and boundaries. That makes method choice consequential: a "
                "within-case design can examine the proposed process, while a new "
                "longitudinal sample can estimate patterned differences across projects."
            ),
            method_designs=[
                GroundedTheoryTestMethodRead(
                    method_id="process_tracing",
                    label="Within-case process tracing",
                    method_fit=(
                        "Best fit for testing whether the deliberative pathway actually "
                        "operates in a bounded disclosure decision."
                    ),
                    observation_unit="One research project's disclosure decision over time.",
                    test_target=(
                        "The sequence from encountered burden or risk, through documented "
                        "weighing of options, to a selected disclosure strategy."
                    ),
                    design=(
                        "Select contrasting projects with similar disclosure requirements "
                        "but different strategies; reconstruct decision timelines; compare "
                        "the predicted pathway with rival explanations and diagnostic records."
                    ),
                    required_new_data=[
                        "Contemporaneous decision records, repository and governance correspondence, and project timelines.",
                        "Interviews with the decision makers focused on specific decisions rather than general attitudes.",
                        "Cases where substantial burden did not produce restrictive disclosure and cases where restriction occurred without high burden.",
                    ],
                    observable_implications=[
                        "Burden or risk is recognized before the restrictive strategy is selected.",
                        "Decision records show weighing of openness against permissions, labour, priority, scrutiny, or publication pressure.",
                        "Removing or absorbing the salient burden changes the considered or selected strategy within a comparable case.",
                    ],
                    rival_explanations=[
                        "The strategy reflects stable researcher preference rather than project-specific deliberation.",
                        "Journal, funder, or repository rules determine the strategy directly.",
                        "The apparent burden is a retrospective justification for a decision made for another reason.",
                    ],
                    assumptions=[
                        "The selected records capture material stages of the decision rather than only its final justification.",
                        "Cases are bounded tightly enough to distinguish project conditions from researcher-level dispositions.",
                    ],
                    current_qualitative_evidence_role=(
                        "The interviews generate the candidate mechanism, boundaries, and "
                        "rivals used to select cases and specify diagnostic observations."
                    ),
                ),
                GroundedTheoryTestMethodRead(
                    method_id="longitudinal_multilevel_model",
                    label="Longitudinal multilevel choice model",
                    method_fit=(
                        "Best fit for estimating whether burden and risk predict disclosure "
                        "strategies across projects after constructs and observations are "
                        "separately developed."
                    ),
                    observation_unit=(
                        "Repeated project-level disclosure decisions nested within "
                        "researchers and institutions."
                    ),
                    test_target=(
                        "Whether measured burden and priority/scrutiny risk precede changes "
                        "in categorical disclosure strategy, and whether deliberative "
                        "appraisals mediate those associations."
                    ),
                    design=(
                        "Recruit projects before disclosure decisions; measure conditions and "
                        "appraisals at multiple points; record the eventual disclosure "
                        "strategy; compare multilevel categorical-choice models and, only if "
                        "measurement supports it, a longitudinal mediation or SEM specification."
                    ),
                    required_new_data=[
                        "Validated measures that preserve the distinct burden, governance, priority, scrutiny, and practicability meanings.",
                        "Repeated observations before and after the disclosure decision from a defined project sampling frame.",
                        "Project, researcher, institution, discipline, and policy covariates plus an explicit missing-data plan.",
                    ],
                    observable_implications=[
                        "Within-project increases in burden or risk precede movement toward delayed, restricted, or minimum-compliance strategies.",
                        "The association differs when institutional support absorbs governance or curation work.",
                        "Models that preserve categorical strategies and project nesting outperform an undifferentiated disclosure score."
                    ],
                    rival_explanations=[
                        "Selection into sensitive projects creates the apparent association.",
                        "Institutional policy or disciplinary norms jointly determine burden reports and disclosure strategy.",
                        "Stable researcher disposition explains both perceived burden and strategy."
                    ],
                    assumptions=[
                        "Constructs can be operationalized without collapsing their qualitative distinctions.",
                        "Temporal ordering, clustering, confounding assumptions, and competing models are explicit.",
                        "Any causal interpretation has design support beyond acceptable model fit."
                    ],
                    current_qualitative_evidence_role=(
                        "The interviews define candidate constructs, response categories, "
                        "boundaries, and rivals; they are not rows in the quantitative model."
                    ),
                ),
            ],
            process_tracing_source_fitness=p5_source_fitness,
            recommended_first_design="process_tracing",
            recommendation_rationale=(
                "Process tracing is the thinner authentic test because P5's distinctive "
                "claim is the deliberative pathway. It can examine that mechanism before "
                "a larger measurement and longitudinal data-collection program is justified."
            ),
            shared_non_claim=(
                "The current interviews motivate both designs but do not test the process, "
                "estimate an association, validate a measure, or identify a causal effect."
            ),
        ),
        quantitative_specification=GroundedTheoryQuantitativeSpecificationRead(
            verdict="conceptual_follow_up_only",
            observation_unit="A researcher's report about one specific research project or disclosure decision.",
            readiness_dimensions=[GroundedTheoryReadinessDimensionRead(dimension=a, status=b, rationale=c) for a, b, c in readiness_specs],
            candidate_constructs=[GroundedTheoryCandidateConstructRead(construct_id=a, label=b, meaning=c, candidate_form=d, measurement_status=e) for a, b, c, d, e in construct_specs],
            candidate_paths=[GroundedTheoryCandidatePathRead(source_construct_id=a, target_construct_id=b, label=c, qualitative_basis=d, transformation_or_assumption=e) for a, b, c, d, e in path_specs],
            hypothesis_generation_register=[
                GroundedTheoryGeneratedHypothesisRead(
                    hypothesis_id="hypothesis-practicability-record-quality",
                    source_construct_id="perceived-practicability",
                    target_construct_id="interpretable-record-quality",
                    wording="Perceived practicability may be associated with interpretable-record quality.",
                    derivation_basis="Integrating account only; no accepted qualitative proposition states this direction.",
                    evidence_status="not_established_by_qualitative_proposition",
                    required_next_evidence="New project-level observations and a separately justified temporal or associational design.",
                )
            ],
            required_data=[
                "Content-valid measures developed from retained category meanings.",
                "Project-specific observations from a defined sampling frame.",
                "Temporal observations when mediation or change is claimed.",
                "Explicit clustering, rival models, identification, and power analysis.",
            ],
            prohibited_inference=theory_view.quantitative_follow_up.prohibited_inference,
        ),
    )


def project_grounded_theory_theory_graph(
    development: GroundedTheoryDevelopmentRead,
    theory_view: GroundedTheoryTheoryViewRead,
) -> GroundedTheoryTheoryGraphRead:
    """Project versioned proposition components and category bindings into a graph."""
    if development.method_status != "full_corpus_iterative_gt_development":
        raise ValueError("The theory graph requires the full-corpus grounded-theory artifact")
    if len(theory_view.effective_propositions) != 7:
        raise ValueError("The theory graph requires seven effective propositions")

    theory_model = project_grounded_theory_theory_model(development, theory_view)
    evidence_by_id = {item.effective_id: item for item in theory_view.effective_propositions}
    theory_node_id = "theory-core-process"
    nodes: list[GroundedTheoryTheoryGraphNode] = [
        GroundedTheoryTheoryGraphNode(
            node_id=theory_node_id,
            node_type="theory",
            label=theory_view.theory_name,
            detail=theory_view.theory_summary,
            href="#theory-in-one-view",
            category_names=[item.name for item in development.categories],
        )
    ]
    edges: list[GroundedTheoryTheoryGraphEdge] = []
    for proposition in theory_model.propositions:
        evidence = evidence_by_id[proposition.effective_id]
        assessments = evidence.evidence_assessments
        proposition_node_id = f"theory-proposition-{proposition.effective_id}"
        category_names = [item.category_name for item in proposition.category_bindings]
        nodes.append(
            GroundedTheoryTheoryGraphNode(
                node_id=proposition_node_id,
                node_type="proposition",
                label=(
                    f"{proposition.effective_id} · "
                    f"{proposition.relation_type.replace('_', ' ').title()} proposition"
                ),
                detail=proposition.authoritative_statement,
                href=f"#effective-{proposition.effective_id}",
                proposition_id=proposition.effective_id,
                inferential_intent=evidence.inferential_intent,
                relation_type=proposition.relation_type,
                temporal_form=proposition.temporal_form,
                configurational_form=proposition.configurational_form,
                epistemic_status=proposition.epistemic_status,
                boundary_conditions=[
                    item.label
                    for item in proposition.components
                    if isinstance(item, GroundedTheoryQualifierComponentRead)
                ],
                category_names=category_names,
                supporting_count=sum(
                    "supporting" in item.stances for item in assessments
                ),
                qualifying_count=sum(
                    "qualifying" in item.stances for item in assessments
                ),
                contradictory_count=sum(
                    "contradictory" in item.stances for item in assessments
                ),
                other_reviewed_count=sum(
                    item.addressing_status == "non_addressing" for item in assessments
                ),
                uncertain_count=sum(
                    item.addressing_status == "uncertain" for item in assessments
                ),
            )
        )
        edges.append(
            GroundedTheoryTheoryGraphEdge(
                edge_id=f"{theory_node_id}-expressed-through-{proposition_node_id}",
                source_id=theory_node_id,
                target_id=proposition_node_id,
                edge_type="theory_proposition",
                directed=False,
                label="THEORY VERSION CONTAINS",
                detail=(
                    f"The candidate theory is expressed through proposition "
                    f"{proposition.effective_id} as one independently inspectable claim."
                ),
                href=f"#effective-{proposition.effective_id}",
                proposition_id=proposition.effective_id,
            )
        )
        component_by_id = {item.component_id: item for item in proposition.components}
        for component in proposition.components:
            component_node_id = f"theory-component-{component.component_id}"
            if isinstance(component, GroundedTheoryRelationComponentRead):
                label = component.predicate.replace("_", " ")
                detail = (
                    f"{component.relation_type} relation; {component.temporal_form}; "
                    f"{component.configurational_form}; {component.polarity}; "
                    f"{component.modality}."
                )
            elif isinstance(component, GroundedTheoryReferenceComponentRead):
                label = component.label
                detail = (
                    f"{component.role_in_parent or 'reference'} participant "
                    f"({component.ref_kind}; {component.referent_ref})."
                )
            elif isinstance(component, GroundedTheoryGroupComponentRead):
                label = component.group_force.replace("_", " ")
                detail = (
                    f"{component.operator.replace('_', ' ')} group; "
                    f"{component.group_force.replace('_', ' ')}; "
                    + (
                        f"minimum {component.minimum_satisfied}; "
                        if component.minimum_satisfied is not None
                        else "no truth-cardinality claim; "
                    )
                    + f"{'ordered' if component.ordered else 'unordered'}; "
                    + f"{component.inference_policy.replace('_', ' ')}."
                )
            else:
                label = component.label
                detail = f"{component.qualifier_kind} qualifier: {component.effect.replace('_', ' ')}."
            nodes.append(
                GroundedTheoryTheoryGraphNode(
                    node_id=component_node_id,
                    node_type="component",
                    label=label,
                    detail=detail,
                    href=f"#effective-{proposition.effective_id}",
                    proposition_id=proposition.effective_id,
                    relation_type=(
                        component.relation_type
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    temporal_form=(
                        component.temporal_form
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    configurational_form=(
                        component.configurational_form
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    epistemic_status=(
                        component.epistemic_status
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    polarity=(
                        component.polarity
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    modality=(
                        component.modality
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    scope=(
                        component.scope
                        if isinstance(component, GroundedTheoryRelationComponentRead)
                        else None
                    ),
                    component_id=component.component_id,
                    component_type=component.component_type,
                    role=component.role_in_parent,
                    referent_ref=(
                        component.referent_ref
                        if isinstance(component, GroundedTheoryReferenceComponentRead)
                        else None
                    ),
                    group_force=(
                        component.group_force
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    minimum_satisfied=(
                        component.minimum_satisfied
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    ordered=(
                        component.ordered
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    inference_policy=(
                        component.inference_policy
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    transition_origin_ref=(
                        component.transition_origin_ref
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    permitted_destination_refs=(
                        component.permitted_destination_refs
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else []
                    ),
                    intermediate_members_optional=(
                        component.intermediate_members_optional
                        if isinstance(component, GroundedTheoryGroupComponentRead)
                        else None
                    ),
                    evidence_status=component.evidence_status,
                )
            )
            if component.component_id == proposition.root_component_id:
                source_id = proposition_node_id
                edge_type: TheoryGraphEdgeType = "proposition_component"
                edge_label = "STRUCTURED AS"
            else:
                if component.parent_component_ref is None:
                    raise ValueError("Non-root theory component requires a parent")
                source_id = f"theory-component-{component.parent_component_ref}"
                edge_type = "component_structure"
                edge_label = (component.role_in_parent or component.component_type).replace("_", " ").upper()
            edges.append(
                GroundedTheoryTheoryGraphEdge(
                    edge_id=f"{source_id}-contains-{component_node_id}",
                    source_id=source_id,
                    target_id=component_node_id,
                    edge_type=edge_type,
                    directed=True,
                    label=edge_label,
                    detail=(
                        f"Versioned component {component.component_id} of proposition "
                        f"{proposition.effective_id}."
                    ),
                    href=f"#effective-{proposition.effective_id}",
                    proposition_id=proposition.effective_id,
                    component_id=component.component_id,
                )
            )
        for binding in proposition.category_bindings:
            target_id = (
                f"theory-component-{binding.component_id}"
                if binding.component_id is not None
                else proposition_node_id
            )
            edges.append(
                GroundedTheoryTheoryGraphEdge(
                    edge_id=(
                        f"{binding.category_id}-binds-{proposition.effective_id}-"
                        f"{binding.role.replace(' ', '-')}"
                    ),
                    source_id=binding.category_id,
                    target_id=target_id,
                    edge_type="category_binding",
                    directed=True,
                    label=(
                        f"{binding.binding_coverage.upper()} · "
                        f"{binding.binding_type.replace('_', ' ').upper()} · "
                        f"{binding.role.upper()}"
                    ),
                    detail=binding.rationale,
                    href=f"#effective-{proposition.effective_id}",
                    proposition_id=proposition.effective_id,
                    component_id=binding.component_id,
                    binding_type=binding.binding_type,
                    binding_coverage=binding.binding_coverage,
                    binding_role=binding.role,
                    concept_feature_id=(
                        binding.concept_feature_ref.feature_id
                        if binding.concept_feature_ref is not None
                        else None
                    ),
                    evidence_count=len(binding.evidence_source_unit_ids),
                )
            )

    proposition_ids_by_category = {item.category_id: [] for item in development.categories}
    binding_types_by_category: dict[str, list[TheoryCategoryBindingType]] = {
        item.category_id: [] for item in development.categories
    }
    binding_coverages_by_category: dict[str, list[TheoryBindingCoverage]] = {
        item.category_id: [] for item in development.categories
    }
    for proposition in theory_model.propositions:
        for binding in proposition.category_bindings:
            proposition_ids_by_category[binding.category_id].append(proposition.effective_id)
            binding_types_by_category[binding.category_id].append(binding.binding_type)
            binding_coverages_by_category[binding.category_id].append(
                binding.binding_coverage
            )
    category_id_by_name = {item.name: item.category_id for item in development.categories}
    relationship_ids_by_category = {name: [] for name in category_id_by_name}
    for relationship in development.relationships:
        for category_name in (relationship.source_category, relationship.target_category):
            if category_name not in relationship_ids_by_category:
                raise ValueError(
                    f"Theory graph relationship {relationship.relationship_id} references an unknown category"
                )
            relationship_ids_by_category[category_name].append(relationship.relationship_id)
    for category in development.categories:
        proposition_ids = sorted(set(proposition_ids_by_category[category.category_id]))
        binding_types = sorted(set(binding_types_by_category[category.category_id]))
        binding_coverages = sorted(
            set(binding_coverages_by_category[category.category_id])
        )
        relationship_ids = sorted(relationship_ids_by_category[category.name])
        semantic = bool({"role_bound", "qualifier_bound"} & set(binding_types))
        only_partial = semantic and set(binding_coverages) == {"partial"}
        if only_partial and relationship_ids:
            integration_status: TheoryCategoryIntegrationStatus = (
                "partial_semantic_and_relationship"
            )
        elif only_partial:
            integration_status = "partial_semantic_only"
        elif semantic and relationship_ids:
            integration_status = "semantic_and_relationship"
        elif semantic:
            integration_status = "semantic_only"
        elif "unresolved" in binding_types:
            integration_status = "unresolved"
        elif "tag_only" in binding_types:
            integration_status = "tag_only"
        elif "ancillary" in binding_types:
            integration_status = "ancillary"
        elif relationship_ids:
            integration_status = "relationship_only"
        else:
            integration_status = "unconnected"
        nodes.append(
            GroundedTheoryTheoryGraphNode(
                node_id=category.category_id,
                node_type="category",
                label=category.name,
                detail=category.definition,
                href=f"#report-{category.category_id}",
                explanatory_role=category.explanatory_role,
                integration_status=integration_status,
                connected_proposition_ids=proposition_ids,
                semantic_binding_types=binding_types,
                semantic_binding_coverages=binding_coverages,
                typed_relationship_ids=relationship_ids,
            )
        )
    relationship_labels = {
        "condition": "SHAPES",
        "enables": "ENABLES",
        "constrains": "CONSTRAINS",
        "response": "RESPONDS THROUGH",
        "consequence": "CONTRIBUTES TO",
        "variation": "VARIES WITH",
    }
    for relationship in development.relationships:
        try:
            source_id = category_id_by_name[relationship.source_category]
            target_id = category_id_by_name[relationship.target_category]
        except KeyError as error:
            raise ValueError(
                f"Theory graph relationship {relationship.relationship_id} references an "
                "unknown category"
            ) from error
        edges.append(
            GroundedTheoryTheoryGraphEdge(
                edge_id=relationship.relationship_id,
                source_id=source_id,
                target_id=target_id,
                edge_type="category_relationship",
                directed=True,
                label=relationship_labels.get(
                    relationship.relationship_type,
                    relationship.relationship_type.replace("_", " ").upper(),
                ),
                detail=relationship.explanation,
                href=f"#report-{relationship.relationship_id}",
                relationship_id=relationship.relationship_id,
                evidence_count=len(relationship.evidence),
                document_count=len({item.document_id for item in relationship.evidence}),
            )
        )

    return GroundedTheoryTheoryGraphRead(
        source_grounded_theory_sha256=theory_view.source_grounded_theory_sha256,
        nodes=nodes,
        edges=edges,
    )


def selected_source_units(
    state: ProjectState, document_ids_in_order: list[str]
) -> list[Segment]:
    """Return canonical source units in declared document and source order."""
    order = {document_id: index for index, document_id in enumerate(document_ids_in_order)}
    if len(order) != len(document_ids_in_order):
        raise ValueError("GT development document order contains duplicates")
    documents = {item.id for item in state.corpus.documents}
    missing = sorted(set(document_ids_in_order) - documents)
    if missing:
        raise ValueError(f"GT development cites missing documents: {missing}")
    units = [item for item in state.segments if item.doc_id in order and item.text.strip()]
    units.sort(key=lambda item: (order[item.doc_id], item.index, item.start_char, item.id))
    if not units:
        raise ValueError("GT development selected no source units")
    return units


def source_units_sha256(units: list[Segment]) -> str:
    payload = [
        {
            "id": item.id,
            "doc_id": item.doc_id,
            "index": item.index,
            "start_char": item.start_char,
            "end_char": item.end_char,
            "speaker": item.speaker,
            "text": item.text,
        }
        for item in units
    ]
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def grounded_theory_proposition_candidate_ids(
    proposal: GroundedTheoryDevelopmentProposal, proposition_index: int
) -> list[str]:
    """Derive the complete source-unit pool reached through linked categories."""
    proposition = proposal.propositions[proposition_index]
    unit_ids = [
        unit_id
        for category_index in proposition.category_indexes
        for incident_index in proposal.categories[category_index - 1].incident_indexes
        for unit_id in proposal.incidents[incident_index - 1].source_unit_ids
    ]
    unit_ids.extend(proposition.supporting_source_unit_ids)
    unit_ids.extend(proposition.qualifying_source_unit_ids)
    return list(dict.fromkeys(unit_ids))


def grounded_theory_candidate_set_sha256(
    statement: str, source_unit_ids: list[str]
) -> str:
    return hashlib.sha256(
        json.dumps(
            {"statement": statement, "source_unit_ids": source_unit_ids},
            ensure_ascii=False,
            sort_keys=False,
            separators=(",", ":"),
        ).encode()
    ).hexdigest()


def project_grounded_theory_development(
    state: ProjectState,
    package: GroundedTheoryDevelopmentPackage,
    *,
    source_state_sha256: str,
) -> GroundedTheoryDevelopmentRead:
    """Validate custody and resolve every development reference to source text."""
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("GT development source-state custody drifted")
    units = selected_source_units(state, package.document_ids_in_order)
    if source_units_sha256(units) != package.source_units_sha256:
        raise ValueError("GT development source-unit custody drifted")
    documents = {item.id: item for item in state.corpus.documents}
    units_by_id = {item.id: item for item in units}

    referenced = [
        *(unit_id for item in package.proposal.incidents for unit_id in item.source_unit_ids),
        *(unit_id for item in package.proposal.memos for unit_id in item.source_unit_ids),
        *package.proposal.core_process.source_unit_ids,
        *(unit_id for item in package.proposal.relationships for unit_id in item.source_unit_ids),
        *(
            unit_id
            for item in package.proposal.propositions
            for unit_id in (
                item.supporting_source_unit_ids + item.qualifying_source_unit_ids
            )
        ),
        *(
            unit_id
            for iteration in package.iteration_history
            for incident in iteration.batch_incidents
            for unit_id in incident.source_unit_ids
        ),
        *(
            unit_id
            for iteration in package.iteration_history
            for change in iteration.category_changes
            for unit_id in change.source_unit_ids
        ),
        *(
            unit_id
            for item in package.category_adequacy
            for unit_id in item.basis_source_unit_ids
        ),
        *(
            unit_id
            for item in (package.appraisal.proposition_appraisals if package.appraisal else [])
            for unit_id in item.supporting_source_unit_ids
        ),
        *(
            row.source_unit_id
            for item in (package.appraisal.proposition_appraisals if package.appraisal else [])
            for row in item.challenging_evidence
        ),
        *(
            row.source_unit_id
            for item in (package.appraisal.proposition_appraisals if package.appraisal else [])
            for row in item.strongest_challenge_attempts
        ),
        *(
            unit_id
            for item in (package.narrative_report.findings if package.narrative_report else [])
            for unit_id in item.source_unit_ids
        ),
    ]
    unknown = sorted(set(referenced) - set(units_by_id))
    if unknown:
        raise ValueError(f"GT development cites unknown source units: {unknown}")
    if package.schema_version == 3:
        for iteration in package.iteration_history:
            batch_document_ids = {
                units_by_id[unit_id].doc_id
                for item in iteration.batch_incidents
                for unit_id in item.source_unit_ids
            }
            missing_batch_documents = sorted(
                set(iteration.document_ids_added) - batch_document_ids
            )
            if missing_batch_documents:
                raise ValueError(
                    f"GT iteration {iteration.iteration_number} incidents omit added documents: "
                    f"{missing_batch_documents}"
                )

    def resolve(unit_ids: list[str]) -> list[GroundedTheorySourceUnitRead]:
        rows = []
        for unit_id in unit_ids:
            unit = units_by_id[unit_id]
            rows.append(
                GroundedTheorySourceUnitRead(
                    source_unit_id=unit.id,
                    document_id=unit.doc_id,
                    document_name=documents[unit.doc_id].name,
                    speaker=unit.speaker or None,
                    start_char=unit.start_char,
                    end_char=unit.end_char,
                    text=unit.text,
                )
            )
        return rows

    proposal = package.proposal
    incident_ids = [f"gt-incident-{index:02d}" for index in range(1, len(proposal.incidents) + 1)]
    comparison_ids = [
        f"gt-comparison-{index:02d}" for index in range(1, len(proposal.comparisons) + 1)
    ]
    category_ids = [f"gt-category-{index:02d}" for index in range(1, len(proposal.categories) + 1)]
    category_names = [item.name for item in proposal.categories]

    def ids_for(indices: list[int], values: list[str]) -> list[str]:
        return [values[index - 1] for index in indices]

    categories = []
    for index, item in enumerate(proposal.categories, start=1):
        unit_ids = list(
            dict.fromkeys(
                unit_id
                for incident_index in item.incident_indexes
                for unit_id in proposal.incidents[incident_index - 1].source_unit_ids
            )
        )
        categories.append(
            GroundedTheoryCategoryRead(
                category_id=f"gt-category-{index:02d}",
                name=item.name,
                definition=item.definition,
                explanatory_role=item.explanatory_role,
                properties=item.properties,
                dimensions=item.dimensions,
                incident_ids=ids_for(item.incident_indexes, incident_ids),
                evidence=resolve(unit_ids),
            )
        )

    appraisal_by_index = (
        {
            item.proposition_index: item
            for item in package.appraisal.proposition_appraisals
        }
        if package.appraisal is not None
        else {}
    )
    if package.appraisal is not None and sorted(appraisal_by_index) != list(
        range(1, len(proposal.propositions) + 1)
    ):
        raise ValueError("GT appraisal must review every development proposition")

    def project_appraisal(
        proposition_index: int,
    ) -> GroundedTheoryPropositionAppraisalRead | None:
        item = appraisal_by_index.get(proposition_index + 1)
        if item is None:
            return None
        linked_candidate_ids = grounded_theory_proposition_candidate_ids(
            proposal, proposition_index
        )
        candidate_ids = list(
            dict.fromkeys(
                [
                    *linked_candidate_ids,
                    *item.supporting_source_unit_ids,
                    *(row.source_unit_id for row in item.challenging_evidence),
                    *(row.source_unit_id for row in item.strongest_challenge_attempts),
                ]
            )
        )
        original = proposal.propositions[proposition_index].statement
        if item.candidate_set_sha256 != grounded_theory_candidate_set_sha256(
            original, candidate_ids
        ):
            raise ValueError(
                f"GT appraisal candidate universe drifted for proposition {proposition_index + 1}"
            )
        available = set(candidate_ids)
        referenced = {
            *item.supporting_source_unit_ids,
            *(row.source_unit_id for row in item.challenging_evidence),
        }
        unknown = sorted(referenced - available)
        if unknown:
            raise ValueError(f"GT appraisal cites source units outside its candidate pool: {unknown}")
        if item.revision_action in {"retain", "needs_more_evidence"}:
            if item.revised_statements != [original]:
                raise ValueError("A retained or evidence-limited proposition must remain unchanged")
        elif item.revised_statements == [original]:
            raise ValueError("A substantive GT revision must change the proposition")
        challenges = {
            row.source_unit_id: row.disposition for row in item.challenging_evidence
        }
        ids_by_disposition = {
            "supporting": item.supporting_source_unit_ids,
            "qualifying": [
                unit_id
                for unit_id, disposition in challenges.items()
                if disposition == "qualifying"
            ],
            "contradictory": [
                unit_id
                for unit_id, disposition in challenges.items()
                if disposition == "contradictory"
            ],
        }
        mentioned = {
            unit_id for values in ids_by_disposition.values() for unit_id in values
        }
        ids_by_disposition["unrelated"] = [
            unit_id for unit_id in candidate_ids if unit_id not in mentioned
        ]
        return GroundedTheoryPropositionAppraisalRead(
            candidate_set_sha256=item.candidate_set_sha256,
            candidate_source_unit_ids=candidate_ids,
            candidate_source_unit_count=len(candidate_ids),
            candidate_document_count=len(
                {units_by_id[unit_id].doc_id for unit_id in candidate_ids}
            ),
            dispositions=[
                GroundedTheoryDispositionRead(
                    disposition=disposition,
                    evidence=resolve(ids_by_disposition[disposition]),
                    source_unit_count=len(ids_by_disposition[disposition]),
                    document_count=len(
                        {
                            units_by_id[unit_id].doc_id
                            for unit_id in ids_by_disposition[disposition]
                        }
                    ),
                )
                for disposition in (
                    "supporting",
                    "qualifying",
                    "contradictory",
                    "unrelated",
                )
            ],
            fit_status=item.fit_status,
            fit_rationale=item.fit_rationale,
            stated_condition=item.stated_condition,
            stated_process_or_response=item.stated_process_or_response,
            stated_consequence=item.stated_consequence,
            workability_status=item.workability_status,
            variation_summary=item.variation_summary,
            revision_action=item.revision_action,
            revision_rationale=item.revision_rationale,
            original_statement=original,
            revised_statements=item.revised_statements,
            change_summary=item.change_summary,
            retained_logic=item.retained_logic,
            added_scope_conditions=item.added_scope_conditions,
            challenge_search_scope=item.challenge_search_scope,
            challenge_search_source_unit_count=item.challenge_search_source_unit_count,
            challenge_search_document_count=item.challenge_search_document_count,
            strongest_challenge_attempts=[
                GroundedTheoryChallengeAttemptRead(
                    disposition=row.disposition,
                    rationale=row.rationale,
                    evidence=resolve([row.source_unit_id])[0],
                )
                for row in item.strongest_challenge_attempts
            ],
            run=package.appraisal.run,
        )

    return GroundedTheoryDevelopmentRead(
        schema_version=package.schema_version,
        method_status=(
            "full_corpus_iterative_gt_development"
            if package.schema_version == 3
            else "five_interview_integrated_gt_prototype"
        ),
        run=package.run,
        document_names_in_order=[documents[item].name for item in package.document_ids_in_order],
        incidents=[
            GroundedTheoryIncidentRead(
                incident_id=incident_ids[index - 1],
                open_code=item.open_code,
                meaning=item.meaning,
                action_or_process=item.action_or_process,
                properties=item.properties,
                dimensions=item.dimensions,
                evidence=resolve(item.source_unit_ids),
            )
            for index, item in enumerate(proposal.incidents, start=1)
        ],
        comparisons=[
            GroundedTheoryComparisonRead(
                comparison_id=comparison_ids[index - 1],
                incident_ids=ids_for(item.incident_indexes, incident_ids),
                comparison_type=item.comparison_type,
                observation=item.observation,
                analytic_consequence=item.analytic_consequence,
            )
            for index, item in enumerate(proposal.comparisons, start=1)
        ],
        categories=categories,
        memos=[
            GroundedTheoryMemoRead(
                memo_id=f"gt-memo-{index:02d}",
                title=item.title,
                comparison_ids=ids_for(item.comparison_indexes, comparison_ids),
                category_ids=ids_for(item.category_indexes, category_ids),
                observation=item.observation,
                analytic_decision=item.analytic_decision,
                uncertainty=item.uncertainty,
                evidence=resolve(item.source_unit_ids),
            )
            for index, item in enumerate(proposal.memos, start=1)
        ],
        core_process=GroundedTheoryCoreProcessRead(
            name=proposal.core_process.name,
            explanation=proposal.core_process.explanation,
            category_names=ids_for(proposal.core_process.category_indexes, category_names),
            conditions=proposal.core_process.conditions,
            actions_or_responses=proposal.core_process.actions_or_responses,
            consequences=proposal.core_process.consequences,
            evidence=resolve(proposal.core_process.source_unit_ids),
        ),
        relationships=[
            GroundedTheoryRelationshipRead(
                relationship_id=f"gt-relationship-{index:02d}",
                source_category=category_names[item.source_category_index - 1],
                relationship_type=item.relationship_type,
                target_category=category_names[item.target_category_index - 1],
                explanation=item.explanation,
                evidence=resolve(item.source_unit_ids),
            )
            for index, item in enumerate(proposal.relationships, start=1)
        ],
        propositions=[
            GroundedTheoryPropositionRead(
                proposition_id=f"gt-development-proposition-{index:02d}",
                statement=item.statement,
                category_names=ids_for(item.category_indexes, category_names),
                supporting_evidence=resolve(item.supporting_source_unit_ids),
                qualifying_evidence=resolve(item.qualifying_source_unit_ids),
                appraisal=project_appraisal(index - 1),
            )
            for index, item in enumerate(proposal.propositions, start=1)
        ],
        iteration_history=[
            GroundedTheoryIterationRead(
                iteration_number=item.iteration_number,
                document_names_added=[documents[value].name for value in item.document_ids_added],
                document_count_after_iteration=len(item.document_ids_after_iteration),
                batch_incidents=[
                    GroundedTheoryIncidentRead(
                        incident_id=(
                            f"gt-iteration-{item.iteration_number:02d}-incident-{index:02d}"
                        ),
                        open_code=incident.open_code,
                        meaning=incident.meaning,
                        action_or_process=incident.action_or_process,
                        properties=incident.properties,
                        dimensions=incident.dimensions,
                        evidence=resolve(incident.source_unit_ids),
                    )
                    for index, incident in enumerate(item.batch_incidents, start=1)
                ],
                incident_consolidation_memo=item.incident_consolidation_memo,
                category_changes=[
                    GroundedTheoryCategoryChangeRead(
                        category_name=change.category_name,
                        change_type=change.change_type,
                        change_summary=change.change_summary,
                        analytic_consequence=change.analytic_consequence,
                        evidence=resolve(change.source_unit_ids),
                    )
                    for change in item.category_changes
                ],
                comparison_memo=item.comparison_memo,
                remaining_uncertainty=item.remaining_uncertainty,
                run=item.run,
            )
            for item in package.iteration_history
        ],
        category_adequacy=[
            GroundedTheoryCategoryAdequacyRead(
                category_name=category_names[item.category_index - 1],
                status=item.status,
                assessment=item.assessment,
                variation_accounted_for=item.variation_accounted_for,
                unresolved_gaps=item.unresolved_gaps,
                evidence=resolve(item.basis_source_unit_ids),
            )
            for item in package.category_adequacy
        ],
        fixed_corpus_assessment=package.fixed_corpus_assessment,
        theoretical_sampling_questions=[
            GroundedTheorySamplingQuestionRead(
                question=item.question,
                category_names=ids_for(item.category_indexes, category_names),
                evidence_gap=item.evidence_gap,
                suggested_next_cases_or_data=item.suggested_next_cases_or_data,
            )
            for item in package.theoretical_sampling_questions
        ],
        narrative_report=(
            GroundedTheoryNarrativeReportRead(
                title=package.narrative_report.title,
                executive_summary=package.narrative_report.executive_summary,
                methods_summary=package.narrative_report.methods_summary,
                findings=[
                    GroundedTheoryNarrativeFindingRead(
                        heading=item.heading,
                        narrative=item.narrative,
                        proposition_ids=ids_for(
                            item.proposition_indexes,
                            [
                                f"gt-development-proposition-{index:02d}"
                                for index in range(1, len(proposal.propositions) + 1)
                            ],
                        ),
                        category_ids=ids_for(item.category_indexes, category_ids),
                        evidence=resolve(item.source_unit_ids),
                    )
                    for item in package.narrative_report.findings
                ],
                integrative_discussion=package.narrative_report.integrative_discussion,
                limitations=package.narrative_report.limitations,
            )
            if package.narrative_report is not None
            else None
        ),
    )


def project_grounded_theory_theory_view(
    development: GroundedTheoryDevelopmentRead,
    package: GroundedTheoryTheoryViewPackage,
    *,
    source_grounded_theory_sha256: str,
) -> GroundedTheoryTheoryViewRead:
    """Bind a prose-authoritative theory view to the accepted full-corpus artifact."""
    if development.method_status != "full_corpus_iterative_gt_development":
        raise ValueError("The theory view requires the full-corpus grounded-theory artifact")
    if package.source_grounded_theory_sha256 != source_grounded_theory_sha256:
        raise ValueError("Theory-view source grounded-theory custody drifted")
    if len(development.propositions) != 6:
        raise ValueError("The current theory view requires six source propositions")

    expected_annotations: list[tuple[str, int, int, str]] = []
    for proposition_index, proposition in enumerate(development.propositions, start=1):
        if proposition.appraisal is None:
            raise ValueError("Every source proposition requires an appraisal")
        revised = proposition.appraisal.revised_statements
        for revised_index, statement in enumerate(revised, start=1):
            suffix = ""
            if len(revised) == 2:
                suffix = chr(ord("a") + revised_index - 1)
            expected_annotations.append(
                (f"P{proposition_index}{suffix}", proposition_index, revised_index, statement)
            )
    actual_annotations = [
        (
            item.effective_id,
            item.source_proposition_index,
            item.revised_statement_index,
            item.authoritative_statement,
        )
        for item in package.effective_propositions
    ]
    if actual_annotations != expected_annotations:
        raise ValueError("Theory-view effective proposition wording or revision lineage drifted")

    split_by_id = {item.effective_id: item for item in package.split_evidence_assessments}
    relationships_by_category: dict[str, list[str]] = {}
    for relationship in development.relationships:
        relationships_by_category.setdefault(relationship.source_category, []).append(
            relationship.relationship_id
        )
        relationships_by_category.setdefault(relationship.target_category, []).append(
            relationship.relationship_id
        )

    effective_rows: list[GroundedTheoryEffectivePropositionRead] = []
    for annotation in package.effective_propositions:
        source = development.propositions[annotation.source_proposition_index - 1]
        appraisal = source.appraisal
        if appraisal is None:
            raise ValueError("Theory-view source appraisal is missing")
        source_by_id = {
            row.source_unit_id: row
            for disposition in appraisal.dispositions
            for row in disposition.evidence
        }
        candidate_ids = appraisal.candidate_source_unit_ids
        if len(candidate_ids) != appraisal.candidate_source_unit_count:
            raise ValueError("Theory-view candidate source accounting drifted")
        if set(candidate_ids) != set(source_by_id):
            raise ValueError("Theory-view candidate source identities drifted")

        if annotation.effective_id in split_by_id:
            split = split_by_id[annotation.effective_id]
            expected_split_hash = grounded_theory_candidate_set_sha256(
                annotation.authoritative_statement, candidate_ids
            )
            if split.candidate_set_sha256 != expected_split_hash:
                raise ValueError(
                    f"Theory-view candidate universe drifted for {annotation.effective_id}"
                )
            assessed_ids = [item.source_unit_id for item in split.evidence_items]
            if assessed_ids != candidate_ids:
                raise ValueError(
                    f"Theory-view split evidence must classify the complete ordered candidate "
                    f"pool for {annotation.effective_id}"
                )
            evidence_assessments = [
                GroundedTheoryEffectiveEvidenceRead(
                    addressing_status=item.addressing_status,
                    stances=item.stances,
                    rationale=item.rationale,
                    evidence=source_by_id[item.source_unit_id],
                )
                for item in split.evidence_items
            ]
            candidate_hash = split.candidate_set_sha256
        else:
            stances_by_id: dict[str, list[str]] = {unit_id: [] for unit_id in candidate_ids}
            for disposition in appraisal.dispositions:
                if disposition.disposition == "unrelated":
                    continue
                for evidence in disposition.evidence:
                    stances_by_id[evidence.source_unit_id].append(disposition.disposition)
            evidence_assessments = [
                GroundedTheoryEffectiveEvidenceRead(
                    addressing_status=("addressing" if stances_by_id[unit_id] else "non_addressing"),
                    stances=stances_by_id[unit_id],
                    rationale=(
                        "The accepted proposition appraisal classified this source unit as "
                        + " and ".join(stances_by_id[unit_id])
                        + "."
                        if stances_by_id[unit_id]
                        else "The accepted proposition appraisal reviewed this source unit but did not find it to address the proposition."
                    ),
                    evidence=source_by_id[unit_id],
                )
                for unit_id in candidate_ids
            ]
            candidate_hash = appraisal.candidate_set_sha256

        relationship_ids = list(
            dict.fromkeys(
                relationship_id
                for category_name in source.category_names
                for relationship_id in relationships_by_category.get(category_name, [])
            )
        )
        effective_rows.append(
            GroundedTheoryEffectivePropositionRead(
                effective_id=annotation.effective_id,
                source_proposition_id=source.proposition_id,
                source_proposition_index=annotation.source_proposition_index,
                revised_statement_index=annotation.revised_statement_index,
                original_statement=source.statement,
                authoritative_statement=annotation.authoritative_statement,
                inferential_intent=annotation.inferential_intent,
                stated_condition=annotation.stated_condition,
                stated_process_or_response=annotation.stated_process_or_response,
                stated_consequence=annotation.stated_consequence,
                boundary_conditions=annotation.boundary_conditions,
                assessment_summary=annotation.assessment_summary,
                revision_action=appraisal.revision_action,
                category_names=source.category_names,
                relationship_ids=relationship_ids,
                candidate_set_sha256=candidate_hash,
                candidate_source_unit_count=len(candidate_ids),
                candidate_document_count=len(
                    {source_by_id[unit_id].document_id for unit_id in candidate_ids}
                ),
                challenge_search_source_unit_count=appraisal.challenge_search_source_unit_count,
                challenge_search_document_count=appraisal.challenge_search_document_count,
                evidence_assessments=evidence_assessments,
            )
        )

    return GroundedTheoryTheoryViewRead(
        source_grounded_theory_sha256=source_grounded_theory_sha256,
        theory_name=development.core_process.name,
        theory_explanation=development.core_process.explanation,
        theory_summary=package.theory_summary,
        run=package.run,
        effective_propositions=effective_rows,
        quantitative_follow_up=package.quantitative_follow_up,
    )
