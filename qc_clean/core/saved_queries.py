"""Deterministic, source-steppable saved evidence queries."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass

from qc_clean.core.analysis_projection import evidence_records
from qc_clean.schemas.domain import ProjectState, Segment
from qc_clean.schemas.saved_queries import (
    SavedEvidenceQuery,
    SavedEvidenceQueryAst,
    SavedEvidenceQueryCreateRequest,
    SavedQueryMatch,
    SavedQueryResultRead,
    SavedQuerySourceSegment,
)
from qc_clean.schemas.visual_analysis import (
    AnalysisEvidenceRecord,
    AnalysisLayer,
    EvidenceIntegrity,
)


class SavedQueryError(ValueError):
    """Base failure for a saved-query operation."""


class SavedQueryIdentityError(SavedQueryError):
    """Unknown query/code identity."""


class SavedQueryConflictError(SavedQueryError):
    """A requested mutation conflicts with retained query state."""


class SavedQueryStaleError(SavedQueryError):
    """The saved definition no longer has a compatible project basis."""


class SavedQueryIntegrityError(SavedQueryError):
    """Current source/coding state cannot support an exact query result."""


class SavedQueryPageError(SavedQueryError):
    """Requested page lies beyond the complete result."""


@dataclass(frozen=True)
class _SegmentIndex:
    ordered: tuple[Segment, ...]
    by_id: dict[str, Segment]
    by_document: dict[str, tuple[Segment, ...]]
    document_names: dict[str, str]


def create_saved_query(
    state: ProjectState,
    request: SavedEvidenceQueryCreateRequest,
) -> SavedEvidenceQuery:
    """Validate and append one query definition without persisting the project."""

    if state.stale_recode_required:
        raise SavedQueryStaleError(
            "Analysis is stale: recoding is required before saving a query"
        )
    name = request.name.strip()
    if not name:
        raise SavedQueryConflictError("Saved query name is required")
    if any(item.name.casefold() == name.casefold() for item in state.saved_evidence_queries):
        raise SavedQueryConflictError(f"Saved query name already exists: {name}")
    source_digest = source_basis_sha256(state)
    _validate_query_code_ids(state, request.ast)
    query = SavedEvidenceQuery(
        name=name,
        description=request.description.strip(),
        layer=request.layer,
        ast=request.ast,
        codebook_version=state.codebook.version,
        source_basis_sha256=source_digest,
    )
    state.saved_evidence_queries.append(query)
    return query


def list_saved_queries(state: ProjectState) -> list[SavedEvidenceQuery]:
    """Return stable saved-query order."""

    return sorted(state.saved_evidence_queries, key=lambda item: (item.created_at, item.id))


def delete_saved_query(state: ProjectState, query_id: str) -> SavedEvidenceQuery:
    """Remove one exact query definition without persisting the project."""

    query = _query(state, query_id)
    state.saved_evidence_queries = [
        item for item in state.saved_evidence_queries if item.id != query_id
    ]
    return query


def run_saved_query(
    state: ProjectState,
    query_id: str,
    *,
    limit: int = 50,
    offset: int = 0,
) -> SavedQueryResultRead:
    """Evaluate one compatible saved query and return a deterministic page."""

    query = _query(state, query_id)
    if state.stale_recode_required:
        raise SavedQueryStaleError(
            "Analysis is stale: recoding is required before rerunning saved queries"
        )
    if query.codebook_version != state.codebook.version:
        raise SavedQueryStaleError(
            "Saved query codebook version no longer matches the active codebook"
        )
    current_source_digest = source_basis_sha256(state)
    if query.source_basis_sha256 != current_source_digest:
        raise SavedQueryStaleError(
            "Saved query source/segment basis no longer matches the project"
        )
    _validate_query_code_ids(state, query.ast)
    segments = _segment_index(state)
    relevant_code_ids = set(query.ast.include_code_ids) | set(
        query.ast.exclude_code_ids
    )
    records = [
        record
        for record in evidence_records(state, query.layer)
        if record.code_id in relevant_code_ids
    ]
    for record in records:
        if record.integrity != EvidenceIntegrity.VERIFIED:
            raise SavedQueryIntegrityError(
                f"Query-relevant coding record {record.record_id!r} is not source verified"
            )
        if record.codebook_version != state.codebook.version:
            raise SavedQueryIntegrityError(
                f"Query-relevant coding record {record.record_id!r} uses a stale codebook version"
            )
    records_by_segment = _bind_records_to_segments(records, segments)
    complete_matches = _evaluate(
        query,
        segments=segments,
        records_by_segment=records_by_segment,
    )
    if offset > len(complete_matches):
        raise SavedQueryPageError(
            f"Saved query offset {offset} is beyond the {len(complete_matches)} available match(es)"
        )
    result_id = _digest(
        {
            "query": _query_identity(query),
            "match_ids": [item.match_id for item in complete_matches],
        }
    )
    page = complete_matches[offset : offset + limit]
    return SavedQueryResultRead(
        project_id=state.id,
        query=query,
        result_id=result_id,
        matches=page,
        total=len(complete_matches),
        returned=len(page),
        limit=limit,
        offset=offset,
    )


def source_basis_sha256(state: ProjectState) -> str:
    """Validate and hash the exact document/segment basis bound at save time."""

    segments = _segment_index(state)
    documents = sorted(state.corpus.documents, key=lambda item: item.id)
    return _digest(
        {
            "documents": [
                {
                    "id": item.id,
                    "name": item.name,
                    "content_sha256": hashlib.sha256(
                        item.content.encode("utf-8")
                    ).hexdigest(),
                }
                for item in documents
            ],
            "segments": [
                {
                    "id": item.id,
                    "doc_id": item.doc_id,
                    "index": item.index,
                    "start_char": item.start_char,
                    "end_char": item.end_char,
                    "text_sha256": hashlib.sha256(
                        item.text.encode("utf-8")
                    ).hexdigest(),
                }
                for item in segments.ordered
            ],
        }
    )


def _query(state: ProjectState, query_id: str) -> SavedEvidenceQuery:
    query = next(
        (item for item in state.saved_evidence_queries if item.id == query_id),
        None,
    )
    if query is None:
        raise SavedQueryIdentityError(f"Unknown saved query: {query_id}")
    return query


def _validate_query_code_ids(
    state: ProjectState,
    ast: SavedEvidenceQueryAst,
) -> None:
    active_rows = [item.id for item in state.codebook.codes if not item.deprecated]
    active = set(active_rows)
    if len(active) != len(active_rows):
        raise SavedQueryIntegrityError("Active codebook contains duplicate code IDs")
    unknown = sorted(
        (set(ast.include_code_ids) | set(ast.exclude_code_ids)) - active
    )
    if unknown:
        raise SavedQueryIdentityError(
            f"Saved query references unknown/deprecated code(s): {', '.join(unknown)}"
        )


def _segment_index(state: ProjectState) -> _SegmentIndex:
    documents = {item.id: item for item in state.corpus.documents}
    if len(documents) != len(state.corpus.documents):
        raise SavedQueryIntegrityError("Project contains duplicate document IDs")
    by_id: dict[str, Segment] = {}
    by_document_mutable: dict[str, list[Segment]] = defaultdict(list)
    for segment in state.segments:
        if segment.id in by_id:
            raise SavedQueryIntegrityError("Project contains duplicate segment IDs")
        document = documents.get(segment.doc_id)
        if document is None:
            raise SavedQueryIntegrityError(
                f"Segment {segment.id!r} references a missing document"
            )
        if (
            segment.index < 0
            or segment.start_char < 0
            or segment.end_char <= segment.start_char
            or segment.end_char > len(document.content)
        ):
            raise SavedQueryIntegrityError(
                f"Segment {segment.id!r} has invalid source coordinates"
            )
        if document.content[segment.start_char : segment.end_char] != segment.text:
            raise SavedQueryIntegrityError(
                f"Segment {segment.id!r} no longer matches source"
            )
        by_id[segment.id] = segment
        by_document_mutable[segment.doc_id].append(segment)
    by_document: dict[str, tuple[Segment, ...]] = {}
    for document_id, document in documents.items():
        rows = by_document_mutable.get(document_id, [])
        if document.content.strip() and not rows:
            raise SavedQueryIntegrityError(
                f"Document {document_id!r} has no canonical segments"
            )
        ordered = sorted(rows, key=lambda item: (item.index, item.start_char, item.id))
        if [item.index for item in ordered] != list(range(len(ordered))):
            raise SavedQueryIntegrityError(
                f"Document {document_id!r} must have contiguous canonical segment indices"
            )
        for previous, current in zip(ordered, ordered[1:]):
            if previous.end_char > current.start_char:
                raise SavedQueryIntegrityError(
                    f"Document {document_id!r} contains overlapping segments"
                )
        by_document[document_id] = tuple(ordered)
    ordered_all = tuple(
        segment
        for document_id in sorted(by_document)
        for segment in by_document[document_id]
    )
    return _SegmentIndex(
        ordered=ordered_all,
        by_id=by_id,
        by_document=by_document,
        document_names={key: value.name for key, value in documents.items()},
    )


def _bind_records_to_segments(
    records: list[AnalysisEvidenceRecord],
    segments: _SegmentIndex,
) -> dict[str, dict[str, list[AnalysisEvidenceRecord]]]:
    bound: dict[str, dict[str, list[AnalysisEvidenceRecord]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for record in records:
        containing = [
            segment
            for segment in segments.by_document.get(record.document_id, ())
            if record.start_char is not None
            and record.end_char is not None
            and segment.start_char <= record.start_char
            and record.end_char <= segment.end_char
        ]
        if len(containing) != 1:
            raise SavedQueryIntegrityError(
                f"Query-relevant coding record {record.record_id!r} must map to exactly one canonical segment"
            )
        bound[containing[0].id][record.code_id].append(record)
    for by_code in bound.values():
        for code_records in by_code.values():
            code_records.sort(
                key=lambda item: (
                    item.start_char if item.start_char is not None else -1,
                    item.end_char if item.end_char is not None else -1,
                    item.record_id,
                )
            )
    return bound


def _evaluate(
    query: SavedEvidenceQuery,
    *,
    segments: _SegmentIndex,
    records_by_segment: dict[str, dict[str, list[AnalysisEvidenceRecord]]],
) -> list[SavedQueryMatch]:
    if query.ast.proximity is None:
        windows = [
            (segment.doc_id, (segment,))
            for segment in segments.ordered
            if _ordinary_segment_matches(
                segment.id,
                query.ast,
                records_by_segment,
            )
        ]
    else:
        left_code, right_code = query.ast.include_code_ids
        windows = []
        for document_id in sorted(segments.by_document):
            document_segments = segments.by_document[document_id]
            left_rows = [
                item for item in document_segments
                if records_by_segment.get(item.id, {}).get(left_code)
            ]
            right_rows = [
                item for item in document_segments
                if records_by_segment.get(item.id, {}).get(right_code)
            ]
            for left in left_rows:
                for right in right_rows:
                    if abs(left.index - right.index) > (
                        query.ast.proximity.max_segment_distance
                    ):
                        continue
                    lower, upper = sorted((left.index, right.index))
                    window = tuple(
                        item
                        for item in document_segments
                        if lower <= item.index <= upper
                    )
                    if _window_contains_excluded(
                        window,
                        query.ast.exclude_code_ids,
                        records_by_segment,
                    ):
                        continue
                    windows.append((document_id, window))
    unique_windows: dict[tuple[str, tuple[str, ...]], tuple[Segment, ...]] = {}
    for document_id, window in windows:
        unique_windows[(document_id, tuple(item.id for item in window))] = window
    matches = [
        _build_match(
            query,
            document_id=document_id,
            window=window,
            segments=segments,
            records_by_segment=records_by_segment,
        )
        for (document_id, _segment_ids), window in sorted(unique_windows.items())
    ]
    return sorted(
        matches,
        key=lambda item: (
            item.document_name.casefold(),
            item.start_char,
            item.end_char,
            item.match_id,
        ),
    )


def _ordinary_segment_matches(
    segment_id: str,
    ast: SavedEvidenceQueryAst,
    records_by_segment: dict[str, dict[str, list[AnalysisEvidenceRecord]]],
) -> bool:
    present = {
        code_id
        for code_id, records in records_by_segment.get(segment_id, {}).items()
        if records
    }
    positive = (
        all(code_id in present for code_id in ast.include_code_ids)
        if ast.operator == "and"
        else any(code_id in present for code_id in ast.include_code_ids)
    )
    return positive and not any(
        code_id in present for code_id in ast.exclude_code_ids
    )


def _window_contains_excluded(
    window: tuple[Segment, ...],
    excluded_code_ids: tuple[str, ...],
    records_by_segment: dict[str, dict[str, list[AnalysisEvidenceRecord]]],
) -> bool:
    return any(
        records_by_segment.get(segment.id, {}).get(code_id)
        for segment in window
        for code_id in excluded_code_ids
    )


def _build_match(
    query: SavedEvidenceQuery,
    *,
    document_id: str,
    window: tuple[Segment, ...],
    segments: _SegmentIndex,
    records_by_segment: dict[str, dict[str, list[AnalysisEvidenceRecord]]],
) -> SavedQueryMatch:
    evidence = sorted(
        (
            record
            for segment in window
            for code_id in query.ast.include_code_ids
            for record in records_by_segment.get(segment.id, {}).get(code_id, ())
        ),
        key=lambda item: (
            item.start_char if item.start_char is not None else -1,
            item.end_char if item.end_char is not None else -1,
            item.record_id,
            item.code_id,
        ),
    )
    if not evidence:
        raise SavedQueryIntegrityError("Saved query produced a match without evidence")
    source_segments = [
        SavedQuerySourceSegment(
            segment_id=item.id,
            document_id=item.doc_id,
            document_name=segments.document_names[item.doc_id],
            index=item.index,
            start_char=item.start_char,
            end_char=item.end_char,
            text=item.text,
        )
        for item in window
    ]
    identity = {
        "query": _query_identity(query),
        "document_id": document_id,
        "segment_ids": [item.id for item in window],
        "evidence": [
            item.model_dump(mode="json")
            for item in evidence
        ],
    }
    return SavedQueryMatch(
        match_id=_digest(identity),
        document_id=document_id,
        document_name=segments.document_names[document_id],
        start_char=min(item.start_char for item in window),
        end_char=max(item.end_char for item in window),
        segments=source_segments,
        evidence=evidence,
        included_code_ids=query.ast.include_code_ids,
        excluded_code_ids=query.ast.exclude_code_ids,
    )


def _query_identity(query: SavedEvidenceQuery) -> dict:
    return {
        "layer": query.layer.value,
        "ast": query.ast.model_dump(mode="json"),
        "codebook_version": query.codebook_version,
        "source_basis_sha256": query.source_basis_sha256,
    }


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
