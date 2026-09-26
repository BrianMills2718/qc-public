"""Same-model Luna batch-32 control for XAI-FUNGI Plan #294."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import tiktoken
from llm_client import acall_llm_structured

from qc_clean.core.thematic_coverage import (
    PrimaryCodingUnit,
    _validate_batch_response,
    build_thematic_coverage_prompt,
)
from qc_clean.core.xai_fungi_application_route_comparison import (
    EXPECTED_CODEBOOK_SHA256,
    EXPECTED_SELECTED_UNIT_COUNT,
    EXPECTED_SYSTEM_ANALYSIS_SHA256,
    load_frozen_comparison_inputs,
    read_route_ledger,
    score_route_decisions,
)
from qc_clean.core.xai_fungi_transfer_execution import DEFAULT_OBSERVABILITY_DB
from qc_clean.schemas.analysis_schemas import ThematicCoverageBatchResponse
from qc_clean.schemas.domain import Codebook


MODEL_REQUEST = "gpt-5.6-luna"
EXPECTED_EXECUTION_MODEL = "openrouter/openai/gpt-5.6-luna"
TRACE_ID = "qualitative_coding/xai-fungi-batch32-plan294-v1"
BASELINE_TRACE_ID = "qualitative_coding/xai-fungi-transfer-plan289-v2"
BASELINE_TASK = "qualitative_coding.xai_fungi.coverage_application"
TASK = "qualitative_coding.xai_fungi.batch32_control.application"
MAX_BUDGET_USD = 0.50
MAX_RETRIES = 2
MAX_TOKENS = 6_000
BATCH_SIZE = 32
EXPECTED_BATCH_SIZES = (32, 32, 32, 32, 32, 25)
SELECTED_BASELINE_BATCHES = (1, 18, 23, 48, 49, 62, 75, 95)
EXPECTED_BASELINE_PROMPT_TOKENS = 115_820
EXPECTED_BASELINE_COMPLETION_TOKENS = 17_776
EXPECTED_BASELINE_TOTAL_TOKENS = 133_596
EXPECTED_BASELINE_COST_USD = 0.251425


async def run_xai_fungi_luna_batch32_control(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    system_bundle_dir: Path | str,
    checkpoint_file: Path | str,
    *,
    observability_db: Path | str = DEFAULT_OBSERVABILITY_DB,
) -> dict[str, Any]:
    """Run/resume the exact same-unit Luna batch-32 condition."""

    selected_units, codebook, baseline, _ = load_frozen_comparison_inputs(
        source_bundle_dir,
        preflight_dir,
        system_bundle_dir,
    )
    batches = _batches(selected_units, BATCH_SIZE)
    if tuple(len(batch) for batch in batches) != EXPECTED_BATCH_SIZES:
        raise ValueError("Plan #294 batch topology drift")
    decisions, prompt_hashes = await _run_batches(
        batches=batches,
        codebook=codebook,
        checkpoint_path=Path(checkpoint_file),
    )
    ledger = read_route_ledger(
        observability_db,
        trace_id=TRACE_ID,
        expected_calls=len(batches),
    )
    baseline_accounting = read_exact_baseline_accounting(observability_db)
    metrics = score_route_decisions(
        unit_ids=[unit.unit_id for unit in selected_units],
        code_ids=[code.id for code in codebook.codes],
        baseline=baseline,
        candidate=decisions,
    )
    gates = evaluate_luna_batch32_gates(metrics=metrics, ledger=ledger)
    reasoning_complete = (
        ledger["reasoning_detail_call_count"] == ledger["logical_call_count"]
    )
    reasoning_tokens = ledger["reasoning_tokens"] if reasoning_complete else None
    visible_accounting = read_visible_response_accounting(observability_db)
    package = {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_luna_batch32_control",
        "status": "complete",
        "contract": {
            "model_request": MODEL_REQUEST,
            "expected_execution_model": EXPECTED_EXECUTION_MODEL,
            "reasoning_control": "omitted_to_match_plan289",
            "trace_id": TRACE_ID,
            "temperature": 0.0,
            "max_tokens": MAX_TOKENS,
            "max_retries": MAX_RETRIES,
            "max_budget_usd": MAX_BUDGET_USD,
            "batch_size": BATCH_SIZE,
            "batch_sizes": list(EXPECTED_BATCH_SIZES),
            "selected_unit_count": EXPECTED_SELECTED_UNIT_COUNT,
            "codebook_sha256": EXPECTED_CODEBOOK_SHA256,
            "system_analysis_sha256": EXPECTED_SYSTEM_ANALYSIS_SHA256,
        },
        "selected_unit_set_sha256": _sha256_jsonable(
            [unit.unit_id for unit in selected_units]
        ),
        "prompt_hashes": prompt_hashes,
        "decisions": [
            {"unit_id": unit_id, "code_ids": list(code_ids)}
            for unit_id, code_ids in decisions.items()
        ],
        "metrics": metrics,
        "gates": gates,
        "ledger": ledger,
        "baseline_accounting": baseline_accounting,
        "deltas": {
            "call_count": ledger["logical_call_count"]
            - baseline_accounting["logical_call_count"],
            "prompt_tokens": ledger["prompt_tokens"]
            - baseline_accounting["prompt_tokens"],
            "completion_tokens": ledger["completion_tokens"]
            - baseline_accounting["completion_tokens"],
            "total_tokens": ledger["total_tokens"]
            - baseline_accounting["total_tokens"],
            "cost_usd": ledger["cost_usd"] - baseline_accounting["cost_usd"],
            "cost_ratio": ledger["cost_usd"] / baseline_accounting["cost_usd"],
            "prompt_token_ratio": ledger["prompt_tokens"]
            / baseline_accounting["prompt_tokens"],
            "completion_token_ratio": ledger["completion_tokens"]
            / baseline_accounting["completion_tokens"],
        },
        "reasoning_accounting": {
            "detail_complete": reasoning_complete,
            "reasoning_tokens": reasoning_tokens,
            "non_reasoning_completion_tokens": (
                ledger["completion_tokens"] - reasoning_tokens
                if reasoning_tokens is not None
                else None
            ),
            "reasoning_share_of_completion": (
                reasoning_tokens / ledger["completion_tokens"]
                if reasoning_tokens is not None and ledger["completion_tokens"]
                else None
            ),
            **visible_accounting,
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
    verify_luna_batch32_package(package)
    return package


def read_exact_baseline_accounting(observability_db: Path | str) -> dict[str, Any]:
    """Select the exact eight original Luna rows matching Plan #293's batches."""

    connection = sqlite3.connect(str(observability_db))
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT prompt_tokens, completion_tokens, total_tokens, cost,
                   marginal_cost, latency_s, error
            FROM llm_calls
            WHERE trace_id = ? AND task = ?
            ORDER BY id
            """,
            (BASELINE_TRACE_ID, BASELINE_TASK),
        ).fetchall()
    finally:
        connection.close()
    if len(rows) != 95 or any(row["error"] for row in rows):
        raise ValueError("Plan #294 exact Plan #289 baseline rows are unavailable")
    selected = [
        row
        for index, row in enumerate(rows, start=1)
        if index in SELECTED_BASELINE_BATCHES
    ]
    result = {
        "logical_call_count": len(selected),
        "prompt_tokens": sum(int(row["prompt_tokens"] or 0) for row in selected),
        "completion_tokens": sum(
            int(row["completion_tokens"] or 0) for row in selected
        ),
        "total_tokens": sum(int(row["total_tokens"] or 0) for row in selected),
        "cost_usd": sum(
            float(
                row["marginal_cost"]
                if row["marginal_cost"] is not None
                else row["cost"] or 0
            )
            for row in selected
        ),
        "latency_seconds": sum(float(row["latency_s"] or 0) for row in selected),
        "selected_original_batches": list(SELECTED_BASELINE_BATCHES),
    }
    expected = {
        "logical_call_count": 8,
        "prompt_tokens": EXPECTED_BASELINE_PROMPT_TOKENS,
        "completion_tokens": EXPECTED_BASELINE_COMPLETION_TOKENS,
        "total_tokens": EXPECTED_BASELINE_TOTAL_TOKENS,
        "cost_usd": EXPECTED_BASELINE_COST_USD,
    }
    for key, value in expected.items():
        if abs(result[key] - value) > 1e-9:
            raise ValueError(f"Plan #294 exact baseline accounting drift: {key}")
    return result


def read_visible_response_accounting(
    observability_db: Path | str,
) -> dict[str, Any]:
    """Compare provider counts with locally visible JSON using Plan #292's tokenizer."""

    connection = sqlite3.connect(str(observability_db))
    try:
        rows = connection.execute(
            """
            SELECT response, completion_tokens, reasoning_tokens
            FROM llm_calls
            WHERE trace_id = ? AND error IS NULL
            ORDER BY id
            """,
            (TRACE_ID,),
        ).fetchall()
    finally:
        connection.close()
    if len(rows) != 6:
        raise ValueError("Plan #294 visible-response accounting is incomplete")
    encoding = tiktoken.get_encoding("o200k_base")
    visible = sum(len(encoding.encode(str(row[0] or ""))) for row in rows)
    completion = sum(int(row[1] or 0) for row in rows)
    reasoning_values = [row[2] for row in rows]
    if any(value is None for value in reasoning_values):
        reasoning = None
    else:
        reasoning = sum(int(value) for value in reasoning_values)
    unobserved = completion - visible
    return {
        "visible_response_tokenizer": "o200k_base",
        "visible_response_tokens": visible,
        "completion_minus_visible_tokens": unobserved,
        "reasoning_share_of_completion_minus_visible": (
            reasoning / unobserved if reasoning is not None and unobserved else None
        ),
        "non_reasoning_minus_visible_residual_tokens": (
            completion - reasoning - visible if reasoning is not None else None
        ),
    }


