"""Focused contracts for Packet 7a source sequence projection."""

from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.sequence_projection import (
    SourceSequenceIdentityError,
    SourceSequenceIntegrityError,
    SourceSequenceQueryError,
    project_source_sequence,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    HumanCodingDecision,
    ManualCodingDisposition,
    ProjectState,
    Provenance,
    Segment,
)
from qc_clean.schemas.visual_analysis import AnalysisLayer


def _state() -> ProjectState:
    content = "Avery: First evidence.\nAvery: Second evidence.\nAvery: Third evidence."
    document = Document(id="doc-avery", name="avery.txt", content=content)
    lines = content.splitlines()
    segments = []
    cursor = 0
    for index, line in enumerate(lines):
        start = content.index(line, cursor)
        end = start + len(line)
        segments.append(
            Segment(
                id=f"segment-{index}",
                doc_id=document.id,
                index=2 - index,
                start_char=start,
                end_char=end,
                speaker="Avery",
                text=line,
                decision="coded",
            )
        )
        cursor = end
    return ProjectState(
        id="sequence-fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(id="VIS", name="Visibility"),
                Code(id="MON", name="Monitoring"),
                Code(id="FALL", name="Fallback"),
                Code(id="EMPTY", name="No applied evidence"),
            ]
        ),
        segments=segments,
        code_applications=[
            _application("a-vis", "VIS", document, "First evidence."),
            _application("a-mon", "MON", document, "Second evidence."),
            _application("a-fall", "FALL", document, "Third evidence."),
        ],
    )


def _application(
    identifier: str,
    code_id: str,
    document: Document,
    quote: str,
) -> CodeApplication:
    start = document.content.index(quote)
    end = start + len(quote)
    return CodeApplication(
        id=identifier,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=end,
        quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
        applied_by=Provenance.LLM,
        codebook_version=1,
    )


def test_sequence_uses_source_ranges_not_conflicting_segment_indexes() -> None:
    result = project_source_sequence(_state(), document_id="doc-avery")

    assert result.availability == "available"
    assert result.basis.coordinate_kind == "source_character_sequence"
    assert result.basis.time_semantics == "none"
    assert result.basis.coverage_semantics == "applied_records_only"
    assert [event.segment_id for event in result.events] == [
        "segment-0",
        "segment-1",
        "segment-2",
    ]
    assert [event.segment_index for event in result.events] == [2, 1, 0]
    assert result.matched_event_count == 3
    assert result.matched_record_count == 3


def test_direct_filter_is_identity_only_and_empty_is_stable() -> None:
    state = _state()
    state.corpus.documents[0].content += (
        "\nAvery: No applied evidence is only prose."
    )
    filtered = project_source_sequence(
        state,
        document_id="doc-avery",
        code_id="MON",
    )
    empty = project_source_sequence(
        state,
        document_id="doc-avery",
        code_id="EMPTY",
    )

    assert [event.segment_id for event in filtered.events] == ["segment-1"]
    assert filtered.events[0].applications[0].code_id == "MON"
    assert empty.events == []
    assert empty.matched_event_count == 0
    assert empty.sequence_id == project_source_sequence(
        state,
        document_id="doc-avery",
        code_id="EMPTY",
    ).sequence_id


def test_multiple_records_in_one_segment_remain_one_event() -> None:
    state = _state()
    state.code_applications.append(
        _application("a-vis-2", "VIS", state.corpus.documents[0], "First evidence.")
    )

    result = project_source_sequence(
        state,
        document_id="doc-avery",
        code_id="VIS",
    )

    assert result.matched_event_count == 1
    assert result.matched_record_count == 2
    assert [item.record_id for item in result.events[0].applications] == [
        "a-vis",
        "a-vis-2",
    ]


def test_human_layer_reports_applied_records_without_absence_claim() -> None:
    state = _state()
    document = state.corpus.documents[0]
    quote = "Second evidence."
    start = document.content.index(quote)
    state.human_coding_decisions.append(
        HumanCodingDecision(
            id="human-1",
            doc_id=document.id,
            start_char=start,
            end_char=start + len(quote),
            quote_text=quote,
            quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
            code_ids=["MON"],
            disposition=ManualCodingDisposition.APPLIED,
            actor="reviewer",
            codebook_version=1,
        )
    )

    result = project_source_sequence(
        state,
        document_id=document.id,
        layer=AnalysisLayer.HUMAN,
    )

    assert result.basis.coverage_semantics == "applied_records_only"
    assert result.matched_event_count == 1
    assert result.events[0].applications[0].layer == AnalysisLayer.HUMAN


