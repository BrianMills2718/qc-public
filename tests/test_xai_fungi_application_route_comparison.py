from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

import qc_clean.core.xai_fungi_application_route_comparison as route
from qc_clean.core.thematic_coverage import PrimaryCodingUnit
from qc_clean.schemas.domain import Code, Codebook


def _units(count: int) -> list[PrimaryCodingUnit]:
    return [
        PrimaryCodingUnit(
            unit_id=f"unit-{index:04d}",
            doc_id="doc",
            primary_text=f"text {index}",
            start_char=index * 10,
            end_char=index * 10 + 6,
        )
        for index in range(count)
    ]


def _codebook() -> Codebook:
    return Codebook(
        codes=[
            Code(id="A", name="A", description="a", definition="a"),
            Code(id="B", name="B", description="b", definition="b"),
        ]
    )


def test_frozen_sample_topology_selects_exact_pre_registered_units() -> None:
    batches = route._selected_route24_batches(_units(2273))
    assert [batch_id for batch_id, _ in batches] == [
        "batch-001",
        "batch-018",
        "batch-023",
        "batch-048",
        "batch-049",
        "batch-062",
        "batch-075",
        "batch-095",
    ]
    selected = [unit for _, batch in batches for unit in batch]
    assert len(selected) == 185
    assert selected[0].unit_id == "unit-0000"
    assert selected[24].unit_id == "unit-0408"
    assert selected[-1].unit_id == "unit-2272"


def test_fidelity_metrics_and_conjunctive_gates_are_exact() -> None:
    unit_ids = ["u1", "u2", "u3", "u4"]
    baseline = {
        "u1": ("A",),
        "u2": ("A", "B"),
        "u3": (),
        "u4": ("B",),
    }
    metrics = route.score_route_decisions(
        unit_ids=unit_ids,
        code_ids=["A", "B"],
        baseline=baseline,
        candidate=dict(baseline),
    )
    assert metrics["exact_code_set_agreement"] == 1
    assert metrics["coded_no_code_agreement"] == 1
    assert metrics["micro_f1"] == 1
    ledger = {
        "cost_usd": 0.001,
        "logical_call_count": 1,
        "execution_models": [route.EXPECTED_EXECUTION_MODEL],
        "usage_detail_columns_present": True,
    }
    gates = route.evaluate_route_gates(
        metrics=metrics,
        ledger=ledger,
        expected_unit_count=4,
    )
    assert gates["all_passed"] is True
    assert gates["projected_95_call_cost_usd"] == pytest.approx(0.095)


def test_unknown_code_and_incomplete_coverage_fail_closed() -> None:
    with pytest.raises(ValueError, match="coverage"):
        route.score_route_decisions(
            unit_ids=["u1", "u2"],
            code_ids=["A"],
            baseline={"u1": (), "u2": ()},
            candidate={"u1": ()},
        )
    with pytest.raises(ValueError, match="unknown code"):
        route.score_route_decisions(
            unit_ids=["u1"],
            code_ids=["A"],
            baseline={"u1": ()},
            candidate={"u1": ("B",)},
        )


def test_batch32_cannot_exist_when_route24_failed() -> None:
    package = _minimal_package()
    package["route24"]["gates"]["all_passed"] = False
    package["batch32"] = {
        "trace_id": route.BATCH32_TRACE_ID,
        "batch_size": 32,
        "batch_count": 6,
        "decisions": package["route24"]["decisions"],
    }
    with pytest.raises(ValueError, match="before route-24 passed"):
        route.verify_route_comparison_package(package)


@pytest.mark.asyncio
async def test_checkpoint_resume_does_not_repeat_completed_call(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    async def fake_call(*args, **kwargs):
        nonlocal calls
        calls += 1
        return (
            {
                "decisions": [
                    {"target_index": 0, "code_ids": ["A"]},
                    {"target_index": 1, "code_ids": []},
                ]
            },
            SimpleNamespace(
                execution_model=route.EXPECTED_EXECUTION_MODEL,
                resolved_model=None,
                model=route.MODEL_REQUEST,
            ),
        )

    monkeypatch.setattr(route, "acall_llm_structured", fake_call)
    units = _units(2)
    batches = [("batch-001", units)]
    checkpoint = tmp_path / "checkpoint.json"
    first, _ = await route._run_condition(
        condition="route24",
        trace_id=route.ROUTE24_TRACE_ID,
        batches=batches,
        codebook=_codebook(),
        checkpoint_path=checkpoint,
    )
    second, _ = await route._run_condition(
        condition="route24",
        trace_id=route.ROUTE24_TRACE_ID,
        batches=batches,
        codebook=_codebook(),
        checkpoint_path=checkpoint,
    )
    assert first == second == {"unit-0000": ("A",), "unit-0001": ()}
    assert calls == 1


def test_route_ledger_requires_and_reports_reasoning_detail(tmp_path: Path) -> None:
    db_path = tmp_path / "calls.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute(
        """
        CREATE TABLE llm_calls (
            id INTEGER PRIMARY KEY,
            trace_id TEXT,
            model TEXT,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            total_tokens INTEGER,
            reasoning_tokens INTEGER,
            cached_tokens INTEGER,
            cache_creation_tokens INTEGER,
            usage_details TEXT,
            cost REAL,
            marginal_cost REAL,
            latency_s REAL,
            error TEXT,
            logical_call_id TEXT
        )
        """
    )
    connection.execute(
        """INSERT INTO llm_calls VALUES
           (1, ?, ?, 100, 20, 120, 7, 3, 0, '{}', 0.001, 0.001, 1.5, NULL, 'one')""",
        (route.ROUTE24_TRACE_ID, route.EXPECTED_EXECUTION_MODEL),
    )
    connection.commit()
    connection.close()

    ledger = route.read_route_ledger(
        db_path,
        trace_id=route.ROUTE24_TRACE_ID,
        expected_calls=1,
    )
    assert ledger["reasoning_tokens"] == 7
    assert ledger["reasoning_detail_call_count"] == 1
    assert ledger["cached_tokens"] == 3


