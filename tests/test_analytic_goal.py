"""Analytic-goal configuration and frozen-run identity tests."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from pathlib import Path

from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.schemas.domain import AnalyticGoal, FrozenAnalyticGoal, ProjectConfig


def _goal() -> AnalyticGoal:
    return AnalyticGoal(
        analytic_profile="thematic_framework",
        research_questions=["How do linguists understand and use Open Science?"],
        intended_use="descriptive_mapping",
        requested_outputs=["codebook", "themes", "claims", "sourced_writeup"],
        interpretive_focus="Understand definitions, practices, barriers, and enablers.",
        non_claims=["No population prevalence estimate."],
    )


def test_goal_requires_question_and_requested_output() -> None:
    goal = _goal()
    assert ProjectConfig(analytic_goal=goal).analytic_goal == goal

    with pytest.raises(ValidationError, match="research_questions"):
        AnalyticGoal(
            analytic_profile="thematic_framework",
            research_questions=[],
            intended_use="descriptive_mapping",
            requested_outputs=["themes"],
        )
    with pytest.raises(ValidationError, match="requested_outputs"):
        AnalyticGoal(
            analytic_profile="thematic_framework",
            research_questions=["What matters?"],
            intended_use="descriptive_mapping",
            requested_outputs=[],
        )


def test_goal_normalizes_whitespace_and_rejects_duplicate_values() -> None:
    goal = _goal().model_copy(
        update={"research_questions": ["  What matters?  "]}
    )
    assert AnalyticGoal.model_validate(goal.model_dump()).research_questions == [
        "What matters?"
    ]

    payload = _goal().model_dump()
    payload["research_questions"] = ["What matters?", "What matters?"]
    with pytest.raises(ValidationError, match="unique"):
        AnalyticGoal.model_validate(payload)


def test_frozen_goal_digest_survives_later_goal_update() -> None:
    original = _goal()
    receipt = freeze_analytic_goal(
        original,
        trace_id="qualitative_coding/project/open-science/run-1",
        frozen_at="2026-07-27T20:00:00+00:00",
    )

    config = ProjectConfig(analytic_goal=original)
    config.analytic_goal = original.model_copy(
        update={"research_questions": ["A later, different question?"]}
    )

    assert receipt.goal.research_questions == original.research_questions
    assert receipt.goal_sha256 == freeze_analytic_goal(
        original,
        trace_id="another-trace",
        frozen_at="2026-07-28T20:00:00+00:00",
    ).goal_sha256
    assert receipt.goal_sha256 != freeze_analytic_goal(
        config.analytic_goal,
        trace_id="another-trace",
        frozen_at="2026-07-28T20:00:00+00:00",
    ).goal_sha256

    corrupted = receipt.model_dump(mode="json")
    corrupted["goal"]["research_questions"] = ["Retrospectively relabeled?"]
    with pytest.raises(ValidationError, match="does not match goal_sha256"):
        FrozenAnalyticGoal.model_validate(corrupted)


def test_each_semantic_pipeline_stage_declares_goal_prompt_governance() -> None:
    stages = Path("qc_clean/core/pipeline/stages")
    expected_minimum_applications = {
        "abductive_synthesis.py": 1,
        "gt_axial_coding.py": 1,
        "gt_constant_comparison.py": 1,
        "gt_selective_coding.py": 1,
        "gt_theory_integration.py": 1,
        "incremental_coding.py": 2,
        "negative_case.py": 1,
        "perspective.py": 1,
        "relationship.py": 1,
        "synthesis.py": 2,
        "thematic_coding.py": 3,
    }
    llm_stage_sources = {
        path.name: path.read_text(encoding="utf-8")
        for path in stages.glob("*.py")
        if "LLMHandler" in path.read_text(encoding="utf-8")
    }

    assert set(llm_stage_sources) == set(expected_minimum_applications)
    for filename, minimum in expected_minimum_applications.items():
        assert llm_stage_sources[filename].count("apply_analytic_goal") >= minimum


def test_qualitative_content_analysis_prompt_preserves_hybrid_category_logic() -> None:
    from qc_clean.core.analytic_goal import analytic_goal_prompt_block

    goal = _goal().model_copy(
        update={
            "analytic_profile": "qualitative_content_analysis",
            "category_development": "hybrid",
        }
    )
    receipt = freeze_analytic_goal(
        goal,
        trace_id="qca-profile-test",
        frozen_at="2026-07-27T20:00:00+00:00",
    )

    block = analytic_goal_prompt_block(receipt)

    assert "Use qualitative content analysis" in block
    assert "deductive frame" in block
    assert "inductive categories" in block
    assert "Do not obey an arbitrary theme/code count" in block
