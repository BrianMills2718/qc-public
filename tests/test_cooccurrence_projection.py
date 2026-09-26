import hashlib

import pytest

from qc_clean.core.cooccurrence_projection import (
    CooccurrenceIntegrityError,
    project_asserted_relationship_evidence,
    project_asserted_relationships,
    project_cooccurrence_evidence_page,
    project_segment_cooccurrence,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    CodeRelationship,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Segment,
)


def _application(
    app_id: str,
    code_id: str,
    text: str,
    start: int,
    *,
    document_id: str = "d",
) -> CodeApplication:
    return CodeApplication(
        id=app_id,
        code_id=code_id,
        doc_id=document_id,
        quote_text=text,
        start_char=start,
        end_char=start + len(text),
        quote_hash=hashlib.sha256(text.encode()).hexdigest(),
    )


def _shared_segment_state() -> ProjectState:
    document = Document(id="d", name="d", content="alpha beta")
    return ProjectState(
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="A", name="A"), Code(id="B", name="B")]),
        segments=[
            Segment(
                id="s",
                doc_id="d",
                start_char=0,
                end_char=len(document.content),
                text=document.content,
            )
        ],
        code_applications=[
            _application("a", "A", "alpha", 0),
            _application("b", "B", "beta", 6),
        ],
    )


def test_segment_cooccurrence_uses_shared_segment_and_typed_source_records():
    state = _shared_segment_state()
    state.code_applications.extend(
        [
            _application("a2", "A", "alpha", 0),
            _application("b2", "B", "beta", 6),
        ]
    )

    edge = project_segment_cooccurrence(state)[0]
    assert edge["edge_kind"] == "derived_cooccurrence"
    assert edge["segment_denominator"] == 1
    assert edge["application_ids"] == ["a", "a2", "b", "b2"]

    page = project_cooccurrence_evidence_page(
        state,
        left_code_id="B",
        right_code_id="A",
    )
    assert len(page["segments"][0]["left_applications"]) == 2
    assert len(page["segments"][0]["right_applications"]) == 2
    left = page["segments"][0]["left_applications"][0]
    right = page["segments"][0]["right_applications"][0]
    assert left["record_id"] == "a"
    assert right["record_id"] == "b"
    assert left["document_name"] == "d"
    assert left["integrity"] == "verified"
    assert left["quote_hash"] == hashlib.sha256(b"alpha").hexdigest()


def test_different_segments_do_not_cooccur_and_lexical_mentions_do_not_decide():
    document = Document(
        id="d",
        name="d",
        content="alpha mentions code B\nbeta",
    )
    state = ProjectState(
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="A", name="A"), Code(id="B", name="B")]),
        segments=[
            Segment(
                id="one",
                doc_id="d",
                start_char=0,
                end_char=21,
                text="alpha mentions code B",
            ),
            Segment(id="two", doc_id="d", start_char=22, end_char=26, text="beta"),
        ],
        code_applications=[
            _application("a", "A", "alpha", 0),
            _application("b", "B", "beta", 22),
        ],
    )

    assert project_segment_cooccurrence(state) == []

    state.segments = []
    with pytest.raises(CooccurrenceIntegrityError, match="exactly one canonical"):
        project_segment_cooccurrence(state)


def test_corrupt_segment_fails_before_counting():
    document = Document(id="d", name="d", content="alpha")
    state = ProjectState(
        corpus=Corpus(documents=[document]),
        segments=[
            Segment(id="s", doc_id="d", start_char=0, end_char=5, text="wrong")
        ],
    )

    with pytest.raises(CooccurrenceIntegrityError, match="no longer matches source"):
        project_segment_cooccurrence(state)


def test_corrupt_application_and_ambiguous_segment_membership_fail():
    state = _shared_segment_state()
    state.code_applications[0].quote_hash = "wrong"
    with pytest.raises(CooccurrenceIntegrityError, match="quote hash does not match source"):
        project_segment_cooccurrence(state)

    state = _shared_segment_state()
    state.segments.append(
        Segment(id="duplicate", doc_id="d", start_char=0, end_char=10, text="alpha beta")
    )
    with pytest.raises(CooccurrenceIntegrityError, match="exactly one canonical"):
        project_segment_cooccurrence(state)