def test_bundle_corruption_is_rejected(tmp_path: Path) -> None:
    root = tmp_path / "bundle"
    report = route.write_route_comparison_bundle(_minimal_package(), root)
    assert report["status"] == "ok"
    comparison = root / "comparison.json"
    comparison.write_text(comparison.read_text() + " ")
    with pytest.raises(ValueError, match="hash mismatch"):
        route.verify_route_comparison_bundle(root)


def test_live_frozen_inputs_reproduce_when_local_evidence_exists() -> None:
    paths = [
        Path("test_output/plan287/script_bundle"),
        Path("test_output/plan288/script_preflight"),
        Path("test_output/plan289/system_bundle"),
    ]
    if not all(path.exists() for path in paths):
        pytest.skip("ignored Plan #287-#289 local evidence is unavailable")
    selected, codebook, baseline, prompt_hashes = route.load_frozen_comparison_inputs(
        *paths
    )
    assert len(selected) == 185
    assert len(codebook.codes) == 16
    assert len(baseline) == 2273
    assert set(f"batch-{value:03d}" for value in route.SELECTED_ORIGINAL_BATCHES) <= set(
        prompt_hashes
    )


def test_committed_aggregate_summary_matches_local_result_when_available() -> None:
    summary = json.loads(
        Path(
            "docs/benchmarks/"
            "xai_fungi_application_route_plan293_2026_07_23/run_summary.json"
        ).read_text()
    )
    assert summary["decision"] == "reject_drop_in_application_route"
    assert summary["accounting"]["reasoning_tokens"] == 0
    local = Path("test_output/plan293/route_comparison_bundle/comparison.json")
    if not local.exists():
        return
    package = json.loads(local.read_text())
    assert summary["accounting"] == {
        key: package["route24"]["ledger"][key]
        for key in summary["accounting"]
    }
    assert summary["fidelity"] == {
        **{
            key: package["route24"]["metrics"][key]
            for key in summary["fidelity"]
            if key != "minimum_supported_code_recall"
        },
        "minimum_supported_code_recall": package["route24"]["gates"][
            "minimum_supported_code_recall"
        ],
    }


def _minimal_package() -> dict:
    decisions = [
        {"unit_id": f"u{index}", "code_ids": []}
        for index in range(route.EXPECTED_SELECTED_UNIT_COUNT)
    ]
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_application_route_comparison",
        "status": "complete",
        "contract": {
            "model_request": route.MODEL_REQUEST,
            "expected_execution_model": route.EXPECTED_EXECUTION_MODEL,
            "reasoning_effort": route.REASONING_EFFORT,
            "temperature": 0.0,
            "max_tokens": route.MAX_TOKENS,
            "max_retries": route.MAX_RETRIES,
            "max_budget_usd_per_condition": route.MAX_BUDGET_USD,
            "selected_original_batches": list(route.SELECTED_ORIGINAL_BATCHES),
            "selected_unit_count": route.EXPECTED_SELECTED_UNIT_COUNT,
            "codebook_sha256": route.EXPECTED_CODEBOOK_SHA256,
            "system_analysis_sha256": route.EXPECTED_SYSTEM_ANALYSIS_SHA256,
        },
        "selected_unit_set_sha256": "a" * 64,
        "original_prompt_hashes": {},
        "route24": {
            "trace_id": route.ROUTE24_TRACE_ID,
            "batch_size": 24,
            "batch_count": 8,
            "prompt_hashes": {},
            "decisions": decisions,
            "metrics": {},
            "ledger": {},
            "gates": {"all_passed": True},
        },
        "batch32": None,
        "claim_boundary": {
            "human_outcomes_opened": False,
            "behavioral_reference_is_ground_truth": False,
            "coding_validity": False,
            "expert_parity": False,
            "default_change": False,
            "full_corpus_authorized": False,
            "superiority": False,
            "sota": False,
        },
    }
