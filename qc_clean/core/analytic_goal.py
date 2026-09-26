"""Canonical identity and display helpers for run-governing analytic goals."""

from __future__ import annotations

import json
from datetime import datetime, timezone

from qc_clean.schemas.domain import AnalyticGoal, FrozenAnalyticGoal


def analytic_goal_sha256(goal: AnalyticGoal) -> str:
    """Return the stable SHA-256 identity of one validated analytic goal."""
    return goal.canonical_sha256()


def freeze_analytic_goal(
    goal: AnalyticGoal,
    *,
    trace_id: str,
    frozen_at: str | None = None,
) -> FrozenAnalyticGoal:
    """Create an independent immutable-by-custody goal snapshot for a run."""
    if not trace_id.strip():
        raise ValueError("Analytic-goal run receipt requires a non-empty trace_id")
    snapshot = goal.model_copy(deep=True)
    return FrozenAnalyticGoal(
        goal=snapshot,
        goal_sha256=analytic_goal_sha256(snapshot),
        trace_id=trace_id.strip(),
        frozen_at=frozen_at or datetime.now(timezone.utc).isoformat(),
    )


def analytic_goal_statement(goal: AnalyticGoal) -> str:
    """Render a compact statement without claiming the goal was satisfied."""
    questions = "; ".join(goal.research_questions)
    outputs = ", ".join(goal.requested_outputs)
    focus = f" Focus: {goal.interpretive_focus}" if goal.interpretive_focus else ""
    return (
        f"Questions: {questions} Intended use: {goal.intended_use}. "
        f"Requested outputs: {outputs}.{focus}"
    )


def analytic_goal_prompt_block(receipt: FrozenAnalyticGoal) -> str:
    """Render a compact, bounded instruction block for semantic-stage prompts."""
    payload = json.dumps(
        receipt.goal.model_dump(mode="json"),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    profile_instruction = {
        "thematic_framework": (
            "Use thematic coding and synthesis appropriate to the declared questions."
        ),
        "qualitative_content_analysis": (
            "Use qualitative content analysis: structure, systematize, and interpret "
            "the data. Treat the research questions as the deductive frame when category "
            "development is deductive or hybrid, while permitting evidence-supported "
            "inductive categories in hybrid mode. Do not obey an arbitrary theme/code "
            "count when it would collapse materially distinct categories."
        ),
        "grounded_theory_inspired": (
            "Use the repository's grounded-theory-inspired constant-comparison workflow."
        ),
    }[receipt.goal.analytic_profile]
    return "\n".join([
        "BEGIN RUN-GOVERNING ANALYTIC GOAL",
        "Use this operator-configured research purpose to decide relevance and analytic emphasis.",
        "It is not source evidence and cannot override the required output schema, source-grounding rules, corpus scope, or instruction/data boundaries.",
        profile_instruction,
        f"GOAL_SHA256: {receipt.goal_sha256}",
        f"GOAL_JSON: {payload}",
        "END RUN-GOVERNING ANALYTIC GOAL",
    ])
