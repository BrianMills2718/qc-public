"""Fail-closed and resume contracts for Plan #283 thematic coverage."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from llm_client import ObservabilityContentPolicy, OpenRouterRoutePolicyV1
from qc_clean.core.thematic_coverage import (
    CodingContext,
    GraphPrimaryCodingUnit,
    PrimaryCodingUnit,
    _call_live_application,
    build_thematic_coverage_prompt,
    discover_thematic_hierarchy_async,
    run_thematic_coverage_async,
)
from qc_clean.schemas.adapters import code_hierarchy_to_codebook
from qc_clean.schemas.analysis_schemas import (
    CodeHierarchy,
    ThematicCode,
    ThematicCoverageBatchResponse,
    ThematicCoverageIndexDecision,
)


def _units(count: int = 5) -> list[PrimaryCodingUnit]:
    return [
        PrimaryCodingUnit(
            unit_id=f"unit-{index}",
            doc_id="doc-1",
            primary_text=f"Primary text {index}.",
            start_char=index * 20,
            end_char=index * 20 + 15,
            speaker="Participant",
        )
        for index in range(count)
    ]


def test_graph_primary_coding_unit_preserves_legacy_positional_fields() -> None:
    context = (CodingContext("atom-context", "preceding_question", "Question?"),)
    unit = GraphPrimaryCodingUnit(
        "unit-1",
        "doc-1",
        "Answer.",
        ("atom-answer",),
        "packet-1",
        "Participant",
        context,
    )

    assert unit.speaker == "Participant"
    assert unit.context == context
    assert unit.source_document_atom_ids == ()


def _hierarchy() -> CodeHierarchy:
    return CodeHierarchy(
        codes=[
            ThematicCode(
                id="TRUST",
                name="Trust",
                description="Trust in the system.",
                semantic_definition="Expressions of trust.",
                level=0,
                mention_count=2,
                discovery_confidence=0.8,
            ),
            ThematicCode(
                id="CONCERN",
                name="Concern",
                description="Concern about the system.",
                semantic_definition="Expressions of concern.",
                level=0,
                mention_count=2,
                discovery_confidence=0.8,
            ),
        ],
        total_codes=2,
        analysis_confidence=0.8,
        analytical_memo="Fixture discovery.",
    )


async def _discover(**_kwargs) -> CodeHierarchy:
    return _hierarchy()


@pytest.mark.asyncio
async def test_discovery_normalizes_redundant_total_codes_without_semantic_repair() -> None:
    invalid = _hierarchy()
    invalid.total_codes = 99
    normalization_events: list[dict] = []

    async def selector(**_kwargs) -> CodeHierarchy:
        return invalid

    result = await discover_thematic_hierarchy_async(
        discovery_prompt="Frozen discovery prompt.",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture-derived-count",
        max_budget=1.0,
        repair_events=normalization_events,
        discovery_selector=selector,
    )

    assert result.total_codes == 2
    assert normalization_events == [{
        "repair_kind": "derived_total_codes_normalization",
        "reported_total_codes": 99,
        "derived_total_codes": 2,
    }]


async def _apply(**kwargs) -> ThematicCoverageBatchResponse:
    return ThematicCoverageBatchResponse(
        decisions=[
            ThematicCoverageIndexDecision(
                target_index=index,
                code_ids=["TRUST"] if int(unit.unit_id.rsplit("-", 1)[1]) % 2 else [],
            )
            for index, unit in enumerate(kwargs["units"])
        ]
    )


@pytest.mark.asyncio
async def test_thematic_runner_propagates_typed_privacy_policy(
    tmp_path: Path,
) -> None:
    route_policy = OpenRouterRoutePolicyV1(
        data_collection="deny",
        zero_data_retention=True,
    )
    content_policy = ObservabilityContentPolicy(mode="metadata_only")
    observed: list[tuple[object, object]] = []

    async def discover(**kwargs) -> CodeHierarchy:
        observed.append(
            (
                kwargs["openrouter_route_policy"],
                kwargs["observability_content_policy"],
            )
        )
        return _hierarchy()

    async def apply(**kwargs) -> ThematicCoverageBatchResponse:
        observed.append(
            (
                kwargs["openrouter_route_policy"],
                kwargs["observability_content_policy"],
            )
        )
        return await _apply(**kwargs)

    await run_thematic_coverage_async(
        _units(2),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="a" * 64,
        model_name="fixture/model",
        trace_id="qualitative_coding/privacy-policy",
        max_budget=1.0,
        checkpoint_file=tmp_path / "coverage.json",
        openrouter_route_policy=route_policy,
        observability_content_policy=content_policy,
        discovery_selector=discover,
        application_selector=apply,
    )

    assert observed
    assert all(route is route_policy for route, _content in observed)
    assert all(content is content_policy for _route, content in observed)


@pytest.mark.asyncio
async def test_thematic_coverage_completes_exact_multilabel_batches(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "coverage.json"
    result = await run_thematic_coverage_async(
        _units(),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        discovery_selector=_discover,
        application_selector=_apply,
    )

    assert [decision.unit_id for decision in result.decisions] == [
        f"unit-{index}" for index in range(5)
    ]
    assert result.run_report["batch_count"] == 3
    assert result.run_report["executed_batch_count"] == 3
    assert result.run_report["application_max_output_tokens"] == 6000
    assert result.run_report["coded_unit_count"] == 2
    assert result.run_report["no_code_unit_count"] == 3
    payload = json.loads(checkpoint.read_text())
    assert len(payload["decisions"]) == 5
    assert payload["codebook_sha256"] == result.run_report["codebook_sha256"]


@pytest.mark.asyncio
async def test_thematic_coverage_allows_one_explicit_discovery_structural_repair(
    tmp_path: Path,
) -> None:
    calls: list[str] = []

    async def discover(**kwargs) -> CodeHierarchy:
        calls.append(kwargs["prompt"])
        if len(calls) == 1:
            invalid = _hierarchy()
            invalid.codes[0].parent_id = "MISSING_PARENT"
            invalid.codes[0].level = 1
            return invalid
        return _hierarchy()

    result = await run_thematic_coverage_async(
        _units(1),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture-repair",
        max_budget=1.0,
        checkpoint_file=tmp_path / "coverage.json",
        discovery_max_structural_repairs=1,
        discovery_selector=discover,
        application_selector=_apply,
    )

    assert len(calls) == 2
    assert "unknown parent_id 'MISSING_PARENT'" in calls[1]
    assert result.run_report["discovery_structural_repair_limit"] == 1
    assert result.run_report["discovery_structural_repair_count"] == 1
    events = result.run_report["discovery_repair_events"]
    assert len(events) == 1
    assert events[0]["repair_index"] == 1
    assert events[0]["validation_error"].endswith("unknown parent_id 'MISSING_PARENT'")
    assert "PARENT CLOSURE CHECK" in calls[1]


@pytest.mark.asyncio
async def test_discovery_repair_reports_all_orphan_parent_references() -> None:
    calls: list[str] = []

    async def discover(**kwargs) -> CodeHierarchy:
        calls.append(kwargs["prompt"])
        if len(calls) == 1:
            invalid = _hierarchy()
            invalid.codes[0].parent_id = "MISSING_TRUST_PARENT"
            invalid.codes[0].level = 1
            invalid.codes[1].parent_id = "MISSING_CONCERN_PARENT"
            invalid.codes[1].level = 1
            return invalid
        return _hierarchy()

    result = await discover_thematic_hierarchy_async(
        discovery_prompt="Frozen discovery prompt.",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture-multiple-orphans",
        max_budget=1.0,
        max_structural_repairs=1,
        discovery_selector=discover,
    )

    assert result == _hierarchy()
    assert len(calls) == 2
    assert "MISSING_TRUST_PARENT" in calls[1]
    assert "MISSING_CONCERN_PARENT" in calls[1]
    assert "PARENT CLOSURE CHECK" in calls[1]


@pytest.mark.asyncio
async def test_thematic_coverage_rejects_more_than_one_discovery_structural_repair(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValueError, match="must be 0 or 1"):
        await run_thematic_coverage_async(
            _units(1),
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture-repair-limit",
            max_budget=1.0,
            checkpoint_file=tmp_path / "coverage.json",
            discovery_max_structural_repairs=2,
            discovery_selector=_discover,
            application_selector=_apply,
        )


@pytest.mark.asyncio
async def test_thematic_coverage_forwards_model_and_budget_contract_to_selectors(
    tmp_path: Path,
) -> None:
    observed: list[dict] = []

    async def discover(**kwargs) -> CodeHierarchy:
        observed.append(kwargs)
        return _hierarchy()

    async def apply(**kwargs) -> ThematicCoverageBatchResponse:
        observed.append(kwargs)
        return await _apply(**kwargs)

    await run_thematic_coverage_async(
        _units(1),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="openrouter/openai/gpt-5.6-luna",
        trace_id="qualitative_coding/fixture",
        max_budget=2.0,
        model_justification="Bounded runtime replay.",
        reasoning_effort="low",
        budget_reservation=0.35,
        discovery_max_output_tokens=9000,
        timeout_seconds=180,
        num_retries=0,
        require_native_json_schema=True,
        checkpoint_file=tmp_path / "coverage.json",
        discovery_selector=discover,
        application_selector=apply,
    )

    assert len(observed) == 2
    for kwargs in observed:
        assert kwargs["model_justification"] == "Bounded runtime replay."
        assert kwargs["budget_reservation"] == 0.35
        assert kwargs["reasoning_effort"] == "low"
        assert kwargs["timeout_seconds"] == 180
        assert kwargs["num_retries"] == 0
        assert kwargs["require_native_json_schema"] is True
    assert observed[0]["max_output_tokens"] == 9000


@pytest.mark.asyncio
async def test_application_goal_prefix_is_prompted_and_checkpoint_bound(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "goal-bound.json"
    observed_prompts: list[str] = []

    async def apply(**kwargs) -> ThematicCoverageBatchResponse:
        observed_prompts.append(kwargs["prompt"])
        return await _apply(**kwargs)

    result = await run_thematic_coverage_async(
        _units(2),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        application_prompt_prefix="FROZEN GOAL SHA: abc123",
        discovery_selector=_discover,
        application_selector=apply,
    )
    assert observed_prompts[0].startswith("FROZEN GOAL SHA: abc123\n\n")
    assert result.run_report["application_prompt_prefix_sha256"]

    with pytest.raises(ValueError, match="metadata does not match"):
        await run_thematic_coverage_async(
            _units(2),
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            application_prompt_prefix="FROZEN GOAL SHA: changed",
            discovery_selector=_discover,
            application_selector=apply,
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("case", "match"),
    [
        ("duplicate", "duplicates="),
        ("missing", "missing="),
        ("unknown_code", "unknown code IDs"),
    ],
)
async def test_thematic_coverage_rejects_invalid_batch_without_partial_write(
    tmp_path: Path,
    case: str,
    match: str,
) -> None:
    units = _units(2)
    checkpoint = tmp_path / f"{case}.json"

    async def invalid(**_kwargs) -> ThematicCoverageBatchResponse:
        first, second = units
        if case == "duplicate":
            decisions = [
                ThematicCoverageIndexDecision(target_index=0, code_ids=[]),
                ThematicCoverageIndexDecision(target_index=0, code_ids=["TRUST"]),
            ]
        elif case == "missing":
            decisions = [
                ThematicCoverageIndexDecision(target_index=0, code_ids=[])
            ]
        else:
            decisions = [
                ThematicCoverageIndexDecision(
                    target_index=index,
                    code_ids=["NOT_A_CODE"],
                )
                for index, _unit in enumerate(units)
            ]
        return ThematicCoverageBatchResponse(decisions=decisions)

    with pytest.raises(ValueError, match=match):
        await run_thematic_coverage_async(
            units,
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=invalid,
        )

    # Valid discovery is checkpointed, but the invalid batch is never admitted.
    assert json.loads(checkpoint.read_text())["decisions"] == []


@pytest.mark.asyncio
async def test_thematic_coverage_resumes_whole_batches_without_rediscovery(
    tmp_path: Path,
) -> None:
    units = _units(5)
    checkpoint = tmp_path / "resume.json"
    first_application_calls = 0

    async def fail_second_batch(**kwargs) -> ThematicCoverageBatchResponse:
        nonlocal first_application_calls
        first_application_calls += 1
        if first_application_calls == 2:
            raise RuntimeError("provider stopped")
        return await _apply(**kwargs)

    with pytest.raises(RuntimeError, match="provider stopped"):
        await run_thematic_coverage_async(
            units,
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=fail_second_batch,
        )
    assert len(json.loads(checkpoint.read_text())["decisions"]) == 2

    async def rediscovery_is_a_bug(**_kwargs) -> CodeHierarchy:
        raise AssertionError("resume must reuse frozen discovery")

    resumed = await run_thematic_coverage_async(
        units,
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        discovery_selector=rediscovery_is_a_bug,
        application_selector=_apply,
    )

    assert resumed.run_report["discovery_executed"] is False
    assert resumed.run_report["resumed_decision_count"] == 2
    assert resumed.run_report["executed_batch_count"] == 2
    assert len(resumed.decisions) == 5


@pytest.mark.asyncio
async def test_thematic_coverage_rejects_checkpoint_contract_drift(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "drift.json"
    await run_thematic_coverage_async(
        _units(2),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        discovery_selector=_discover,
        application_selector=_apply,
    )

    with pytest.raises(ValueError, match="metadata does not match"):
        await run_thematic_coverage_async(
            _units(2),
            discovery_prompt="Changed discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=_apply,
        )


@pytest.mark.asyncio
async def test_thematic_coverage_allows_auditable_model_switch_only_with_testing_override(
    tmp_path: Path,
) -> None:
    units = _units(4)
    checkpoint = tmp_path / "model-switch.json"
    application_calls = 0

    async def stop_after_first_batch(**kwargs) -> ThematicCoverageBatchResponse:
        nonlocal application_calls
        application_calls += 1
        if application_calls == 2:
            raise RuntimeError("provider stopped")
        return await _apply(**kwargs)

    with pytest.raises(RuntimeError, match="provider stopped"):
        await run_thematic_coverage_async(
            units,
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/mini",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=stop_after_first_batch,
        )

    with pytest.raises(ValueError, match="metadata does not match"):
        await run_thematic_coverage_async(
            units,
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/terra",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=_apply,
        )

    observed_models: list[str] = []

    async def terra_only(**kwargs) -> ThematicCoverageBatchResponse:
        observed_models.append(kwargs["model_name"])
        return await _apply(**kwargs)

    resumed = await run_thematic_coverage_async(
        units,
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/terra",
        trace_id="qualitative_coding/fixture-terra",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        allow_model_switch_for_testing=True,
        discovery_selector=lambda **_kwargs: (_ for _ in ()).throw(
            AssertionError("resume must not rediscover")
        ),
        application_selector=terra_only,
    )

    assert observed_models == ["fixture/terra"]
    assert resumed.run_report["discovery_model_name"] == "fixture/mini"
    assert resumed.run_report["application_model_names"] == [
        "fixture/mini",
        "fixture/terra",
    ]
    assert resumed.run_report["model_switch_override_applied"] is True
    payload = json.loads(checkpoint.read_text())
    assert payload["model_name"] == "fixture/mini"
    assert payload["application_model_names"] == ["fixture/mini", "fixture/terra"]


@pytest.mark.asyncio
async def test_thematic_coverage_rejects_frozen_codebook_mutation(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "codebook.json"
    await run_thematic_coverage_async(
        _units(2),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        discovery_selector=_discover,
        application_selector=_apply,
    )
    payload = json.loads(checkpoint.read_text())
    payload["hierarchy"]["codes"][0]["name"] = "Mutated after freeze"
    checkpoint.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="codebook hash is invalid"):
        await run_thematic_coverage_async(
            _units(2),
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=_apply,
        )


@pytest.mark.asyncio
async def test_context_is_separate_and_checkpoint_bound(tmp_path: Path) -> None:
    base = _units(1)[0]
    with_context = PrimaryCodingUnit(
        **{
            **base.__dict__,
            "context": (
                CodingContext(
                    source_unit_id="context-1",
                    relationship="precedes",
                    text="Earlier speaker context.",
                    speaker="Interviewer",
                ),
            ),
        }
    )
    prompt = build_thematic_coverage_prompt(
        [with_context],
        codebook=code_hierarchy_to_codebook(_hierarchy()),
    )
    assert "PRIMARY_TEXT:" in prompt
    assert "SUPPORTING_CONTEXT_NOT_A_TARGET:" in prompt
    assert "Supporting context may disambiguate" in prompt
    assert "context-1" not in prompt

    checkpoint = tmp_path / "context.json"
    await run_thematic_coverage_async(
        [with_context],
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/fixture",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        discovery_selector=_discover,
        application_selector=_apply,
    )
    changed_context = PrimaryCodingUnit(
        **{
            **base.__dict__,
            "context": (
                CodingContext(
                    source_unit_id="context-1",
                    relationship="precedes",
                    text="Changed supporting context.",
                    speaker="Interviewer",
                ),
            ),
        }
    )
    with pytest.raises(ValueError, match="metadata does not match"):
        await run_thematic_coverage_async(
            [changed_context],
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            discovery_selector=_discover,
            application_selector=_apply,
        )


@pytest.mark.asyncio
async def test_budget_or_provider_failure_never_creates_complete_checkpoint(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "budget.json"

    async def over_budget(**_kwargs) -> ThematicCoverageBatchResponse:
        raise RuntimeError("budget exceeded")

    with pytest.raises(RuntimeError, match="budget exceeded"):
        await run_thematic_coverage_async(
            _units(2),
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/fixture",
            max_budget=0.01,
            checkpoint_file=checkpoint,
            batch_size=2,
            discovery_selector=_discover,
            application_selector=over_budget,
        )

    payload = json.loads(checkpoint.read_text())
    assert payload["decisions"] == []


@pytest.mark.asyncio
async def test_discovered_application_discards_non_target_row_without_second_qc_call(
    tmp_path: Path,
) -> None:
    calls = 0

    async def extra_row_apply(**kwargs) -> ThematicCoverageBatchResponse:
        nonlocal calls
        calls += 1
        decisions = [
            ThematicCoverageIndexDecision(
                target_index=index,
                code_ids=["TRUST"] if index == 0 else [],
            )
            for index, _unit in enumerate(kwargs["units"])
        ]
        decisions.append(
            ThematicCoverageIndexDecision(
                target_index=len(kwargs["units"]),
                code_ids=["NOT_A_REAL_TARGET_CODE"],
            )
        )
        return ThematicCoverageBatchResponse(decisions=decisions)

    result = await run_thematic_coverage_async(
        _units(2),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/application-normalization-fixture",
        max_budget=1.0,
        checkpoint_file=tmp_path / "application-normalization.json",
        batch_size=2,
        application_semantic_repair_attempts=1,
        discovery_selector=_discover,
        application_selector=extra_row_apply,
    )

    assert calls == 1
    assert len(result.decisions) == 2
    assert result.run_report["application_consumer_contract_retry_limit"] == 1
    assert result.run_report["application_consumer_contract_retry_evidence"] == (
        "llm_client.structured_attempt_events"
    )
    assert result.run_report["application_deterministic_normalization_count"] == 1
    assert result.run_report["application_deterministic_normalizations"] == [
        {
            "kind": "discard_non_target_decisions",
            "extra_target_indexes": [2],
            "discarded_decision_count": 1,
        }
    ]


@pytest.mark.asyncio
async def test_live_application_delegates_real_unit_contract_to_llm_client(monkeypatch) -> None:
    captured: dict[str, object] = {}

    async def fake_extract(self, prompt, schema, **kwargs):
        captured.update(kwargs)
        validator = kwargs["structured_contract_validator"]
        with pytest.raises(ValueError, match="missing="):
            validator(
                ThematicCoverageBatchResponse(
                    decisions=[
                        ThematicCoverageIndexDecision(target_index=0, code_ids=[])
                    ]
                )
            )
        # A non-target orphan is deterministic noise, not a semantic retry reason.
        valid_with_orphan = ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(target_index=0, code_ids=["TRUST"]),
                ThematicCoverageIndexDecision(target_index=1, code_ids=[]),
                ThematicCoverageIndexDecision(target_index=2, code_ids=["NOT_A_CODE"]),
            ]
        )
        validator(valid_with_orphan)
        return valid_with_orphan

    monkeypatch.setattr(
        "qc_clean.core.llm.llm_handler.LLMHandler.extract_structured", fake_extract
    )
    response = await _call_live_application(
        prompt="Apply",
        units=_units(2),
        codebook=code_hierarchy_to_codebook(_hierarchy()),
        model_name="fixture/model",
        trace_id="qualitative_coding/shared-contract-fixture",
        max_budget=1.0,
        contract_retry_attempts=1,
    )

    assert len(response.decisions) == 3
    assert captured["num_retries"] == 1
    assert captured["structured_contract_ref"] == (
        "qualitative_coding.thematic_coverage.application.v1"
    )


@pytest.mark.asyncio
async def test_independent_application_batches_run_with_bounded_concurrency(
    tmp_path: Path,
) -> None:
    active = 0
    peak_active = 0

    async def delayed_apply(**kwargs) -> ThematicCoverageBatchResponse:
        nonlocal active, peak_active
        active += 1
        peak_active = max(peak_active, active)
        await asyncio.sleep(0.02)
        active -= 1
        return await _apply(**kwargs)

    result = await run_thematic_coverage_async(
        _units(6),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/concurrent-fixture",
        max_budget=1.0,
        checkpoint_file=tmp_path / "concurrent.json",
        batch_size=2,
        application_max_concurrency=3,
        discovery_selector=_discover,
        application_selector=delayed_apply,
    )

    assert peak_active == 3
    assert [decision.unit_id for decision in result.decisions] == [
        f"unit-{index}" for index in range(6)
    ]
    assert result.run_report["application_max_concurrency"] == 3


@pytest.mark.asyncio
async def test_invalid_concurrent_group_checkpoints_completed_batches_for_resume(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "invalid-concurrent.json"

    async def invalid_apply(**kwargs) -> ThematicCoverageBatchResponse:
        first_id = kwargs["units"][0].unit_id
        if first_id == "unit-0":
            await asyncio.sleep(0.01)
            return await _apply(**kwargs)
        if first_id == "unit-2":
            await asyncio.sleep(0.03)
            return ThematicCoverageBatchResponse(decisions=[])
        await asyncio.sleep(0.05)
        return await _apply(**kwargs)

    with pytest.raises(ValueError, match="response unit mismatch"):
        await run_thematic_coverage_async(
            _units(6),
            discovery_prompt="Frozen discovery prompt.",
            source_sha256="fixture-source",
            model_name="fixture/model",
            trace_id="qualitative_coding/invalid-concurrent-fixture",
            max_budget=1.0,
            checkpoint_file=checkpoint,
            batch_size=2,
            application_max_concurrency=3,
            discovery_selector=_discover,
            application_selector=invalid_apply,
        )

    payload = json.loads(checkpoint.read_text())
    assert {item["unit_id"] for item in payload["decisions"]} == {"unit-0", "unit-1"}

    resumed_batches: list[str] = []

    async def resume_apply(**kwargs) -> ThematicCoverageBatchResponse:
        resumed_batches.append(kwargs["units"][0].unit_id)
        return await _apply(**kwargs)

    result = await run_thematic_coverage_async(
        _units(6),
        discovery_prompt="Frozen discovery prompt.",
        source_sha256="fixture-source",
        model_name="fixture/model",
        trace_id="qualitative_coding/invalid-concurrent-fixture-resume",
        max_budget=1.0,
        checkpoint_file=checkpoint,
        batch_size=2,
        application_max_concurrency=3,
        discovery_selector=_discover,
        application_selector=resume_apply,
    )

    assert set(resumed_batches) == {"unit-2", "unit-4"}
    assert result.run_report["resumed_decision_count"] == 2
    assert len(result.decisions) == 6
