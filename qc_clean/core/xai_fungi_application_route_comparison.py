"""Frozen-subset application-route comparison for XAI-FUNGI Plan #293."""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from llm_client import acall_llm_structured

from qc_clean.core.thematic_coverage import (
    PrimaryCodingUnit,
    _codebook_sha256,
    _validate_batch_response,
    build_thematic_coverage_prompt,
)
from qc_clean.core.xai_fungi_transfer_execution import (
    DEFAULT_OBSERVABILITY_DB,
    load_xai_fungi_execution_inputs,
)
from qc_clean.schemas.analysis_schemas import ThematicCoverageBatchResponse
from qc_clean.schemas.domain import Codebook


MODEL_REQUEST = "deepseek-v4-flash"
EXPECTED_EXECUTION_MODEL = "openrouter/deepseek/deepseek-v4-flash"
REASONING_EFFORT = "none"
ROUTE24_TRACE_ID = "qualitative_coding/xai-fungi-route-plan293-v1-b24"
BATCH32_TRACE_ID = "qualitative_coding/xai-fungi-route-plan293-v1-b32"
TASK = "qualitative_coding.xai_fungi.route_comparison.application"
MAX_BUDGET_USD = 0.25
MAX_RETRIES = 2
MAX_TOKENS = 6_000
SELECTED_ORIGINAL_BATCHES = (1, 18, 23, 48, 49, 62, 75, 95)
EXPECTED_SELECTED_UNIT_COUNT = 185
EXPECTED_CODEBOOK_SHA256 = (
    "a5c2e80ef75aed9990fc61de9e66175b51c0c88f48bcf9e9289eeffd946a60be"
)
EXPECTED_SYSTEM_ANALYSIS_SHA256 = (
    "690e72d712da6ba2d852a37e050acd2beb4ac35cf53e0ee6f0baf54c8225b7f9"
)


def load_frozen_comparison_inputs(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    system_bundle_dir: Path | str,
) -> tuple[list[PrimaryCodingUnit], Codebook, dict[str, tuple[str, ...]], dict[str, str]]:
    """Load and verify the exact Plan #289 source, codebook, and reference decisions."""

    system_path = Path(system_bundle_dir) / "system_analysis.json"
    if _sha256_file(system_path) != EXPECTED_SYSTEM_ANALYSIS_SHA256:
        raise ValueError("Plan #293 baseline system-analysis hash drift")
    system = _read_json_object(system_path)
    inputs = load_xai_fungi_execution_inputs(source_bundle_dir, preflight_dir)
    codebook = Codebook.model_validate(system["codebook"])
    if _codebook_sha256(codebook) != EXPECTED_CODEBOOK_SHA256:
        raise ValueError("Plan #293 frozen codebook hash drift")
    baseline = {
        str(row["unit_id"]): tuple(str(value) for value in row["code_ids"])
        for row in system["decisions"]
    }
    if len(baseline) != len(inputs.units):
        raise ValueError("Plan #293 baseline decision cardinality drift")
    prompt_hashes = {
        str(key): str(value)
        for key, value in system["runner_report"]["batch_prompt_hashes"].items()
    }
    selected_batches = _selected_route24_batches(inputs.units)
    for batch_id, batch in selected_batches:
        actual = _sha256_text(build_thematic_coverage_prompt(batch, codebook=codebook))
        expected = prompt_hashes[batch_id]
        if actual != expected:
            raise ValueError(f"Plan #293 frozen prompt hash drift: {batch_id}")
    selected_units = [unit for _, batch in selected_batches for unit in batch]
    if len(selected_units) != EXPECTED_SELECTED_UNIT_COUNT:
        raise ValueError("Plan #293 selected-unit cardinality drift")
    if len({unit.unit_id for unit in selected_units}) != len(selected_units):
        raise ValueError("Plan #293 selected units are duplicated")
    return selected_units, codebook, baseline, prompt_hashes


