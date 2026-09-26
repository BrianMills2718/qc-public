from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from llm_client import ObservabilityContentPolicy, OpenRouterRoutePolicyV1
from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.core.partitioned_qca_discovery import (
    discover_partitioned_qca_hierarchy,
    partition_documents_by_chars,
)
from qc_clean.schemas.analysis_schemas import CodeHierarchy, ThematicCode
from qc_clean.schemas.domain import AnalyticGoal, Document


def _hierarchy(code_id: str) -> CodeHierarchy:
    return CodeHierarchy(
        codes=[
            ThematicCode(
                id=code_id,
                name=code_id.title(),
                description="Fixture category description.",
                semantic_definition="Fixture category definition.",
                parent_id=None,
                level=0,
                example_quotes=[],
                mention_count=1,
                discovery_confidence=0.7,
                reasoning="Fixture reasoning.",
            )
        ],
        total_codes=1,
        analysis_confidence=0.7,
        analytical_memo="Fixture memo.",
    )


def _goal():
    return freeze_analytic_goal(
        AnalyticGoal(
            analytic_profile="qualitative_content_analysis",
            category_development="hybrid",
            research_questions=["What matters?"],
            intended_use="descriptive_mapping",
            requested_outputs=["codebook"],
        ),
        trace_id="fixture-trace",
    )


def test_partitioning_covers_every_document_without_splitting() -> None:
    documents = [
        Document(id="a", name="A", content="a" * 4),
        Document(id="b", name="B", content="b" * 6),
        Document(id="c", name="C", content="c" * 3),
    ]
    groups = partition_documents_by_chars(documents, max_chars=7)
    assert [[doc.id for doc in group] for group in groups] == [["a"], ["b"], ["c"]]
    assert sum(len(group) for group in groups) == len(documents)


def test_partitioned_discovery_calls_each_group_then_consolidates() -> None:
    documents = [
        Document(id="a", name="A", content="alpha"),
        Document(id="b", name="B", content="bravo"),
        Document(id="c", name="C", content="charlie"),
    ]
    prompts = []
    policies = []
    route_policy = OpenRouterRoutePolicyV1(
        data_collection="deny",
        zero_data_retention=True,
    )
    content_policy = ObservabilityContentPolicy(mode="metadata_only")

    async def selector(**kwargs):
        prompts.append(kwargs["prompt"])
        policies.append(
            (
                kwargs["openrouter_route_policy"],
                kwargs["observability_content_policy"],
            )
        )
        if "CANDIDATE-TAXONOMY CONSOLIDATION" in kwargs["prompt"]:
            return _hierarchy("CONSOLIDATED")
        return _hierarchy(f"GROUP_{len(prompts)}")

    result = asyncio.run(
        discover_partitioned_qca_hierarchy(
            documents,
            frozen_goal=_goal(),
            model_name="fixture/model",
            trace_id="fixture-trace",
            max_budget=1,
            max_chars=10,
            max_structural_repairs=1,
            openrouter_route_policy=route_policy,
            observability_content_policy=content_policy,
            discovery_selector=selector,
        )
    )
    assert len(prompts) == 3
    assert result.hierarchy.codes[0].id == "CONSOLIDATED"
    assert result.report["document_count"] == 3
    assert result.report["group_count"] == 2
    assert sum(row["source_chars"] for row in result.report["groups"]) == 17
    assert all("BEGIN RUN-GOVERNING ANALYTIC GOAL" in prompt for prompt in prompts)
    assert all(route is route_policy for route, _content in policies)
    assert all(content is content_policy for _route, content in policies)


