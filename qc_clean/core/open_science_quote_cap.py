"""Frozen paired quote-cap ablation for the Open Science source state."""

from __future__ import annotations

import hashlib
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.grounding import MatchStatus, grounding_issue, resolve_and_anchor
from qc_clean.core.pipeline.stages.thematic_coding import (
    _build_combined_text,
    _build_phase1_prompt,
)
from qc_clean.schemas.adapters import code_hierarchy_to_codebook
from qc_clean.schemas.analysis_schemas import CodeHierarchy
from qc_clean.schemas.domain import GroundingIssueStatus, ProjectState


Variant = Literal["default_two", "expanded_five"]
PairCaller = Callable[[str, str], Awaitable[CodeHierarchy]]
Checkpoint = Callable[[str, dict[str, Any]], None]

_EDIT_ONE = (
    "normally 2 source-groundable quotes",
    "normally 5 source-groundable quotes",
)
_EDIT_TWO = (
    "Normally provide exactly 2 valid quotes",
    "Normally provide exactly 5 valid quotes",
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuoteCapPrompt(_StrictModel):
    variant: Variant
    prompt: str
    prompt_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class QuoteCapPromptPackage(_StrictModel):
    schema_version: Literal[1] = 1
    execution_order: list[Variant]
    records: list[QuoteCapPrompt]


def build_quote_cap_prompts(
    source_state: ProjectState | dict[str, Any], *, protocol_seed: str
) -> dict[str, Any]:
    """Build byte-frozen A/B prompts and deterministic execution order."""
    state = ProjectState.model_validate(source_state)
    if not protocol_seed:
        raise ValueError("Quote-cap protocol seed must be non-empty")
    if state.codebook.codes or state.code_applications or state.claims:
        raise ValueError("Quote-cap runner requires a source-only state")
    default = _build_phase1_prompt(_build_combined_text(state), state.corpus.num_documents)
    expanded = _replace_once(default, *_EDIT_ONE)
    expanded = _replace_once(expanded, *_EDIT_TWO)
    order: list[Variant] = ["default_two", "expanded_five"]
    if int(hashlib.sha256(protocol_seed.encode("utf-8")).hexdigest(), 16) % 2:
        order.reverse()
    prompts = {"default_two": default, "expanded_five": expanded}
    records = [QuoteCapPrompt(
        variant=variant, prompt=prompts[variant],
        prompt_sha256=hashlib.sha256(prompts[variant].encode("utf-8")).hexdigest(),
    ) for variant in order]
    return QuoteCapPromptPackage(
        execution_order=order, records=records
    ).model_dump(mode="json")


async def run_quote_cap_pair_async(
    source_state: ProjectState | dict[str, Any],
    *,
    model_name: str,
    trace_id: str,
    max_budget: float,
    protocol_seed: str,
    caller: PairCaller | None = None,
    checkpoint: Checkpoint | None = None,
) -> dict[str, Any]:
    """Run each prompt once and ground its output, stopping on any failure."""
    if not model_name or not trace_id or max_budget <= 0:
        raise ValueError("Quote-cap model, trace, and positive budget are required")
    state = ProjectState.model_validate(source_state)
    prompts = build_quote_cap_prompts(state, protocol_seed=protocol_seed)
    call = caller or _live_caller(model_name, trace_id, max_budget)
    variants: dict[str, Any] = {}
    for record in prompts["records"]:
        response = CodeHierarchy.model_validate(
            await call(record["prompt"], record["variant"])
        )
        grounded = _ground_response(state, response)
        variants[record["variant"]] = {
            "prompt_sha256": record["prompt_sha256"],
            "accepted_application_count": len(grounded.code_applications),
            "grounding_issue_count": len(grounded.grounding_issues),
            "state": grounded.model_dump(mode="json"),
        }
        if checkpoint is not None:
            checkpoint(record["variant"], variants[record["variant"]])
    return {
        "schema_version": 1,
        "model_request": model_name,
        "trace_id": trace_id,
        "max_budget_usd": max_budget,
        "execution_order": prompts["execution_order"],
        "variants": variants,
        "model_call_count": 2,
    }


def _live_caller(model_name: str, trace_id: str, max_budget: float) -> PairCaller:
    async def call(prompt: str, _variant: str) -> CodeHierarchy:
        from qc_clean.core.llm.llm_handler import LLMHandler

        llm = LLMHandler(
            model_name=model_name,
            temperature=0.0,
            max_retries=0,
            model_justification=(
                "Use the model selected for the paired quote-cap ablation so "
                "the experimental condition remains explicit."
            ),
        )
        result = await llm.extract_structured(
            prompt, CodeHierarchy, max_tokens=20000,
            task="qualitative_coding.open_science_quote_cap",
            trace_id=trace_id, max_budget=max_budget,
        )
        return CodeHierarchy.model_validate(result)
    return call


def _ground_response(source: ProjectState, response: CodeHierarchy) -> ProjectState:
    state = source.model_copy(deep=True)
    state.codebook = code_hierarchy_to_codebook(response)
    for thematic_code in response.codes:
        for quote in thematic_code.example_quotes:
            application, match = resolve_and_anchor(
                quote, state.corpus.documents, code_id=thematic_code.id,
                codebook_version=state.codebook.version,
                confidence=thematic_code.discovery_confidence,
                segments=state.segments, allow_fuzzy=False,
            )
            if application is not None:
                state.code_applications.append(application)
                continue
            status = (
                GroundingIssueStatus.AMBIGUOUS_MATCH
                if match.status is MatchStatus.AMBIGUOUS
                else GroundingIssueStatus.NO_SOURCE_MATCH
            )
            state.grounding_issues.append(grounding_issue(
                stage_name="thematic_coding", code_id=thematic_code.id,
                quote=quote, status=status,
                occurrence_count=match.total_occurrences,
            ))
    return state


def _replace_once(value: str, old: str, new: str) -> str:
    if value.count(old) != 1:
        raise ValueError(f"Frozen quote-cap prompt text drifted: {old!r}")
    return value.replace(old, new, 1)
