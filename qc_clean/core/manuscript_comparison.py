"""Blind, scope-matched comparison of complete qualitative-analysis outputs."""

from __future__ import annotations

import hashlib
import json
import re
from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ManuscriptComparisonDimension(str, Enum):
    RESEARCH_QUESTION_COVERAGE = "research_question_coverage"
    ANALYTIC_SPECIFICITY = "analytic_specificity"
    INTERPRETIVE_COHERENCE = "interpretive_coherence"
    CROSS_CASE_DIFFERENTIATION = "cross_case_differentiation"
    NEGATIVE_CASE_INTEGRATION = "negative_case_integration"
    RELATIONSHIP_INSIGHT = "relationship_and_mechanism_insight"
    EVIDENCE_USE = "evidence_use"
    RESEARCH_UTILITY = "research_utility"


class ComparisonQuote(_StrictModel):
    quote_id: str = Field(min_length=1)
    participant_id: str = Field(pattern=r"^A(?:0[2-9]|1[0-9]|2[0-6])$")
    quote_text: str = Field(min_length=12, max_length=900)


class ComparisonProposition(_StrictModel):
    proposition_id: str = Field(min_length=1)
    text: str = Field(min_length=40, max_length=1_000)
    evidence_quotes: list[ComparisonQuote] = Field(min_length=1, max_length=4)


class ComparisonRelationship(ComparisonProposition):
    relationship_kind: Literal[
        "mechanism",
        "enabling_condition",
        "constraint",
        "qualification",
        "tension",
    ]
    conditions: str = Field(min_length=20, max_length=500)
    pathway: str = Field(min_length=30, max_length=700)
    consequence: str = Field(min_length=20, max_length=500)


class ResearchQuestionAnalysis(_StrictModel):
    research_question_id: Literal["RQ1", "RQ2", "RQ3"]
    propositions: list[ComparisonProposition] = Field(min_length=2, max_length=8)


class NormalizedQualitativeAnalysis(_StrictModel):
    schema_version: Literal[1] = 1
    analysis_id: str = Field(min_length=1)
    answers_by_research_question: list[ResearchQuestionAnalysis] = Field(
        min_length=3, max_length=3
    )
    # Theme count should reflect the source analysis rather than an arbitrary
    # three-item quota. RQ propositions preserve the required analytic coverage.
    themes: list[ComparisonProposition] = Field(min_length=2, max_length=12)
    cross_case_variations: list[ComparisonProposition] = Field(
        min_length=1, max_length=10
    )
    relationships: list[ComparisonRelationship] = Field(min_length=3, max_length=10)
    negative_or_deviant_cases: list[ComparisonProposition] = Field(
        min_length=1, max_length=10
    )
    limitations: list[str] = Field(min_length=1, max_length=8)

    @model_validator(mode="after")
    def complete_and_unique(self) -> "NormalizedQualitativeAnalysis":
        question_ids = [
            item.research_question_id for item in self.answers_by_research_question
        ]
        if len(question_ids) != len(set(question_ids)) or set(question_ids) != {
            "RQ1",
            "RQ2",
            "RQ3",
        }:
            raise ValueError("Normalized analysis must answer RQ1, RQ2, and RQ3")
        propositions = [
            item
            for answer in self.answers_by_research_question
            for item in answer.propositions
        ] + [
            *self.themes,
            *self.cross_case_variations,
            *self.relationships,
            *self.negative_or_deviant_cases,
        ]
        proposition_ids = [item.proposition_id for item in propositions]
        quote_ids = [
            quote.quote_id
            for proposition in propositions
            for quote in proposition.evidence_quotes
        ]
        if len(proposition_ids) != len(set(proposition_ids)):
            raise ValueError("Normalized proposition IDs must be unique")
        if len(quote_ids) != len(set(quote_ids)):
            raise ValueError("Normalized quote IDs must be unique")
        return self


class ManuscriptDimensionScore(_StrictModel):
    dimension: ManuscriptComparisonDimension
    rating: Literal["excellent", "good", "adequate", "poor"]
    citations: list[str] = Field(min_length=1, max_length=8)
    rationale: str = Field(min_length=40, max_length=1_000)


