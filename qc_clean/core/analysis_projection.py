"""Pure, source-safe read projections for the visual analysis workspace."""

from __future__ import annotations

import hashlib
from collections import defaultdict
from urllib.parse import quote

from qc_clean.schemas.domain import (
    AbductiveExplanationStatus,
    ClaimAdjudicationStatus,
    ClaimKind,
    CodeApplication,
    HumanCodingDecision,
    ManualCodingDisposition,
    ProjectState,
)
from qc_clean.schemas.visual_analysis import (
    AnalysisBasis,
    AnalysisDocumentColumn,
    AnalysisEvidencePage,
    AnalysisEvidenceRecord,
    AnalysisLayer,
    AnalysisMatrixCell,
    AnalysisMatrixRead,
    AnalysisMatrixRow,
    AnalysisMatrixTotals,
    EvidenceIntegrity,
    AnalysisAttentionItem,
    AnalysisAttentionRead,
    AttentionSeverity,
    ThemeClaimSummary,
    ThemeCodeSummary,
    ThemePatternSummary,
    ThemeProfileRead,
    ThemeProfileTotals,
    ThemeRelationshipSummary,
)


class AnalysisProjectionError(ValueError):
    """Base class for a request that cannot produce an honest projection."""


class AnalysisIdentityError(AnalysisProjectionError):
    """Raised for an unknown code or document identity."""


class AnalysisIntegrityError(AnalysisProjectionError):
    """Raised when a supposedly anchored record no longer resolves to source."""


class AnalysisQueryError(AnalysisProjectionError):
    """Raised when a semantically valid query asks beyond a bounded result set."""


def _basis(state: ProjectState, layer: AnalysisLayer) -> AnalysisBasis:
    return AnalysisBasis(
        layer=layer,
        codebook_version=state.codebook.version,
        stale_recode_required=state.stale_recode_required,
    )


def _warnings(state: ProjectState, records: list[AnalysisEvidenceRecord]) -> list[str]:
    warnings = list(state.data_warnings)
    if state.stale_recode_required:
        warnings.append("Analysis is stale: recoding is required before treating counts as current.")
    unanchored = sum(item.integrity == EvidenceIntegrity.UNANCHORED for item in records)
    if unanchored:
        warnings.append(
            f"{unanchored} coding record(s) lack exact source offsets/hash and are shown as unanchored."
        )
    return warnings


def _validate_code_hierarchy(state: ProjectState) -> list[str]:
    active_codes = [code for code in state.codebook.codes if not code.deprecated]
    by_id = {code.id: code for code in active_codes}
    if len(by_id) != len(active_codes):
        raise AnalysisIntegrityError("Active codebook contains duplicate code IDs")
    for code in active_codes:
        if code.parent_id is not None and code.parent_id not in by_id:
            raise AnalysisIntegrityError(
                f"Active code {code.id!r} references missing/deprecated parent {code.parent_id!r}"
            )
    visiting: set[str] = set()
    visited: set[str] = set()

    def visit(code_id: str) -> None:
        if code_id in visited:
            return
        if code_id in visiting:
            raise AnalysisIntegrityError("Active code hierarchy contains a cycle")
        visiting.add(code_id)
        parent_id = by_id[code_id].parent_id
        if parent_id is not None:
            visit(parent_id)
        visiting.remove(code_id)
        visited.add(code_id)

    for code_id in by_id:
        visit(code_id)

    children: dict[str | None, list[str]] = defaultdict(list)
    for code in active_codes:
        children[code.parent_id].append(code.id)
    for child_ids in children.values():
        child_ids.sort(key=lambda item: (by_id[item].level, by_id[item].name.casefold(), item))

    ordered: list[str] = []

    def append_subtree(parent_id: str | None) -> None:
        for child_id in children[parent_id]:
            ordered.append(child_id)
            append_subtree(child_id)

    append_subtree(None)
    return ordered