def evaluate_luna_batch32_gates(
    *,
    metrics: dict[str, Any],
    ledger: dict[str, Any],
) -> dict[str, Any]:
    """Apply only the frozen structural/fidelity gates; cost remains measured."""

    supported_recalls = [
        row["recall"]
        for row in metrics["per_code"].values()
        if row["reference_positive"] >= 5
    ]
    checks = {
        "complete_coverage": metrics["unit_count"] == EXPECTED_SELECTED_UNIT_COUNT,
        "execution_route": ledger["execution_models"] == [EXPECTED_EXECUTION_MODEL],
        "coded_no_code_agreement": metrics["coded_no_code_agreement"] >= 0.85,
        "micro_f1": metrics["micro_f1"] >= 0.80,
        "exact_code_set_agreement": metrics["exact_code_set_agreement"] >= 0.65,
        "application_count_ratio": 0.70
        <= metrics["application_count_ratio"]
        <= 1.30,
        "supported_code_recall": all(
            value is not None and value >= 0.50 for value in supported_recalls
        ),
        "usage_detail_schema": ledger["usage_detail_columns_present"],
    }
    return {
        "all_passed": all(checks.values()),
        "checks": checks,
        "minimum_supported_code_recall": min(supported_recalls)
        if supported_recalls
        else None,
    }