class ManuscriptCandidateScorecard(_StrictModel):
    schema_version: Literal[1] = 1
    dimensions: list[ManuscriptDimensionScore]
    overall_rating: Literal["excellent", "good", "adequate", "poor"]
    overall_rationale: str = Field(min_length=40, max_length=1_200)

    @model_validator(mode="after")
    def complete_dimensions(self) -> "ManuscriptCandidateScorecard":
        returned = [item.dimension for item in self.dimensions]
        if len(returned) != len(set(returned)) or set(returned) != set(
            ManuscriptComparisonDimension
        ):
            raise ValueError(
                "Scorecard must return every comparison dimension exactly once"
            )
        return self


class ManuscriptDimensionJudgment(_StrictModel):
    dimension: ManuscriptComparisonDimension
    preferred: Literal["candidate_a", "candidate_b", "tie"]
    candidate_a_citations: list[str] = Field(min_length=1, max_length=8)
    candidate_b_citations: list[str] = Field(min_length=1, max_length=8)
    rationale: str = Field(min_length=40, max_length=1_000)


class ManuscriptJudgePayload(_StrictModel):
    schema_version: Literal[1] = 1
    dimensions: list[ManuscriptDimensionJudgment]
    overall: Literal["candidate_a", "candidate_b", "tie", "mixed"]
    overall_rationale: str = Field(min_length=40, max_length=1_200)

    @model_validator(mode="after")
    def complete_dimensions(self) -> "ManuscriptJudgePayload":
        returned = [item.dimension for item in self.dimensions]
        if len(returned) != len(set(returned)) or set(returned) != set(
            ManuscriptComparisonDimension
        ):
            raise ValueError("Judge must return every comparison dimension exactly once")
        return self


class ManuscriptJudgePresentation(_StrictModel):
    orientation: Literal["system_as_a", "human_as_a"]
    payload: ManuscriptJudgePayload
    logical_call_id: str = Field(min_length=1)


class ManuscriptJudgeReadout(_StrictModel):
    judge_name: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    controls_passed: list[
        Literal[
            "identity",
            "unsupported_claim",
            "unsupported_claim_mirrored",
            "scorecard_degradation",
            "scorecard_identity",
            "scorecard_unsupported",
            "scorecard_unsupported_mirrored",
        ]
    ] = Field(min_length=2, max_length=4)
    protocol: Literal[
        "pairwise_full_analysis_v1",
        "independent_scorecards_v2",
    ] = "pairwise_full_analysis_v1"
    system_scorecard: ManuscriptCandidateScorecard | None = None
    human_scorecard: ManuscriptCandidateScorecard | None = None
    presentations: list[ManuscriptJudgePresentation] = Field(min_length=2, max_length=2)
    dimension_results: dict[
        ManuscriptComparisonDimension,
        Literal["system", "human", "tie", "mixed"],
    ]
    overall_result: Literal["system", "human", "tie", "tradeoff", "mixed"]

    @model_validator(mode="after")
    def balanced_and_reconciled(self) -> "ManuscriptJudgeReadout":
        legacy_controls = {
            "identity",
            "unsupported_claim",
        }
        current_controls = {
            "identity",
            "unsupported_claim",
            "unsupported_claim_mirrored",
        }
        scorecard_controls = {
            "scorecard_degradation",
            "scorecard_identity",
            "scorecard_unsupported",
            "scorecard_unsupported_mirrored",
        }
        actual_controls = set(self.controls_passed)
        allowed_controls = {frozenset(legacy_controls), frozenset(current_controls)}
        if self.protocol == "independent_scorecards_v2":
            if self.system_scorecard is None or self.human_scorecard is None:
                raise ValueError("Scorecard protocol requires both candidate scorecards")
            allowed_controls = {frozenset(scorecard_controls)}
        if frozenset(actual_controls) not in allowed_controls:
            raise ValueError(
                "Judge readout requires either the complete legacy or current "
                "comparison controls"
            )
        if {item.orientation for item in self.presentations} != {
            "system_as_a",
            "human_as_a",
        }:
            raise ValueError("Judge readout requires both candidate orders")
        expected_dimensions, expected_overall = reconcile_presentations(
            self.presentations
        )
        if (
            self.protocol == "pairwise_full_analysis_v1"
            and expected_overall == "tradeoff"
        ):
            expected_overall = "mixed"
        if self.dimension_results != expected_dimensions:
            raise ValueError("Dimension reconciliation does not match presentations")
        if self.overall_result != expected_overall:
            raise ValueError("Overall reconciliation does not match presentations")
        return self