def _source_record(
    *,
    state: ProjectState,
    layer: AnalysisLayer,
    record: CodeApplication | HumanCodingDecision,
    code_id: str,
) -> AnalysisEvidenceRecord:
    documents = {document.id: document for document in state.corpus.documents}
    document = documents.get(record.doc_id)
    if document is None:
        raise AnalysisIntegrityError(
            f"Coding record {record.id!r} references missing document {record.doc_id!r}"
        )

    start = record.start_char
    end = record.end_char
    quote_hash = record.quote_hash
    if layer == AnalysisLayer.MODEL and (start is None or end is None or quote_hash is None):
        integrity = EvidenceIntegrity.UNANCHORED
    else:
        if start is None or end is None or quote_hash is None:
            raise AnalysisIntegrityError(f"Coding record {record.id!r} lacks required exact anchor")
        if start < 0 or end <= start or end > len(document.content):
            raise AnalysisIntegrityError(f"Coding record {record.id!r} has invalid source offsets")
        source_text = document.content[start:end]
        if source_text != record.quote_text:
            raise AnalysisIntegrityError(f"Coding record {record.id!r} quote text does not match source")
        if hashlib.sha256(source_text.encode("utf-8")).hexdigest() != quote_hash:
            raise AnalysisIntegrityError(f"Coding record {record.id!r} quote hash does not match source")
        integrity = EvidenceIntegrity.VERIFIED

    return AnalysisEvidenceRecord(
        record_id=record.id,
        layer=layer,
        code_id=code_id,
        document_id=record.doc_id,
        document_name=document.name,
        quote_text=record.quote_text,
        speaker=getattr(record, "speaker", None),
        start_char=start,
        end_char=end,
        quote_hash=quote_hash,
        confidence=record.confidence if isinstance(record, CodeApplication) else None,
        codebook_version=record.codebook_version,
        integrity=integrity,
    )


def evidence_records(state: ProjectState, layer: AnalysisLayer) -> list[AnalysisEvidenceRecord]:
    """Return all selected-layer records after validating source and code identities."""
    active_code_ids = {code.id for code in state.codebook.codes if not code.deprecated}
    records: list[AnalysisEvidenceRecord] = []
    if layer == AnalysisLayer.MODEL:
        for application in state.code_applications:
            if application.code_id not in active_code_ids:
                raise AnalysisIntegrityError(
                    f"Coding record {application.id!r} references unknown/deprecated code {application.code_id!r}"
                )
            records.append(_source_record(state=state, layer=layer, record=application, code_id=application.code_id))
    else:
        for decision in state.human_coding_decisions:
            if decision.disposition != ManualCodingDisposition.APPLIED:
                continue
            for code_id in decision.code_ids:
                if code_id not in active_code_ids:
                    raise AnalysisIntegrityError(
                        f"Coding record {decision.id!r} references unknown/deprecated code {code_id!r}"
                    )
                records.append(_source_record(state=state, layer=layer, record=decision, code_id=code_id))
    return sorted(
        records,
        key=lambda item: (
            item.document_name.casefold(),
            item.start_char is None,
            item.start_char if item.start_char is not None else 0,
            item.end_char if item.end_char is not None else 0,
            item.record_id,
            item.code_id,
        ),
    )


def project_matrix(state: ProjectState, layer: AnalysisLayer = AnalysisLayer.MODEL) -> AnalysisMatrixRead:
    """Project direct code counts across all documents with source-integrity checks."""
    ordered_code_ids = _validate_code_hierarchy(state)
    code_by_id = {code.id: code for code in state.codebook.codes if not code.deprecated}
    documents = sorted(state.corpus.documents, key=lambda document: (document.name.casefold(), document.id))
    records = evidence_records(state, layer)
    by_cell: dict[tuple[str, str], list[AnalysisEvidenceRecord]] = defaultdict(list)
    for record in records:
        by_cell[(record.code_id, record.document_id)].append(record)

    rows: list[AnalysisMatrixRow] = []
    for code_id in ordered_code_ids:
        code = code_by_id[code_id]
        cells: list[AnalysisMatrixCell] = []
        direct_count = 0
        for document in documents:
            cell_records = by_cell[(code_id, document.id)]
            count = len(cell_records)
            direct_count += count
            cells.append(
                AnalysisMatrixCell(
                    code_id=code_id,
                    document_id=document.id,
                    count=count,
                    verified_count=sum(item.integrity == EvidenceIntegrity.VERIFIED for item in cell_records),
                    unanchored_count=sum(item.integrity == EvidenceIntegrity.UNANCHORED for item in cell_records),
                )
            )
        rows.append(
            AnalysisMatrixRow(
                code_id=code.id,
                name=code.name,
                description=code.description,
                parent_id=code.parent_id,
                level=code.level,
                direct_count=direct_count,
                cells=cells,
            )
        )

    return AnalysisMatrixRead(
        project_id=state.id,
        project_name=state.name,
        basis=_basis(state, layer),
        documents=[AnalysisDocumentColumn(document_id=document.id, name=document.name) for document in documents],
        rows=rows,
        totals=AnalysisMatrixTotals(
            documents_count=len(documents),
            codes_count=len(rows),
            records_count=len(records),
            verified_count=sum(item.integrity == EvidenceIntegrity.VERIFIED for item in records),
            unanchored_count=sum(item.integrity == EvidenceIntegrity.UNANCHORED for item in records),
        ),
        warnings=_warnings(state, records),
    )


