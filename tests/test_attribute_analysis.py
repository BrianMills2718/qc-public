"""Focused contracts for Packet 6a attribute configuration and comparison."""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from qc_clean.core.attribute_analysis import (
    AttributeAnalysisConflictError,
    AttributeAnalysisIntegrityError,
    AttributeAnalysisPageError,
    configuration_sha256,
    project_attribute_comparison,
    project_attribute_comparison_evidence,
    read_analysis_subject_configuration,
    replace_analysis_subject_configuration,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.attribute_analysis import (
    AnalysisSubjectConfigurationCandidate,
    AnalysisSubjectConfigurationReplaceRequest,
    AttributeComparisonEvidenceRequest,
    AttributeComparisonRequest,
    AttributeOption,
    BooleanAttributeDefinition,
    CaseDocumentMembership,
    CaseRecord,
    CategoricalAttributeDefinition,
    CategoricalOptionGroupKey,
    ConcreteAttributeAssignment,
    DeclarationProvenance,
    MissingAttributeAssignment,
    NotRecordedGroupKey,
    OrdinalAttributeDefinition,
    OutsideCaseScopeGroupKey,
    SegmentSetScope,
    WholeDocumentScope,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Provenance,
    Segment,
)
from qc_clean.schemas.visual_analysis import AnalysisLayer


def _provenance() -> DeclarationProvenance:
    return DeclarationProvenance(
        source_kind="fixture",
        source_label="Packet 6a test fixture",
        created_at="2026-07-25T00:00:00",
    )


def _application(identifier: str, document: Document, code_id: str = "VIS") -> CodeApplication:
    return CodeApplication(
        id=identifier,
        code_id=code_id,
        doc_id=document.id,
        quote_text=document.content,
        start_char=0,
        end_char=len(document.content),
        quote_hash=hashlib.sha256(document.content.encode()).hexdigest(),
        applied_by=Provenance.LLM,
        codebook_version=1,
    )


def _canonical_state() -> tuple[ProjectState, AnalysisSubjectConfigurationCandidate]:
    documents = [
        Document(id=f"doc-{index}", name=f"Interview {index}", content=f"Evidence {index}.")
        for index in range(1, 5)
    ]
    state = ProjectState(
        id="attribute-demo",
        corpus=Corpus(documents=documents),
        codebook=Codebook(
            version=1,
            codes=[Code(id="VIS", name="Workflow Visibility")],
        ),
        segments=[
            Segment(
                id=f"segment-{index}",
                doc_id=document.id,
                index=0,
                start_char=0,
                end_char=len(document.content),
                text=document.content,
                decision="coded" if index < 4 else "no_code",
            )
            for index, document in enumerate(documents, start=1)
        ],
        code_applications=[
            _application(f"app-{index}", document)
            for index, document in enumerate(documents[:3], start=1)
        ],
    )
    cases = [
        CaseRecord(
            id=f"case-{index}",
            label=label,
            kind="participant",
            provenance=_provenance(),
        )
        for index, label in enumerate(("Avery", "Jordan", "Morgan", "Riley"), start=1)
    ]
    memberships = [
        CaseDocumentMembership(
            id=f"membership-{index}",
            case_id=case.id,
            document_id=document.id,
            scope=WholeDocumentScope(),
            provenance=_provenance(),
        )
        for index, (case, document) in enumerate(zip(cases, documents), start=1)
    ]
    definition = CategoricalAttributeDefinition(
        id="role-family",
        name="Role family",
        subject_kind="case",
        case_kind="participant",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Fixture declaration",
        provenance=_provenance(),
        options=(
            AttributeOption(id="outside_case_scope", label="Coordination lead"),
            AttributeOption(id="support", label="Support role"),
        ),
    )
    assignments = [
        ConcreteAttributeAssignment(
            attribute_id=definition.id,
            subject_kind="case",
            subject_id=case.id,
            value="outside_case_scope" if index <= 2 else "support",
            provenance=_provenance(),
        )
        for index, case in enumerate(cases, start=1)
    ]
    return state, AnalysisSubjectConfigurationCandidate(
        cases=cases,
        memberships=memberships,
        attribute_definitions=[definition],
        attribute_assignments=assignments,
    )


def _install(
    state: ProjectState,
    candidate: AnalysisSubjectConfigurationCandidate,
) -> None:
    result = replace_analysis_subject_configuration(
        state,
        AnalysisSubjectConfigurationReplaceRequest(configuration=candidate),
    )
    assert result.configuration is not None
    assert result.configuration.revision == 1
    assert result.config_sha256 == configuration_sha256(result.configuration)


def _request(**overrides) -> AttributeComparisonRequest:
    return AttributeComparisonRequest(
        subject_kind="case",
        attribute_definition_id="role-family",
        code_id="VIS",
        **overrides,
    )


def test_configuration_digest_stale_and_destructive_omission_fail_without_mutation() -> None:
    state, candidate = _canonical_state()
    _install(state, candidate)
    original = state.analysis_subject_configuration.model_dump_json()

    with pytest.raises(AttributeAnalysisConflictError, match="digest is stale"):
        replace_analysis_subject_configuration(
            state,
            AnalysisSubjectConfigurationReplaceRequest(
                configuration=candidate,
                expected_config_sha256="0" * 64,
            ),
        )
    assert state.analysis_subject_configuration.model_dump_json() == original

    omitted = candidate.model_copy(
        update={
            "cases": candidate.cases[:-1],
            "memberships": candidate.memberships[:-1],
            "attribute_assignments": candidate.attribute_assignments[:-1],
        },
        deep=True,
    )
    with pytest.raises(AttributeAnalysisConflictError, match="cannot remove"):
        replace_analysis_subject_configuration(
            state,
            AnalysisSubjectConfigurationReplaceRequest(
                configuration=omitted,
                expected_config_sha256=configuration_sha256(
                    state.analysis_subject_configuration
                ),
            ),
        )
    assert state.analysis_subject_configuration.model_dump_json() == original


def test_configuration_round_trips_through_project_store(tmp_path) -> None:
    state, candidate = _canonical_state()
    _install(state, candidate)
    expected_digest = configuration_sha256(state.analysis_subject_configuration)

    store = ProjectStore(projects_dir=tmp_path)
    store.save(state)
    loaded = store.load(state.id)

    assert loaded.analysis_subject_configuration is not None
    assert loaded.analysis_subject_configuration.revision == 1
    assert configuration_sha256(loaded.analysis_subject_configuration) == expected_digest


def test_additive_update_increments_revision_and_can_disable_comparison() -> None:
    state, candidate = _canonical_state()
    _install(state, candidate)
    expected = configuration_sha256(state.analysis_subject_configuration)
    updated = candidate.model_copy(deep=True)
    updated.cases[0].label = "Avery updated"
    updated.attribute_definitions[0].comparison_allowed = False

    read = replace_analysis_subject_configuration(
        state,
        AnalysisSubjectConfigurationReplaceRequest(
            configuration=updated,
            expected_config_sha256=expected,
        ),
    )

    assert read.configuration is not None
    assert read.configuration.revision == 2
    assert read.configuration.cases[0].label == "Avery updated"
    with pytest.raises(AttributeAnalysisConflictError, match="does not permit"):
        project_attribute_comparison(state, _request())


def test_canonical_prevalence_uses_unique_cases_and_typed_collision_free_keys() -> None:
    state, candidate = _canonical_state()
    _install(state, candidate)

    result = project_attribute_comparison(state, _request())

    assert [
        (
            group.label,
            group.positive_subject_count,
            group.denominator_subject_count,
            group.application_count,
        )
        for group in result.groups
    ] == [
        ("Coordination lead", 2, 2, 2),
        ("Support role", 1, 2, 1),
    ]
    assert isinstance(result.groups[0].key, CategoricalOptionGroupKey)
    assert result.groups[0].key.option_id == "outside_case_scope"
    assert result.totals.positive_subject_count == 3
    assert result.totals.verified_application_count == 3

    page = project_attribute_comparison_evidence(
        state,
        AttributeComparisonEvidenceRequest(
            **_request().model_dump(),
            group_key=result.groups[0].key,
        ),
    )
    assert page.page_kind == "subject_group"
    assert [item.subject_id for item in page.subjects] == ["case-1", "case-2"]
    assert all(item.positive for item in page.subjects)


def test_known_human_layer_is_conflict_but_unknown_layer_is_schema_error() -> None:
    state, candidate = _canonical_state()
    _install(state, candidate)

    with pytest.raises(AttributeAnalysisConflictError, match="human_coverage_unavailable"):
        project_attribute_comparison(
            state,
            _request(layer=AnalysisLayer.HUMAN),
        )

    with pytest.raises(ValidationError):
        AttributeComparisonRequest(
            subject_kind="case",
            attribute_definition_id="role-family",
            code_id="VIS",
            layer="unknown",
        )


def test_excluding_all_missing_subjects_returns_null_zero_denominators() -> None:
    state, candidate = _canonical_state()
    candidate.attribute_assignments = [
        MissingAttributeAssignment(
            attribute_id="role-family",
            subject_kind="case",
            subject_id=case.id,
            reason="withheld",
            provenance=_provenance(),
        )
        for case in candidate.cases
    ]
    _install(state, candidate)

    result = project_attribute_comparison(
        state,
        _request(missing_policy="exclude_from_denominator"),
    )

    assert result.totals.denominator_subject_count == 0
    assert result.totals.excluded_missing_count == 4
    assert len(result.groups) == 2
    assert all(group.denominator_subject_count == 0 for group in result.groups)
    assert all(group.prevalence is None for group in result.groups)
    assert all(not group.evidence_available for group in result.groups)


def test_included_missing_and_not_recorded_remain_distinct_groups() -> None:
    state, candidate = _canonical_state()
    candidate.attribute_assignments = [
        *candidate.attribute_assignments[:2],
        MissingAttributeAssignment(
            attribute_id="role-family",
            subject_kind="case",
            subject_id="case-3",
            reason="withheld",
            provenance=_provenance(),
        ),
    ]
    _install(state, candidate)

    result = project_attribute_comparison(state, _request())

    assert [group.label for group in result.groups] == [
        "Coordination lead",
        "Support role",
        "Withheld",
        "Not recorded",
    ]
    assert result.groups[1].prevalence is None
    assert result.groups[2].positive_subject_count == 1
    assert isinstance(result.groups[3].key, NotRecordedGroupKey)
    assert result.groups[3].positive_subject_count == 0
    assert result.totals.explicit_missing_count == 1
    assert result.totals.not_recorded_count == 1


def test_incomplete_model_coverage_rejects_prevalence() -> None:
    state, candidate = _canonical_state()
    state.segments[-1].decision = None
    _install(state, candidate)

    with pytest.raises(AttributeAnalysisConflictError, match="Incomplete model coverage"):
        project_attribute_comparison(state, _request())


def test_one_case_with_repeated_interviews_counts_once() -> None:
    state, candidate = _canonical_state()
    document = Document(id="doc-5", name="Avery follow-up", content="More evidence.")
    state.corpus.documents.append(document)
    state.segments.append(
        Segment(
            id="segment-5",
            doc_id=document.id,
            index=0,
            start_char=0,
            end_char=len(document.content),
            text=document.content,
            decision="coded",
        )
    )
    state.code_applications.append(_application("app-5", document))
    candidate.memberships.append(
        CaseDocumentMembership(
            id="membership-5",
            case_id="case-1",
            document_id=document.id,
            scope=WholeDocumentScope(),
            provenance=_provenance(),
        )
    )
    _install(state, candidate)

    result = project_attribute_comparison(state, _request())

    assert result.groups[0].denominator_subject_count == 2
    assert result.groups[0].positive_subject_count == 2
    assert result.groups[0].application_count == 3


def test_model_decision_must_agree_with_retained_applications() -> None:
    state, candidate = _canonical_state()
    state.segments[0].decision = "no_code"
    _install(state, candidate)

    with pytest.raises(AttributeAnalysisIntegrityError, match="decision conflicts"):
        project_attribute_comparison(state, _request())


def test_unanchored_or_stale_selected_application_rejects() -> None:
    state, candidate = _canonical_state()
    state.code_applications[0].start_char = None
    state.code_applications[0].end_char = None
    state.code_applications[0].quote_hash = None
    _install(state, candidate)

    with pytest.raises(AttributeAnalysisIntegrityError, match="not source verified"):
        project_attribute_comparison(state, _request())

    state, candidate = _canonical_state()
    state.code_applications[0].codebook_version = 2
    _install(state, candidate)
    with pytest.raises(AttributeAnalysisIntegrityError, match="stale codebook"):
        project_attribute_comparison(state, _request())


def test_invalid_option_and_duplicate_assignment_reject_before_mutation() -> None:
    state, candidate = _canonical_state()
    candidate.attribute_assignments[0] = candidate.attribute_assignments[0].model_copy(
        update={"value": "missing-option"}
    )
    with pytest.raises(AttributeAnalysisConflictError, match="unknown option"):
        _install(state, candidate)
    assert state.analysis_subject_configuration is None

    state, candidate = _canonical_state()
    candidate.attribute_assignments.append(candidate.attribute_assignments[0])
    with pytest.raises(AttributeAnalysisConflictError, match="duplicate logical"):
        _install(state, candidate)
    assert state.analysis_subject_configuration is None


def test_document_boolean_comparison_uses_false_then_true_order() -> None:
    state, candidate = _canonical_state()
    definition = BooleanAttributeDefinition(
        id="document-wave",
        name="Later wave",
        subject_kind="document",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Fixture",
        provenance=_provenance(),
        true_label="Later",
        false_label="Earlier",
    )
    candidate.cases = []
    candidate.memberships = []
    candidate.attribute_definitions = [definition]
    candidate.attribute_assignments = [
        ConcreteAttributeAssignment(
            attribute_id=definition.id,
            subject_kind="document",
            subject_id=document.id,
            value=index >= 3,
            provenance=_provenance(),
        )
        for index, document in enumerate(state.corpus.documents, start=1)
    ]
    _install(state, candidate)

    result = project_attribute_comparison(
        state,
        AttributeComparisonRequest(
            subject_kind="document",
            attribute_definition_id=definition.id,
            code_id="VIS",
        ),
    )

    assert [group.label for group in result.groups] == ["Earlier", "Later"]
    assert [
        (group.positive_subject_count, group.denominator_subject_count)
        for group in result.groups
    ] == [(2, 2), (1, 2)]


def test_ordinal_comparison_preserves_declared_option_order() -> None:
    state, candidate = _canonical_state()
    definition = OrdinalAttributeDefinition(
        id="role-family",
        name="Experience",
        subject_kind="case",
        case_kind="participant",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Fixture",
        provenance=_provenance(),
        ordered_options=(
            AttributeOption(id="low", label="Low"),
            AttributeOption(id="medium", label="Medium"),
            AttributeOption(id="high", label="High"),
        ),
    )
    candidate.attribute_definitions = [definition]
    candidate.attribute_assignments = [
        ConcreteAttributeAssignment(
            attribute_id=definition.id,
            subject_kind="case",
            subject_id=case.id,
            value=value,
            provenance=_provenance(),
        )
        for case, value in zip(
            candidate.cases,
            ("high", "low", "medium", "high"),
        )
    ]
    _install(state, candidate)

    result = project_attribute_comparison(state, _request())

    assert [group.label for group in result.groups] == ["Low", "Medium", "High"]
    assert [
        (group.positive_subject_count, group.denominator_subject_count)
        for group in result.groups
    ] == [(1, 1), (1, 1), (1, 2)]


def test_focus_group_outside_scope_steps_down_and_overlap_rejects() -> None:
    document = Document(
        id="focus",
        name="Focus group",
        content="A visible.Interviewer visible.B quiet.",
    )
    boundaries = ((0, 10), (10, 30), (30, len(document.content)))
    segments = [
        Segment(
            id=f"focus-{index}",
            doc_id=document.id,
            index=index,
            start_char=start,
            end_char=end,
            text=document.content[start:end],
            decision="coded" if index < 2 else "no_code",
        )
        for index, (start, end) in enumerate(boundaries)
    ]

    def application(identifier: str, segment: Segment) -> CodeApplication:
        return CodeApplication(
            id=identifier,
            code_id="VIS",
            doc_id=document.id,
            quote_text=segment.text,
            start_char=segment.start_char,
            end_char=segment.end_char,
            quote_hash=hashlib.sha256(segment.text.encode()).hexdigest(),
            codebook_version=1,
        )

    state = ProjectState(
        id="focus-project",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(version=1, codes=[Code(id="VIS", name="Visibility")]),
        segments=segments,
        code_applications=[
            application("participant-app", segments[0]),
            application("interviewer-app", segments[1]),
        ],
    )
    cases = [
        CaseRecord(
            id="case-a",
            label="A",
            kind="participant",
            provenance=_provenance(),
        ),
        CaseRecord(
            id="case-b",
            label="B",
            kind="participant",
            provenance=_provenance(),
        ),
    ]
    definition = CategoricalAttributeDefinition(
        id="role-family",
        name="Role",
        subject_kind="case",
        case_kind="participant",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Fixture",
        provenance=_provenance(),
        options=(
            AttributeOption(id="one", label="One"),
            AttributeOption(id="two", label="Two"),
        ),
    )
    memberships = [
        CaseDocumentMembership(
            id="membership-a",
            case_id="case-a",
            document_id=document.id,
            scope=SegmentSetScope(segment_ids=(segments[0].id,)),
            provenance=_provenance(),
        ),
        CaseDocumentMembership(
            id="membership-b",
            case_id="case-b",
            document_id=document.id,
            scope=SegmentSetScope(segment_ids=(segments[2].id,)),
            provenance=_provenance(),
        ),
    ]
    candidate = AnalysisSubjectConfigurationCandidate(
        cases=cases,
        memberships=memberships,
        attribute_definitions=[definition],
        attribute_assignments=[
            ConcreteAttributeAssignment(
                attribute_id=definition.id,
                subject_kind="case",
                subject_id=case.id,
                value="one",
                provenance=_provenance(),
            )
            for case in cases
        ],
    )
    _install(state, candidate)

    result = project_attribute_comparison(state, _request())
    assert result.groups[0].positive_subject_count == 1
    assert result.totals.outside_case_scope_application_count == 1
    outside = project_attribute_comparison_evidence(
        state,
        AttributeComparisonEvidenceRequest(
            **_request().model_dump(),
            group_key=OutsideCaseScopeGroupKey(),
        ),
    )
    assert outside.page_kind == "outside_case_scope"
    assert [item.record_id for item in outside.applications] == ["interviewer-app"]

    state.analysis_subject_configuration.memberships[1].scope = SegmentSetScope(
        segment_ids=(segments[0].id, segments[2].id)
    )
    with pytest.raises(AttributeAnalysisConflictError, match="2 eligible subjects"):
        project_attribute_comparison(state, _request())


def test_dense_evidence_paging_keeps_comparison_identity() -> None:
    state = ProjectState(
        id="dense-project",
        codebook=Codebook(version=1, codes=[Code(id="VIS", name="Visibility")]),
    )
    cases = []
    memberships = []
    assignments = []
    for index in range(101):
        text = f"Evidence {index}."
        document = Document(id=f"doc-{index}", name=f"Doc {index}", content=text)
        state.corpus.documents.append(document)
        state.segments.append(
            Segment(
                id=f"segment-{index}",
                doc_id=document.id,
                index=0,
                start_char=0,
                end_char=len(text),
                text=text,
                decision="coded",
            )
        )
        state.code_applications.append(_application(f"app-{index}", document))
        case = CaseRecord(
            id=f"case-{index:03d}",
            label=f"Case {index:03d}",
            kind="participant",
            provenance=_provenance(),
        )
        cases.append(case)
        memberships.append(
            CaseDocumentMembership(
                id=f"membership-{index}",
                case_id=case.id,
                document_id=document.id,
                scope=WholeDocumentScope(),
                provenance=_provenance(),
            )
        )
        assignments.append(
            ConcreteAttributeAssignment(
                attribute_id="role-family",
                subject_kind="case",
                subject_id=case.id,
                value="one",
                provenance=_provenance(),
            )
        )
    definition = CategoricalAttributeDefinition(
        id="role-family",
        name="Role",
        subject_kind="case",
        case_kind="participant",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Fixture",
        provenance=_provenance(),
        options=(
            AttributeOption(id="one", label="One"),
            AttributeOption(id="two", label="Two"),
        ),
    )
    _install(
        state,
        AnalysisSubjectConfigurationCandidate(
            cases=cases,
            memberships=memberships,
            attribute_definitions=[definition],
            attribute_assignments=assignments,
        ),
    )
    result = project_attribute_comparison(state, _request())
    first = project_attribute_comparison_evidence(
        state,
        AttributeComparisonEvidenceRequest(
            **_request().model_dump(),
            group_key=result.groups[0].key,
            limit=100,
        ),
    )
    last = project_attribute_comparison_evidence(
        state,
        AttributeComparisonEvidenceRequest(
            **_request().model_dump(),
            group_key=result.groups[0].key,
            limit=100,
            offset=100,
        ),
    )

    assert first.comparison_id == last.comparison_id == result.comparison_id
    assert first.returned == 100
    assert last.returned == 1
    with pytest.raises(AttributeAnalysisPageError, match="beyond"):
        project_attribute_comparison_evidence(
            state,
            AttributeComparisonEvidenceRequest(
                **_request().model_dump(),
                group_key=result.groups[0].key,
                offset=102,
            ),
        )


def test_read_without_configuration_is_explicit_null() -> None:
    read = read_analysis_subject_configuration(ProjectState(id="empty"))
    assert read.configuration is None
    assert read.config_sha256 is None
