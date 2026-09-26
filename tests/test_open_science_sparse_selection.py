from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.open_science_sparse_selection import (
    select_character_budgeted_lexical_applications,
    select_lexical_applications,
)
from qc_clean.schemas.domain import (
    Code, CodeApplication, Codebook, Corpus, Document, ProjectState, Segment,
)


def _state() -> ProjectState:
    documents = [
        Document(id="d1", name="one", content="Open data sharing helps reuse."),
        Document(id="d2", name="two", content="Training improves statistical skills."),
    ]
    return ProjectState(
        id="fixture",
        corpus=Corpus(documents=documents),
        codebook=Codebook(codes=[
            Code(id="DATA", name="Data sharing", description="Open reusable datasets"),
            Code(id="TRAINING", name="Training", description="Statistical skills courses"),
        ]),
        segments=[
            Segment(id="s1", doc_id="d1", index=0, start_char=0, end_char=30,
                    text=documents[0].content),
            Segment(id="s2", doc_id="d2", index=0, start_char=0,
                    end_char=len(documents[1].content),
                    text=documents[1].content),
        ],
    )


def test_selector_is_fixed_budget_grounded_and_deterministic() -> None:
    first = select_lexical_applications(_state(), budget=2)
    second = select_lexical_applications(_state(), budget=2)
    assert first == second
    assert first["budget"] == 2
    assert first["selected_count"] == 2
    assert {(x["code_id"], x["segment_id"]) for x in first["selections"]} == {
        ("DATA", "s1"), ("TRAINING", "s2")
    }
    for app in first["applications"]:
        doc = next(x for x in _state().corpus.documents if x.id == app["doc_id"])
        assert doc.content[app["start_char"]:app["end_char"]] == app["quote_text"]
        assert app["quote_hash"] == hashlib.sha256(app["quote_text"].encode()).hexdigest()


def test_selector_rejects_bad_budget_duplicate_segments_and_bad_anchors() -> None:
    with pytest.raises(ValueError, match="budget"):
        select_lexical_applications(_state(), budget=0)
    with pytest.raises(ValueError, match="exceeds"):
        select_lexical_applications(_state(), budget=3)

    duplicate = _state()
    duplicate.segments.append(duplicate.segments[0].model_copy())
    with pytest.raises(ValueError, match="Duplicate segment"):
        select_lexical_applications(duplicate, budget=1)

    bad = _state()
    bad.segments[0].text = "not source text"
    with pytest.raises(ValueError, match="round-trip"):
        select_lexical_applications(bad, budget=1)


def test_selector_skips_duplicate_segment_across_codes_with_stable_ties() -> None:
    state = _state()
    state.codebook.codes = [
        Code(id="A", name="Open data", description="sharing reuse"),
        Code(id="B", name="Open data", description="sharing reuse"),
    ]
    result = select_lexical_applications(state, budget=2)
    assert [x["segment_id"] for x in result["selections"]] == ["s1", "s2"]
    assert result["selections"][0]["code_id"] == "A"


def test_character_budget_selector_preserves_exact_length_multiset_and_anchors() -> None:
    baseline = [
        CodeApplication(code_id="DATA", doc_id="d1", start_char=0, end_char=8,
                        quote_text="Open dat"),
        CodeApplication(code_id="TRAINING", doc_id="d2", start_char=0, end_char=5,
                        quote_text="Train"),
    ]
    result = select_character_budgeted_lexical_applications(_state(), baseline)
    assert result["baseline_lengths"] == [8, 5]
    assert sorted(
        len(app["quote_text"]) for app in result["applications"]
    ) == [5, 8]
    assert result["selected_characters"] == 13
    for app in result["applications"]:
        doc = next(x for x in _state().corpus.documents if x.id == app["doc_id"])
        assert doc.content[app["start_char"]:app["end_char"]] == app["quote_text"]


def test_character_budget_selector_uses_earliest_best_window_and_fails_if_impossible() -> None:
    state = ProjectState(
        id="window",
        corpus=Corpus(documents=[Document(id="d", name="d", content="data xxx data")]),
        codebook=Codebook(codes=[Code(id="DATA", name="data")]),
        segments=[Segment(id="s", doc_id="d", index=0, start_char=0, end_char=13,
                          text="data xxx data")],
    )
    baseline = [CodeApplication(
        code_id="DATA", doc_id="d", start_char=0, end_char=4, quote_text="data"
    )]
    result = select_character_budgeted_lexical_applications(state, baseline)
    assert result["applications"][0]["start_char"] == 0
    assert result["applications"][0]["quote_text"] == "data"

    baseline[0].end_char = 20
    baseline[0].quote_text = "x" * 20
    with pytest.raises(ValueError, match="baseline anchor"):
        select_character_budgeted_lexical_applications(state, baseline)
