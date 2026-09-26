"""Tests for printed speaker-turn attribution in NYC CRZ hearing transcripts.

Observed 2026-09-14: the completed six-hearing Describe had 0 detected speakers,
every segment speaker was "" and every code application speaker was None,
because the court-reporter format prefixes each label with a printed line number.
"""

from __future__ import annotations

import pytest

from qc_clean.core.nyc_crz_speaker_turns import (
    SpeakerTurnError,
    backfill_speaker_turns,
    speaker_at,
    turn_labels,
)
from qc_clean.schemas.domain import CodeApplication, Corpus, Document, ProjectState, Segment

# Shape copied from hearing_2022_08_25.pdf: printed line numbers, blank spacer lines.
TRANSCRIPT = (
    "1             MR. OLIVA:  Good evening.  We\n  \n"
    "2             will now begin the hearing.  Today is\n  \n"
    "3             Thursday, August 25, 2022.\n  \n"
    "4                   ALPHA BAH:  I drive a taxi and this\n  \n"
    "5             toll will hurt my family.\n  \n"
    "6                   MS. FLAX:  Thank you.  Next speaker.\n"
)


def _offset(fragment: str) -> int:
    index = TRANSCRIPT.index(fragment)
    assert index >= 0
    return index


def test_labels_are_found_behind_printed_line_numbers() -> None:
    labels = turn_labels(TRANSCRIPT)
    assert [label.label for label in labels] == ["MR. OLIVA", "ALPHA BAH", "MS. FLAX"]


def test_prose_with_a_colon_is_not_a_label() -> None:
    assert turn_labels("3             Today is Thursday: we begin.\n") == []


def test_unlabelled_continuation_belongs_to_the_preceding_turn() -> None:
    labels = turn_labels(TRANSCRIPT)
    assert speaker_at(labels, _offset("will now begin")) == "MR. OLIVA"
    assert speaker_at(labels, _offset("toll will hurt")) == "ALPHA BAH"
    assert speaker_at(labels, 0) == ""


def test_backfill_attributes_segments_and_applications_without_resegmenting() -> None:
    document = Document(id="d1", name="hearing.pdf", content=TRANSCRIPT)
    start = _offset("toll will hurt")
    segment = Segment(
        id="seg-1", doc_id="d1", index=0, start_char=start, end_char=start + 10, text=TRANSCRIPT[start:start + 10]
    )
    application = CodeApplication(
        code_id="c1", doc_id="d1", quote_text=TRANSCRIPT[start:start + 10], start_char=start, end_char=start + 10
    )
    state = ProjectState(
        name="p", corpus=Corpus(documents=[document]), segments=[segment], code_applications=[application]
    )
    report = backfill_speaker_turns(state)
    assert state.corpus.documents[0].detected_speakers == ["MR. OLIVA", "ALPHA BAH", "MS. FLAX"]
    assert state.segments[0].speaker == "ALPHA BAH"
    assert state.segments[0].id == "seg-1"
    assert state.code_applications[0].speaker == "ALPHA BAH"
    assert report["d1"] == {"turns": 3, "speakers": 3, "segments_attributed": 1, "applications_attributed": 1}


def test_backfill_fails_loud_when_a_document_has_no_labels() -> None:
    state = ProjectState(
        name="p", corpus=Corpus(documents=[Document(id="d1", name="plain.txt", content="no labels here\n")])
    )
    with pytest.raises(SpeakerTurnError):
        backfill_speaker_turns(state)
