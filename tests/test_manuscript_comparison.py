from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.manuscript_comparison import (
    ComparisonProposition,
    ComparisonQuote,
    ComparisonRelationship,
    ManuscriptCandidateScorecard,
    ManuscriptComparisonDimension,
    ManuscriptDimensionScore,
    ManuscriptDimensionJudgment,
    ManuscriptJudgePayload,
    ManuscriptJudgePresentation,
    ManuscriptJudgeReadout,
    NormalizedQualitativeAnalysis,
    ResearchQuestionAnalysis,
    reconcile_presentations,
    repair_dangling_bracket_quotes,
    validate_judge_citations,
    validate_normalized_analysis,
    validate_scorecard_citations,
)
from scripts.run_qualitative_manuscript_comparison import (
    _degraded_scorecard_passes,
    _receipt_matches_prompt,
    _bounded_conclusion,
    _renderer_prompt,
    _scorecard_prompt,
    _scorecard_reconciliation_prompt,
)


def test_comparison_cache_requires_exact_prompt_hash() -> None:
    prompt = "current blind-comparison prompt"
    receipt = {"prompt_sha256": hashlib.sha256(prompt.encode()).hexdigest()}

    assert _receipt_matches_prompt(receipt, prompt)
    assert not _receipt_matches_prompt(receipt, prompt + " changed")


def _proposition(index: int) -> ComparisonProposition:
    return ComparisonProposition(
        proposition_id=f"P{index:03d}",
        text="A sufficiently specific qualitative proposition grounded in one passage.",
        evidence_quotes=[
            ComparisonQuote(
                quote_id=f"Q{index:03d}",
                participant_id="A02",
                quote_text="This is one exact interview quotation.",
            )
        ],
    )


def _analysis() -> NormalizedQualitativeAnalysis:
    return NormalizedQualitativeAnalysis(
        analysis_id="anonymous-analysis",
        answers_by_research_question=[
            ResearchQuestionAnalysis(
                research_question_id=f"RQ{index}",
                propositions=[
                    _proposition((index * 2) - 1),
                    _proposition(index * 2),
                ],
            )
            for index in range(1, 4)
        ],
        themes=[_proposition(index) for index in range(7, 10)],
        cross_case_variations=[_proposition(10)],
        relationships=[
            ComparisonRelationship(
                **_proposition(index).model_dump(),
                relationship_kind="mechanism",
                conditions="The pathway applies in a clearly bounded research setting.",
                pathway=(
                    "Participants interpret an available resource and change how they "
                    "approach the practice."
                ),
                consequence="The practice becomes more feasible and visible to participants.",
            )
            for index in range(11, 14)
        ],
        negative_or_deviant_cases=[_proposition(14)],
        limitations=["One bounded limitation."],
    )


def test_renderer_requires_distinct_structured_mechanisms() -> None:
    prompt = _renderer_prompt(["RQ1", "RQ2", "RQ3"], "Source analysis")

    assert "at least three distinct relationships or mechanisms" in prompt
    assert "Do not collapse different pathways" in prompt
    assert "participant reasoning or process" in prompt
    assert "not proven causal effects" in prompt


def test_normalized_analysis_accepts_two_distinct_source_themes() -> None:
    payload = _analysis().model_dump(mode="json")
    payload["themes"] = payload["themes"][:2]

    parsed = NormalizedQualitativeAnalysis.model_validate(payload)

    assert len(parsed.themes) == 2


def _payload(preferred: str) -> ManuscriptJudgePayload:
    return ManuscriptJudgePayload(
        dimensions=[
            ManuscriptDimensionJudgment(
                dimension=dimension,
                preferred=preferred,
                candidate_a_citations=["P001"],
                candidate_b_citations=["P001"],
                rationale=(
                    "The same bounded rationale is long enough and cites both "
                    "anonymous candidate analyses for this dimension."
                ),
            )
            for dimension in ManuscriptComparisonDimension
        ],
        overall=preferred,
        overall_rationale=(
            "The overall preference follows the consistently observed material "
            "differences across the complete frozen rubric."
        ),
    )


def _scorecard(rating: str) -> ManuscriptCandidateScorecard:
    return ManuscriptCandidateScorecard(
        dimensions=[
            ManuscriptDimensionScore(
                dimension=dimension,
                rating=rating,
                citations=["P001"],
                rationale=(
                    "The anchored category follows the displayed proposition and "
                    "the exact qualitative dimension in the frozen rubric."
                ),
            )
            for dimension in ManuscriptComparisonDimension
        ],
        overall_rating=rating,
        overall_rationale=(
            "The overall category follows the complete set of dimension-specific "
            "anchored judgments without comparing an imagined alternative."
        ),
    )


