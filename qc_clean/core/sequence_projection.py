"""Deterministic source-character sequence projection."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict

from qc_clean.core.analysis_projection import AnalysisProjectionError, evidence_records
from qc_clean.schemas.domain import Document, ProjectState, Segment
from qc_clean.schemas.sequence_analysis import (
    SourceSequenceBasis,
    SourceSequenceEvent,
    SourceSequenceRead,
)
from qc_clean.schemas.visual_analysis import (
    AnalysisEvidenceRecord,
    AnalysisLayer,
    EvidenceIntegrity,
)


class SourceSequenceError(ValueError):
    """Base failure for source-sequence projection."""


class SourceSequenceIdentityError(SourceSequenceError):
    """A requested project object does not exist."""


class SourceSequenceQueryError(SourceSequenceError):
    """A structurally valid query cannot select the requested page."""


class SourceSequenceIntegrityError(SourceSequenceError):
    """Persisted source or analysis state cannot support an honest sequence."""


def project_source_sequence(
    state: ProjectState,
    *,
    document_id: str,
    layer: AnalysisLayer = AnalysisLayer.MODEL,
    code_id: str | None = None,
    limit: int = 100,
    offset: int = 0,
) -> SourceSequenceRead:
    """Return direct applied records in exact canonical source order."""

    if state.stale_recode_required:
        raise SourceSequenceIntegrityError(
            "Analysis is stale: recoding is required before source-sequence use"
        )
    document = _document(state, document_id)
    active_code_ids = _active_code_ids(state)
    if code_id is not None:
        if code_id not in active_code_ids:
            raise SourceSequenceIdentityError(f"Unknown active code {code_id!r}")
    if not 1 <= limit <= 100:
        raise SourceSequenceQueryError("Sequence limit must be between 1 and 100")
    if offset < 0:
        raise SourceSequenceQueryError("Sequence offset cannot be negative")

    segments = _segments(state, document)
    try:
        all_records = evidence_records(state, layer)
    except AnalysisProjectionError as exc:
        raise SourceSequenceIntegrityError(str(exc)) from exc
    document_records = [
        record for record in all_records if record.document_id == document.id
    ]
    record_keys = [
        (
            record.record_id,
            record.code_id if layer == AnalysisLayer.HUMAN else "",
        )
        for record in document_records
    ]
    if len(record_keys) != len(set(record_keys)):
        raise SourceSequenceIntegrityError(
            "Selected layer contains duplicate coding record identities"
        )
    if not segments and document_records:
        raise SourceSequenceIntegrityError(
            f"Document {document.id!r} has applied records but no canonical segments"
        )

    records_by_segment: dict[str, list[AnalysisEvidenceRecord]] = defaultdict(list)
    for record in document_records:
        if record.integrity != EvidenceIntegrity.VERIFIED:
            raise SourceSequenceIntegrityError(
                f"Coding record {record.record_id!r} is not source verified"
            )
        if record.codebook_version != state.codebook.version:
            raise SourceSequenceIntegrityError(
                f"Coding record {record.record_id!r} uses a stale codebook version"
            )
        matched = [
            segment
            for segment in segments
            if (
                record.start_char is not None
                and record.end_char is not None
                and segment.start_char <= record.start_char
                and record.end_char <= segment.end_char
            )
        ]
        if len(matched) != 1:
            raise SourceSequenceIntegrityError(
                f"Coding record {record.record_id!r} maps to "
                f"{len(matched)} canonical segments"
            )
        records_by_segment[matched[0].id].append(record)

    events: list[SourceSequenceEvent] = []
    for segment in segments:
        records = records_by_segment.get(segment.id, [])
        if code_id is not None:
            records = [record for record in records if record.code_id == code_id]
        if not records:
            continue
        events.append(
            SourceSequenceEvent(
                segment_id=segment.id,
                segment_index=segment.index,
                start_char=segment.start_char,
                end_char=segment.end_char,
                source_position_fraction=(
                    segment.start_char / max(len(document.content), 1)
                ),
                speaker=segment.speaker,
                text=segment.text,
                applications=records,
            )
        )

    if offset > len(events):
        raise SourceSequenceQueryError(
            f"Sequence offset {offset} is beyond the {len(events)} available event(s)"
        )
    basis = SourceSequenceBasis(
        layer=layer,
        direct_code_id=code_id,
        codebook_version=state.codebook.version,
        document_id=document.id,
        document_name=document.name,
        document_char_count=len(document.content),
        document_sha256=hashlib.sha256(document.content.encode()).hexdigest(),
    )
    sequence_id = _digest(
        {
            "project_id": state.id,
            "basis": basis.model_dump(mode="json"),
            "segments": [
                {
                    "id": segment.id,
                    "index": segment.index,
                    "start_char": segment.start_char,
                    "end_char": segment.end_char,
                    "text": segment.text,
                }
                for segment in segments
            ],
            "events": [event.model_dump(mode="json") for event in events],
        }
    )
    page = events[offset : offset + limit]
    return SourceSequenceRead(
        project_id=state.id,
        sequence_id=sequence_id,
        availability="available" if segments else "no_canonical_segments",
        basis=basis,
        canonical_segment_count=len(segments),
        matched_event_count=len(events),
        matched_record_count=sum(
            len(event.applications) for event in events
        ),
        returned=len(page),
        limit=limit,
        offset=offset,
        events=page,
    )


def _document(state: ProjectState, document_id: str) -> Document:
    matches = [item for item in state.corpus.documents if item.id == document_id]
    if len(matches) != 1:
        raise SourceSequenceIdentityError(f"Unknown document {document_id!r}")
    return matches[0]


def _active_code_ids(state: ProjectState) -> set[str]:
    active_ids = [item.id for item in state.codebook.codes if not item.deprecated]
    if len(active_ids) != len(set(active_ids)):
        raise SourceSequenceIntegrityError("Codebook contains duplicate active code IDs")
    return set(active_ids)


def _segments(state: ProjectState, document: Document) -> list[Segment]:
    all_ids = [item.id for item in state.segments]
    if len(all_ids) != len(set(all_ids)):
        raise SourceSequenceIntegrityError("Project contains duplicate segment IDs")
    rows = sorted(
        (item for item in state.segments if item.doc_id == document.id),
        key=lambda item: (item.start_char, item.end_char, item.index, item.id),
    )
    previous_end = -1
    for segment in rows:
        if (
            segment.index < 0
            or segment.start_char < 0
            or segment.end_char <= segment.start_char
            or segment.end_char > len(document.content)
        ):
            raise SourceSequenceIntegrityError(
                f"Segment {segment.id!r} has an invalid source range"
            )
        if segment.start_char < previous_end:
            raise SourceSequenceIntegrityError(
                f"Segment {segment.id!r} overlaps a prior canonical segment"
            )
        if document.content[segment.start_char : segment.end_char] != segment.text:
            raise SourceSequenceIntegrityError(
                f"Segment {segment.id!r} text does not match its source range"
            )
        previous_end = segment.end_char
    return rows


def _digest(payload: object) -> str:
    encoded = json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()
