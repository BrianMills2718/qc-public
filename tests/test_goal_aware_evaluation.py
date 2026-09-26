from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from qc_clean.core.goal_aware_evaluation import (
    BlindAnalysisPacket,
    BlindControlPlan,
    BlindJudgePayload,
    BlindJudgeResponse,
    ControlJudgePayload,
    ControlJudgeResponse,
    ControlOutcome,
    DimensionJudgment,
    EvaluationReadout,
    EvaluationRubric,
    GoalAwareEvaluationProtocol,
    ModelExecutionContract,
    ReconciledJudgment,
    RubricDimension,
    StudyObjectiveSource,
    build_human_blind_packet,
    evaluate_control_response,
    reconcile_blind_orientations,
    validate_source_only_preflight,
)
from scripts.run_goal_aware_open_science_blind_judge import (
    _judge_prompt,
    _synthetic_control,
)
from qc_clean.core.open_science_interview_comparator import HumanAnalysisPackage
from qc_clean.schemas.domain import (
    AnalyticGoal,
    Codebook,
    Corpus,
    Document,
    ProjectConfig,
    ProjectState,
)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _model(model: str, family: str, trace: str) -> ModelExecutionContract:
    return ModelExecutionContract(
        model_request=model,
        model_family=family,
        provider="openrouter",
        model_justification="Fixture model execution rationale.",
        reasoning_effort="low",
        prompt_revision="plan339-v1",
        trace_id=trace,
        max_budget_usd=2,
        max_retries=0,
        timeout_seconds=180,
        max_output_tokens=6000,
        max_structural_repairs=1,
    )


def _goal() -> AnalyticGoal:
    return AnalyticGoal(
        analytic_profile="qualitative_content_analysis",
        category_development="hybrid",
        research_questions=["What do linguists understand by Open Science?"],
        intended_use="descriptive_mapping",
        requested_outputs=["codebook", "claims", "negative_cases", "sourced_writeup"],
    )


def _protocol() -> dict:
    goal = _goal()
    excerpt = "The study seeks insights into linguists' understandings of Open Science."
    return {
        "protocol_id": "plan339-open-science-v1",
        "comparison_target": "coding_representation_with_common_renderer",
        "objective_source": StudyObjectiveSource(
            article_doi="10.3998/jep.7974",
            article_sha256="a" * 64,
            page=3,
            exact_excerpt=excerpt,
            excerpt_sha256=_sha(excerpt),
        ),
        "analytic_goal": goal,
        "analytic_goal_sha256": goal.canonical_sha256(),
        "source_project_state_sha256": "b" * 64,
        "corpus_sha256": "c" * 64,
        "transcript_ids": ["A02", "A03"],
        "selection_rule": "Released English interviews only",
        "human_package_sha256": "d" * 64,
        "human_analysis_sealed_until_system_sha256": True,
        "system_discovery_max_source_chars": 50000,
        "system_application_batch_size": 24,
        "system_run": _model("deepseek-v4-flash", "deepseek", "system"),
        "common_renderer": _model("deepseek-v4-flash", "deepseek", "render"),
        "blind_judge": _model("gpt-5.6-luna", "openai-gpt", "judge"),
        "rubric": EvaluationRubric(
            rubric_id="goal-aware-qual-v1", dimensions=list(RubricDimension)
        ),
        "controls": BlindControlPlan(),
        "population_limitation": "English interview sample only; not the article survey.",
        "non_claims": ["Not expert validation or an empirical superiority claim."],
    }


def test_protocol_rejects_goal_drift_and_same_family_judge() -> None:
    payload = _protocol()
    assert (
        GoalAwareEvaluationProtocol.model_validate(
            payload
        ).analytic_goal.category_development
        == "hybrid"
    )

    drifted = dict(payload, analytic_goal_sha256="e" * 64)
    with pytest.raises(ValidationError, match="analytic goal"):
        GoalAwareEvaluationProtocol.model_validate(drifted)

    same_family = dict(payload, blind_judge=_model("deepseek-r1", "deepseek", "judge"))
    with pytest.raises(ValidationError, match="different model family"):
        GoalAwareEvaluationProtocol.model_validate(same_family)

    renderer_only = dict(
        same_family,
        common_renderer=_model("gemini-pro", "google", "render"),
        judge_independence_mode="different_from_renderer_only",
    )
    assert (
        GoalAwareEvaluationProtocol.model_validate(
            renderer_only
        ).judge_independence_mode
        == "different_from_renderer_only"
    )

    system_only = dict(
        payload,
        blind_judge=_model("gemini-pro", "deepseek", "judge"),
        system_run=_model("terra", "openai-gpt", "system"),
        judge_independence_mode="different_from_system_only",
    )
    assert (
        GoalAwareEvaluationProtocol.model_validate(system_only).judge_independence_mode
        == "different_from_system_only"
    )