def write_luna_batch32_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write and verify the local Plan #294 bundle."""

    verify_luna_batch32_package(package)
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"Plan #294 output already exists: {root}")
    payload = _json_bytes(package)
    manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_luna_batch32_control_bundle",
        "files": {"control.json": _sha256_bytes(payload)},
    }
    root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{root.name}.", dir=root.parent))
    try:
        (temporary / "control.json").write_bytes(payload)
        (temporary / "bundle_manifest.json").write_bytes(_json_bytes(manifest))
        os.replace(temporary, root)
    except Exception:
        for path in temporary.glob("*"):
            path.unlink(missing_ok=True)
        temporary.rmdir()
        raise
    return verify_luna_batch32_bundle(root)


def verify_luna_batch32_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """Verify local file integrity and semantic package invariants."""

    root = Path(bundle_dir)
    manifest = _read_json_object(root / "bundle_manifest.json")
    if {path.name for path in root.iterdir()} != {
        "control.json",
        "bundle_manifest.json",
    }:
        raise ValueError("Plan #294 bundle file set mismatch")
    if _sha256_file(root / "control.json") != manifest["files"]["control.json"]:
        raise ValueError("Plan #294 control hash mismatch")
    package = _read_json_object(root / "control.json")
    verify_luna_batch32_package(package)
    return {
        "status": "ok",
        "all_gates_passed": package["gates"]["all_passed"],
        "reasoning_detail_complete": package["reasoning_accounting"][
            "detail_complete"
        ],
        "control_sha256": manifest["files"]["control.json"],
    }