def project_evidence_page(
    state: ProjectState,
    *,
    code_id: str,
    document_id: str | None,
    layer: AnalysisLayer = AnalysisLayer.MODEL,
    limit: int = 50,
    offset: int = 0,
) -> AnalysisEvidencePage:
    """Return one bounded source-evidence page for a selected matrix cell/row."""
    active_codes = {code.id for code in state.codebook.codes if not code.deprecated}
    if code_id not in active_codes:
        raise AnalysisIdentityError(f"Unknown active code: {code_id}")
    document_ids = {document.id for document in state.corpus.documents}
    if document_id is not None and document_id not in document_ids:
        raise AnalysisIdentityError(f"Unknown document: {document_id}")
    records = [
        item for item in evidence_records(state, layer)
        if item.code_id == code_id and (document_id is None or item.document_id == document_id)
    ]
    if offset > len(records):
        raise AnalysisQueryError(
            f"Evidence offset {offset} is beyond the {len(records)} available record(s)"
        )
    return AnalysisEvidencePage(
        project_id=state.id,
        project_name=state.name,
        basis=_basis(state, layer),
        code_id=code_id,
        document_id=document_id,
        evidence=records[offset : offset + limit],
        returned=len(records[offset : offset + limit]),
        total=len(records),
        limit=limit,
        offset=offset,
        warnings=_warnings(state, records),
    )


def _review_url(project_id: str, target_type: str, target_id: str | None = None) -> str | None:
    modes = {"codebook": "codebook_policy", "code_application": "codes", "claim": "claims", "negative_case": "negative_cases", "code_relationship": "relationships", "entity_relationship": "relationships", "abductive_candidate": "abductive_candidates"}
    mode = modes.get(target_type)
    if mode is None:
        return None
    base = f"/review/{quote(project_id, safe='')}?mode={mode}"
    return base if target_id is None else f"{base}&target_id={quote(target_id, safe='')}"


def _validate_analysis_references(state: ProjectState) -> None:
    active_code_ids = {code.id for code in state.codebook.codes if not code.deprecated}
    entity_ids = {entity.id for entity in state.entities}
    for relationship in state.code_relationships:
        if relationship.source_code_id not in active_code_ids or relationship.target_code_id not in active_code_ids:
            raise AnalysisIntegrityError(f"Code relationship {relationship.id!r} references an unknown/deprecated code")
    for relationship in state.entity_relationships:
        if relationship.entity_1_id not in entity_ids or relationship.entity_2_id not in entity_ids:
            raise AnalysisIntegrityError(f"Entity relationship {relationship.id!r} references an unknown entity")


