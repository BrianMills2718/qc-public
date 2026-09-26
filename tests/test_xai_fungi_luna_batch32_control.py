from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest

import qc_clean.core.xai_fungi_luna_batch32_control as control
from qc_clean.core.thematic_coverage import PrimaryCodingUnit
from qc_clean.schemas.domain import Code, Codebook


def _units(count: int) -> list[PrimaryCodingUnit]:
    return [
        PrimaryCodingUnit(
            unit_id=f"unit-{index:03d}",
            doc_id="doc",
            primary_text=f"text {index}",
            start_char=index * 10,
            end_char=index * 10 + 6,
        )
        for index in range(count)
    ]


def _codebook() -> Codebook:
    return Codebook(
        codes=[Code(id="A", name="A", description="a", definition="a")]
    )


def test_batch32_topology_is_exact() -> None:
    batches = control._batches(_units(185), 32)
    assert tuple(map(len, batches)) == (32, 32, 32, 32, 32, 25)
    assert [unit.unit_id for batch in batches for unit in batch] == [
        f"unit-{index:03d}" for index in range(185)
    ]


@pytest.mark.asyncio
async def test_checkpoint_resume_never_duplicates_calls(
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
                execution_model=control.EXPECTED_EXECUTION_MODEL,
                resolved_model=None,
                model=control.MODEL_REQUEST,
            ),
        )

    monkeypatch.setattr(control, "acall_llm_structured", fake_call)
    batches = [_units(2)]
    checkpoint = tmp_path / "checkpoint.json"
    first, _ = await control._run_batches(
        batches=batches,
        codebook=_codebook(),
        checkpoint_path=checkpoint,
    )
    second, _ = await control._run_batches(
        batches=batches,
        codebook=_codebook(),
        checkpoint_path=checkpoint,
    )
    assert first == second
    assert calls == 1


def test_luna_gates_are_fidelity_only() -> None:
    metrics = {
        "unit_count": 185,
        "coded_no_code_agreement": 0.9,
        "micro_f1": 0.85,
        "exact_code_set_agreement": 0.7,
        "application_count_ratio": 1.0,
        "per_code": {
            "A": {"reference_positive": 10, "recall": 0.6},
        },
    }
    ledger = {
        "execution_models": [control.EXPECTED_EXECUTION_MODEL],
        "usage_detail_columns_present": True,
    }
    assert control.evaluate_luna_batch32_gates(
        metrics=metrics,
        ledger=ledger,
    )["all_passed"]
    metrics["micro_f1"] = 0.79
    assert not control.evaluate_luna_batch32_gates(
        metrics=metrics,
        ledger=ledger,
    )["all_passed"]


def test_exact_baseline_accounting_selects_pre_registered_rows(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "calls.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute(
        """
        CREATE TABLE llm_calls (
            id INTEGER PRIMARY KEY,
            trace_id TEXT,
            task TEXT,
            prompt_tokens INTEGER,
            completion_tokens INTEGER,
            total_tokens INTEGER,
            cost REAL,
            marginal_cost REAL,
            latency_s REAL,
            error TEXT
        )
        """
    )
    selected = set(control.SELECTED_BASELINE_BATCHES)
    selected_prompt = control.EXPECTED_BASELINE_PROMPT_TOKENS
    selected_completion = control.EXPECTED_BASELINE_COMPLETION_TOKENS
    selected_cost = control.EXPECTED_BASELINE_COST_USD
    for index in range(1, 96):
        prompt = selected_prompt if index == 1 else 0
        completion = selected_completion if index == 1 else 0
        cost = selected_cost if index == 1 else 0
        if index not in selected:
            prompt = completion = cost = 0
        connection.execute(
            """INSERT INTO llm_calls
               (id, trace_id, task, prompt_tokens, completion_tokens,
                total_tokens, cost, marginal_cost, latency_s, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0, NULL)""",
            (
                index,
                control.BASELINE_TRACE_ID,
                control.BASELINE_TASK,
                prompt,
                completion,
                prompt + completion,
                cost,
                cost,
            ),
        )
    connection.commit()
    connection.close()
    result = control.read_exact_baseline_accounting(db_path)
    assert result["logical_call_count"] == 8
    assert result["prompt_tokens"] == selected_prompt
    assert result["completion_tokens"] == selected_completion
    assert result["cost_usd"] == pytest.approx(selected_cost)


