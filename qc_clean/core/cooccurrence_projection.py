"""Segment-bound, source-safe derived code co-occurrence."""

from __future__ import annotations

from collections import defaultdict

from qc_clean.core.analysis_projection import AnalysisIntegrityError, evidence_records
from qc_clean.schemas.domain import ProjectState
from qc_clean.schemas.visual_analysis import AnalysisLayer, EvidenceIntegrity


class CooccurrenceIntegrityError(ValueError):
    pass


def project_cooccurrence_evidence_page(state: ProjectState, *, left_code_id: str, right_code_id: str, limit: int = 50, offset: int = 0) -> dict:
    """Return verified applications for one derived pair, grouped by segment."""
    left_code_id, right_code_id = sorted((left_code_id, right_code_id))
    if left_code_id == right_code_id:
        raise CooccurrenceIntegrityError("Co-occurrence requires two distinct active codes")
    edges = _cooccurrence_rows(state)
    edge = next((item for item in edges if item["left_code_id"] == left_code_id and item["right_code_id"] == right_code_id), None)
    if edge is None:
        raise CooccurrenceIntegrityError("No derived co-occurrence edge exists for this code pair")
    apps = {item.record_id: item for item in _verified_model_records(state)}
    segments = _validated_segments(state)
    rows = []
    for segment_id in edge["segment_ids"]:
        segment = segments[segment_id]
        ids = edge["applications_by_segment"][segment_id]
        rows.append({"segment_id": segment.id, "document_id": segment.doc_id, "start_char": segment.start_char, "end_char": segment.end_char, "left_applications": [apps[item_id].model_dump(mode="json") for item_id in ids if apps[item_id].code_id == left_code_id], "right_applications": [apps[item_id].model_dump(mode="json") for item_id in ids if apps[item_id].code_id == right_code_id]})
    if offset > len(rows): raise CooccurrenceIntegrityError(f"Evidence offset {offset} is beyond the {len(rows)} available segment(s)")
    return {"edge_kind": "derived_cooccurrence", "left_code_id": left_code_id, "right_code_id": right_code_id, "segment_denominator": edge["segment_denominator"], "segments": rows[offset:offset + limit], "total": len(rows), "returned": len(rows[offset:offset + limit]), "limit": limit, "offset": offset, "stale_recode_required": state.stale_recode_required, "warnings": _stale_warnings(state)}


def project_segment_cooccurrence(state: ProjectState) -> list[dict]:
    return [{key: value for key, value in row.items() if key != "applications_by_segment"} for row in _cooccurrence_rows(state)]


def _cooccurrence_rows(state: ProjectState) -> list[dict]:
    active = {code.id for code in state.codebook.codes if not code.deprecated}
    segments = _validated_segments(state)
    records = _verified_model_records(state)
    by_segment: dict[str, list] = defaultdict(list)
    for record in records:
        if record.code_id not in active:
            raise CooccurrenceIntegrityError(f"Application {record.record_id!r} has an inactive code reference")
        matches = [
            segment
            for segment in segments.values()
            if segment.doc_id == record.document_id
            and segment.start_char <= record.start_char
            and record.end_char <= segment.end_char
        ]
        if len(matches) != 1:
            raise CooccurrenceIntegrityError(
                f"Application {record.record_id!r} does not map to exactly one canonical segment"
            )
        by_segment[matches[0].id].append(record)
    pairs: dict[tuple[str, str], dict] = {}
    for segment_id, apps in by_segment.items():
        by_code = defaultdict(list)
        for app in apps: by_code[app.code_id].append(app.record_id)
        codes = sorted(by_code)
        for index, left in enumerate(codes):
            for right in codes[index + 1:]:
                row = pairs.setdefault((left, right), {"edge_kind": "derived_cooccurrence", "left_code_id": left, "right_code_id": right, "segment_ids": [], "application_ids": []})
                row.setdefault("applications_by_segment", {})[segment_id] = sorted(by_code[left] + by_code[right])
                row["segment_ids"].append(segment_id)
                row["application_ids"].extend(sorted(by_code[left] + by_code[right]))
    return [{**row, "segment_ids": sorted(row["segment_ids"]), "application_ids": sorted(set(row["application_ids"])), "cooccurring_segment_count": len(row["segment_ids"]), "segment_denominator": len(state.segments)} for _, row in sorted(pairs.items())]


