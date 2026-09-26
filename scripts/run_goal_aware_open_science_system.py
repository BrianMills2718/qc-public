#!/usr/bin/env python3
"""Run the frozen source-only Plan #339 system condition."""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sqlite3
import sys
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.goal_aware_evaluation import (
    GoalAwareEvaluationProtocol,
    canonical_sha256,
    validate_source_only_preflight,
)
from qc_clean.core.pipeline.pipeline_engine import PipelineContext
from qc_clean.core.pipeline.pipeline_factory import create_pipeline
from qc_clean.schemas.domain import PipelineStatus, ProjectState


MODELS_URL = "https://openrouter.ai/api/v1/models"
CREDITS_URL = "https://openrouter.ai/api/v1/credits"


async def run(root: Path, *, observability_db: Path) -> dict:
    protocol = GoalAwareEvaluationProtocol.model_validate_json(
        (root / "protocol.json").read_text(encoding="utf-8")
    )
    source_path = root / "source_state_goal_configured.json"
    state = ProjectState.model_validate_json(source_path.read_text(encoding="utf-8"))
    if canonical_sha256(state) != protocol.source_project_state_sha256:
        raise ValueError("Configured source state hash does not match frozen protocol")
    validate_source_only_preflight(
        state, analytic_goal_sha256=protocol.analytic_goal_sha256
    )
    if (root / "system_state.json").exists():
        raise FileExistsError("Frozen system state already exists")

    route = _certify_route(protocol.system_run)
    _write_json(root / "system_route_readiness.json", route)

    runtime = root / "runtime"
    runtime.mkdir(exist_ok=True)

    async def save_callback(updated: ProjectState) -> None:
        _write_json(runtime / "latest_completed_stage_state.json", updated.model_dump(mode="json"))

    pipeline = create_pipeline(
        methodology=state.config.methodology.value,
        on_stage_complete=save_callback,
        enable_human_review=False,
        enable_abductive_synthesis=False,
    )
    context = PipelineContext(
        model_name=protocol.system_run.model_request,
        model_justification=protocol.system_run.model_justification,
        reasoning_effort=protocol.system_run.reasoning_effort,
        trace_id=protocol.system_run.trace_id,
        task_prefix="qualitative_coding.plan339",
        max_budget=protocol.system_run.max_budget_usd,
        budget_reservation=0.02,
        llm_max_retries=protocol.system_run.max_retries,
        llm_timeout_seconds=protocol.system_run.timeout_seconds,
        llm_max_output_tokens=protocol.system_run.max_output_tokens,
        require_native_json_schema=True,
        exhaustive_coding=True,
        exhaustive_checkpoint_file=str(runtime / "thematic_coverage.json"),
        thematic_discovery_strategy="partitioned_qca_consolidation",
        thematic_discovery_max_chars=protocol.system_discovery_max_source_chars,
        thematic_application_batch_size=protocol.system_application_batch_size,
        thematic_discovery_max_structural_repairs=(
            protocol.system_run.max_structural_repairs
        ),
    )
    try:
        result = await pipeline.run(state, context)
    except Exception:
        _write_json(runtime / "failed_state.json", state.model_dump(mode="json"))
        usage = _observed_usage(protocol.system_run.trace_id, observability_db)
        if usage is not None:
            _write_json(runtime / "observed_usage.json", usage)
        raise
    if result.pipeline_status != PipelineStatus.COMPLETED:
        raise RuntimeError("System pipeline did not reach completed status")
    if (
        result.last_run_analytic_goal is None
        or result.last_run_analytic_goal.goal_sha256 != protocol.analytic_goal_sha256
    ):
        raise RuntimeError("Completed system state lost the frozen analytic goal")
    state_payload = result.model_dump(mode="json")
    state_sha = canonical_sha256(state_payload)
    usage = _observed_usage(protocol.system_run.trace_id, observability_db)
    if usage is None:
        raise RuntimeError("Completed system run has no observability record")
    manifest = {
        "schema_version": 1,
        "protocol_sha256": canonical_sha256(protocol),
        "system_state_sha256": state_sha,
        "analytic_goal_sha256": protocol.analytic_goal_sha256,
        "trace_id": protocol.system_run.trace_id,
        "document_count": len(result.corpus.documents),
        "segment_count": len(result.segments),
        "code_count": len(result.codebook.codes),
        "application_count": len(result.code_applications),
        "claim_count": len(result.claims),
        "observed_usage": usage,
        "human_package_opened_by_runner": False,
    }
    _write_json(root / "system_state.json", state_payload)
    _write_json(root / "system_run_manifest.json", manifest)
    return manifest


