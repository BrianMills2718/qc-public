"""Strict contracts for evidence-steppable source sequence analysis."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.schemas.visual_analysis import AnalysisEvidenceRecord, AnalysisLayer


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourceSequenceBasis(_StrictModel):
    layer: AnalysisLayer
    direct_code_id: str | None = None
    codebook_version: int = Field(ge=1)
    unit: Literal["canonical_segment"] = "canonical_segment"
    ordering: Literal["source_character_offset"] = "source_character_offset"
    coordinate_kind: Literal[
        "source_character_sequence"
    ] = "source_character_sequence"
    time_semantics: Literal["none"] = "none"
    coverage_semantics: Literal["applied_records_only"] = "applied_records_only"
    document_id: str
    document_name: str
    document_char_count: int = Field(ge=0)
    document_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class SourceSequenceEvent(_StrictModel):
    segment_id: str
    segment_index: int = Field(ge=0)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    source_position_fraction: float = Field(ge=0, le=1)
    speaker: str
    text: str
    applications: list[AnalysisEvidenceRecord] = Field(min_length=1)


class SourceSequenceRead(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: str
    sequence_id: str = Field(pattern=r"^[0-9a-f]{64}$")
    availability: Literal["available", "no_canonical_segments"]
    basis: SourceSequenceBasis
    canonical_segment_count: int = Field(ge=0)
    matched_event_count: int = Field(ge=0)
    matched_record_count: int = Field(ge=0)
    returned: int = Field(ge=0)
    limit: int = Field(ge=1, le=100)
    offset: int = Field(ge=0)
    events: list[SourceSequenceEvent]
