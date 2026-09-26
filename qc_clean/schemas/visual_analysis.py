"""Strict read contracts for the source-steppable analysis workspace."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict


class AnalysisLayer(str, Enum):
    """One retained coding layer selected for an analysis projection."""

    MODEL = "model"
    HUMAN = "human"


class EvidenceIntegrity(str, Enum):
    """Whether an evidence record can be re-derived from current source text."""

    VERIFIED = "verified"
    UNANCHORED = "unanchored"


class _StrictRead(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AnalysisBasis(_StrictRead):
    schema_version: Literal["1"] = "1"
    layer: AnalysisLayer
    unit: Literal["coding_record"] = "coding_record"
    column_dimension: Literal["document"] = "document"
    codebook_version: int
    stale_recode_required: bool


class AnalysisDocumentColumn(_StrictRead):
    document_id: str
    name: str


class AnalysisEvidenceRecord(_StrictRead):
    record_id: str
    layer: AnalysisLayer
    code_id: str
    document_id: str
    document_name: str
    quote_text: str
    speaker: str | None
    start_char: int | None
    end_char: int | None
    quote_hash: str | None
    confidence: float | None
    codebook_version: int
    integrity: EvidenceIntegrity


class AnalysisMatrixCell(_StrictRead):
    code_id: str
    document_id: str
    count: int
    verified_count: int
    unanchored_count: int


class AnalysisMatrixTotals(_StrictRead):
    documents_count: int
    codes_count: int
    records_count: int
    verified_count: int
    unanchored_count: int


class AnalysisMatrixRow(_StrictRead):
    code_id: str
    name: str
    description: str
    parent_id: str | None
    level: int
    direct_count: int
    cells: list[AnalysisMatrixCell]


class AnalysisMatrixRead(_StrictRead):
    project_id: str
    project_name: str
    basis: AnalysisBasis
    documents: list[AnalysisDocumentColumn]
    rows: list[AnalysisMatrixRow]
    totals: AnalysisMatrixTotals
    warnings: list[str]


class AnalysisEvidencePage(_StrictRead):
    project_id: str
    project_name: str
    basis: AnalysisBasis
    code_id: str
    document_id: str | None
    evidence: list[AnalysisEvidenceRecord]
    returned: int
    total: int
    limit: int
    offset: int
    warnings: list[str]


class ThemeCodeSummary(_StrictRead):
    code_id: str; name: str; description: str; definition: str; parent_id: str | None; level: int; provenance: str; codebook_version: int


class ThemeClaimSummary(_StrictRead):
    claim_id: str; claim_kind: str; claim_text: str; support_status: str; adjudication_status: str; supporting_anchor_count: int; contrary_anchor_count: int; review_url: str


class ThemePatternSummary(_StrictRead):
    pattern_id: str; pattern_kind: str; summary: str; count: int; total: int; causal_interpretation_status: str


class ThemeRelationshipSummary(_StrictRead):
    relationship_id: str; relationship_family: Literal["code"]; source_code_id: str; target_code_id: str; relationship_type: str; strength: float; evidence_count: int; review_url: str


class ThemeProfileTotals(_StrictRead):
    evidence_count: int; claims_count: int; negative_cases_count: int; patterns_count: int; relationships_count: int


class ThemeProfileRead(_StrictRead):
    project_id: str; project_name: str; basis: AnalysisBasis; code: ThemeCodeSummary; evidence: AnalysisEvidencePage; claims: list[ThemeClaimSummary]; negative_cases: list[ThemeClaimSummary]; patterns: list[ThemePatternSummary]; relationships: list[ThemeRelationshipSummary]; totals: ThemeProfileTotals; truncated_sections: list[str]; warnings: list[str]


class AttentionSeverity(str, Enum):
    BLOCKING = "blocking"; REVIEW = "review"; INFO = "info"


class AnalysisAttentionItem(_StrictRead):
    id: str; severity: AttentionSeverity; reason_code: str; reason_label: str; summary: str; target_type: str; target_id: str; review_url: str | None


class AnalysisAttentionRead(_StrictRead):
    project_id: str; project_name: str; items: list[AnalysisAttentionItem]; counts_by_severity: dict[AttentionSeverity, int]; returned: int; total: int; limit: int; offset: int


class CooccurrenceEdgeRead(_StrictRead):
    edge_kind: Literal["derived_cooccurrence"]
    left_code_id: str; right_code_id: str; segment_ids: list[str]; application_ids: list[str]; cooccurring_segment_count: int; segment_denominator: int


class CooccurrenceRead(_StrictRead):
    project_id: str
    unit: Literal["canonical_segment"]
    edges: list[CooccurrenceEdgeRead]
    stale_recode_required: bool
    warnings: list[str]


class CooccurrenceEvidenceSegmentRead(_StrictRead):
    segment_id: str
    document_id: str
    start_char: int
    end_char: int
    left_applications: list[AnalysisEvidenceRecord]
    right_applications: list[AnalysisEvidenceRecord]


class CooccurrenceEvidencePage(_StrictRead):
    edge_kind: Literal["derived_cooccurrence"]
    left_code_id: str; right_code_id: str; segment_denominator: int; segments: list[CooccurrenceEvidenceSegmentRead]; total: int; returned: int; limit: int; offset: int
    stale_recode_required: bool
    warnings: list[str]


class AssertedRelationshipEdgeRead(_StrictRead):
    edge_kind: Literal["asserted_relationship"]
    relationship_id: str
    source_code_id: str
    target_code_id: str
    relationship_type: str
    strength: float
    evidence_application_ids: list[str]
    legacy_evidence: list[str]
    evidence_integrity: Literal["verified", "unanchored"]
    conditions: list[str]
    consequences: list[str]


class AssertedRelationshipsRead(_StrictRead):
    project_id: str
    relationships: list[AssertedRelationshipEdgeRead]
    stale_recode_required: bool
    warnings: list[str]


class AssertedRelationshipEvidencePage(_StrictRead):
    relationship: AssertedRelationshipEdgeRead
    evidence: list[AnalysisEvidenceRecord]
    stale_recode_required: bool
    warnings: list[str]