def test_independent_scorecard_prompt_is_shorter_than_pairwise_input() -> None:
    analysis = _analysis()
    score_prompt = _scorecard_prompt(["RQ1", "RQ2", "RQ3"], analysis)
    reconcile_prompt = _scorecard_reconciliation_prompt(
        ["RQ1", "RQ2", "RQ3"], _scorecard("good"), _scorecard("adequate")
    )

    assert "do not compare it with an imagined alternative" in score_prompt
    assert "already passed schema" in score_prompt
    assert "ANONYMOUS ANALYSIS" not in reconcile_prompt
    assert len(reconcile_prompt) < len(score_prompt)


def test_scorecard_citations_and_degradation_control() -> None:
    analysis = _analysis()
    clean = _scorecard("good")
    degraded = _scorecard("poor")

    validate_scorecard_citations(clean, analysis=analysis)
    assert _degraded_scorecard_passes(clean, degraded)

    invalid = clean.model_copy(deep=True)
    invalid.dimensions[0].citations = ["P999"]
    with pytest.raises(ValueError, match="unknown comparison propositions"):
        validate_scorecard_citations(invalid, analysis=analysis)


def test_scorecard_protocol_requires_all_controls_and_scorecards() -> None:
    presentations = [
        ManuscriptJudgePresentation(
            orientation="system_as_a",
            payload=_payload("candidate_a"),
            logical_call_id="call-1",
        ),
        ManuscriptJudgePresentation(
            orientation="human_as_a",
            payload=_payload("candidate_b"),
            logical_call_id="call-2",
        ),
    ]
    dimensions, overall = reconcile_presentations(presentations)
    payload = {
        "judge_name": "scorecard-judge",
        "model_name": "provider/model",
        "reasoning_effort": "medium",
        "protocol": "independent_scorecards_v2",
        "controls_passed": [
            "scorecard_degradation",
            "scorecard_identity",
            "scorecard_unsupported",
            "scorecard_unsupported_mirrored",
        ],
        "system_scorecard": _scorecard("good"),
        "human_scorecard": _scorecard("adequate"),
        "presentations": presentations,
        "dimension_results": dimensions,
        "overall_result": overall,
    }

    assert ManuscriptJudgeReadout.model_validate(payload).protocol == (
        "independent_scorecards_v2"
    )
    payload["controls_passed"] = payload["controls_passed"][:-1]
    with pytest.raises(ValueError, match="complete legacy or current"):
        ManuscriptJudgeReadout.model_validate(payload)


def test_quote_validation_accepts_pdf_layout_noise_but_rejects_changed_words() -> None:
    analysis = _analysis()
    source = (
        "This is one exact inter-\nview quotation.\n206\n"
        "Le Foll “Well, parts of linguistics is open”\n"
    )
    validate_normalized_analysis(analysis, source_text=source * 9)
    changed = analysis.model_copy(deep=True)
    changed.themes[0].evidence_quotes[0].quote_text = (
        "This is one invented interview quotation."
    )
    with pytest.raises(ValueError, match="does not occur"):
        validate_normalized_analysis(changed, source_text=source * 9)


def test_dangling_editorial_bracket_is_repaired_to_literal_source_text() -> None:
    analysis = _analysis()
    payload = analysis.model_dump(mode="json")
    payload["themes"][0]["evidence_quotes"][0]["quote_text"] = (
        "my supervisor] convinced me with the advantages."
    )
    malformed = NormalizedQualitativeAnalysis.model_validate(payload)
    source = (
        "This is one exact interview quotation. "
        "Eventually [my supervisor] convinced me with the advantages."
    )

    repaired = repair_dangling_bracket_quotes(malformed, source_text=source)

    assert (
        repaired.themes[0].evidence_quotes[0].quote_text
        == "convinced me with the advantages."
    )
    validate_normalized_analysis(repaired, source_text=source)


def test_quote_validation_accepts_single_letter_pdf_kerning_split() -> None:
    analysis = _analysis()
    payload = analysis.model_dump(mode="json")
    payload["themes"][0]["evidence_quotes"][0]["quote_text"] = (
        "To me, that sounds antiquated."
    )
    split_pdf = NormalizedQualitativeAnalysis.model_validate(payload)
    source = (
        "This is one exact interview quotation. "
        "T o me, that sounds antiquated."
    )

    validate_normalized_analysis(split_pdf, source_text=source)