def test_pair_evidence_paginates_101_segments_without_asserted_edges():
    lines = [f"a{i} b{i}" for i in range(101)]
    content = "\n".join(lines)
    segments = []
    applications = []
    cursor = 0
    for index, line in enumerate(lines):
        segments.append(
            Segment(
                id=f"s{index:03}",
                doc_id="d",
                start_char=cursor,
                end_char=cursor + len(line),
                text=line,
            )
        )
        applications.extend(
            [
                _application(f"a{index:03}", "A", f"a{index}", cursor),
                _application(
                    f"b{index:03}",
                    "B",
                    f"b{index}",
                    cursor + len(f"a{index}") + 1,
                ),
            ]
        )
        cursor += len(line) + 1
    state = ProjectState(
        corpus=Corpus(documents=[Document(id="d", name="d", content=content)]),
        codebook=Codebook(codes=[Code(id="A", name="A"), Code(id="B", name="B")]),
        segments=segments,
        code_applications=applications,
        code_relationships=[
            CodeRelationship(
                id="asserted-only",
                source_code_id="A",
                target_code_id="B",
                relationship_type="causes",
            )
        ],
    )

    page = project_cooccurrence_evidence_page(
        state,
        left_code_id="A",
        right_code_id="B",
        limit=100,
        offset=0,
    )
    last = project_cooccurrence_evidence_page(
        state,
        left_code_id="A",
        right_code_id="B",
        limit=100,
        offset=100,
    )

    assert page["total"] == 101
    assert page["returned"] == 100
    assert last["returned"] == 1
    assert last["segments"][0]["segment_id"] == "s100"
    assert "relationship" not in page


def test_asserted_relationship_uses_only_explicit_application_identities():
    state = _shared_segment_state()
    state.code_relationships = [
        CodeRelationship(
            id="r",
            source_code_id="A",
            target_code_id="B",
            relationship_type="qualifies",
            evidence=["alpha beta"],
            evidence_application_ids=["a", "b"],
        )
    ]

    relationships = project_asserted_relationships(state)
    assert relationships[0]["edge_kind"] == "asserted_relationship"
    assert relationships[0]["evidence_integrity"] == "verified"
    assert project_segment_cooccurrence(state)[0]["edge_kind"] == "derived_cooccurrence"

    page = project_asserted_relationship_evidence(state, relationship_id="r")
    assert [item["record_id"] for item in page["evidence"]] == ["a", "b"]
    assert page["warnings"] == []


def test_legacy_asserted_relationship_text_remains_unanchored():
    state = _shared_segment_state()
    state.code_relationships = [
        CodeRelationship(
            id="legacy",
            source_code_id="A",
            target_code_id="B",
            evidence=["alpha"],
        )
    ]

    page = project_asserted_relationship_evidence(
        state,
        relationship_id="legacy",
    )

    assert page["relationship"]["evidence_integrity"] == "unanchored"
    assert page["evidence"] == []
    assert "not treated as verified" in page["warnings"][0]


def test_relationship_reads_propagate_stale_state():
    state = _shared_segment_state()
    state.stale_recode_required = True
    state.code_relationships = [
        CodeRelationship(
            id="r",
            source_code_id="A",
            target_code_id="B",
            evidence_application_ids=["a"],
        )
    ]

    pair = project_cooccurrence_evidence_page(
        state,
        left_code_id="A",
        right_code_id="B",
    )
    asserted = project_asserted_relationship_evidence(state, relationship_id="r")

    assert pair["stale_recode_required"] is True
    assert pair["warnings"]
    assert asserted["stale_recode_required"] is True
    assert asserted["warnings"]


def test_unrelated_unanchored_application_does_not_poison_asserted_evidence():
    state = _shared_segment_state()
    state.code_applications.append(
        CodeApplication(id="legacy-app", code_id="A", doc_id="d", quote_text="alpha")
    )
    state.code_relationships = [
        CodeRelationship(
            id="r",
            source_code_id="A",
            target_code_id="B",
            evidence_application_ids=["a", "b"],
        )
    ]

    page = project_asserted_relationship_evidence(state, relationship_id="r")

    assert [item["record_id"] for item in page["evidence"]] == ["a", "b"]