def test_rubric_requires_every_dimension_once() -> None:
    with pytest.raises(ValidationError, match="every required"):
        EvaluationRubric(rubric_id="incomplete", dimensions=[RubricDimension.GOAL_FIT])


def test_blind_packet_hides_origin_and_validates_exact_evidence_hash() -> None:
    quote = "Open access is only one part of Open Science."
    base = {
        "packet_id": "candidate-a",
        "analytic_goal_sha256": "a" * 64,
        "corpus_sha256": "b" * 64,
        "categories": [
            {
                "category_id": "category-001",
                "title": "Broader than open access",
                "application_count": 1,
                "document_count": 1,
                "evidence": [
                    {
                        "evidence_id": "evidence-001",
                        "document_id": "document-001",
                        "start_char": 10,
                        "end_char": 55,
                        "quote_text": quote,
                        "quote_sha256": _sha(quote),
                    }
                ],
            }
        ],
        "limitations": [],
    }
    assert BlindAnalysisPacket.model_validate(base).packet_id == "candidate-a"
    with pytest.raises(ValidationError, match="leaks origin"):
        BlindAnalysisPacket.model_validate(dict(base, origin="human"))
    invalid = dict(base)
    invalid["categories"] = [dict(base["categories"][0])]
    invalid["categories"][0]["evidence"] = [
        dict(base["categories"][0]["evidence"][0], quote_sha256="c" * 64)
    ]
    with pytest.raises(ValidationError, match="quote_sha256"):
        BlindAnalysisPacket.model_validate(invalid)


def test_judge_response_requires_every_dimension_exactly_once() -> None:
    row = {
        "dimension": "goal_fit",
        "candidate_a": 3,
        "candidate_b": 2,
        "preferred": "candidate_a",
        "packet_citations": ["candidate-a:proposition-1"],
        "rationale": "Candidate A answers the stated question more directly.",
    }
    payload = {
        "orientation": "left_as_a",
        "replicate": 1,
        "dimensions": [row],
        "supported_novel_insights_a": [],
        "supported_novel_insights_b": [],
        "material_evidence_errors_a": [],
        "material_evidence_errors_b": [],
        "overall": "candidate_a",
        "overall_rationale": "Bounded fixture result.",
    }
    with pytest.raises(ValidationError, match="every rubric dimension"):
        BlindJudgeResponse.model_validate(payload)


def test_blind_prompt_and_llm_schema_exclude_harness_and_expected_control_outcomes() -> (
    None
):
    protocol = GoalAwareEvaluationProtocol.model_validate(_protocol())
    fixture_a, fixture_b = _synthetic_control("unsupported_proposition")
    prompt = _judge_prompt(protocol, candidate_a=fixture_a, candidate_b=fixture_b)
    assert "identity_permutation" not in prompt
    assert "unsupported_proposition" not in prompt
    assert "Prefer B" not in prompt
    assert "Emit preferred" not in prompt
    assert "Every dimension must cite at least one anonymous" in prompt
    assert "Use tie only when both candidates can be defensibly assessed" in prompt
    assert "orientation" not in BlindJudgePayload.model_json_schema()["properties"]
    assert "replicate" not in BlindJudgePayload.model_json_schema()["properties"]
    assert "control_id" not in ControlJudgePayload.model_json_schema()["properties"]