def test_reconciliation_translates_candidate_order_and_exposes_position_bias() -> None:
    stable = [
        ManuscriptJudgePresentation(
            orientation="system_as_a",
            payload=_payload("candidate_a"),
            logical_call_id="call-1",
        ),
        ManuscriptJudgePresentation(
            orientation="human_as_a",
            payload=_payload("candidate_b"),
            logical_call_id="call-2",
        ),
    ]
    dimensions, overall = reconcile_presentations(stable)
    assert set(dimensions.values()) == {"system"}
    assert overall == "system"

    position_biased = [
        stable[0].model_copy(update={"payload": _payload("candidate_b")}),
        stable[1].model_copy(update={"payload": _payload("candidate_b")}),
    ]
    dimensions, overall = reconcile_presentations(position_biased)
    assert set(dimensions.values()) == {"mixed"}
    assert overall == "mixed"

    tradeoff_payload = _payload("tie").model_copy(update={"overall": "mixed"})
    stable_tradeoff = [
        stable[0].model_copy(update={"payload": tradeoff_payload}),
        stable[1].model_copy(update={"payload": tradeoff_payload}),
    ]
    dimensions, overall = reconcile_presentations(stable_tradeoff)
    assert set(dimensions.values()) == {"tie"}
    assert overall == "tradeoff"


def test_judge_citations_must_resolve_to_displayed_propositions() -> None:
    analysis = _analysis()
    valid = _payload("tie")
    valid.dimensions[0].candidate_a_citations = ["P001-P003", "Q001"]
    valid.dimensions[0].candidate_b_citations = ["limitations"]
    validate_judge_citations(
        valid,
        candidate_a=analysis,
        candidate_b=analysis,
    )

    grouped = _payload("tie")
    grouped.dimensions[0].candidate_a_citations = ["P001 (Q001)"]
    grouped.dimensions[0].candidate_b_citations = ["P001-P003 (Q001-Q003)"]
    validate_judge_citations(
        grouped,
        candidate_a=analysis,
        candidate_b=analysis,
    )
    invalid = _payload("tie")
    invalid.dimensions[0].candidate_b_citations = ["P999"]
    with pytest.raises(ValueError, match="unknown comparison propositions"):
        validate_judge_citations(
            invalid,
            candidate_a=analysis,
            candidate_b=analysis,
        )


def test_bounded_conclusion_does_not_call_mixed_results_a_shared_preference() -> None:
    presentations = [
        ManuscriptJudgePresentation(
            orientation="system_as_a",
            payload=_payload("candidate_b"),
            logical_call_id="call-1",
        ),
        ManuscriptJudgePresentation(
            orientation="human_as_a",
            payload=_payload("candidate_b"),
            logical_call_id="call-2",
        ),
    ]
    dimension_results, overall_result = reconcile_presentations(presentations)
    readout = {
        "judge_name": "judge",
        "model_name": "provider/model",
        "reasoning_effort": "medium",
        "controls_passed": [
            "identity",
            "unsupported_claim",
            "unsupported_claim_mirrored",
        ],
        "presentations": presentations,
        "dimension_results": dimension_results,
        "overall_result": overall_result,
    }
    from qc_clean.core.manuscript_comparison import ManuscriptJudgeReadout

    conclusion = _bounded_conclusion(
        [
            ManuscriptJudgeReadout.model_validate(readout),
            ManuscriptJudgeReadout.model_validate(
                {**readout, "judge_name": "judge-2"}
            ),
        ]
    )
    assert "did not produce an order-stable overall winner" in conclusion
    assert "same overall preference" not in conclusion


def test_legacy_two_control_readout_remains_loadable() -> None:
    presentations = [
        ManuscriptJudgePresentation(
            orientation="system_as_a",
            payload=_payload("candidate_a"),
            logical_call_id="call-1",
        ),
        ManuscriptJudgePresentation(
            orientation="human_as_a",
            payload=_payload("candidate_b"),
            logical_call_id="call-2",
        ),
    ]
    dimension_results, overall_result = reconcile_presentations(presentations)

    readout = ManuscriptJudgeReadout.model_validate(
        {
            "judge_name": "legacy-judge",
            "model_name": "provider/model",
            "reasoning_effort": "medium",
            "controls_passed": ["identity", "unsupported_claim"],
            "presentations": presentations,
            "dimension_results": dimension_results,
            "overall_result": overall_result,
        }
    )

    assert readout.controls_passed == ["identity", "unsupported_claim"]
