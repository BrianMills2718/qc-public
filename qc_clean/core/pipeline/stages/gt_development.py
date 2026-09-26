"""Grounded-theory development stage.

The demonstration's theory objects -- incidents, constant comparisons,
categories with properties and dimensions, theoretical memos, an integrating
core process, typed relationships, and scoped propositions -- were produced only
by scripts pinned to the Open Science corpus, so a researcher's own run ended at
core categories and a theoretical model. This stage runs the same method over
whatever documents the project holds and persists the result on `ProjectState`.

It is opt-in. Development is one additional model call over the whole corpus, so
enabling it by default would silently change the cost of every grounded-theory
run.
"""

from __future__ import annotations

import hashlib
import json
import logging

from qc_clean.schemas.domain import ProjectState

from ..pipeline_engine import PipelineContext, PipelineStage

logger = logging.getLogger(__name__)


def project_state_digest(state: ProjectState) -> str:
    """Stable content hash of a project state, used as the theory's custody anchor.

    Serialized with sorted keys so the same state always yields the same digest;
    the developed package records this to bind itself to the exact state it was
    developed from.
    """
    encoded = json.dumps(
        state.model_dump(mode="json"), sort_keys=True, ensure_ascii=False
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


class GTDevelopmentStage(PipelineStage):
    """Develop a grounded theory over the project's own corpus."""

    def name(self) -> str:
        return "gt_development"

    def can_execute(self, state: ProjectState) -> bool:
        return len(state.corpus.documents) > 0

    async def execute(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        from qc_clean.core.grounded_theory_production import develop_grounded_theory

        logger.info(
            "Starting gt_development: documents=%d, segments=%d, model=%s",
            len(state.corpus.documents), len(state.segments), ctx.model_name,
        )
        package = await develop_grounded_theory(
            state,
            source_state_sha256=project_state_digest(state),
            model_name=ctx.model_name,
            reasoning_effort=ctx.reasoning_effort,
            trace_id=f"qualitative_coding.gt_development.{state.id}",
            max_budget=ctx.max_budget if ctx.max_budget is not None else 1.0,
        )
        state.grounded_theory_development = package
        proposal = package.proposal
        logger.info(
            "gt_development complete: %d incidents, %d comparisons, %d categories, "
            "%d memos, %d relationships, %d propositions",
            len(proposal.incidents), len(proposal.comparisons), len(proposal.categories),
            len(proposal.memos), len(proposal.relationships), len(proposal.propositions),
        )
        return state
