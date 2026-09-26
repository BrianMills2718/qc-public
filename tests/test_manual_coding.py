"""Focused contracts for the separate human manual-coding layer."""

import pytest

from qc_clean.core.manual_coding import record_manual_coding
from qc_clean.core.grounding import quote_hash
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    HumanCodingDecisionRequest,
    ManualCodingDisposition,
    ProjectState,
    Segment,
)


@pytest.fixture
def state():
    content = "First meaningful span. Second meaningful span."
    return ProjectState(
        corpus=Corpus(documents=[Document(id="doc-1", name="interview.txt", content=content)]),
        codebook=Codebook(version=3, codes=[Code(id="trust", name="Trust"), Code(id="risk", name="Risk")]),
        code_applications=[CodeApplication(id="model-app", code_id="trust", doc_id="doc-1", quote_text="First")],
        segments=[Segment(id="segment-1", doc_id="doc-1", start_char=0, end_char=21, text="First meaningful span.")],
    )


def test_records_multicode_arbitrary_and_overlapping_human_spans_separately(state):
    first = record_manual_coding(
        state,
        HumanCodingDecisionRequest(
            doc_id="doc-1", start_char=6, end_char=21, code_ids=["trust", "risk"],
            disposition="applied", actor="coder-a", codebook_version=3,
        ),
    )
    second = record_manual_coding(
        state,
        HumanCodingDecisionRequest(
            doc_id="doc-1", start_char=10, end_char=21, code_ids=["trust"],
            disposition="applied", actor="coder-a", codebook_version=3,
        ),
    )

    assert len(state.code_applications) == 1
    assert [item.id for item in state.human_coding_decisions] == [first.id, second.id]
    assert first.quote_text == "meaningful span"
    assert first.quote_hash == quote_hash(state.corpus.documents[0].content, 6, 21)
    assert first.code_ids == ["trust", "risk"]


def test_nonapplied_disposition_requires_exact_segment_and_retains_whole_unit(state):
    decision = record_manual_coding(
        state,
        HumanCodingDecisionRequest(
            doc_id="doc-1", start_char=0, end_char=21, code_ids=[], disposition="no_code",
            actor="coder-a", codebook_version=3, segment_id="segment-1",
        ),
    )
    assert decision.disposition == ManualCodingDisposition.NO_CODE
    assert decision.segment_id == "segment-1"

    before = list(state.human_coding_decisions)
    with pytest.raises(ValueError, match="exactly match"):
        record_manual_coding(
            state,
            HumanCodingDecisionRequest(
                doc_id="doc-1", start_char=1, end_char=21, code_ids=[], disposition="uncertain",
                actor="coder-a", codebook_version=3, segment_id="segment-1",
            ),
        )
    assert state.human_coding_decisions == before


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"code_ids": ["missing"]}, "inactive code"),
        ({"codebook_version": 2}, "active version"),
        ({"end_char": 999}, "exceeds"),
        ({"code_ids": ["trust", "trust"]}, "must not repeat"),
    ],
)
def test_invalid_applied_decision_does_not_mutate_state(state, overrides, message):
    payload = {
        "doc_id": "doc-1", "start_char": 0, "end_char": 5, "code_ids": ["trust"],
        "disposition": "applied", "actor": "coder-a", "codebook_version": 3,
    }
    payload.update(overrides)
    with pytest.raises(ValueError, match=message):
        record_manual_coding(state, HumanCodingDecisionRequest(**payload))
    assert state.human_coding_decisions == []