def project_theme_profile(state: ProjectState, *, code_id: str, layer: AnalysisLayer = AnalysisLayer.MODEL, evidence_limit: int = 50, evidence_offset: int = 0, section_limit: int = 50) -> ThemeProfileRead:
    _validate_analysis_references(state)
    code = next((item for item in state.codebook.codes if item.id == code_id and not item.deprecated), None)
    if code is None:
        raise AnalysisIdentityError(f"Unknown active code: {code_id}")
    evidence = project_evidence_page(state, code_id=code_id, document_id=None, layer=layer, limit=evidence_limit, offset=evidence_offset)
    def claims(kind: ClaimKind | None):
        rows = [claim for claim in state.claims if code_id in claim.scope.code_ids and (kind is None or claim.claim_kind == kind)]
        return sorted(rows, key=lambda item: item.id)
    def claim_rows(rows):
        return [ThemeClaimSummary(claim_id=item.id, claim_kind=item.claim_kind.value, claim_text=item.claim_text, support_status=item.support_status.value, adjudication_status=item.adjudication_status.value, supporting_anchor_count=len(item.supporting_anchors), contrary_anchor_count=len(item.contrary_anchors), review_url=_review_url(state.id, "negative_case" if item.claim_kind == ClaimKind.NEGATIVE_CASE else "claim", item.id)) for item in rows[:section_limit]]
    ordinary, negative = claims(None), claims(ClaimKind.NEGATIVE_CASE)
    ordinary = [item for item in ordinary if item.claim_kind != ClaimKind.NEGATIVE_CASE]
    patterns = sorted([item for item in state.observed_patterns if code_id in item.code_ids], key=lambda item: item.id)
    relationships = sorted([item for item in state.code_relationships if code_id in {item.source_code_id, item.target_code_id}], key=lambda item: item.id)
    truncated = []
    for name, rows in (("claims", ordinary), ("negative_cases", negative), ("patterns", patterns), ("relationships", relationships)):
        if len(rows) > section_limit: truncated.append(name)
    return ThemeProfileRead(project_id=state.id, project_name=state.name, basis=_basis(state, layer), code=ThemeCodeSummary(code_id=code.id, name=code.name, description=code.description, definition=code.definition, parent_id=code.parent_id, level=code.level, provenance=code.provenance.value, codebook_version=state.codebook.version), evidence=evidence, claims=claim_rows(ordinary), negative_cases=claim_rows(negative), patterns=[ThemePatternSummary(pattern_id=item.id, pattern_kind=item.pattern_kind.value, summary=item.summary, count=item.count, total=item.total, causal_interpretation_status=item.causal_interpretation_status.value) for item in patterns[:section_limit]], relationships=[ThemeRelationshipSummary(relationship_id=item.id, relationship_family="code", source_code_id=item.source_code_id, target_code_id=item.target_code_id, relationship_type=item.relationship_type, strength=item.strength, evidence_count=len(item.evidence), review_url=_review_url(state.id, "code_relationship", item.id)) for item in relationships[:section_limit]], totals=ThemeProfileTotals(evidence_count=evidence.total, claims_count=len(ordinary), negative_cases_count=len(negative), patterns_count=len(patterns), relationships_count=len(relationships)), truncated_sections=truncated, warnings=_warnings(state, evidence_records(state, layer)))


_ATTENTION_REASON_LABELS = {
    "stale_codebook": "Codebook changed since coding",
    "corrupt_reference": "Broken reference",
    "unanchored_application": "Missing source anchor",
    "grounding_issue": "Source anchor needs repair",
    "pending_negative_case": "Negative case awaiting review",
    "pending_claim": "Claim awaiting review",
    "pending_code_relationship": "Code relationship awaiting review",
    "pending_entity_relationship": "Entity relationship awaiting review",
    "provisional_abductive_candidate": "Provisional explanation awaiting review",
    "no_attention_items": "Nothing needs attention",
}


def _attention_label(reason: str) -> str:
    return _ATTENTION_REASON_LABELS.get(reason, reason.replace("_", " ").capitalize())


