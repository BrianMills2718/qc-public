"""Zero-call fixed-budget passage-selection diagnostic for Plan #278."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from math import log
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.schemas.domain import CodeApplication, ProjectState, Provenance


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class LexicalSelection(_StrictModel):
    rank: int = Field(ge=1)
    code_id: str
    doc_id: str
    segment_id: str
    segment_index: int = Field(ge=0)
    score: float = Field(ge=0)


class SparseSelectionResult(_StrictModel):
    schema_version: Literal[1] = 1
    method: Literal["fixed_budget_code_segment_bm25"] = "fixed_budget_code_segment_bm25"
    budget: int = Field(gt=0)
    selected_count: int = Field(gt=0)
    selections: list[LexicalSelection]
    applications: list[dict[str, Any]]
    model_calls: Literal[0] = 0
    cost_usd: Literal[0.0] = 0.0


class CharacterBudgetSelectionResult(_StrictModel):
    schema_version: Literal[1] = 1
    method: Literal[
        "exact_length_multiset_code_segment_bm25_windows"
    ] = "exact_length_multiset_code_segment_bm25_windows"
    baseline_lengths: list[int]
    selected_count: int = Field(gt=0)
    selected_characters: int = Field(gt=0)
    selections: list[LexicalSelection]
    applications: list[dict[str, Any]]
    model_calls: Literal[0] = 0
    cost_usd: Literal[0.0] = 0.0


_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_'-]*")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "have", "in", "into", "is", "it", "its", "of", "on", "or",
    "that", "the", "their", "this", "to", "was", "were", "with",
}


def select_lexical_applications(
    state: ProjectState | dict[str, Any], *, budget: int
) -> dict[str, Any]:
    """Select exactly ``budget`` grounded segment/code pairs without gold input."""
    project = ProjectState.model_validate(state)
    if budget < 1:
        raise ValueError("Selection budget must be at least 1")
    documents, codes, segments, candidates = _ranking_context(project)
    if budget > len(segments):
        raise ValueError("Selection budget exceeds the unique segment count")

    selected: list[tuple[float, str, str, int, str]] = []
    selected_segments: set[str] = set()
    for candidate in candidates:
        if candidate[4] in selected_segments:
            continue
        selected.append(candidate)
        selected_segments.add(candidate[4])
        if len(selected) == budget:
            break
    if len(selected) != budget:
        raise ValueError("Could not satisfy the fixed selection budget")

    selection_rows: list[LexicalSelection] = []
    applications: list[dict[str, Any]] = []
    for rank, (score, code_id, doc_id, segment_index, segment_id) in enumerate(selected, 1):
        segment = segments[segment_id]
        digest = hashlib.sha256(segment.text.encode("utf-8")).hexdigest()
        app_id = "lexical-app-" + hashlib.sha256(
            f"{code_id}\0{segment_id}".encode("utf-8")
        ).hexdigest()[:16]
        selection_rows.append(LexicalSelection(
            rank=rank, code_id=code_id, doc_id=doc_id, segment_id=segment_id,
            segment_index=segment_index, score=score,
        ))
        applications.append(CodeApplication(
            id=app_id, code_id=code_id, doc_id=doc_id,
            quote_text=segment.text, speaker=segment.speaker or None,
            start_char=segment.start_char, end_char=segment.end_char,
            quote_hash=digest, confidence=0.0, applied_by=Provenance.SYSTEM,
            codebook_version=project.codebook.version,
        ).model_dump(mode="json"))
    return SparseSelectionResult(
        budget=budget, selected_count=len(selected),
        selections=selection_rows, applications=applications,
    ).model_dump(mode="json")


def select_character_budgeted_lexical_applications(
    state: ProjectState | dict[str, Any],
    baseline_applications: list[CodeApplication | dict[str, Any]],
) -> dict[str, Any]:
    """Select source-only windows preserving the baseline quote-length multiset."""
    project = ProjectState.model_validate(state)
    documents, codes, segments, candidates = _ranking_context(project)
    baseline = [CodeApplication.model_validate(value) for value in baseline_applications]
    if not baseline:
        raise ValueError("Character-budget selection requires baseline applications")
    lengths: list[int] = []
    for app in baseline:
        if app.start_char is None or app.end_char is None or app.doc_id not in documents:
            raise ValueError(f"Invalid baseline anchor: {app.id}")
        content = documents[app.doc_id].content
        if (
            app.start_char < 0 or app.end_char <= app.start_char
            or app.end_char > len(content)
            or content[app.start_char:app.end_char] != app.quote_text
        ):
            raise ValueError(f"Invalid baseline anchor: {app.id}")
        lengths.append(app.end_char - app.start_char)
    lengths.sort(reverse=True)

    selected_segments: set[str] = set()
    selected: list[tuple[float, str, str, int, str, int]] = []
    for target_length in lengths:
        match = next((
            candidate for candidate in candidates
            if candidate[4] not in selected_segments
            and len(segments[candidate[4]].text) >= target_length
        ), None)
        if match is None:
            raise ValueError("Could not satisfy the exact baseline length multiset")
        selected_segments.add(match[4])
        selected.append((*match, target_length))

    selection_rows: list[LexicalSelection] = []
    applications: list[dict[str, Any]] = []
    for rank, (score, code_id, doc_id, segment_index, segment_id, length) in enumerate(selected, 1):
        segment = segments[segment_id]
        code = codes[code_id]
        query = _terms(" ".join((code.name, code.description, code.definition)))
        relative_start = _best_window_start(segment.text, length, query)
        quote = segment.text[relative_start:relative_start + length]
        start = segment.start_char + relative_start
        end = start + length
        digest = hashlib.sha256(quote.encode("utf-8")).hexdigest()
        app_id = "char-budget-app-" + hashlib.sha256(
            f"{code_id}\0{segment_id}\0{start}\0{end}".encode("utf-8")
        ).hexdigest()[:16]
        selection_rows.append(LexicalSelection(
            rank=rank, code_id=code_id, doc_id=doc_id, segment_id=segment_id,
            segment_index=segment_index, score=score,
        ))
        applications.append(CodeApplication(
            id=app_id, code_id=code_id, doc_id=doc_id, quote_text=quote,
            speaker=segment.speaker or None, start_char=start, end_char=end,
            quote_hash=digest, confidence=0.0, applied_by=Provenance.SYSTEM,
            codebook_version=project.codebook.version,
        ).model_dump(mode="json"))
    candidate_lengths = sorted(
        (len(value["quote_text"]) for value in applications), reverse=True
    )
    if candidate_lengths != lengths:
        raise ValueError("Candidate application lengths drifted from the baseline multiset")
    return CharacterBudgetSelectionResult(
        baseline_lengths=lengths, selected_count=len(applications),
        selected_characters=sum(lengths), selections=selection_rows,
        applications=applications,
    ).model_dump(mode="json")


def _ranking_context(project: ProjectState) -> tuple[
    dict[str, Any], dict[str, Any], dict[str, Any],
    list[tuple[float, str, str, int, str]],
]:
    documents = _unique(project.corpus.documents, "document")
    codes = _unique(project.codebook.codes, "code")
    segments = _unique(project.segments, "segment")
    if not codes or not segments:
        raise ValueError("Selection requires at least one code and one segment")
    counts_by_segment: dict[str, Counter[str]] = {}
    document_frequency: Counter[str] = Counter()
    token_lengths: dict[str, int] = {}
    for segment in segments.values():
        if segment.doc_id not in documents:
            raise ValueError(f"Unknown segment document: {segment.id}")
        document = documents[segment.doc_id]
        if (
            segment.start_char < 0 or segment.end_char <= segment.start_char
            or segment.end_char > len(document.content)
            or document.content[segment.start_char:segment.end_char] != segment.text
        ):
            raise ValueError(f"Segment source round-trip failed: {segment.id}")
        counts = Counter(_term_sequence(segment.text))
        counts_by_segment[segment.id] = counts
        token_lengths[segment.id] = sum(counts.values())
        document_frequency.update(counts.keys())
    average_length = sum(token_lengths.values()) / len(token_lengths)
    candidates: list[tuple[float, str, str, int, str]] = []
    for code in codes.values():
        query = _terms(" ".join((code.name, code.description, code.definition)))
        for segment in segments.values():
            score = _bm25(
                query, counts_by_segment[segment.id], token_lengths[segment.id],
                average_length, len(segments), document_frequency,
            )
            candidates.append((score, code.id, segment.doc_id, segment.index, segment.id))
    candidates.sort(key=lambda row: (-row[0], row[1], row[2], row[3], row[4]))
    return documents, codes, segments, candidates


def _best_window_start(text: str, length: int, query: set[str]) -> int:
    maximum_start = len(text) - length
    starts = {0, maximum_start}
    for match in _TOKEN_RE.finditer(text):
        starts.add(min(max(match.start() - length // 2, 0), maximum_start))
    scored = [
        (sum(term in query for term in _term_sequence(text[start:start + length])), start)
        for start in starts
    ]
    return min(scored, key=lambda value: (-value[0], value[1]))[1]


def _unique(values: list[Any], label: str) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for value in values:
        if value.id in result:
            raise ValueError(f"Duplicate {label} ID: {value.id}")
        result[value.id] = value
    return result


def _term_sequence(text: str) -> list[str]:
    return [value for value in _TOKEN_RE.findall(text.casefold()) if value not in _STOPWORDS]


def _terms(text: str) -> set[str]:
    return set(_term_sequence(text))


def _bm25(
    query: set[str], counts: Counter[str], length: int, average_length: float,
    corpus_size: int, document_frequency: Counter[str], *, k1: float = 1.5,
    b: float = 0.75,
) -> float:
    if not query or not counts or not average_length:
        return 0.0
    score = 0.0
    length_norm = 1 - b + b * length / average_length
    for term in sorted(query):
        tf = counts.get(term, 0)
        if not tf:
            continue
        df = document_frequency.get(term, 0)
        inverse_frequency = log(1 + ((corpus_size - df + 0.5) / (df + 0.5)))
        score += inverse_frequency * ((tf * (k1 + 1)) / (tf + k1 * length_norm))
    return score
