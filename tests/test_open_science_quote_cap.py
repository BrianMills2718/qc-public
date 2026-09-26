from __future__ import annotations

import difflib

import pytest

from qc_clean.core.open_science_quote_cap import (
    build_quote_cap_prompts,
    run_quote_cap_pair_async,
)
from qc_clean.schemas.analysis_schemas import CodeHierarchy, ThematicCode
from qc_clean.schemas.domain import Corpus, Document, ProjectState


def _state() -> ProjectState:
    return ProjectState(
        id="source-only",
        corpus=Corpus(documents=[Document(
            id="d1", name="one", content="Interviewer: Why?\nParticipant: Open data helps reuse."
        )]),
    )


def test_quote_cap_prompt_changes_exactly_two_frozen_lines() -> None:
    package = build_quote_cap_prompts(_state(), protocol_seed="frozen")
    prompts = {row["variant"]: row["prompt"] for row in package["records"]}
    changed = [line for line in difflib.ndiff(
        prompts["default_two"].splitlines(), prompts["expanded_five"].splitlines()
    ) if line.startswith(("- ", "+ "))]
    assert len(changed) == 4
    assert sum("normally 2 source-groundable quotes" in line for line in changed) == 1
    assert sum("normally 5 source-groundable quotes" in line for line in changed) == 1
    assert sum("exactly 2 valid quotes" in line for line in changed) == 1
    assert sum("exactly 5 valid quotes" in line for line in changed) == 1
    assert set(package["execution_order"]) == {"default_two", "expanded_five"}
    assert package == build_quote_cap_prompts(_state(), protocol_seed="frozen")


@pytest.mark.asyncio
async def test_quote_cap_pair_grounds_outputs_and_stops_on_failure() -> None:
    seen: list[str] = []

    async def caller(prompt: str, variant: str) -> CodeHierarchy:
        seen.append(variant)
        quote = "Open data helps reuse."
        return CodeHierarchy(
            codes=[ThematicCode(
                id="OPEN_DATA", name="Open data", description="Sharing data",
                semantic_definition="Data is shared", parent_id=None, level=0,
                example_quotes=[quote], mention_count=1, discovery_confidence=0.8,
                reasoning="Present in source",
            )],
            total_codes=1, analysis_confidence=0.8,
        )

    result = await run_quote_cap_pair_async(
        _state(), model_name="gpt-5-mini", trace_id="fixture", max_budget=1.0,
        protocol_seed="frozen", caller=caller,
        checkpoint=lambda variant, _result: seen.append(f"checkpoint:{variant}"),
    )
    assert [value for value in seen if not value.startswith("checkpoint:")] == result["execution_order"]
    assert [value.removeprefix("checkpoint:") for value in seen if value.startswith("checkpoint:")] == result["execution_order"]
    for variant in result["variants"].values():
        assert variant["accepted_application_count"] == 1
        assert variant["grounding_issue_count"] == 0
        assert len(variant["state"]["code_applications"]) == 1

    calls = 0
    async def failing(_prompt: str, _variant: str) -> CodeHierarchy:
        nonlocal calls
        calls += 1
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError, match="stop"):
        await run_quote_cap_pair_async(
            _state(), model_name="gpt-5-mini", trace_id="fixture", max_budget=1.0,
            protocol_seed="frozen", caller=failing,
        )
    assert calls == 1