async def run_xai_fungi_application_route_comparison(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    system_bundle_dir: Path | str,
    checkpoint_file: Path | str,
    *,
    observability_db: Path | str = DEFAULT_OBSERVABILITY_DB,
) -> dict[str, Any]:
    """Run/resume route-24 and conditionally run the same units at batch 32."""

    selected_units, codebook, baseline, original_prompt_hashes = (
        load_frozen_comparison_inputs(
            source_bundle_dir,
            preflight_dir,
            system_bundle_dir,
        )
    )
    route24_batches = _selected_route24_batches(selected_units, already_selected=True)
    checkpoint_path = Path(checkpoint_file)
    route24_decisions, route24_prompts = await _run_condition(
        condition="route24",
        trace_id=ROUTE24_TRACE_ID,
        batches=route24_batches,
        codebook=codebook,
        checkpoint_path=checkpoint_path,
    )
    route24_ledger = read_route_ledger(
        observability_db,
        trace_id=ROUTE24_TRACE_ID,
        expected_calls=len(route24_batches),
    )
    route24_metrics = score_route_decisions(
        unit_ids=[unit.unit_id for unit in selected_units],
        code_ids=[code.id for code in codebook.codes],
        baseline=baseline,
        candidate=route24_decisions,
    )
    route24_gates = evaluate_route_gates(
        metrics=route24_metrics,
        ledger=route24_ledger,
        expected_unit_count=EXPECTED_SELECTED_UNIT_COUNT,
    )

    batch32_result: dict[str, Any] | None = None
    if route24_gates["all_passed"]:
        batch32_batches = [
            (f"batch32-{index + 1:03d}", batch)
            for index, batch in enumerate(_batches(selected_units, 32))
        ]
        batch32_decisions, batch32_prompts = await _run_condition(
            condition="batch32",
            trace_id=BATCH32_TRACE_ID,
            batches=batch32_batches,
            codebook=codebook,
            checkpoint_path=checkpoint_path,
        )
        batch32_ledger = read_route_ledger(
            observability_db,
            trace_id=BATCH32_TRACE_ID,
            expected_calls=len(batch32_batches),
        )
        batch32_metrics = score_route_decisions(
            unit_ids=[unit.unit_id for unit in selected_units],
            code_ids=[code.id for code in codebook.codes],
            baseline=baseline,
            candidate=batch32_decisions,
        )
        batch32_gates = evaluate_route_gates(
            metrics=batch32_metrics,
            ledger=batch32_ledger,
            expected_unit_count=EXPECTED_SELECTED_UNIT_COUNT,
        )
        batch32_result = {
            "trace_id": BATCH32_TRACE_ID,
            "batch_size": 32,
            "batch_count": len(batch32_batches),
            "prompt_hashes": batch32_prompts,
            "decisions": _decision_rows(batch32_decisions),
            "metrics": batch32_metrics,
            "ledger": batch32_ledger,
            "gates": batch32_gates,
            "relative_to_route24": {
                "observed_cost_ratio": _safe_ratio(
                    batch32_ledger["cost_usd"],
                    route24_ledger["cost_usd"],
                ),
                "prompt_token_ratio": _safe_ratio(
                    batch32_ledger["prompt_tokens"],
                    route24_ledger["prompt_tokens"],
                ),
                "completion_token_ratio": _safe_ratio(
                    batch32_ledger["completion_tokens"],
                    route24_ledger["completion_tokens"],
                ),
            },
        }

    package = {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_application_route_comparison",
        "status": "complete",
        "contract": {
            "model_request": MODEL_REQUEST,
            "expected_execution_model": EXPECTED_EXECUTION_MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "temperature": 0.0,
            "max_tokens": MAX_TOKENS,
            "max_retries": MAX_RETRIES,
            "max_budget_usd_per_condition": MAX_BUDGET_USD,
            "selected_original_batches": list(SELECTED_ORIGINAL_BATCHES),
            "selected_unit_count": EXPECTED_SELECTED_UNIT_COUNT,
            "codebook_sha256": EXPECTED_CODEBOOK_SHA256,
            "system_analysis_sha256": EXPECTED_SYSTEM_ANALYSIS_SHA256,
        },
        "selected_unit_set_sha256": _sha256_jsonable(
            [unit.unit_id for unit in selected_units]
        ),
        "original_prompt_hashes": {
            batch_id: original_prompt_hashes[batch_id]
            for batch_id, _ in route24_batches
        },
        "route24": {
            "trace_id": ROUTE24_TRACE_ID,
            "batch_size": 24,
            "batch_count": len(route24_batches),
            "prompt_hashes": route24_prompts,
            "decisions": _decision_rows(route24_decisions),
            "metrics": route24_metrics,
            "ledger": route24_ledger,
            "gates": route24_gates,
        },
        "batch32": batch32_result,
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
    verify_route_comparison_package(package)
    return package


def score_route_decisions(
    *,
    unit_ids: Sequence[str],
    code_ids: Sequence[str],
    baseline: dict[str, tuple[str, ...]],
    candidate: dict[str, tuple[str, ...]],
) -> dict[str, Any]:
    """Compute exact reference-fidelity metrics without treating the reference as gold."""

    expected_units = set(unit_ids)
    if set(candidate) != expected_units:
        raise ValueError("Plan #293 candidate decision coverage mismatch")
    if not expected_units <= set(baseline):
        raise ValueError("Plan #293 baseline does not cover selected units")
    valid_codes = set(code_ids)
    for unit_id in unit_ids:
        if not set(candidate[unit_id]) <= valid_codes:
            raise ValueError(f"Plan #293 candidate used an unknown code: {unit_id}")

    exact = 0
    coded_agreement = 0
    true_positive = false_positive = false_negative = true_negative = 0
    per_code: dict[str, dict[str, int | float | None]] = {}
    for code_id in code_ids:
        tp = fp = fn = tn = 0
        for unit_id in unit_ids:
            reference_positive = code_id in baseline[unit_id]
            candidate_positive = code_id in candidate[unit_id]
            if reference_positive and candidate_positive:
                tp += 1
            elif candidate_positive:
                fp += 1
            elif reference_positive:
                fn += 1
            else:
                tn += 1
        per_code[code_id] = {
            "reference_positive": tp + fn,
            "candidate_positive": tp + fp,
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "true_negative": tn,
            "recall": tp / (tp + fn) if tp + fn else None,
        }
        true_positive += tp
        false_positive += fp
        false_negative += fn
        true_negative += tn

    for unit_id in unit_ids:
        reference = set(baseline[unit_id])
        observed = set(candidate[unit_id])
        exact += reference == observed
        coded_agreement += bool(reference) == bool(observed)
    denominator = 2 * true_positive + false_positive + false_negative
    reference_applications = sum(len(baseline[unit_id]) for unit_id in unit_ids)
    candidate_applications = sum(len(candidate[unit_id]) for unit_id in unit_ids)
    return {
        "unit_count": len(unit_ids),
        "code_count": len(code_ids),
        "exact_code_set_agreement": exact / len(unit_ids),
        "coded_no_code_agreement": coded_agreement / len(unit_ids),
        "micro_f1": 2 * true_positive / denominator if denominator else 1.0,
        "true_positive": true_positive,
        "false_positive": false_positive,
        "false_negative": false_negative,
        "true_negative": true_negative,
        "reference_application_count": reference_applications,
        "candidate_application_count": candidate_applications,
        "application_count_ratio": _safe_ratio(
            candidate_applications,
            reference_applications,
        ),
        "per_code": per_code,
    }


def evaluate_route_gates(
    *,
    metrics: dict[str, Any],
    ledger: dict[str, Any],
    expected_unit_count: int,
) -> dict[str, Any]:
    """Apply the pre-registered conjunctive route-interchangeability gates."""

    supported_recalls = [
        row["recall"]
        for row in metrics["per_code"].values()
        if row["reference_positive"] >= 5
    ]
    projected_cost = ledger["cost_usd"] * 95 / ledger["logical_call_count"]
    gates = {
        "complete_coverage": metrics["unit_count"] == expected_unit_count,
        "execution_route": ledger["execution_models"] == [EXPECTED_EXECUTION_MODEL],
        "coded_no_code_agreement": metrics["coded_no_code_agreement"] >= 0.85,
        "micro_f1": metrics["micro_f1"] >= 0.80,
        "exact_code_set_agreement": metrics["exact_code_set_agreement"] >= 0.65,
        "application_count_ratio": 0.70
        <= metrics["application_count_ratio"]
        <= 1.30,
        "supported_code_recall": all(value is not None and value >= 0.50 for value in supported_recalls),
        "observed_cost": ledger["cost_usd"] <= 0.05,
        "projected_full_application_cost": projected_cost <= 0.50,
        "usage_detail_schema": ledger["usage_detail_columns_present"],
    }
    return {
        "all_passed": all(gates.values()),
        "checks": gates,
        "projected_95_call_cost_usd": projected_cost,
        "minimum_supported_code_recall": min(supported_recalls) if supported_recalls else None,
    }


def read_route_ledger(
    observability_db: Path | str,
    *,
    trace_id: str,
    expected_calls: int,
) -> dict[str, Any]:
    """Read exact condition accounting, including optional reasoning-token detail."""

    connection = sqlite3.connect(str(observability_db))
    connection.row_factory = sqlite3.Row
    try:
        columns = {
            str(row[1])
            for row in connection.execute("PRAGMA table_info(llm_calls)").fetchall()
        }
        detail_columns = {
            "reasoning_tokens",
            "cached_tokens",
            "cache_creation_tokens",
            "usage_details",
        }
        if not detail_columns <= columns:
            raise ValueError("Plan #293 observability database lacks usage-detail columns")
        rows = connection.execute(
            """
            SELECT model, prompt_tokens, completion_tokens, total_tokens,
                   reasoning_tokens, cached_tokens, cache_creation_tokens,
                   cost, marginal_cost, latency_s, error, logical_call_id
            FROM llm_calls
            WHERE trace_id = ?
            ORDER BY id
            """,
            (trace_id,),
        ).fetchall()
    finally:
        connection.close()
    successful = [row for row in rows if not row["error"]]
    logical_ids = {
        str(row["logical_call_id"]) for row in successful if row["logical_call_id"]
    }
    if len(rows) != expected_calls or len(successful) != expected_calls:
        raise ValueError(
            f"Plan #293 trace is incomplete: rows={len(rows)}, "
            f"successful={len(successful)}, expected={expected_calls}"
        )
    if len(logical_ids) != expected_calls:
        raise ValueError("Plan #293 trace lacks unique logical call IDs")

    reasoning_values = [
        int(row["reasoning_tokens"])
        for row in successful
        if row["reasoning_tokens"] is not None
    ]
    return {
        "physical_call_count": len(rows),
        "logical_call_count": len(logical_ids),
        "execution_models": sorted({str(row["model"]) for row in successful}),
        "prompt_tokens": sum(int(row["prompt_tokens"] or 0) for row in rows),
        "completion_tokens": sum(int(row["completion_tokens"] or 0) for row in rows),
        "total_tokens": sum(int(row["total_tokens"] or 0) for row in rows),
        "reasoning_tokens": sum(reasoning_values) if reasoning_values else None,
        "reasoning_detail_call_count": len(reasoning_values),
        "cached_tokens": sum(int(row["cached_tokens"] or 0) for row in rows),
        "cache_creation_tokens": sum(
            int(row["cache_creation_tokens"] or 0) for row in rows
        ),
        "cost_usd": sum(
            float(
                row["marginal_cost"]
                if row["marginal_cost"] is not None
                else row["cost"] or 0
            )
            for row in rows
        ),
        "latency_seconds": sum(float(row["latency_s"] or 0) for row in rows),
        "usage_detail_columns_present": True,
    }


def write_route_comparison_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write the local comparison plus its content hash."""

    verify_route_comparison_package(package)
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"Plan #293 output already exists: {root}")
    payload = _json_bytes(package)
    manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_application_route_comparison_bundle",
        "files": {"comparison.json": _sha256_bytes(payload)},
    }
    root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{root.name}.", dir=root.parent))
    try:
        (temporary / "comparison.json").write_bytes(payload)
        (temporary / "bundle_manifest.json").write_bytes(_json_bytes(manifest))
        os.replace(temporary, root)
    except Exception:
        for path in temporary.glob("*"):
            path.unlink(missing_ok=True)
        temporary.rmdir()
        raise
    return verify_route_comparison_bundle(root)


def verify_route_comparison_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """Verify the local two-file bundle and semantic package invariants."""

    root = Path(bundle_dir)
    manifest = _read_json_object(root / "bundle_manifest.json")
    if set(path.name for path in root.iterdir()) != {
        "comparison.json",
        "bundle_manifest.json",
    }:
        raise ValueError("Plan #293 bundle file set mismatch")
    if _sha256_file(root / "comparison.json") != manifest["files"]["comparison.json"]:
        raise ValueError("Plan #293 comparison hash mismatch")
    package = _read_json_object(root / "comparison.json")
    verify_route_comparison_package(package)
    return {
        "status": "ok",
        "route24_passed": package["route24"]["gates"]["all_passed"],
        "batch32_ran": package["batch32"] is not None,
        "batch32_passed": (
            package["batch32"]["gates"]["all_passed"]
            if package["batch32"] is not None
            else None
        ),
        "comparison_sha256": manifest["files"]["comparison.json"],
    }


def verify_route_comparison_package(package: dict[str, Any]) -> None:
    """Fail closed on internal route-comparison drift without source text."""

    if package.get("schema_version") != 1 or package.get("status") != "complete":
        raise ValueError("Plan #293 package status/schema drift")
    contract = package.get("contract", {})
    expected = {
        "model_request": MODEL_REQUEST,
        "expected_execution_model": EXPECTED_EXECUTION_MODEL,
        "reasoning_effort": REASONING_EFFORT,
        "temperature": 0.0,
        "max_tokens": MAX_TOKENS,
        "max_retries": MAX_RETRIES,
        "max_budget_usd_per_condition": MAX_BUDGET_USD,
        "selected_original_batches": list(SELECTED_ORIGINAL_BATCHES),
        "selected_unit_count": EXPECTED_SELECTED_UNIT_COUNT,
        "codebook_sha256": EXPECTED_CODEBOOK_SHA256,
        "system_analysis_sha256": EXPECTED_SYSTEM_ANALYSIS_SHA256,
    }
    if contract != expected:
        raise ValueError("Plan #293 package contract drift")
    route24 = package["route24"]
    if (
        route24["trace_id"] != ROUTE24_TRACE_ID
        or route24["batch_size"] != 24
        or route24["batch_count"] != len(SELECTED_ORIGINAL_BATCHES)
        or len(route24["decisions"]) != EXPECTED_SELECTED_UNIT_COUNT
    ):
        raise ValueError("Plan #293 route-24 topology drift")
    if len({row["unit_id"] for row in route24["decisions"]}) != len(
        route24["decisions"]
    ):
        raise ValueError("Plan #293 route-24 decisions are duplicated")
    batch32 = package["batch32"]
    if batch32 is not None:
        if not route24["gates"]["all_passed"]:
            raise ValueError("Plan #293 batch 32 ran before route-24 passed")
        if (
            batch32["trace_id"] != BATCH32_TRACE_ID
            or batch32["batch_size"] != 32
            or batch32["batch_count"] != 6
            or len(batch32["decisions"]) != EXPECTED_SELECTED_UNIT_COUNT
        ):
            raise ValueError("Plan #293 batch-32 topology drift")
    if package["claim_boundary"] != {
        "human_outcomes_opened": False,
        "behavioral_reference_is_ground_truth": False,
        "coding_validity": False,
        "expert_parity": False,
        "default_change": False,
        "full_corpus_authorized": False,
        "superiority": False,
        "sota": False,
    }:
        raise ValueError("Plan #293 claim boundary drift")


async def _run_condition(
    *,
    condition: str,
    trace_id: str,
    batches: Sequence[tuple[str, Sequence[PrimaryCodingUnit]]],
    codebook: Codebook,
    checkpoint_path: Path,
) -> tuple[dict[str, tuple[str, ...]], dict[str, str]]:
    checkpoint = _load_checkpoint(checkpoint_path)
    valid_code_ids = {code.id for code in codebook.codes}
    decisions: dict[str, tuple[str, ...]] = {}
    prompt_hashes: dict[str, str] = {}
    for batch_id, batch in batches:
        prompt = build_thematic_coverage_prompt(batch, codebook=codebook)
        prompt_hash = _sha256_text(prompt)
        prompt_hashes[batch_id] = prompt_hash
        key = f"{condition}/{batch_id}"
        saved = checkpoint["batches"].get(key)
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
                    "The selected model is an explicit comparison condition "
                    "in the XAI-fungi application-route experiment."
                ),
                response_model=ThematicCoverageBatchResponse,
                num_retries=MAX_RETRIES,
                task=TASK,
                trace_id=trace_id,
                max_budget=MAX_BUDGET_USD,
                temperature=0.0,
                max_tokens=MAX_TOKENS,
                reasoning_effort=REASONING_EFFORT,
            )
            execution_model = meta.execution_model or meta.resolved_model or meta.model
            if execution_model != EXPECTED_EXECUTION_MODEL:
                raise ValueError(f"Plan #293 execution route drift: {execution_model}")
            response = ThematicCoverageBatchResponse.model_validate(parsed)
            validated = _validate_batch_response(
                response,
                batch=batch,
                valid_code_ids=valid_code_ids,
            )
            saved = {
                "trace_id": trace_id,
                "prompt_sha256": prompt_hash,
                "execution_model": execution_model,
                "decisions": [
                    {"unit_id": row.unit_id, "code_ids": list(row.code_ids)}
                    for row in validated
                ],
            }
            checkpoint["batches"][key] = saved
            _write_checkpoint(checkpoint_path, checkpoint)
        if (
            saved["trace_id"] != trace_id
            or saved["prompt_sha256"] != prompt_hash
            or saved["execution_model"] != EXPECTED_EXECUTION_MODEL
        ):
            raise ValueError(f"Plan #293 checkpoint drift: {key}")
        saved_rows = saved["decisions"]
        if [row["unit_id"] for row in saved_rows] != [unit.unit_id for unit in batch]:
            raise ValueError(f"Plan #293 checkpoint decision order drift: {key}")
        for row in saved_rows:
            code_ids = tuple(str(value) for value in row["code_ids"])
            if len(code_ids) != len(set(code_ids)) or not set(code_ids) <= valid_code_ids:
                raise ValueError(f"Plan #293 checkpoint code drift: {key}")
            if row["unit_id"] in decisions:
                raise ValueError(f"Plan #293 duplicate condition decision: {row['unit_id']}")
            decisions[str(row["unit_id"])] = code_ids
    return decisions, prompt_hashes


def _selected_route24_batches(
    units: Sequence[PrimaryCodingUnit],
    *,
    already_selected: bool = False,
) -> list[tuple[str, list[PrimaryCodingUnit]]]:
    if already_selected:
        sizes = [24] * 7 + [17]
        result: list[tuple[str, list[PrimaryCodingUnit]]] = []
        offset = 0
        for batch_number, size in zip(SELECTED_ORIGINAL_BATCHES, sizes, strict=True):
            result.append(
                (
                    f"batch-{batch_number:03d}",
                    list(units[offset : offset + size]),
                )
            )
            offset += size
        if offset != len(units):
            raise ValueError("Plan #293 preselected route-24 topology drift")
        return result
    result = []
    for batch_number in SELECTED_ORIGINAL_BATCHES:
        start = (batch_number - 1) * 24
        result.append(
            (f"batch-{batch_number:03d}", list(units[start : start + 24]))
        )
    return result


def _batches(
    units: Sequence[PrimaryCodingUnit],
    size: int,
) -> list[list[PrimaryCodingUnit]]:
    return [list(units[start : start + size]) for start in range(0, len(units), size)]


def _decision_rows(decisions: dict[str, tuple[str, ...]]) -> list[dict[str, Any]]:
    return [
        {"unit_id": unit_id, "code_ids": list(code_ids)}
        for unit_id, code_ids in decisions.items()
    ]


def _load_checkpoint(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {
            "schema_version": 1,
            "package_type": "qualitative_coding.xai_fungi_route_comparison_checkpoint",
            "model_request": MODEL_REQUEST,
            "reasoning_effort": REASONING_EFFORT,
            "batches": {},
        }
    payload = _read_json_object(path)
    if {
        "schema_version": payload.get("schema_version"),
        "package_type": payload.get("package_type"),
        "model_request": payload.get("model_request"),
        "reasoning_effort": payload.get("reasoning_effort"),
    } != {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_route_comparison_checkpoint",
        "model_request": MODEL_REQUEST,
        "reasoning_effort": REASONING_EFFORT,
    }:
        raise ValueError("Plan #293 checkpoint contract drift")
    if not isinstance(payload.get("batches"), dict):
        raise ValueError("Plan #293 checkpoint batches are invalid")
    return payload


def _write_checkpoint(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(_json_bytes(payload))
    os.replace(temporary, path)


def _safe_ratio(numerator: float | int, denominator: float | int) -> float:
    if denominator == 0:
        return math.inf if numerator else 1.0
    return numerator / denominator


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON object {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return payload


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
