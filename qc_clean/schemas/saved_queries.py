"""Strict contracts for persisted Boolean/proximity evidence queries."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.visual_analysis import AnalysisEvidenceRecord, AnalysisLayer


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CanonicalSegmentProximity(_StrictModel):
    """Explicit ordered-source proximity over canonical segments."""

    unit: Literal["canonical_segment"] = "canonical_segment"
    max_segment_distance: int = Field(ge=0, le=10)


class SavedEvidenceQueryAst(_StrictModel):
    """Bounded flat AST; exclusions are positive-query-scoped Boolean NOT."""

    operator: Literal["and", "or"]
    include_code_ids: tuple[str, ...] = Field(min_length=1, max_length=8)
    exclude_code_ids: tuple[str, ...] = Field(default=(), max_length=8)
    proximity: CanonicalSegmentProximity | None = None

    @model_validator(mode="after")
    def validate_expression(self) -> "SavedEvidenceQueryAst":
        if any(not code_id.strip() for code_id in self.include_code_ids):
            raise ValueError("Included code IDs must be non-empty")
        if any(not code_id.strip() for code_id in self.exclude_code_ids):
            raise ValueError("Excluded code IDs must be non-empty")
        if len(set(self.include_code_ids)) != len(self.include_code_ids):
            raise ValueError("Included code IDs must be unique")
        if len(set(self.exclude_code_ids)) != len(self.exclude_code_ids):
            raise ValueError("Excluded code IDs must be unique")
        if set(self.include_code_ids) & set(self.exclude_code_ids):
            raise ValueError("Included and excluded code IDs must be disjoint")
        if self.proximity is not None and (
            self.operator != "and" or len(self.include_code_ids) != 2
        ):
            raise ValueError(
                "Canonical-segment proximity requires AND with exactly two included codes"
            )
        return self


class SavedEvidenceQueryCreateRequest(_StrictModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    layer: AnalysisLayer = AnalysisLayer.MODEL
    ast: SavedEvidenceQueryAst


class SavedEvidenceQuery(_StrictModel):
    schema_version: Literal[1] = 1
    id: str = Field(default_factory=lambda: f"query_{uuid.uuid4().hex}")
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)
    layer: AnalysisLayer
    ast: SavedEvidenceQueryAst
    codebook_version: int = Field(ge=1)
    source_basis_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    created_at: str = Field(default_factory=lambda: datetime.now().isoformat())


class SavedEvidenceQueryListRead(_StrictModel):
    project_id: str
    items: list[SavedEvidenceQuery]


class SavedQuerySourceSegment(_StrictModel):
    segment_id: str
    document_id: str
    document_name: str
    index: int = Field(ge=0)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    text: str


class SavedQueryMatch(_StrictModel):
    match_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    document_id: str
    document_name: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    segments: list[SavedQuerySourceSegment] = Field(min_length=1)
    evidence: list[AnalysisEvidenceRecord] = Field(min_length=1)
    included_code_ids: tuple[str, ...] = Field(min_length=1)
    excluded_code_ids: tuple[str, ...] = ()


class SavedQueryResultRead(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: str
    query: SavedEvidenceQuery
    result_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    matches: list[SavedQueryMatch]
    total: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    warnings: list[str] = Field(default_factory=list)


class SavedEvidenceQueryDeleteRead(_StrictModel):
    project_id: str
    deleted_query_id: str