def project_asserted_relationships(state: ProjectState) -> list[dict]:
    """Return stored code relationships without inventing evidence links."""
    active = {code.id for code in state.codebook.codes if not code.deprecated}
    records = {item.record_id: item for item in _model_records(state)}
    seen_ids: set[str] = set()
    rows: list[dict] = []
    for relationship in state.code_relationships:
        if relationship.id in seen_ids:
            raise CooccurrenceIntegrityError(
                f"Asserted relationship {relationship.id!r} has a duplicate identity"
            )
        seen_ids.add(relationship.id)
        if relationship.source_code_id not in active or relationship.target_code_id not in active:
            raise CooccurrenceIntegrityError(
                f"Asserted relationship {relationship.id!r} references an inactive code"
            )
        evidence_ids = sorted(set(relationship.evidence_application_ids))
        for application_id in evidence_ids:
            record = records.get(application_id)
            if record is None:
                raise CooccurrenceIntegrityError(
                    f"Asserted relationship {relationship.id!r} references unknown application {application_id!r}"
                )
            if record.integrity != EvidenceIntegrity.VERIFIED:
                raise CooccurrenceIntegrityError(
                    f"Asserted relationship {relationship.id!r} evidence "
                    f"{application_id!r} lacks a verified source anchor"
                )
            if record.code_id not in {
                relationship.source_code_id,
                relationship.target_code_id,
            }:
                raise CooccurrenceIntegrityError(
                    f"Asserted relationship {relationship.id!r} evidence {application_id!r} "
                    "does not belong to either endpoint code"
                )
        rows.append({
            "edge_kind": "asserted_relationship",
            "relationship_id": relationship.id,
            "source_code_id": relationship.source_code_id,
            "target_code_id": relationship.target_code_id,
            "relationship_type": relationship.relationship_type,
            "strength": relationship.strength,
            "evidence_application_ids": evidence_ids,
            "legacy_evidence": list(relationship.evidence),
            "evidence_integrity": "verified" if evidence_ids else "unanchored",
            "conditions": list(relationship.conditions),
            "consequences": list(relationship.consequences),
        })
    return sorted(rows, key=lambda row: row["relationship_id"])


def project_asserted_relationship_evidence(state: ProjectState, *, relationship_id: str) -> dict:
    """Step one stored relationship down to explicitly linked source records."""
    relationships = project_asserted_relationships(state)
    relationship = next(
        (item for item in relationships if item["relationship_id"] == relationship_id),
        None,
    )
    if relationship is None:
        raise CooccurrenceIntegrityError(
            f"Unknown asserted relationship {relationship_id!r}"
        )
    records = {item.record_id: item for item in _model_records(state)}
    evidence = [
        records[application_id].model_dump(mode="json")
        for application_id in relationship["evidence_application_ids"]
    ]
    warnings = []
    warnings.extend(_stale_warnings(state))
    if not evidence:
        warnings.append(
            "This relationship has no explicit evidence application IDs. "
            "Legacy free-text evidence is not treated as verified source evidence."
        )
    return {
        "relationship": relationship,
        "evidence": evidence,
        "stale_recode_required": state.stale_recode_required,
        "warnings": warnings,
    }


def _stale_warnings(state: ProjectState) -> list[str]:
    if not state.stale_recode_required:
        return []
    return [
        "The codebook changed after coding. Recode before treating these "
        "relationship results as current."
    ]


def _verified_model_records(state: ProjectState) -> list:
    records = _model_records(state)
    for record in records:
        if record.integrity != EvidenceIntegrity.VERIFIED:
            raise CooccurrenceIntegrityError(
                f"Application {record.record_id!r} lacks a verified source anchor"
            )
    return records


def _model_records(state: ProjectState) -> list:
    try:
        return evidence_records(state, AnalysisLayer.MODEL)
    except AnalysisIntegrityError as error:
        raise CooccurrenceIntegrityError(str(error)) from error


def _validated_segments(state: ProjectState) -> dict:
    documents = {doc.id: doc for doc in state.corpus.documents}
    segment_ids: set[str] = set()
    segments = {}
    for segment in state.segments:
        if segment.id in segment_ids or segment.doc_id not in documents:
            raise CooccurrenceIntegrityError(f"Segment {segment.id!r} has an invalid identity reference")
        segment_ids.add(segment.id)
        segments[segment.id] = segment
        document = documents[segment.doc_id]
        if segment.start_char < 0 or segment.end_char <= segment.start_char or segment.end_char > len(document.content):
            raise CooccurrenceIntegrityError(f"Segment {segment.id!r} has invalid source offsets")
        if document.content[segment.start_char:segment.end_char] != segment.text:
            raise CooccurrenceIntegrityError(f"Segment {segment.id!r} no longer matches source")
    return segments