def verify_luna_batch32_package(package: dict[str, Any]) -> None:
    """Fail closed on internal topology, accounting, and claim-boundary drift."""

    expected_contract = {
        "model_request": MODEL_REQUEST,
        "expected_execution_model": EXPECTED_EXECUTION_MODEL,
        "reasoning_control": "omitted_to_match_plan289",
        "trace_id": TRACE_ID,
        "temperature": 0.0,
        "max_tokens": MAX_TOKENS,
        "max_retries": MAX_RETRIES,
        "max_budget_usd": MAX_BUDGET_USD,
        "batch_size": BATCH_SIZE,
        "batch_sizes": list(EXPECTED_BATCH_SIZES),
        "selected_unit_count": EXPECTED_SELECTED_UNIT_COUNT,
        "codebook_sha256": EXPECTED_CODEBOOK_SHA256,
        "system_analysis_sha256": EXPECTED_SYSTEM_ANALYSIS_SHA256,
    }
    if (
        package.get("schema_version") != 1
        or package.get("status") != "complete"
        or package.get("contract") != expected_contract
    ):
        raise ValueError("Plan #294 package contract drift")
    decisions = package.get("decisions", [])
    if len(decisions) != EXPECTED_SELECTED_UNIT_COUNT or len(
        {row["unit_id"] for row in decisions}
    ) != EXPECTED_SELECTED_UNIT_COUNT:
        raise ValueError("Plan #294 decision topology drift")
    if package["ledger"]["logical_call_count"] != 6:
        raise ValueError("Plan #294 call topology drift")
    if package["baseline_accounting"]["cost_usd"] != EXPECTED_BASELINE_COST_USD:
        raise ValueError("Plan #294 baseline cost drift")
    reasoning = package["reasoning_accounting"]
    if reasoning["detail_complete"]:
        if (
            not isinstance(reasoning["reasoning_tokens"], int)
            or reasoning["reasoning_tokens"] < 0
            or reasoning["non_reasoning_completion_tokens"]
            != package["ledger"].get("completion_tokens", 1)
            - reasoning["reasoning_tokens"]
        ):
            raise ValueError("Plan #294 complete reasoning accounting drift")
    elif any(
        reasoning[key] is not None
        for key in (
            "reasoning_tokens",
            "non_reasoning_completion_tokens",
            "reasoning_share_of_completion",
        )
    ):
        raise ValueError("Plan #294 incomplete reasoning detail was inferred")
    if reasoning["visible_response_tokenizer"] != "o200k_base":
        raise ValueError("Plan #294 visible-response tokenizer drift")
    if package["claim_boundary"] != {
        "human_outcomes_opened": False,
        "coding_validity": False,
        "expert_parity": False,
        "default_change": False,
        "full_corpus_authorized": False,
        "superiority": False,
        "sota": False,
    }:
        raise ValueError("Plan #294 claim boundary drift")