def _certify_route(contract) -> dict:
    """Verify the frozen provider boundary before any pipeline call."""
    if contract.provider != "openrouter":
        raise ValueError(f"Unsupported evaluation provider: {contract.provider}")
    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ValueError("OPENROUTER_API_KEY is missing")
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    with httpx.Client(timeout=30, trust_env=False) as client:
        models_response = client.get(MODELS_URL, headers=headers)
        models_response.raise_for_status()
        credits_response = client.get(CREDITS_URL, headers=headers)
        credits_response.raise_for_status()
    route_id = contract.model_request.removeprefix("openrouter/")
    row = next(
        (item for item in models_response.json().get("data", []) if item.get("id") == route_id),
        None,
    )
    if row is None:
        raise ValueError(f"OpenRouter route is unavailable: {route_id}")
    parameters = set(row.get("supported_parameters") or [])
    if "response_format" not in parameters or "max_tokens" not in parameters:
        raise ValueError("OpenRouter route lacks required structured-output parameters")
    credit = credits_response.json().get("data", {})
    available = float(credit["total_credits"]) - float(credit["total_usage"])
    if available < contract.max_budget_usd:
        raise ValueError("Available OpenRouter credit does not cover the frozen trace ceiling")
    return {
        "schema_version": 1,
        "model_request": contract.model_request,
        "provider": "openrouter",
        "route_present": True,
        "native_response_format_declared": True,
        "max_tokens_declared": True,
        "context_length": row.get("context_length"),
        "available_credit_usd": available,
        "required_trace_ceiling_usd": contract.max_budget_usd,
        "ceiling_covered": True,
    }


def _observed_usage(trace_id: str, database: Path) -> dict | None:
    if not database.is_file():
        return None
    with sqlite3.connect(database) as connection:
        row = connection.execute(
            """
            SELECT COUNT(*), COALESCE(SUM(prompt_tokens), 0),
                   COALESCE(SUM(completion_tokens), 0),
                   COALESCE(SUM(reasoning_tokens), 0),
                   COALESCE(SUM(cost), 0),
                   COALESCE(SUM(CASE WHEN error IS NULL THEN 0 ELSE 1 END), 0),
                   COALESCE(SUM(retry_count), 0)
            FROM llm_calls WHERE trace_id = ?
            """,
            (trace_id,),
        ).fetchone()
    if row is None or int(row[0]) == 0:
        return None
    return {
        "trace_id": trace_id,
        "call_count": int(row[0]),
        "prompt_tokens": int(row[1]),
        "completion_tokens": int(row[2]),
        "reasoning_tokens": int(row[3]),
        "total_cost_usd": float(row[4]),
        "error_count": int(row[5]),
        "retry_count": int(row[6]),
    }


def _write_json(path: Path, payload: object) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "evaluation_dir",
        type=Path,
        nargs="?",
        default=Path("test_output/plan339/open_science_goal_aware_v8"),
    )
    parser.add_argument(
        "--observability-db",
        type=Path,
        default=Path.home() / "projects" / "data" / "llm_observability.db",
    )
    args = parser.parse_args()
    result = asyncio.run(
        run(args.evaluation_dir.resolve(), observability_db=args.observability_db)
    )
    print(json.dumps(result, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