class QualitativeManuscriptComparison(_StrictModel):
    schema_version: Literal[1, 2] = 1
    comparison_id: str = Field(min_length=1)
    system_manuscript_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    human_article_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    research_questions: list[str] = Field(min_length=3, max_length=3)
    shared_scope: list[str] = Field(min_length=1)
    excluded_advantages: list[str] = Field(min_length=1)
    system_analysis: NormalizedQualitativeAnalysis
    human_analysis: NormalizedQualitativeAnalysis
    renderer_model: str = Field(min_length=1)
    renderer_reasoning_effort: str = Field(min_length=1)
    renderer_logical_call_ids: list[str] = Field(min_length=2, max_length=2)
    normalization_notes: list[str] = Field(min_length=1)
    judges: list[ManuscriptJudgeReadout] = Field(min_length=1)
    bounded_conclusion: str = Field(min_length=1)


def validate_normalized_analysis(
    analysis: NormalizedQualitativeAnalysis,
    *,
    source_text: str,
) -> None:
    """Prove every quotation round-trips after PDF whitespace normalization."""
    def normalize(value: str) -> str:
        value = re.sub(
            r"\n\d{3}\n[^\n]*(?:Le Foll|Journal of Electronic Publishing)[^\n]*\n",
            "\n",
            value,
            flags=re.IGNORECASE,
        )
        value = re.sub(r"\[([A-Za-z])\]", r"\1", value)
        value = re.sub(r"\[[^\]]+\]", "", value)
        value = re.sub(r"(?<=\w)-\s+(?=\w)", "", value)
        # Repair occasional PDF kerning extraction such as ``T o me``.
        value = re.sub(r"\b([A-Za-z])\s+([a-z])\b", r"\1\2", value)
        value = re.sub(
            r"\b\d{3}\s+le foll\s+well parts of linguistics is open\b",
            "",
            value,
            flags=re.IGNORECASE,
        )
        value = re.sub(
            r"\b\d{3}\s+journal of electronic publishing\s+29\s+1\b",
            "",
            value,
            flags=re.IGNORECASE,
        )
        return " ".join(re.findall(r"\w+", value.casefold()))

    normalized_source = normalize(source_text)
    propositions = [
        item
        for answer in analysis.answers_by_research_question
        for item in answer.propositions
    ] + [
        *analysis.themes,
        *analysis.cross_case_variations,
        *analysis.relationships,
        *analysis.negative_or_deviant_cases,
    ]
    for proposition in propositions:
        for quote in proposition.evidence_quotes:
            if normalize(quote.quote_text) not in normalized_source:
                raise ValueError(
                    f"Comparison quote does not occur in source: {quote.quote_id}"
                )


def repair_dangling_bracket_quotes(
    analysis: NormalizedQualitativeAnalysis,
    *,
    source_text: str,
) -> NormalizedQualitativeAnalysis:
    """Repair only a PDF quote truncated inside an editorial bracket.

    PDF extraction and model selection can occasionally turn
    ``[my supervisor] convinced me`` into ``my supervisor] convinced me``.
    Removing the dangling fragment leaves a literal, reviewable source quote;
    this function does not infer or alter the quote's meaning.
    """
    payload = analysis.model_dump(mode="json")
    groups = [
        *[
            item["propositions"]
            for item in payload["answers_by_research_question"]
        ],
        payload["themes"],
        payload["cross_case_variations"],
        payload["relationships"],
        payload["negative_or_deviant_cases"],
    ]
    for group in groups:
        for proposition in group:
            for quote in proposition["evidence_quotes"]:
                text = quote["quote_text"]
                candidates: list[str] = []
                if "]" in text and "[" not in text:
                    candidates.append(text.split("]", 1)[1].strip())
                if "[" in text and "]" not in text:
                    candidates.append(text.split("[", 1)[0].strip())
                valid = [
                    candidate
                    for candidate in candidates
                    if len(candidate) >= 12 and candidate in source_text
                ]
                if len(valid) == 1:
                    quote["quote_text"] = valid[0]
    return NormalizedQualitativeAnalysis.model_validate(payload)