def test_package_rejects_incomplete_reasoning_inference() -> None:
    package = _minimal_package()
    package["reasoning_accounting"] = {
        "detail_complete": False,
        "reasoning_tokens": None,
        "non_reasoning_completion_tokens": None,
        "reasoning_share_of_completion": None,
        "visible_response_tokenizer": "o200k_base",
        "visible_response_tokens": 1,
        "completion_minus_visible_tokens": 0,
        "reasoning_share_of_completion_minus_visible": None,
        "non_reasoning_minus_visible_residual_tokens": None,
    }
    control.verify_luna_batch32_package(package)
    package["reasoning_accounting"]["reasoning_tokens"] = 1
    with pytest.raises(ValueError, match="was inferred"):
        control.verify_luna_batch32_package(package)


def test_committed_summary_matches_local_control_when_available() -> None:
    summary = json.loads(
        Path(
            "docs/benchmarks/"
            "xai_fungi_luna_batch32_plan294_2026_07_23/run_summary.json"
        ).read_text()
    )
    assert summary["reasoning_accounting"]["reasoning_tokens"] == 9385
    assert summary["decision"] == "cost_promising_not_promoted"
    local = Path("test_output/plan294/luna_batch32_bundle_v2/control.json")
    if not local.exists():
        return
    package = json.loads(local.read_text())
    assert summary["reasoning_accounting"] == package["reasoning_accounting"]
    assert summary["baseline"] == {
        key: package["baseline_accounting"][key] for key in summary["baseline"]
    }
    assert summary["batch32"] == {
        key: package["ledger"][key] for key in summary["batch32"]
    }


def _minimal_package() -> dict:
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_luna_batch32_control",
        "status": "complete",
        "contract": {
            "model_request": control.MODEL_REQUEST,
            "expected_execution_model": control.EXPECTED_EXECUTION_MODEL,
            "reasoning_control": "omitted_to_match_plan289",
            "trace_id": control.TRACE_ID,
            "temperature": 0.0,
            "max_tokens": control.MAX_TOKENS,
            "max_retries": control.MAX_RETRIES,
            "max_budget_usd": control.MAX_BUDGET_USD,
            "batch_size": control.BATCH_SIZE,
            "batch_sizes": list(control.EXPECTED_BATCH_SIZES),
            "selected_unit_count": control.EXPECTED_SELECTED_UNIT_COUNT,
            "codebook_sha256": control.EXPECTED_CODEBOOK_SHA256,
            "system_analysis_sha256": control.EXPECTED_SYSTEM_ANALYSIS_SHA256,
        },
        "decisions": [
            {"unit_id": f"u{index}", "code_ids": []}
            for index in range(control.EXPECTED_SELECTED_UNIT_COUNT)
        ],
        "ledger": {"logical_call_count": 6},
        "baseline_accounting": {"cost_usd": control.EXPECTED_BASELINE_COST_USD},
        "reasoning_accounting": {
            "detail_complete": True,
            "reasoning_tokens": 0,
            "non_reasoning_completion_tokens": 1,
            "reasoning_share_of_completion": 0,
            "visible_response_tokenizer": "o200k_base",
            "visible_response_tokens": 1,
            "completion_minus_visible_tokens": 0,
            "reasoning_share_of_completion_minus_visible": None,
            "non_reasoning_minus_visible_residual_tokens": 0,
        },
        "claim_boundary": {
            "human_outcomes_opened": False,
            "coding_validity": False,
            "expert_parity": False,
            "default_change": False,
            "full_corpus_authorized": False,
            "superiority": False,
            "sota": False,
        },
    }