def test_no_segments_is_explicit_only_when_no_records_exist() -> None:
    state = _state()
    state.segments = []
    state.code_applications = []

    result = project_source_sequence(state, document_id="doc-avery")

    assert result.availability == "no_canonical_segments"
    assert result.canonical_segment_count == 0
    assert result.events == []

    state.code_applications.append(
        _application("unmapped", "VIS", state.corpus.documents[0], "First evidence.")
    )
    with pytest.raises(SourceSequenceIntegrityError, match="no canonical segments"):
        project_source_sequence(state, document_id="doc-avery")


@pytest.mark.parametrize(
    "corruption",
    [
        "overlap",
        "range",
        "text",
        "duplicate",
        "negative_index",
        "duplicate_code",
        "duplicate_record",
    ],
)
def test_corrupt_segment_registry_fails_loud(corruption: str) -> None:
    state = _state()
    if corruption == "overlap":
        state.segments[1].start_char = state.segments[0].end_char - 1
    elif corruption == "range":
        state.segments[0].end_char = len(state.corpus.documents[0].content) + 1
    elif corruption == "text":
        state.segments[0].text = "changed"
    elif corruption == "duplicate":
        state.segments[1].id = state.segments[0].id
    elif corruption == "negative_index":
        state.segments[0].index = -1
    elif corruption == "duplicate_code":
        state.codebook.codes[1].id = state.codebook.codes[0].id
    else:
        state.code_applications[1].id = state.code_applications[0].id

    with pytest.raises(SourceSequenceIntegrityError):
        project_source_sequence(state, document_id="doc-avery")


def test_unanchored_stale_and_unmappable_records_fail_loud() -> None:
    unanchored = _state()
    unanchored.code_applications[0].start_char = None
    unanchored.code_applications[0].end_char = None
    unanchored.code_applications[0].quote_hash = None
    with pytest.raises(SourceSequenceIntegrityError, match="not source verified"):
        project_source_sequence(unanchored, document_id="doc-avery")

    stale = _state()
    stale.stale_recode_required = True
    with pytest.raises(SourceSequenceIntegrityError, match="stale"):
        project_source_sequence(stale, document_id="doc-avery")

    stale_record = _state()
    stale_record.code_applications[0].codebook_version = 2
    with pytest.raises(SourceSequenceIntegrityError, match="stale codebook"):
        project_source_sequence(stale_record, document_id="doc-avery")

    unmappable = _state()
    unmappable.segments = unmappable.segments[1:]
    with pytest.raises(SourceSequenceIntegrityError, match="maps to 0"):
        project_source_sequence(unmappable, document_id="doc-avery")


def test_unknown_identity_and_beyond_page_are_distinct() -> None:
    state = _state()
    with pytest.raises(SourceSequenceIdentityError, match="Unknown document"):
        project_source_sequence(state, document_id="missing")
    with pytest.raises(SourceSequenceIdentityError, match="Unknown active code"):
        project_source_sequence(state, document_id="doc-avery", code_id="missing")
    with pytest.raises(SourceSequenceQueryError, match="beyond"):
        project_source_sequence(state, document_id="doc-avery", offset=4)


def test_page_identity_is_stable_and_source_positions_are_bounded() -> None:
    state = _state()
    first = project_source_sequence(
        state,
        document_id="doc-avery",
        limit=1,
    )
    second = project_source_sequence(
        state,
        document_id="doc-avery",
        limit=1,
        offset=1,
    )

    assert first.sequence_id == second.sequence_id
    assert first.events[0].segment_id == "segment-0"
    assert second.events[0].segment_id == "segment-1"
    assert 0 <= first.events[0].source_position_fraction <= 1

    other_project = state.model_copy(deep=True)
    other_project.id = "different-project"
    assert project_source_sequence(
        other_project,
        document_id="doc-avery",
        limit=1,
    ).sequence_id != first.sequence_id


def test_dense_sequence_pages_after_complete_source_ordering() -> None:
    content = "\n".join(
        f"Avery: evidence {index:03d}" for index in range(101)
    )
    document = Document(id="dense-doc", name="dense.txt", content=content)
    state = ProjectState(
        id="dense-sequence",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="DENSE", name="Dense")]),
    )
    cursor = 0
    for index, line in enumerate(content.splitlines()):
        start = content.index(line, cursor)
        end = start + len(line)
        state.segments.append(
            Segment(
                id=f"dense-{index:03d}",
                doc_id=document.id,
                index=index,
                start_char=start,
                end_char=end,
                speaker="Avery",
                text=line,
                decision="coded",
            )
        )
        state.code_applications.append(
            _application(
                f"dense-application-{index:03d}",
                "DENSE",
                document,
                f"evidence {index:03d}",
            )
        )
        cursor = end

    first = project_source_sequence(
        state,
        document_id=document.id,
        limit=100,
    )
    second = project_source_sequence(
        state,
        document_id=document.id,
        limit=100,
        offset=100,
    )

    assert first.returned == 100
    assert second.returned == 1
    assert second.events[0].segment_id == "dense-100"
    assert first.sequence_id == second.sequence_id