def validate_judge_citations(
    payload: ManuscriptJudgePayload,
    *,
    candidate_a: NormalizedQualitativeAnalysis,
    candidate_b: NormalizedQualitativeAnalysis,
) -> None:
    """Require every judge citation to identify a displayed proposition."""

    def citation_ids(analysis: NormalizedQualitativeAnalysis) -> set[str]:
        propositions = [
            proposition
            for group in (
                *(
                    answer.propositions
                    for answer in analysis.answers_by_research_question
                ),
                analysis.themes,
                analysis.cross_case_variations,
                analysis.relationships,
                analysis.negative_or_deviant_cases,
            )
            for proposition in group
        ]
        return {
            "limitations",
            *(proposition.proposition_id for proposition in propositions),
            *(
                quote.quote_id
                for proposition in propositions
                for quote in proposition.evidence_quotes
            ),
        }

    def unknown(citations: list[str], known: set[str]) -> set[str]:
        unresolved: set[str] = set()
        for citation in citations:
            if citation in known:
                continue
            references = re.findall(
                r"limitations|[PQ]\d{3}(?:-[PQ]\d{3})?",
                citation,
            )
            if not references:
                unresolved.add(citation)
                continue
            for reference in references:
                if reference in known:
                    continue
                match = re.fullmatch(r"([PQ])(\d{3})-\1(\d{3})", reference)
                if match is None:
                    unresolved.add(citation)
                    break
                prefix, start, end = match.groups()
                expanded = {
                    f"{prefix}{index:03d}"
                    for index in range(int(start), int(end) + 1)
                }
                if not expanded or not expanded.issubset(known):
                    unresolved.add(citation)
                    break
        return unresolved

    known_a = citation_ids(candidate_a)
    known_b = citation_ids(candidate_b)
    for judgment in payload.dimensions:
        unknown_a = unknown(judgment.candidate_a_citations, known_a)
        unknown_b = unknown(judgment.candidate_b_citations, known_b)
        if unknown_a or unknown_b:
            raise ValueError(
                "Judge cited unknown comparison propositions: "
                f"candidate_a={sorted(unknown_a)}, candidate_b={sorted(unknown_b)}"
            )


def validate_scorecard_citations(
    scorecard: ManuscriptCandidateScorecard,
    *,
    analysis: NormalizedQualitativeAnalysis,
) -> None:
    """Require every independent score to cite a displayed proposition or quote."""
    propositions = [
        proposition
        for group in (
            *(answer.propositions for answer in analysis.answers_by_research_question),
            analysis.themes,
            analysis.cross_case_variations,
            analysis.relationships,
            analysis.negative_or_deviant_cases,
        )
        for proposition in group
    ]
    known = {
        "limitations",
        *(proposition.proposition_id for proposition in propositions),
        *(
            quote.quote_id
            for proposition in propositions
            for quote in proposition.evidence_quotes
        ),
    }
    unknown = {
        citation
        for item in scorecard.dimensions
        for citation in item.citations
        if citation not in known
    }
    if unknown:
        raise ValueError(
            f"Scorecard cited unknown comparison propositions: {sorted(unknown)}"
        )


def scorecard_rating_value(rating: str) -> int:
    """Map anchored categories to an ordinal used only by deterministic controls."""
    return {"poor": 0, "adequate": 1, "good": 2, "excellent": 3}[rating]


def reconcile_presentations(
    presentations: list[ManuscriptJudgePresentation],
) -> tuple[
    dict[ManuscriptComparisonDimension, Literal["system", "human", "tie", "mixed"]],
    Literal["system", "human", "tie", "tradeoff", "mixed"],
]:
    def origin(preference: str, orientation: str) -> str:
        if preference in {"tie", "mixed"}:
            return preference
        preferred_a = preference == "candidate_a"
        system_is_a = orientation == "system_as_a"
        return "system" if preferred_a == system_is_a else "human"

    results: dict[ManuscriptComparisonDimension, str] = {}
    for dimension in ManuscriptComparisonDimension:
        values = {
            origin(
                next(
                    item
                    for item in presentation.payload.dimensions
                    if item.dimension == dimension
                ).preferred,
                presentation.orientation,
            )
            for presentation in presentations
        }
        results[dimension] = next(iter(values)) if len(values) == 1 else "mixed"
    overall_values = {
        origin(item.payload.overall, item.orientation) for item in presentations
    }
    if overall_values == {"mixed"}:
        overall = "tradeoff"
    else:
        overall = (
            next(iter(overall_values)) if len(overall_values) == 1 else "mixed"
        )
    return results, overall  # type: ignore[return-value]


def canonical_sha256(value: BaseModel) -> str:
    payload = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
