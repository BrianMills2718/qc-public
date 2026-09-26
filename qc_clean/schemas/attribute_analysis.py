"""Strict contracts for case/document attributes and comparison projections."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from qc_clean.schemas.visual_analysis import AnalysisEvidenceRecord, AnalysisLayer


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


CaseKind = Literal["participant", "organization", "site", "event", "other"]
SubjectKind = Literal["case", "document"]
MissingReason = Literal["not_collected", "unknown", "not_applicable", "withheld"]


class DeclarationProvenance(_StrictModel):
    source_kind: Literal["human_entered", "imported", "fixture"]
    source_label: str = Field(min_length=1, max_length=240)
    actor: str | None = Field(default=None, min_length=1, max_length=240)
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class CaseRecord(_StrictModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1, max_length=240)
    kind: CaseKind
    description: str = Field(default="", max_length=2000)
    provenance: DeclarationProvenance


class WholeDocumentScope(_StrictModel):
    kind: Literal["whole_document"] = "whole_document"


class SegmentSetScope(_StrictModel):
    kind: Literal["segment_set"] = "segment_set"
    segment_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_segments(self) -> "SegmentSetScope":
        if len(set(self.segment_ids)) != len(self.segment_ids):
            raise ValueError("Segment-set membership IDs must be unique")
        if any(not item.strip() for item in self.segment_ids):
            raise ValueError("Segment-set membership IDs must be non-empty")
        return self


MembershipScope = Annotated[
    WholeDocumentScope | SegmentSetScope,
    Field(discriminator="kind"),
]


class CaseDocumentMembership(_StrictModel):
    id: str = Field(min_length=1)
    case_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    scope: MembershipScope
    provenance: DeclarationProvenance


class AttributeOption(_StrictModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1, max_length=240)


class _AttributeDefinitionBase(_StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1, max_length=240)
    subject_kind: SubjectKind
    case_kind: CaseKind | None = None
    sensitivity: Literal["ordinary", "sensitive"]
    comparison_allowed: StrictBool
    source_description: str = Field(min_length=1, max_length=2000)
    provenance: DeclarationProvenance

    @model_validator(mode="after")
    def validate_subject_kind(self) -> "_AttributeDefinitionBase":
        if self.subject_kind == "case" and self.case_kind is None:
            raise ValueError("Case attributes require case_kind")
        if self.subject_kind == "document" and self.case_kind is not None:
            raise ValueError("Document attributes cannot carry case_kind")
        return self


class CategoricalAttributeDefinition(_AttributeDefinitionBase):
    value_type: Literal["categorical"] = "categorical"
    options: tuple[AttributeOption, ...] = Field(min_length=2, max_length=50)

    @model_validator(mode="after")
    def validate_options(self) -> "CategoricalAttributeDefinition":
        if len({item.id for item in self.options}) != len(self.options):
            raise ValueError("Categorical option IDs must be unique")
        return self


class OrdinalAttributeDefinition(_AttributeDefinitionBase):
    value_type: Literal["ordinal"] = "ordinal"
    ordered_options: tuple[AttributeOption, ...] = Field(min_length=2, max_length=50)

    @model_validator(mode="after")
    def validate_options(self) -> "OrdinalAttributeDefinition":
        if len({item.id for item in self.ordered_options}) != len(
            self.ordered_options
        ):
            raise ValueError("Ordinal option IDs must be unique")
        return self


class BooleanAttributeDefinition(_AttributeDefinitionBase):
    value_type: Literal["boolean"] = "boolean"
    true_label: str = Field(min_length=1, max_length=240)
    false_label: str = Field(min_length=1, max_length=240)


DiscreteAttributeDefinition = Annotated[
    CategoricalAttributeDefinition
    | OrdinalAttributeDefinition
    | BooleanAttributeDefinition,
    Field(discriminator="value_type"),
]


class _AttributeAssignmentBase(_StrictModel):
    attribute_id: str = Field(min_length=1)
    subject_kind: SubjectKind
    subject_id: str = Field(min_length=1)
    provenance: DeclarationProvenance


class ConcreteAttributeAssignment(_AttributeAssignmentBase):
    state: Literal["value"] = "value"
    value: str | StrictBool


class MissingAttributeAssignment(_AttributeAssignmentBase):
    state: Literal["missing"] = "missing"
    reason: MissingReason


AttributeAssignment = Annotated[
    ConcreteAttributeAssignment | MissingAttributeAssignment,
    Field(discriminator="state"),
]


class AnalysisSubjectConfigurationCandidate(_StrictModel):
    schema_version: Literal[1] = 1
    cases: list[CaseRecord] = Field(default_factory=list)
    memberships: list[CaseDocumentMembership] = Field(default_factory=list)
    attribute_definitions: list[DiscreteAttributeDefinition] = Field(
        default_factory=list
    )
    attribute_assignments: list[AttributeAssignment] = Field(default_factory=list)


class AnalysisSubjectConfiguration(AnalysisSubjectConfigurationCandidate):
    revision: int = Field(ge=1)


class AnalysisSubjectConfigurationRead(_StrictModel):
    project_id: str
    configuration: AnalysisSubjectConfiguration | None
    config_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class AnalysisSubjectConfigurationReplaceRequest(_StrictModel):
    configuration: AnalysisSubjectConfigurationCandidate
    expected_config_sha256: str | None = Field(
        default=None,
        pattern=r"^[0-9a-f]{64}$",
    )


class CategoricalOptionGroupKey(_StrictModel):
    kind: Literal["categorical_option"] = "categorical_option"
    option_id: str = Field(min_length=1)


class OrdinalOptionGroupKey(_StrictModel):
    kind: Literal["ordinal_option"] = "ordinal_option"
    option_id: str = Field(min_length=1)


class BooleanValueGroupKey(_StrictModel):
    kind: Literal["boolean_value"] = "boolean_value"
    value: StrictBool


class MissingGroupKey(_StrictModel):
    kind: Literal["missing"] = "missing"
    reason: MissingReason


class NotRecordedGroupKey(_StrictModel):
    kind: Literal["not_recorded"] = "not_recorded"


class OutsideCaseScopeGroupKey(_StrictModel):
    kind: Literal["outside_case_scope"] = "outside_case_scope"


AttributeComparisonGroupKey = Annotated[
    CategoricalOptionGroupKey
    | OrdinalOptionGroupKey
    | BooleanValueGroupKey
    | MissingGroupKey
    | NotRecordedGroupKey
    | OutsideCaseScopeGroupKey,
    Field(discriminator="kind"),
]


class AttributeComparisonRequest(_StrictModel):
    subject_kind: SubjectKind
    attribute_definition_id: str = Field(min_length=1)
    code_id: str = Field(min_length=1)
    layer: AnalysisLayer = AnalysisLayer.MODEL
    measure: Literal["subject_prevalence"] = "subject_prevalence"
    missing_policy: Literal[
        "include_as_groups",
        "exclude_from_denominator",
    ] = "include_as_groups"


class AttributeComparisonBasis(_StrictModel):
    layer: AnalysisLayer
    direct_code_id: str
    codebook_version: int = Field(ge=1)
    subject_kind: SubjectKind
    case_kind: CaseKind | None
    attribute_definition_id: str
    configuration_revision: int = Field(ge=1)
    config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    measure: Literal["subject_prevalence"] = "subject_prevalence"
    coverage: Literal["complete_examined"] = "complete_examined"
    missing_policy: Literal["include_as_groups", "exclude_from_denominator"]


class AttributeComparisonGroup(_StrictModel):
    key: AttributeComparisonGroupKey
    label: str
    denominator_subject_count: int = Field(ge=0)
    positive_subject_count: int = Field(ge=0)
    prevalence: float | None = Field(default=None, ge=0, le=1)
    application_count: int = Field(ge=0)
    subject_ids: list[str]
    evidence_available: bool


class AttributeComparisonTotals(_StrictModel):
    configured_subject_count: int = Field(ge=0)
    denominator_subject_count: int = Field(ge=0)
    positive_subject_count: int = Field(ge=0)
    verified_application_count: int = Field(ge=0)
    outside_case_scope_application_count: int = Field(ge=0)
    outside_case_scope_evidence_available: bool
    concrete_value_count: int = Field(ge=0)
    explicit_missing_count: int = Field(ge=0)
    not_recorded_count: int = Field(ge=0)
    excluded_missing_count: int = Field(ge=0)


class AttributeComparisonRead(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: str
    comparison_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    basis: AttributeComparisonBasis
    groups: list[AttributeComparisonGroup]
    totals: AttributeComparisonTotals


class AttributeComparisonEvidenceRequest(AttributeComparisonRequest):
    group_key: AttributeComparisonGroupKey
    limit: int = Field(default=50, ge=1, le=100)
    offset: int = Field(default=0, ge=0)


class AttributeComparisonSubjectEvidence(_StrictModel):
    subject_id: str
    subject_label: str
    membership_ids: list[str]
    document_ids: list[str]
    segment_ids: list[str]
    positive: bool
    applications: list[AnalysisEvidenceRecord]


class SubjectGroupEvidencePage(_StrictModel):
    page_kind: Literal["subject_group"] = "subject_group"
    comparison_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    group_key: AttributeComparisonGroupKey
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    subjects: list[AttributeComparisonSubjectEvidence]


class OutsideCaseScopeEvidencePage(_StrictModel):
    page_kind: Literal["outside_case_scope"] = "outside_case_scope"
    comparison_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    group_key: OutsideCaseScopeGroupKey
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    applications: list[AnalysisEvidenceRecord]


AttributeComparisonEvidencePage = Annotated[
    SubjectGroupEvidencePage | OutsideCaseScopeEvidencePage,
    Field(discriminator="page_kind"),
]