def _short_quote(text: str, limit: int = 90) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def project_attention(state: ProjectState, *, limit: int = 100, offset: int = 0) -> AnalysisAttentionRead:
    from qc_clean.core.pipeline.review import ReviewManager

    _validate_analysis_references(state)

    review_manager = ReviewManager(state)
    codes_by_id = {code.id: code for code in state.codebook.codes}
    entities_by_id = {entity.id: entity for entity in state.entities}
    items: list[AnalysisAttentionItem] = []
    def add(severity: AttentionSeverity, reason: str, target_type: str, target_id: str, summary: str, review_url: str | None = None):
        items.append(AnalysisAttentionItem(id=f"{reason}:{target_id}", severity=severity, reason_code=reason, reason_label=_attention_label(reason), summary=summary, target_type=target_type, target_id=target_id, review_url=review_url if review_url is not None else _review_url(state.id, target_type, target_id)))
    if state.stale_recode_required: add(AttentionSeverity.BLOCKING, "stale_codebook", "codebook", "codebook", "Recoding is required before treating analysis as current.", _review_url(state.id, "codebook"))
    for record in evidence_records(state, AnalysisLayer.MODEL):
        if record.integrity == EvidenceIntegrity.UNANCHORED: add(AttentionSeverity.REVIEW, "unanchored_application", "code_application", record.record_id, "Model application lacks an exact source anchor.")
    for issue in state.grounding_issues: add(AttentionSeverity.REVIEW, "grounding_issue", "grounding_issue", issue.id, "Grounding repair has no current review action.")
    for claim in state.claims:
        target_type = "negative_case" if claim.claim_kind == ClaimKind.NEGATIVE_CASE else "claim"
        if claim.adjudication_status == ClaimAdjudicationStatus.PENDING or review_manager.is_target_reviewable(target_type, claim.id):
            add(
                AttentionSeverity.REVIEW,
                "pending_negative_case" if target_type == "negative_case" else "pending_claim",
                target_type,
                claim.id,
                f"“{_short_quote(claim.claim_text)}” is pending review.",
            )
    for relationship in state.code_relationships:
        if review_manager.is_target_reviewable("code_relationship", relationship.id):
            source_name = codes_by_id.get(relationship.source_code_id)
            target_name = codes_by_id.get(relationship.target_code_id)
            label = (
                f"{source_name.name if source_name else relationship.source_code_id} "
                f"→ {target_name.name if target_name else relationship.target_code_id} "
                f"({relationship.relationship_type.replace('_', ' ')})"
            )
            add(AttentionSeverity.REVIEW, "pending_code_relationship", "code_relationship", relationship.id, f"{label} is pending review.")
    for relationship in state.entity_relationships:
        if review_manager.is_target_reviewable("entity_relationship", relationship.id):
            entity_1 = entities_by_id.get(relationship.entity_1_id)
            entity_2 = entities_by_id.get(relationship.entity_2_id)
            label = (
                f"{entity_1.name if entity_1 else relationship.entity_1_id} "
                f"→ {entity_2.name if entity_2 else relationship.entity_2_id} "
                f"({relationship.relationship_type.replace('_', ' ')})"
            )
            add(AttentionSeverity.REVIEW, "pending_entity_relationship", "entity_relationship", relationship.id, f"{label} is pending review.")
    for candidate in state.abductive_explanations:
        if candidate.status == AbductiveExplanationStatus.CANDIDATE:
            add(
                AttentionSeverity.REVIEW,
                "provisional_abductive_candidate",
                "abductive_candidate",
                candidate.id,
                f"“{_short_quote(candidate.explanation_text)}” is a provisional explanation awaiting review.",
            )
    if not items: add(AttentionSeverity.INFO, "no_attention_items", "none", "none", "No current review attention items.")
    review_urls = [item.review_url for item in items if item.review_url is not None]
    if len(set(review_urls)) != len(review_urls):
        raise AnalysisIntegrityError(
            "Attention queue contains duplicate review targets; exact focus would be ambiguous"
        )
    order = {"stale_codebook": 0, "corrupt_reference": 1, "unanchored_application": 2, "grounding_issue": 3, "pending_negative_case": 4, "pending_claim": 5, "pending_code_relationship": 6, "pending_entity_relationship": 7, "provisional_abductive_candidate": 8, "no_attention_items": 9}
    items.sort(key=lambda item: (order[item.reason_code], item.target_id))
    if offset > len(items): raise AnalysisQueryError(f"Attention offset {offset} is beyond the {len(items)} available item(s)")
    counts = {severity: sum(item.severity == severity for item in items) for severity in AttentionSeverity}
    return AnalysisAttentionRead(project_id=state.id, project_name=state.name, items=items[offset:offset + limit], counts_by_severity=counts, returned=len(items[offset:offset + limit]), total=len(items), limit=limit, offset=offset)
