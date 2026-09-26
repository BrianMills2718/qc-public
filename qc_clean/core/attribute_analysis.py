"""Deterministic case/document attribute configuration and comparison services."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass

from qc_clean.core.analysis_projection import AnalysisProjectionError, evidence_records
from qc_clean.schemas.attribute_analysis import (
    AnalysisSubjectConfiguration,
    AnalysisSubjectConfigurationCandidate,
    AnalysisSubjectConfigurationRead,
    AnalysisSubjectConfigurationReplaceRequest,
    AttributeAssignment,
    AttributeComparisonBasis,
    AttributeComparisonEvidenceRequest,
    AttributeComparisonGroup,
    AttributeComparisonGroupKey,
    AttributeComparisonRead,
    AttributeComparisonRequest,
    AttributeComparisonSubjectEvidence,
    AttributeComparisonTotals,
    BooleanAttributeDefinition,
    BooleanValueGroupKey,
    CaseDocumentMembership,
    CategoricalAttributeDefinition,
    CategoricalOptionGroupKey,
    ConcreteAttributeAssignment,
    DiscreteAttributeDefinition,
    MissingAttributeAssignment,
    MissingGroupKey,
    NotRecordedGroupKey,
    OrdinalAttributeDefinition,
    OrdinalOptionGroupKey,
    OutsideCaseScopeEvidencePage,
    OutsideCaseScopeGroupKey,
    SegmentSetScope,
    SubjectGroupEvidencePage,
)
from qc_clean.schemas.domain import ProjectState, Segment
from qc_clean.schemas.visual_analysis import (
    AnalysisEvidenceRecord,
    AnalysisLayer,
    EvidenceIntegrity,
)


class AttributeAnalysisError(ValueError):
    """Base failure for attribute-analysis operations."""


class AttributeAnalysisIdentityError(AttributeAnalysisError):
    """A request references an unknown project object."""


class AttributeAnalysisConflictError(AttributeAnalysisError):
    """Valid input conflicts with current configuration or coverage."""


class AttributeAnalysisIntegrityError(AttributeAnalysisError):
    """Persisted project state cannot support an honest result."""


class AttributeAnalysisPageError(AttributeAnalysisError):
    """A requested evidence page lies beyond the complete result."""


@dataclass(frozen=True)
class _SegmentIndex:
    by_id: dict[str, Segment]
    by_document: dict[str, tuple[Segment, ...]]


@dataclass(frozen=True)
class _Subject:
    id: str
    label: str
    membership_ids: tuple[str, ...]
    document_ids: tuple[str, ...]
    segment_ids: tuple[str, ...]


@dataclass(frozen=True)
class _ProjectedComparison:
    read: AttributeComparisonRead
    subjects: dict[str, _Subject]
    subject_group_keys: dict[str, AttributeComparisonGroupKey]
    applications_by_subject: dict[str, tuple[AnalysisEvidenceRecord, ...]]
    outside_applications: tuple[AnalysisEvidenceRecord, ...]


_MISSING_REASON_ORDER = (
    "not_collected",
    "unknown",
    "not_applicable",
    "withheld",
)


def configuration_sha256(
    configuration: AnalysisSubjectConfiguration | None,
) -> str | None:
    """Return the canonical digest for one persisted configuration."""

    if configuration is None:
        return None
    return _digest(configuration.model_dump(mode="json"))


def read_analysis_subject_configuration(
    state: ProjectState,
) -> AnalysisSubjectConfigurationRead:
    """Return the current optional configuration and its canonical digest."""

    return AnalysisSubjectConfigurationRead(
        project_id=state.id,
        configuration=state.analysis_subject_configuration,
        config_sha256=configuration_sha256(state.analysis_subject_configuration),
    )


def replace_analysis_subject_configuration(
    state: ProjectState,
    request: AnalysisSubjectConfigurationReplaceRequest,
) -> AnalysisSubjectConfigurationRead:
    """Validate and replace configuration in memory without persisting state."""

    current = state.analysis_subject_configuration
    current_digest = configuration_sha256(current)
    if request.expected_config_sha256 != current_digest:
        raise AttributeAnalysisConflictError(
            "Analysis-subject configuration digest is stale"
        )
    _validate_candidate(state, request.configuration)
    if current is not None:
        _validate_additive_update(current, request.configuration)
    replacement = AnalysisSubjectConfiguration(
        **request.configuration.model_dump(mode="python"),
        revision=1 if current is None else current.revision + 1,
    )
    state.analysis_subject_configuration = replacement
    return read_analysis_subject_configuration(state)


def project_attribute_comparison(
    state: ProjectState,
    request: AttributeComparisonRequest,
) -> AttributeComparisonRead:
    """Return one complete denominator-honest attribute comparison."""

    return _project(state, request).read


def project_attribute_comparison_evidence(
    state: ProjectState,
    request: AttributeComparisonEvidenceRequest,
) -> SubjectGroupEvidencePage | OutsideCaseScopeEvidencePage:
    """Recompute a comparison and page one exact evidence group."""

    comparison_request = AttributeComparisonRequest(
        subject_kind=request.subject_kind,
        attribute_definition_id=request.attribute_definition_id,
        code_id=request.code_id,
        layer=request.layer,
        measure=request.measure,
        missing_policy=request.missing_policy,
    )
    projection = _project(state, comparison_request)
    if isinstance(request.group_key, OutsideCaseScopeGroupKey):
        rows = projection.outside_applications
        if not rows:
            raise AttributeAnalysisIdentityError(
                "Outside-case-scope evidence group is unavailable"
            )
        _validate_page(request.offset, len(rows))
        page = list(rows[request.offset : request.offset + request.limit])
        return OutsideCaseScopeEvidencePage(
            comparison_id=projection.read.comparison_id,
            group_key=request.group_key,
            total=len(rows),
            returned=len(page),
            limit=request.limit,
            offset=request.offset,
            applications=page,
        )

    group_signature = _group_key_signature(request.group_key)
    matching_group = next(
        (
            item
            for item in projection.read.groups
            if _group_key_signature(item.key) == group_signature
        ),
        None,
    )
    if matching_group is None:
        raise AttributeAnalysisIdentityError("Unknown comparison group")
    subject_ids = tuple(matching_group.subject_ids)
    _validate_page(request.offset, len(subject_ids))
    selected_ids = subject_ids[request.offset : request.offset + request.limit]
    subjects = [
        _subject_evidence(projection, subject_id)
        for subject_id in selected_ids
    ]
    return SubjectGroupEvidencePage(
        comparison_id=projection.read.comparison_id,
        group_key=request.group_key,
        total=len(subject_ids),
        returned=len(subjects),
        limit=request.limit,
        offset=request.offset,
        subjects=subjects,
    )


def _project(
    state: ProjectState,
    request: AttributeComparisonRequest,
) -> _ProjectedComparison:
    if request.layer == AnalysisLayer.HUMAN:
        raise AttributeAnalysisConflictError(
            "human_coverage_unavailable: human applications do not establish "
            "exhaustive selected-code coverage"
        )
    if state.stale_recode_required:
        raise AttributeAnalysisConflictError(
            "Analysis is stale: recoding is required before comparison"
        )
    configuration = state.analysis_subject_configuration
    if configuration is None:
        raise AttributeAnalysisConflictError(
            "Analysis-subject configuration has not been created"
        )
    candidate = AnalysisSubjectConfigurationCandidate(
        **configuration.model_dump(
            mode="python",
            exclude={"revision"},
        )
    )
    _validate_candidate(state, candidate)
    definition = _definition(configuration, request.attribute_definition_id)
    if request.subject_kind != definition.subject_kind:
        raise AttributeAnalysisConflictError(
            "Requested subject kind does not match the attribute definition"
        )
    if not definition.comparison_allowed:
        raise AttributeAnalysisConflictError(
            "Attribute definition does not permit comparison"
        )
    _active_code(state, request.code_id)
    segments = _segment_index(state)
    subjects = _subjects(state, configuration, definition, segments)
    assignments = {
        _assignment_key(item): item
        for item in configuration.attribute_assignments
        if item.attribute_id == definition.id
    }
    concrete_groups = _concrete_groups(definition)
    subject_group_keys: dict[str, AttributeComparisonGroupKey] = {}
    included_subject_ids: set[str] = set()
    concrete_count = explicit_missing_count = not_recorded_count = 0
    for subject_id in sorted(subjects):
        assignment = assignments.get((definition.id, definition.subject_kind, subject_id))
        if isinstance(assignment, ConcreteAttributeAssignment):
            concrete_count += 1
            key, _label = _concrete_assignment_group(definition, assignment)
            included_subject_ids.add(subject_id)
        elif isinstance(assignment, MissingAttributeAssignment):
            explicit_missing_count += 1
            key = MissingGroupKey(reason=assignment.reason)
            if request.missing_policy == "include_as_groups":
                included_subject_ids.add(subject_id)
        else:
            not_recorded_count += 1
            key = NotRecordedGroupKey()
            if request.missing_policy == "include_as_groups":
                included_subject_ids.add(subject_id)
        subject_group_keys[subject_id] = key

    for subject_id in sorted(included_subject_ids):
        missing_segments = [
            segment_id
            for segment_id in subjects[subject_id].segment_ids
            if segments.by_id[segment_id].decision not in {"coded", "no_code"}
        ]
        if missing_segments:
            raise AttributeAnalysisConflictError(
                "Incomplete model coverage for subject "
                f"{subject_id!r}: {len(missing_segments)} segment(s)"
            )

    try:
        records = evidence_records(state, AnalysisLayer.MODEL)
    except AnalysisProjectionError as exc:
        raise AttributeAnalysisIntegrityError(str(exc)) from exc
    records_by_segment: dict[str, list[AnalysisEvidenceRecord]] = defaultdict(list)
    for record in records:
        if record.integrity != EvidenceIntegrity.VERIFIED:
            raise AttributeAnalysisIntegrityError(
                f"Model application {record.record_id!r} is not source verified"
            )
        if record.codebook_version != state.codebook.version:
            raise AttributeAnalysisIntegrityError(
                f"Model application {record.record_id!r} uses a stale codebook version"
            )
        records_by_segment[_containing_segment(record, segments).id].append(record)
    denominator_segment_ids = {
        segment_id
        for subject_id in included_subject_ids
        for segment_id in subjects[subject_id].segment_ids
    }
    for segment_id in sorted(denominator_segment_ids):
        segment = segments.by_id[segment_id]
        has_applications = bool(records_by_segment.get(segment_id))
        if (segment.decision == "coded") != has_applications:
            raise AttributeAnalysisIntegrityError(
                f"Segment {segment_id!r} decision conflicts with model applications"
            )

    relevant_records = tuple(item for item in records if item.code_id == request.code_id)
    applications_by_subject_mutable: dict[
        str, list[AnalysisEvidenceRecord]
    ] = defaultdict(list)
    outside_applications: list[AnalysisEvidenceRecord] = []
    positive_subject_ids: set[str] = set()
    for record in relevant_records:
        segment = _containing_segment(record, segments)
        matched = [
            subject_id
            for subject_id, subject in subjects.items()
            if segment.id in subject.segment_ids
        ]
        if len(matched) > 1:
            raise AttributeAnalysisConflictError(
                f"Selected-code application {record.record_id!r} maps to "
                f"{len(matched)} eligible subjects"
            )
        if not matched:
            if request.subject_kind == "document":
                raise AttributeAnalysisIntegrityError(
                    f"Application {record.record_id!r} has no document subject"
                )
            outside_applications.append(record)
            continue
        subject_id = matched[0]
        applications_by_subject_mutable[subject_id].append(record)
        if subject_id in included_subject_ids:
            positive_subject_ids.add(subject_id)

    group_subjects: dict[str, list[str]] = defaultdict(list)
    group_keys: dict[str, AttributeComparisonGroupKey] = {}
    group_labels = dict(concrete_groups)
    for subject_id in sorted(included_subject_ids):
        key = subject_group_keys[subject_id]
        signature = _group_key_signature(key)
        group_keys[signature] = key
        group_subjects[signature].append(subject_id)
        if isinstance(key, MissingGroupKey):
            group_labels[signature] = key.reason.replace("_", " ").title()
        elif isinstance(key, NotRecordedGroupKey):
            group_labels[signature] = "Not recorded"

    groups: list[AttributeComparisonGroup] = []
    for key, label in _ordered_group_definitions(
        definition,
        group_keys,
        group_labels,
    ):
        signature = _group_key_signature(key)
        subject_ids = group_subjects.get(signature, [])
        positive = [item for item in subject_ids if item in positive_subject_ids]
        application_count = sum(
            len(applications_by_subject_mutable.get(item, ()))
            for item in subject_ids
        )
        denominator = len(subject_ids)
        groups.append(
            AttributeComparisonGroup(
                key=key,
                label=label,
                denominator_subject_count=denominator,
                positive_subject_count=len(positive),
                prevalence=None if denominator == 0 else len(positive) / denominator,
                application_count=application_count,
                subject_ids=subject_ids,
                evidence_available=denominator > 0,
            )
        )

    config_digest = configuration_sha256(configuration)
    if config_digest is None:
        raise AttributeAnalysisIntegrityError("Configuration digest is unavailable")
    totals = AttributeComparisonTotals(
        configured_subject_count=len(subjects),
        denominator_subject_count=len(included_subject_ids),
        positive_subject_count=len(positive_subject_ids),
        verified_application_count=len(relevant_records),
        outside_case_scope_application_count=len(outside_applications),
        outside_case_scope_evidence_available=bool(outside_applications),
        concrete_value_count=concrete_count,
        explicit_missing_count=explicit_missing_count,
        not_recorded_count=not_recorded_count,
        excluded_missing_count=(
            explicit_missing_count + not_recorded_count
            if request.missing_policy == "exclude_from_denominator"
            else 0
        ),
    )
    basis = AttributeComparisonBasis(
        layer=request.layer,
        direct_code_id=request.code_id,
        codebook_version=state.codebook.version,
        subject_kind=request.subject_kind,
        case_kind=definition.case_kind,
        attribute_definition_id=definition.id,
        configuration_revision=configuration.revision,
        config_sha256=config_digest,
        missing_policy=request.missing_policy,
    )
    comparison_id = _digest(
        {
            "request": request.model_dump(mode="json"),
            "basis": basis.model_dump(mode="json"),
            "documents": [
                {
                    "id": item.id,
                    "content_sha256": hashlib.sha256(
                        item.content.encode("utf-8")
                    ).hexdigest(),
                }
                for item in sorted(state.corpus.documents, key=lambda row: row.id)
            ],
            "segments": [
                item.model_dump(mode="json")
                for item in sorted(state.segments, key=lambda row: (row.doc_id, row.index, row.id))
            ],
            "applications": [
                item.model_dump(mode="json")
                for item in relevant_records
            ],
            "groups": [item.model_dump(mode="json") for item in groups],
            "totals": totals.model_dump(mode="json"),
        }
    )
    read = AttributeComparisonRead(
        project_id=state.id,
        comparison_id=comparison_id,
        basis=basis,
        groups=groups,
        totals=totals,
    )
    applications_by_subject = {
        key: tuple(
            sorted(
                value,
                key=lambda row: (
                    row.document_id,
                    row.start_char if row.start_char is not None else -1,
                    row.record_id,
                ),
            )
        )
        for key, value in applications_by_subject_mutable.items()
    }
    return _ProjectedComparison(
        read=read,
        subjects=subjects,
        subject_group_keys=subject_group_keys,
        applications_by_subject=applications_by_subject,
        outside_applications=tuple(outside_applications),
    )


def _validate_candidate(
    state: ProjectState,
    candidate: AnalysisSubjectConfigurationCandidate,
) -> None:
    documents = {item.id: item for item in state.corpus.documents}
    if len(documents) != len(state.corpus.documents):
        raise AttributeAnalysisIntegrityError("Project contains duplicate document IDs")
    segments = {item.id: item for item in state.segments}
    if len(segments) != len(state.segments):
        raise AttributeAnalysisIntegrityError("Project contains duplicate segment IDs")
    cases = _unique(candidate.cases, "case")
    memberships = _unique(candidate.memberships, "membership")
    definitions = _unique(candidate.attribute_definitions, "attribute definition")
    for membership in memberships.values():
        if membership.case_id not in cases:
            raise AttributeAnalysisConflictError(
                f"Membership {membership.id!r} references an unknown case"
            )
        if membership.document_id not in documents:
            raise AttributeAnalysisConflictError(
                f"Membership {membership.id!r} references an unknown document"
            )
        if isinstance(membership.scope, SegmentSetScope):
            for segment_id in membership.scope.segment_ids:
                segment = segments.get(segment_id)
                if segment is None or segment.doc_id != membership.document_id:
                    raise AttributeAnalysisConflictError(
                        f"Membership {membership.id!r} references a segment "
                        "outside its document"
                    )
    seen_assignments: set[tuple[str, str, str]] = set()
    for assignment in candidate.attribute_assignments:
        key = _assignment_key(assignment)
        if key in seen_assignments:
            raise AttributeAnalysisConflictError(
                "Attribute assignments contain a duplicate logical identity"
            )
        seen_assignments.add(key)
        definition = definitions.get(assignment.attribute_id)
        if definition is None:
            raise AttributeAnalysisConflictError(
                "Attribute assignment references an unknown definition"
            )
        if assignment.subject_kind != definition.subject_kind:
            raise AttributeAnalysisConflictError(
                "Attribute assignment subject kind conflicts with its definition"
            )
        if assignment.subject_kind == "case":
            case = cases.get(assignment.subject_id)
            if case is None or case.kind != definition.case_kind:
                raise AttributeAnalysisConflictError(
                    "Attribute assignment references an ineligible case"
                )
        elif assignment.subject_id not in documents:
            raise AttributeAnalysisConflictError(
                "Attribute assignment references an unknown document"
            )
        if isinstance(assignment, ConcreteAttributeAssignment):
            _concrete_assignment_group(definition, assignment)


def _validate_additive_update(
    current: AnalysisSubjectConfiguration,
    candidate: AnalysisSubjectConfigurationCandidate,
) -> None:
    current_cases = {item.id: item for item in current.cases}
    candidate_cases = {item.id: item for item in candidate.cases}
    current_memberships = {item.id: item for item in current.memberships}
    candidate_memberships = {item.id: item for item in candidate.memberships}
    current_definitions = {item.id: item for item in current.attribute_definitions}
    candidate_definitions = {item.id: item for item in candidate.attribute_definitions}
    current_assignments = {_assignment_key(item): item for item in current.attribute_assignments}
    candidate_assignments = {
        _assignment_key(item): item for item in candidate.attribute_assignments
    }
    _require_retained(current_cases, candidate_cases, "case")
    _require_retained(current_memberships, candidate_memberships, "membership")
    _require_retained(current_definitions, candidate_definitions, "attribute definition")
    _require_retained(current_assignments, candidate_assignments, "attribute assignment")
    for identity, old in current_cases.items():
        new = candidate_cases[identity]
        if old.kind != new.kind or old.provenance != new.provenance:
            raise AttributeAnalysisConflictError(
                f"Existing case {identity!r} has immutable-field changes"
            )
    for identity, old in current_memberships.items():
        new = candidate_memberships[identity]
        if (
            old.case_id != new.case_id
            or old.document_id != new.document_id
            or old.provenance != new.provenance
        ):
            raise AttributeAnalysisConflictError(
                f"Existing membership {identity!r} has immutable-field changes"
            )
    for identity, old in current_definitions.items():
        new = candidate_definitions[identity]
        if (
            old.subject_kind != new.subject_kind
            or old.case_kind != new.case_kind
            or old.value_type != new.value_type
            or old.provenance != new.provenance
        ):
            raise AttributeAnalysisConflictError(
                f"Existing attribute definition {identity!r} has immutable-field changes"
            )
        old_options = _definition_options(old)
        new_options = _definition_options(new)
        _require_retained(old_options, new_options, "attribute option")
    for identity, old in current_assignments.items():
        if old.provenance != candidate_assignments[identity].provenance:
            raise AttributeAnalysisConflictError(
                f"Existing assignment {identity!r} has immutable provenance"
            )


def _definition(
    configuration: AnalysisSubjectConfiguration,
    definition_id: str,
) -> DiscreteAttributeDefinition:
    definition = next(
        (
            item
            for item in configuration.attribute_definitions
            if item.id == definition_id
        ),
        None,
    )
    if definition is None:
        raise AttributeAnalysisIdentityError(
            f"Unknown attribute definition: {definition_id}"
        )
    return definition


def _active_code(state: ProjectState, code_id: str) -> None:
    active_ids = [item.id for item in state.codebook.codes if not item.deprecated]
    if len(active_ids) != len(set(active_ids)):
        raise AttributeAnalysisIntegrityError(
            "Active codebook contains duplicate code IDs"
        )
    if code_id not in active_ids:
        raise AttributeAnalysisIdentityError(f"Unknown active code: {code_id}")


def _segment_index(state: ProjectState) -> _SegmentIndex:
    documents = {item.id: item for item in state.corpus.documents}
    by_id: dict[str, Segment] = {}
    by_document_mutable: dict[str, list[Segment]] = defaultdict(list)
    for segment in state.segments:
        if segment.id in by_id:
            raise AttributeAnalysisIntegrityError("Project contains duplicate segment IDs")
        document = documents.get(segment.doc_id)
        if document is None:
            raise AttributeAnalysisIntegrityError(
                f"Segment {segment.id!r} references an unknown document"
            )
        if (
            segment.index < 0
            or segment.start_char < 0
            or segment.end_char <= segment.start_char
            or segment.end_char > len(document.content)
            or document.content[segment.start_char : segment.end_char] != segment.text
        ):
            raise AttributeAnalysisIntegrityError(
                f"Segment {segment.id!r} does not round-trip to source"
            )
        by_id[segment.id] = segment
        by_document_mutable[segment.doc_id].append(segment)
    by_document: dict[str, tuple[Segment, ...]] = {}
    for document_id, document in documents.items():
        rows = sorted(
            by_document_mutable.get(document_id, ()),
            key=lambda item: (item.index, item.start_char, item.id),
        )
        if document.content.strip() and not rows:
            raise AttributeAnalysisIntegrityError(
                f"Document {document_id!r} has no canonical segments"
            )
        if [item.index for item in rows] != list(range(len(rows))):
            raise AttributeAnalysisIntegrityError(
                f"Document {document_id!r} has non-contiguous segment indices"
            )
        for previous, current in zip(rows, rows[1:]):
            if previous.end_char > current.start_char:
                raise AttributeAnalysisIntegrityError(
                    f"Document {document_id!r} contains overlapping segments"
                )
        by_document[document_id] = tuple(rows)
    return _SegmentIndex(by_id=by_id, by_document=by_document)


def _subjects(
    state: ProjectState,
    configuration: AnalysisSubjectConfiguration,
    definition: DiscreteAttributeDefinition,
    segments: _SegmentIndex,
) -> dict[str, _Subject]:
    if definition.subject_kind == "document":
        return {
            document.id: _Subject(
                id=document.id,
                label=document.name,
                membership_ids=(),
                document_ids=(document.id,),
                segment_ids=tuple(
                    item.id for item in segments.by_document.get(document.id, ())
                ),
            )
            for document in sorted(
                state.corpus.documents,
                key=lambda item: (item.name.casefold(), item.id),
            )
        }
    memberships_by_case: dict[str, list[CaseDocumentMembership]] = defaultdict(list)
    for membership in configuration.memberships:
        memberships_by_case[membership.case_id].append(membership)
    result: dict[str, _Subject] = {}
    for case in sorted(
        (
            item
            for item in configuration.cases
            if item.kind == definition.case_kind
        ),
        key=lambda item: (item.label.casefold(), item.id),
    ):
        memberships = sorted(
            memberships_by_case.get(case.id, ()),
            key=lambda item: item.id,
        )
        if not memberships:
            raise AttributeAnalysisConflictError(
                f"Eligible case {case.id!r} has no source membership"
            )
        segment_ids: set[str] = set()
        document_ids: set[str] = set()
        for membership in memberships:
            document_ids.add(membership.document_id)
            if isinstance(membership.scope, SegmentSetScope):
                segment_ids.update(membership.scope.segment_ids)
            else:
                segment_ids.update(
                    item.id
                    for item in segments.by_document.get(membership.document_id, ())
                )
        if not segment_ids:
            raise AttributeAnalysisConflictError(
                f"Eligible case {case.id!r} has no canonical source segments"
            )
        result[case.id] = _Subject(
            id=case.id,
            label=case.label,
            membership_ids=tuple(item.id for item in memberships),
            document_ids=tuple(sorted(document_ids)),
            segment_ids=tuple(sorted(segment_ids)),
        )
    return result


def _concrete_groups(
    definition: DiscreteAttributeDefinition,
) -> list[tuple[str, str]]:
    if isinstance(definition, CategoricalAttributeDefinition):
        return [
            (
                _group_key_signature(CategoricalOptionGroupKey(option_id=item.id)),
                item.label,
            )
            for item in definition.options
        ]
    if isinstance(definition, OrdinalAttributeDefinition):
        return [
            (
                _group_key_signature(OrdinalOptionGroupKey(option_id=item.id)),
                item.label,
            )
            for item in definition.ordered_options
        ]
    return [
        (
            _group_key_signature(BooleanValueGroupKey(value=False)),
            definition.false_label,
        ),
        (
            _group_key_signature(BooleanValueGroupKey(value=True)),
            definition.true_label,
        ),
    ]


def _ordered_group_definitions(
    definition: DiscreteAttributeDefinition,
    group_keys: dict[str, AttributeComparisonGroupKey],
    labels: dict[str, str],
) -> list[tuple[AttributeComparisonGroupKey, str]]:
    concrete: list[tuple[AttributeComparisonGroupKey, str]] = []
    if isinstance(definition, CategoricalAttributeDefinition):
        concrete = [
            (CategoricalOptionGroupKey(option_id=item.id), item.label)
            for item in definition.options
        ]
    elif isinstance(definition, OrdinalAttributeDefinition):
        concrete = [
            (OrdinalOptionGroupKey(option_id=item.id), item.label)
            for item in definition.ordered_options
        ]
    else:
        concrete = [
            (BooleanValueGroupKey(value=False), definition.false_label),
            (BooleanValueGroupKey(value=True), definition.true_label),
        ]
    extras: list[tuple[AttributeComparisonGroupKey, str]] = []
    for reason in _MISSING_REASON_ORDER:
        key = MissingGroupKey(reason=reason)
        signature = _group_key_signature(key)
        if signature in group_keys:
            extras.append((group_keys[signature], labels[signature]))
    not_recorded = NotRecordedGroupKey()
    signature = _group_key_signature(not_recorded)
    if signature in group_keys:
        extras.append((group_keys[signature], labels[signature]))
    return concrete + extras


def _concrete_assignment_group(
    definition: DiscreteAttributeDefinition,
    assignment: ConcreteAttributeAssignment,
) -> tuple[AttributeComparisonGroupKey, str]:
    if isinstance(definition, CategoricalAttributeDefinition):
        if not isinstance(assignment.value, str):
            raise AttributeAnalysisConflictError(
                "Categorical attribute assignment requires an option ID"
            )
        option = next(
            (item for item in definition.options if item.id == assignment.value),
            None,
        )
        if option is None:
            raise AttributeAnalysisConflictError(
                "Categorical assignment references an unknown option"
            )
        return CategoricalOptionGroupKey(option_id=option.id), option.label
    if isinstance(definition, OrdinalAttributeDefinition):
        if not isinstance(assignment.value, str):
            raise AttributeAnalysisConflictError(
                "Ordinal attribute assignment requires an option ID"
            )
        option = next(
            (
                item
                for item in definition.ordered_options
                if item.id == assignment.value
            ),
            None,
        )
        if option is None:
            raise AttributeAnalysisConflictError(
                "Ordinal assignment references an unknown option"
            )
        return OrdinalOptionGroupKey(option_id=option.id), option.label
    if not isinstance(assignment.value, bool):
        raise AttributeAnalysisConflictError(
            "Boolean attribute assignment requires a Boolean value"
        )
    return (
        BooleanValueGroupKey(value=assignment.value),
        definition.true_label if assignment.value else definition.false_label,
    )


def _containing_segment(
    record: AnalysisEvidenceRecord,
    segments: _SegmentIndex,
) -> Segment:
    containing = [
        item
        for item in segments.by_document.get(record.document_id, ())
        if record.start_char is not None
        and record.end_char is not None
        and item.start_char <= record.start_char
        and record.end_char <= item.end_char
    ]
    if len(containing) != 1:
        raise AttributeAnalysisIntegrityError(
            f"Application {record.record_id!r} must map to exactly one canonical segment"
        )
    return containing[0]


def _subject_evidence(
    projection: _ProjectedComparison,
    subject_id: str,
) -> AttributeComparisonSubjectEvidence:
    subject = projection.subjects[subject_id]
    applications = list(projection.applications_by_subject.get(subject_id, ()))
    return AttributeComparisonSubjectEvidence(
        subject_id=subject.id,
        subject_label=subject.label,
        membership_ids=list(subject.membership_ids),
        document_ids=list(subject.document_ids),
        segment_ids=list(subject.segment_ids),
        positive=bool(applications),
        applications=applications,
    )


def _assignment_key(
    assignment: AttributeAssignment,
) -> tuple[str, str, str]:
    return (
        assignment.attribute_id,
        assignment.subject_kind,
        assignment.subject_id,
    )


def _definition_options(
    definition: DiscreteAttributeDefinition,
) -> dict[str, object]:
    if isinstance(definition, CategoricalAttributeDefinition):
        return {item.id: item for item in definition.options}
    if isinstance(definition, OrdinalAttributeDefinition):
        return {item.id: item for item in definition.ordered_options}
    return {}


def _unique(items: list[object], label: str) -> dict[str, object]:
    result: dict[str, object] = {}
    for item in items:
        identity = getattr(item, "id")
        if identity in result:
            raise AttributeAnalysisConflictError(
                f"Configuration contains duplicate {label} ID: {identity}"
            )
        result[identity] = item
    return result


def _require_retained(
    current: dict[object, object],
    candidate: dict[object, object],
    label: str,
) -> None:
    missing = set(current) - set(candidate)
    if missing:
        raise AttributeAnalysisConflictError(
            f"Slice 6a cannot remove existing {label}: {sorted(str(item) for item in missing)}"
        )


def _validate_page(offset: int, total: int) -> None:
    if offset > total:
        raise AttributeAnalysisPageError(
            f"Evidence offset {offset} is beyond the {total} available row(s)"
        )


def _group_key_signature(key: AttributeComparisonGroupKey) -> str:
    return json.dumps(
        key.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
    )


def _digest(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