def test_identity_control_accepts_tie_or_shared_insufficiency_without_preference() -> (
    None
):
    payload = ControlJudgePayload(
        dimensions=[
            DimensionJudgment(
                dimension=dimension,
                candidate_a="insufficient_evidence",
                candidate_b="insufficient_evidence",
                preferred="insufficient_evidence",
                packet_citations=["fixture-evidence"],
                rationale="The fixtures are equivalent and under-evidenced.",
            )
            for dimension in RubricDimension
        ],
        material_evidence_errors_a=[],
        material_evidence_errors_b=[],
        overall="insufficient_evidence",
        overall_rationale="The fixtures are equivalent and under-evidenced.",
    )
    assert evaluate_control_response(
        ControlJudgeResponse(control_id="identity_permutation", **payload.model_dump())
    ).passed


def test_readout_requires_exact_call_and_control_receipts() -> None:
    response = BlindJudgeResponse(
        orientation="left_as_a",
        replicate=1,
        dimensions=[
            DimensionJudgment(
                dimension=dimension,
                candidate_a=3,
                candidate_b=3,
                preferred="tie",
                packet_citations=["candidate-a:evidence-001"],
                rationale="Fixture tie.",
            )
            for dimension in RubricDimension
        ],
        supported_novel_insights_a=[],
        supported_novel_insights_b=[],
        material_evidence_errors_a=[],
        material_evidence_errors_b=[],
        overall="tie",
        overall_rationale="Fixture tie.",
    )
    swapped = response.model_copy(update={"orientation": "right_as_a"})
    second_left = response.model_copy(update={"replicate": 2})
    second_right = swapped.model_copy(update={"replicate": 2})
    payload = {
        "protocol_sha256": "a" * 64,
        "system_state_sha256": "b" * 64,
        "human_packet_sha256": "c" * 64,
        "system_packet_sha256": "d" * 64,
        "renderer_trace_id": "renderer-root",
        "renderer_logical_call_ids": ["render-a", "render-b"],
        "judge_trace_id": "judge-root",
        "judge_replicates": 2,
        "orientation_logical_call_ids": [
            "judge-left-r1",
            "judge-right-r1",
            "judge-left-r2",
            "judge-right-r2",
        ],
        "control_logical_call_ids": {
            "identity_permutation": [
                "judge-control-identity-a",
                "judge-control-identity-b",
            ],
            "unsupported_proposition": [
                "judge-control-unsupported-a",
                "judge-control-unsupported-b",
            ],
        },
        "controls": [
            ControlOutcome(control_id=control_id, passed=True, evidence="fixture")
            for control_id in (
                "identity_permutation",
                "unsupported_proposition",
            )
        ],
        "orientation_responses": [response, swapped, second_left, second_right],
        "candidate_origins": {"candidate-a": "system", "candidate-b": "human"},
        "reconciled_dimensions": [
            ReconciledJudgment(
                dimension=dimension,
                presentation_preferences={
                    "left_as_a_r1": "tie",
                    "right_as_a_r1": "tie",
                    "left_as_a_r2": "tie",
                    "right_as_a_r2": "tie",
                },
                reconciled="tie",
            )
            for dimension in RubricDimension
        ],
        "reconciled_overall": "tie",
        "valid": True,
        "bounded_conclusion": "Fixture only.",
    }
    assert EvaluationReadout.model_validate(payload).valid is True
    invalid = dict(
        payload,
        control_logical_call_ids={
            **payload["control_logical_call_ids"],
            "orientation_swap": ["not-a-control"],
        },
    )
    with pytest.raises(ValidationError, match="exact control call receipts"):
        EvaluationReadout.model_validate(invalid)
    extra_orientation_receipt = dict(
        payload,
        orientation_logical_call_ids=[
            *payload["orientation_logical_call_ids"],
            "judge-extra",
        ],
    )
    with pytest.raises(ValidationError, match="every blind orientation replicate"):
        EvaluationReadout.model_validate(extra_orientation_receipt)
    invalid_reconciliation = dict(payload, reconciled_overall="system")
    with pytest.raises(ValidationError, match="deterministic reconciliation"):
        EvaluationReadout.model_validate(invalid_reconciliation)