async def _run_batches(
    *,
    batches: Sequence[Sequence[PrimaryCodingUnit]],
    codebook: Codebook,
    checkpoint_path: Path,
) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    checkpoint = _load_checkpoint(checkpoint_path)
    valid_code_ids = {code.id for code in codebook.codes}
    decisions: dict[str, tuple[str, ...]] = {}
    prompt_hashes: dict[str, str] = {}
    for index, batch in enumerate(batches, start=1):
        batch_id = f"batch32-{index:03d}"
        prompt = build_thematic_coverage_prompt(batch, codebook=codebook)
        prompt_hash = _sha256_text(prompt)
        prompt_hashes[batch_id] = prompt_hash
        saved = checkpoint["batches"].get(batch_id)
        if saved is None:
            parsed, meta = await acall_llm_structured(
                MODEL_REQUEST,
                [
                    {
                        "role": "system",
                        "content": (
                            "You are an expert at extracting structured information "
                            "from text. Return your response as valid JSON that matches "
                            "the provided schema."
                        ),
                    },
                    {"role": "user", "content": prompt},
                ],
                model_justification=(
                    "GPT-5.6 Luna is the preregistered control route for the "
                    "XAI-fungi batch-32 experiment."
                ),
                response_model=ThematicCoverageBatchResponse,
                num_retries=MAX_RETRIES,
                task=TASK,
                trace_id=TRACE_ID,
                max_budget=MAX_BUDGET_USD,
                temperature=0.0,
                max_tokens=MAX_TOKENS,
            )
            execution_model = meta.execution_model or meta.resolved_model or meta.model
            if execution_model != EXPECTED_EXECUTION_MODEL:
                raise ValueError(f"Plan #294 execution route drift: {execution_model}")
            validated = _validate_batch_response(
                ThematicCoverageBatchResponse.model_validate(parsed),
                batch=batch,
                valid_code_ids=valid_code_ids,
            )
            saved = {
                "prompt_sha256": prompt_hash,
                "execution_model": execution_model,
                "decisions": [
                    {"unit_id": row.unit_id, "code_ids": list(row.code_ids)}
                    for row in validated
                ],
            }
            checkpoint["batches"][batch_id] = saved
            _write_checkpoint(checkpoint_path, checkpoint)
        if (
            saved["prompt_sha256"] != prompt_hash
            or saved["execution_model"] != EXPECTED_EXECUTION_MODEL
            or [row["unit_id"] for row in saved["decisions"]]
            != [unit.unit_id for unit in batch]
        ):
            raise ValueError(f"Plan #294 checkpoint drift: {batch_id}")
        for row in saved["decisions"]:
            code_ids = tuple(str(value) for value in row["code_ids"])
            if len(code_ids) != len(set(code_ids)) or not set(code_ids) <= valid_code_ids:
                raise ValueError(f"Plan #294 checkpoint code drift: {batch_id}")
            if row["unit_id"] in decisions:
                raise ValueError(f"Plan #294 duplicate decision: {row['unit_id']}")
            decisions[str(row["unit_id"])] = code_ids
    return decisions, prompt_hashes


def _batches(
    units: Sequence[PrimaryCodingUnit],
    size: int,
) -> list[list[PrimaryCodingUnit]]:
    return [list(units[start : start + size]) for start in range(0, len(units), size)]


def _load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "schema_version": 1,
            "package_type": "qualitative_coding.xai_fungi_luna_batch32_checkpoint",
            "trace_id": TRACE_ID,
            "batches": {},
        }
    payload = _read_json_object(path)
    if {
        key: payload.get(key)
        for key in ("schema_version", "package_type", "trace_id")
    } != {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_luna_batch32_checkpoint",
        "trace_id": TRACE_ID,
    }:
        raise ValueError("Plan #294 checkpoint contract drift")
    return payload


def _write_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(_json_bytes(payload))
    os.replace(temporary, path)


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON object {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")


def _sha256_jsonable(value: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_file(path: Path) -> str:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"Could not hash {path}: {exc}") from exc


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()
