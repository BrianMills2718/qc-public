"""Strict contracts for source-cited analytic write-ups."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _StrictRead(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SourcedWriteupCitation(_StrictRead):
    marker: str
    application_id: str
    code_id: str
    code_name: str
    document_id: str
    document_name: str
    speaker: str | None
    start_char: int
    end_char: int
    quote_text: str
    quote_hash: str


class SourcedWriteupSection(_StrictRead):
    proposition_id: str
    kind: Literal["key_finding", "cross_cutting_pattern"]
    heading: str
    text: str
    supporting_code_ids: list[str]
    citation_markers: list[str]
    # Markers grouped by identical source span (same document + exact
    # offsets), in first-appearance order. Two codes can legitimately apply
    # to the same passage; this lets a renderer print that quote once with
    # every applicable marker/code attached, instead of the same quote text
    # repeated once per marker.
    citation_groups: list[list[str]]


class UnresolvedWriteupProposition(_StrictRead):
    proposition_id: str
    kind: Literal["key_finding", "cross_cutting_pattern"]
    text: str
    reason: Literal["no_exact_application_support"]


class SourcedWriteupCounts(_StrictRead):
    sourced_sections: int
    unresolved_propositions: int
    unique_citations: int


class SourcedWriteupGoalRead(_StrictRead):
    research_questions: list[str] = Field(min_length=1)
    analytic_profile: str
    category_development: str
    intended_use: str
    requested_outputs: list[str]
    interpretive_focus: str
    non_claims: list[str]


class SourcedWriteupScopeRead(_StrictRead):
    document_count: int = Field(ge=0)
    phenomenon: str
    population: str
    sampling_frame: str
    inclusion_criteria: list[str]
    exclusion_criteria: list[str]
    notes: str


class SourcedWriteupRead(_StrictRead):
    schema_version: Literal["2"] = "2"
    project_id: str
    project_name: str
    source_state_sha256: str
    title: str
    corpus_scope_statement: str
    analytic_goal_statement: str
    analytic_goal_sha256: str | None
    analytic_goal: SourcedWriteupGoalRead | None
    corpus_scope: SourcedWriteupScopeRead
    sections: list[SourcedWriteupSection]
    unresolved: list[UnresolvedWriteupProposition]
    citations: list[SourcedWriteupCitation]
    counts: SourcedWriteupCounts
    warnings: list[str]
    caution: str
    markdown: str
