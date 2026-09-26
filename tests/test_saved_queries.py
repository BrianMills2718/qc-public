"""Deterministic contract tests for Packet 5 saved evidence queries."""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from qc_clean.core.saved_queries import (
    SavedQueryConflictError,
    SavedQueryIntegrityError,
    SavedQueryPageError,
    SavedQueryStaleError,
    create_saved_query,
    delete_saved_query,
    run_saved_query,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Segment,
)
from qc_clean.schemas.saved_queries import (
    CanonicalSegmentProximity,
    SavedEvidenceQueryAst,
    SavedEvidenceQueryCreateRequest,
)


def _application(
    record_id: str,
    code_id: str,
    document: Document,
    quote: str,
) -> CodeApplication:
    start = document.content.index(quote)
    return CodeApplication(
        id=record_id,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        codebook_version=1,
    )


def _state() -> ProjectState:
    lines = (
        "Visibility and monitoring overlap.",
        "Visibility only.",
        "Monitoring later.",
        "Excluded visibility.",
    )
    content = "\n".join(lines)
    document = Document(id="doc-1", name="Interview.txt", content=content)
    segments = []
    cursor = 0
    for index, line in enumerate(lines):
        segments.append(
            Segment(
                id=f"segment-{index}",
                doc_id=document.id,
                index=index,
                start_char=cursor,
                end_char=cursor + len(line),
                text=line,
                decision="coded",
            )
        )
        cursor += len(line) + 1
    return ProjectState(
        id="saved-query-fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(id="VISIBILITY", name="Visibility"),
                Code(id="MONITORING", name="Monitoring"),
                Code(id="EXCLUDED", name="Excluded"),
            ]
        ),
        segments=segments,
        code_applications=[
            _application("V0", "VISIBILITY", document, lines[0]),
            _application("M0", "MONITORING", document, lines[0]),
            _application("V1", "VISIBILITY", document, lines[1]),
            _application("M2", "MONITORING", document, lines[2]),
            _application("V3", "VISIBILITY", document, lines[3]),
            _application("X3", "EXCLUDED", document, lines[3]),
        ],
    )


def _request(
    *,
    name: str = "Visibility and monitoring",
    operator: str = "and",
    include: tuple[str, ...] = ("VISIBILITY", "MONITORING"),
    exclude: tuple[str, ...] = (),
    distance: int | None = None,
) -> SavedEvidenceQueryCreateRequest:
    return SavedEvidenceQueryCreateRequest(
        name=name,
        ast=SavedEvidenceQueryAst(
            operator=operator,
            include_code_ids=include,
            exclude_code_ids=exclude,
            proximity=(
                CanonicalSegmentProximity(max_segment_distance=distance)
                if distance is not None
                else None
            ),
        ),
    )


def test_and_query_saves_reruns_with_exact_step_down_and_stable_identity() -> None:
    state = _state()
    query = create_saved_query(state, _request())

    first = run_saved_query(state, query.id)
    second = run_saved_query(state, query.id)

    assert first == second
    assert first.total == 1
    assert first.matches[0].segments[0].segment_id == "segment-0"
    assert [item.record_id for item in first.matches[0].evidence] == ["M0", "V0"]
    assert first.matches[0].segments[0].text == (
        state.corpus.documents[0].content[
            first.matches[0].start_char : first.matches[0].end_char
        ]
    )
    restored = ProjectState.model_validate_json(state.model_dump_json())
    assert run_saved_query(restored, query.id).result_id == first.result_id


def test_or_and_positive_scoped_exclusion_have_explicit_segment_semantics() -> None:
    state = _state()
    query = create_saved_query(
        state,
        _request(
            name="Either, excluding excluded",
            operator="or",
            exclude=("EXCLUDED",),
        ),
    )

    result = run_saved_query(state, query.id)

    assert [item.segments[0].segment_id for item in result.matches] == [
        "segment-0",
        "segment-1",
        "segment-2",
    ]