def test_partitioned_discovery_repairs_one_orphaned_parent_explicitly() -> None:
    documents = [Document(id="a", name="A", content="alpha")]
    prompts = []

    async def selector(**kwargs):
        prompts.append(kwargs["prompt"])
        if len(prompts) == 1:
            invalid = _hierarchy("CHILD")
            invalid.codes[0].parent_id = "MISSING_PARENT"
            invalid.codes[0].level = 1
            return invalid
        if "STRUCTURAL REPAIR" in kwargs["prompt"]:
            return _hierarchy("REPAIRED_TOP_LEVEL")
        return _hierarchy("CONSOLIDATED")

    result = asyncio.run(
        discover_partitioned_qca_hierarchy(
            documents,
            frozen_goal=_goal(),
            model_name="fixture/model",
            trace_id="fixture-trace",
            max_budget=1,
            max_chars=10,
            max_structural_repairs=1,
            discovery_selector=selector,
        )
    )
    assert len(prompts) == 3
    assert "unknown parent_id" in prompts[1]
    assert result.report["structural_repair_count"] == 1
    event = result.report["groups"][0]["structural_repairs"][0]
    assert event["validation_error"].endswith("unknown parent_id 'MISSING_PARENT'")


def test_partitioned_discovery_checkpoints_each_completed_group(tmp_path: Path) -> None:
    documents = [
        Document(id="a", name="A", content="alpha"),
        Document(id="b", name="B", content="bravo"),
    ]
    checkpoint = tmp_path / "partitioned.json"
    calls = 0

    async def interrupted_selector(**_kwargs):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("fixture timeout")
        return _hierarchy("GROUP_ONE")

    with pytest.raises(RuntimeError, match="fixture timeout"):
        asyncio.run(
            discover_partitioned_qca_hierarchy(
                documents,
                frozen_goal=_goal(),
                model_name="fixture/model",
                trace_id="fixture-trace",
                max_budget=1,
                max_chars=5,
                checkpoint_file=checkpoint,
                discovery_selector=interrupted_selector,
            )
        )
    assert checkpoint.exists()

    resumed_calls = 0

    async def resumed_selector(**_kwargs):
        nonlocal resumed_calls
        resumed_calls += 1
        return _hierarchy("GROUP_TWO" if resumed_calls == 1 else "CONSOLIDATED")

    result = asyncio.run(
        discover_partitioned_qca_hierarchy(
            documents,
            frozen_goal=_goal(),
            model_name="fixture/model",
            trace_id="fixture-trace",
            max_budget=1,
            max_chars=5,
            checkpoint_file=checkpoint,
            discovery_selector=resumed_selector,
        )
    )
    assert resumed_calls == 2
    assert result.report["group_count"] == 2


def test_partitioned_discovery_bounds_parallel_group_calls() -> None:
    documents = [
        Document(id=str(index), name=str(index), content="x" * 5)
        for index in range(4)
    ]
    active = 0
    maximum_active = 0
    group_calls = 0

    async def selector(**kwargs):
        nonlocal active, maximum_active, group_calls
        if "CANDIDATE-TAXONOMY CONSOLIDATION" in kwargs["prompt"]:
            return _hierarchy("CONSOLIDATED")
        group_calls += 1
        active += 1
        maximum_active = max(maximum_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return _hierarchy(f"GROUP_{group_calls}")

    result = asyncio.run(
        discover_partitioned_qca_hierarchy(
            documents,
            frozen_goal=_goal(),
            model_name="fixture/model",
            trace_id="fixture-trace",
            max_budget=1,
            max_chars=5,
            max_concurrency=2,
            discovery_selector=selector,
        )
    )

    assert group_calls == 4
    assert maximum_active == 2
    assert result.report["max_group_concurrency"] == 2


def test_partitioned_discovery_rejects_nonpositive_concurrency() -> None:
    with pytest.raises(ValueError, match="max_concurrency must be positive"):
        asyncio.run(
            discover_partitioned_qca_hierarchy(
                [Document(id="a", name="A", content="alpha")],
                frozen_goal=_goal(),
                model_name="fixture/model",
                trace_id="fixture-trace",
                max_budget=1,
                max_chars=10,
                max_concurrency=0,
            )
        )
