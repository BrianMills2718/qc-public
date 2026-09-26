"""Labelled speaker turns for the NYC CRZ court-reporter hearing transcripts.

`nyc_crz_transcript` deliberately stops at printed lines. Labelled turns are
still reproducible without semantic inference: the stenographer prints each
turn as ``<line number>  <UPPERCASE LABEL>:`` (``MR. OLIVA:``, ``ALPHA BAH:``).
This module finds those labels by character offset and attributes existing
segments and code applications to the turn that contains them. It never
re-segments a document, so segment ids and coded passages stay valid.

Scope limits, kept explicit:
- a label is the printed stenographer label, not a verified identity or role;
- text before the first label in a document stays unattributed (``""``);
- speech the stenographer did not label is attributed to the preceding label.
"""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

from qc_clean.schemas.domain import ProjectState

# Optional printed line number, then an all-uppercase label of 1-5 tokens, then
# a colon. Uppercase-only tokens keep ordinary prose ("Today is Thursday:") out.
_TURN_LABEL = re.compile(
    r"(?m)^[ \t]*(?:\d{1,3}[ \t]+)?"
    r"([A-Z][A-Z'’.\-]*(?:[ \t]+[A-Z][A-Z'’.\-]*){0,4}):[ \t]"
)


class SpeakerTurnError(RuntimeError):
    """Raised when a transcript that should carry labelled turns has none."""


@dataclass(frozen=True)
class TurnLabel:
    """One printed speaker label and where its turn's text begins."""

    label: str
    label_start: int
    text_start: int


def turn_labels(content: str) -> list[TurnLabel]:
    """Return every printed speaker label in document order."""
    return [
        TurnLabel(label=m.group(1).strip(), label_start=m.start(1), text_start=m.end())
        for m in _TURN_LABEL.finditer(content)
    ]


def speaker_at(labels: list[TurnLabel], offset: int) -> str:
    """Label of the turn containing ``offset``; ``""`` before the first label."""
    starts = [label.label_start for label in labels]
    index = bisect.bisect_right(starts, offset) - 1
    return labels[index].label if index >= 0 else ""


def backfill_speaker_turns(state: ProjectState) -> dict[str, dict[str, int]]:
    """Attribute segments and code applications to printed speaker turns in place.

    Returns per-document counts. Fails loud when any document has no labels,
    because silently leaving a whole hearing unattributed is the defect this
    exists to fix.
    """
    labels_by_doc: dict[str, list[TurnLabel]] = {}
    report: dict[str, dict[str, int]] = {}
    for document in state.corpus.documents:
        labels = turn_labels(document.content)
        if not labels:
            raise SpeakerTurnError(f"no printed speaker labels found in {document.name}")
        labels_by_doc[document.id] = labels
        ordered: list[str] = []
        for label in labels:
            if label.label not in ordered:
                ordered.append(label.label)
        document.detected_speakers = ordered
        report[document.id] = {
            "turns": len(labels),
            "speakers": len(ordered),
            "segments_attributed": 0,
            "applications_attributed": 0,
        }

    for segment in state.segments:
        labels = labels_by_doc.get(segment.doc_id)
        if labels is None:
            continue
        segment.speaker = speaker_at(labels, segment.start_char)
        if segment.speaker:
            report[segment.doc_id]["segments_attributed"] += 1

    for application in state.code_applications:
        labels = labels_by_doc.get(application.doc_id)
        if labels is None or application.start_char is None:
            continue
        application.speaker = speaker_at(labels, application.start_char) or None
        if application.speaker:
            report[application.doc_id]["applications_attributed"] += 1
    return report