def test_proximity_uses_ordered_same_document_segment_distance() -> None:
    state = _state()
    query = create_saved_query(state, _request(distance=1))

    result = run_saved_query(state, query.id)

    assert [
        tuple(segment.segment_id for segment in match.segments)
        for match in result.matches
    ] == [
        ("segment-0",),
        ("segment-0", "segment-1"),
        ("segment-1", "segment-2"),
        ("segment-2", "segment-3"),
    ]


def test_proximity_never_combines_codes_across_documents() -> None:
    state = _state()
    second = Document(
        id="doc-2",
        name="Second.txt",
        content="Monitoring elsewhere.",
    )
    state.corpus.documents.append(second)
    state.segments.append(
        Segment(
            id="segment-second",
            doc_id=second.id,
            index=0,
            start_char=0,
            end_char=len(second.content),
            text=second.content,
        )
    )
    state.code_applications = [
        item for item in state.code_applications if item.code_id != "MONITORING"
    ]
    state.code_applications.append(
        _application("M_SECOND", "MONITORING", second, second.content)
    )
    query = create_saved_query(state, _request(distance=10))

    assert run_saved_query(state, query.id).matches == []


def test_query_paging_does_not_change_complete_result_identity() -> None:
    state = _state()
    query = create_saved_query(
        state,
        _request(name="Either", operator="or"),
    )

    first = run_saved_query(state, query.id, limit=2)
    second = run_saved_query(state, query.id, limit=2, offset=2)

    assert first.result_id == second.result_id
    assert first.total == second.total == 4
    assert {item.match_id for item in first.matches}.isdisjoint(
        item.match_id for item in second.matches
    )
    with pytest.raises(SavedQueryPageError, match="beyond"):
        run_saved_query(state, query.id, offset=5)


def test_compatible_application_change_updates_result_identity() -> None:
    state = _state()
    query = create_saved_query(state, _request())
    before = run_saved_query(state, query.id)
    state.code_applications[0].speaker = "Changed speaker metadata"

    after = run_saved_query(state, query.id)

    assert after.total == before.total
    assert after.result_id != before.result_id
    assert after.matches[0].match_id != before.matches[0].match_id


def test_stale_codebook_source_and_recode_states_fail_without_query_mutation() -> None:
    state = _state()
    query = create_saved_query(state, _request())
    original = state.saved_evidence_queries.copy()

    state.stale_recode_required = True
    with pytest.raises(SavedQueryStaleError, match="recoding"):
        run_saved_query(state, query.id)
    assert state.saved_evidence_queries == original

    state.stale_recode_required = False
    state.codebook.version += 1
    with pytest.raises(SavedQueryStaleError, match="codebook version"):
        run_saved_query(state, query.id)

    state.codebook.version -= 1
    state.segments[0].text = "corrupt"
    with pytest.raises(SavedQueryIntegrityError, match="no longer matches source"):
        run_saved_query(state, query.id)


def test_unanchored_relevant_application_fails_complete_run() -> None:
    state = _state()
    query = create_saved_query(state, _request())
    state.code_applications.append(
        CodeApplication(
            id="unanchored",
            code_id="VISIBILITY",
            doc_id="doc-1",
            quote_text="legacy",
        )
    )

    with pytest.raises(SavedQueryIntegrityError, match="not source verified"):
        run_saved_query(state, query.id)


def test_malformed_segment_universe_fails_before_query_write() -> None:
    state = _state()
    state.segments[1].index = 3

    with pytest.raises(SavedQueryIntegrityError, match="contiguous"):
        create_saved_query(state, _request())
    assert state.saved_evidence_queries == []


def test_invalid_ast_duplicate_name_and_delete_are_fail_loud() -> None:
    with pytest.raises(ValidationError, match="exactly two"):
        _request(include=("VISIBILITY",), distance=1)
    with pytest.raises(ValidationError, match="disjoint"):
        _request(exclude=("VISIBILITY",))

    state = _state()
    query = create_saved_query(state, _request())
    with pytest.raises(SavedQueryConflictError, match="already exists"):
        create_saved_query(state, _request(name=query.name.upper()))

    assert delete_saved_query(state, query.id) == query
    assert state.saved_evidence_queries == []
