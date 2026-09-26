"""Tests for independent claim-discipline review of synthesis findings.

Observed 2026-09-14: the NYC six-hearing synthesis called opposition "dominant"
and a demand "near-consensus" although its frozen goal forbade prevalence claims,
and no step checked findings against those non-claims.
"""

from __future__ import annotations

import asyncio

import pytest

from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.core.claim_discipline_review import (
    ClaimReviewError,
    FindingVerdict,
    ReviewResponse,
    review_findings,
)
from qc_clean.schemas.domain import (
    AnalyticClaim,
    AnalyticGoal,
    ClaimAnchor,
    ClaimKind,
    ClaimScope,
    ProjectState,
)

NON_CLAIM = "No population prevalence or representativeness claim."


def _state(non_claims: list[str]) -> ProjectState:
    goal = AnalyticGoal.model_validate({
        "analytic_profile": "thematic_framework",
        "category_development": "inductive",
        "research_questions": ["What concerns appear?"],
        "intended_use": "descriptive_mapping",
        "requested_outputs": ["themes"],
        "non_claims": non_claims,
    })
    finding = AnalyticClaim(
        id="finding-1",
        claim_kind=ClaimKind.SYNTHESIS_FINDING,
        source_stage="synthesis",
        claim_text="Opposition was dominant among New Yorkers.",
        scope=ClaimScope(corpus_level=True),
        origin_object_type="synthesis",
        origin_object_id="finding:0",
        supporting_anchors=[ClaimAnchor(doc_id="d1", quote_text="I oppose the toll.")],
    )
    return ProjectState(
        id="p1",
        claims=[finding],
        last_run_analytic_goal=freeze_analytic_goal(goal, trace_id="t"),
    )


def test_review_keeps_original_text_and_records_violation() -> None:
    seen_prompts: list[str] = []

    async def call(prompt, schema):
        seen_prompts.append(prompt)
        return ReviewResponse(verdicts=[FindingVerdict(
            finding_id="finding-1", verdict="violates", violated_non_claims=[NON_CLAIM],
            problem_phrases=["dominant among New Yorkers"],
            bounded_rewording="Many hearing speakers voiced opposition.",
            rationale="Implies population prevalence from self-selected testimony.",
        )])

    state = _state([NON_CLAIM])
    review = asyncio.run(review_findings(
        state, call=call, reviewer_model="reviewer", trace_id="trace", corpus_description="hearings",
    ))

    assert review.violation_count == 1
    assert review.findings[0].original_text == "Opposition was dominant among New Yorkers."
    assert state.claims[0].claim_text == "Opposition was dominant among New Yorkers."
    assert NON_CLAIM in seen_prompts[0]
    assert "I oppose the toll." in seen_prompts[0]


def test_review_fails_loud_when_reviewer_skips_a_finding() -> None:
    async def call(prompt, schema):
        return ReviewResponse(verdicts=[])

    with pytest.raises(ClaimReviewError):
        asyncio.run(review_findings(
            _state([NON_CLAIM]), call=call, reviewer_model="r", trace_id="t", corpus_description="c",
        ))


def test_review_refuses_a_project_without_non_claims() -> None:
    async def call(prompt, schema):  # pragma: no cover - must not be reached
        raise AssertionError("reviewer must not be called")

    with pytest.raises(ClaimReviewError):
        asyncio.run(review_findings(
            _state([]), call=call, reviewer_model="r", trace_id="t", corpus_description="c",
        ))


def test_project_claim_review_command_writes_artifact_and_refuses_overwrite(tmp_path) -> None:
    from types import SimpleNamespace

    from qc_clean.core.cli.commands import project as project_commands
    from qc_clean.core.persistence.project_store import ProjectStore

    store = ProjectStore(tmp_path)
    store.save(_state([NON_CLAIM]))

    async def call(prompt, schema):
        return ReviewResponse(verdicts=[FindingVerdict(
            finding_id="finding-1", verdict="compliant", bounded_rewording="same", rationale="ok",
        )])

    args = SimpleNamespace(
        project_id="p1", reviewer_model="reviewer", model_justification="test",
        corpus_description="hearings", max_budget=1.0, budget_reservation=0.1,
    )
    assert project_commands._review_claims(store, args, call=call) == 0
    assert (tmp_path / "p1.claim_discipline_review.json").exists()
    assert project_commands._review_claims(store, args, call=call) == 2