def test_orientation_reconciliation_translates_swapped_candidates_without_averaging() -> (
    None
):
    left = BlindJudgeResponse(
        orientation="left_as_a",
        replicate=1,
        dimensions=[
            DimensionJudgment(
                dimension=dimension,
                candidate_a=4,
                candidate_b=3,
                preferred="candidate_a",
                packet_citations=["evidence-001"],
                rationale="Fixture preference.",
            )
            for dimension in RubricDimension
        ],
        supported_novel_insights_a=[],
        supported_novel_insights_b=[],
        material_evidence_errors_a=[],
        material_evidence_errors_b=[],
        overall="candidate_a",
        overall_rationale="Fixture preference.",
    )
    right = left.model_copy(
        update={
            "orientation": "right_as_a",
            "dimensions": [
                row.model_copy(update={"preferred": "candidate_b"})
                for row in left.dimensions
            ],
            "overall": "candidate_b",
        }
    )
    left_second = left.model_copy(update={"replicate": 2})
    right_second = right.model_copy(update={"replicate": 2})
    dimensions, overall = reconcile_blind_orientations(
        [left, right, left_second, right_second],
        candidate_origins={"candidate-a": "system", "candidate-b": "human"},
    )
    assert overall == "system"
    assert {row.reconciled for row in dimensions} == {"system"}

    mixed_dimensions, mixed_overall = reconcile_blind_orientations(
        [
            left,
            right.model_copy(update={"overall": "candidate_a"}),
            left_second,
            right_second,
        ],
        candidate_origins={"candidate-a": "system", "candidate-b": "human"},
    )
    assert mixed_overall == "mixed"
    assert {row.reconciled for row in mixed_dimensions} == {"system"}


def test_preflight_rejects_missing_goal_or_human_leakage() -> None:
    goal = _goal()
    state = ProjectState(
        config=ProjectConfig(
            analytic_goal=goal,
            extra={"human_analysis_present_in_state": False},
        )
    )
    assert (
        validate_source_only_preflight(
            state, analytic_goal_sha256=goal.canonical_sha256()
        )["human_analysis_present_in_state"]
        is False
    )
    state.codebook = Codebook(codes=[{"name": "Leaked author category"}])
    with pytest.raises(ValueError, match="analytic artifacts"):
        validate_source_only_preflight(
            state, analytic_goal_sha256=goal.canonical_sha256()
        )


def test_human_packet_round_trips_evidence_and_is_deterministic() -> None:
    content = (
        "Before context. Open access is only one part of Open Science. After context."
    )
    quote = "Open access is only one part of Open Science."
    start = content.index(quote)
    state = ProjectState(
        id="source",
        corpus=Corpus(documents=[Document(id="doc-a02", name="A02", content=content)]),
    )
    corpus_sha = "c" * 64
    state_sha = "d" * 64
    human = HumanAnalysisPackage.model_validate(
        {
            "schema_version": 1,
            "package_type": "qualitative_coding.open_science_human_analysis",
            "dataset_name": "fixture",
            "split": "public_comparator",
            "project_id": "source",
            "project_state_sha256": state_sha,
            "corpus_sha256": corpus_sha,
            "normalization": "none",
            "adjudication": {
                "coder_count": 1,
                "coder": "study author",
                "protocol": "fixture",
                "human_human_agreement": "not_available",
                "associated_article_doi": "10.3998/jep.7974",
            },
            "human_codes": [{"id": "human-code-1", "name": "Open Science scope"}],
            "applications": [
                {
                    "id": "human-app-1",
                    "source_row_number": 2,
                    "code_id": "human-code-1",
                    "doc_id": "doc-a02",
                    "start_char": start,
                    "end_char": start + len(quote),
                    "quote_text": quote,
                    "quote_sha256": _sha(quote),
                    "imported_start_pos": start,
                    "imported_end_pos": start + len(quote),
                }
            ],
            "exclusions": [],
            "counts": {
                "document_count": 1,
                "input_annotation_count": 1,
                "human_category_count": 1,
                "accepted_application_count": 1,
                "exclusion_count": 0,
            },
            "caveats": ["fixture"],
        }
    )
    kwargs = {
        "packet_id": "candidate-a",
        "analytic_goal_sha256": "a" * 64,
        "corpus_sha256": corpus_sha,
        "sample_seed": "plan339",
    }
    first = build_human_blind_packet(state, human, **kwargs)
    second = build_human_blind_packet(state, human, **kwargs)
    assert first == second
    assert first.categories[0].evidence[0].quote_text == quote
    assert first.categories[0].evidence[0].context_before == "Before context. "
