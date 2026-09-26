#!/usr/bin/env python3
"""Run the explicitly authorized, two-call Plan #329 canary.

The script is intentionally inert unless ``--execute`` is supplied. It keeps
responses, state, and rendered prompts in ignored ``test_output`` while writing
only a source-safe aggregate receipt for later review.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

import tiktoken

from qc_clean.core.llm.llm_handler import LLMHandler
from qc_clean.core.pipeline.pipeline_engine import (
    PipelineContext,
    SynthesisEntailmentVerifierConfig,
)
from qc_clean.core.pipeline.stages.synthesis import SynthesisStage
from qc_clean.schemas.analysis_schemas import SynthesisEntailmentResponse
from scripts.preflight_opt_in_synthesis_entailment_canary import (
    OUTPUT,
    build_material,
    canonical_json,
)

ROOT = Path(__file__).resolve().parents[1]
DB = Path("/home/brian/projects/data/llm_observability.db")
TRACE_ID = "qualitative_coding/synthesis-entailment/plan329-canary-v1"
MODEL = "gpt-5.6-luna"
SYNTHESIS_BUDGET = 0.025
VERIFIER_BUDGET = 0.015
COMBINED_CEILING = 0.05
SYNTHESIS_OUTPUT_TOKENS = 1500
VERIFIER_OUTPUT_TOKENS = 1200
TIMEOUT_SECONDS = 180
VERIFIER_PROMPT_TOKEN_CEILING = 12000
FROZEN_MATERIAL = {
    "input_sha256": "0b37040de8fc8d51c5b8e518e448af5f720f751ed8408defd7ccbdd60b4db964",
    "phase_context_sha256": "74e600ffefed991bbc3f480172290991750b5e2a23c961d09da19a5b4fb3b507",
    "source_map_sha256": "98c2bd46bdbfc5754a49325473717edb98ab92c06e6fdbcb2b67eb105eda24dc",
    "synthesis_prompt_sha256": "ce27e69221a2641b841a3515a2aa51c636cddce7a446f6c885486ba9abfabe9e",
    "analysis_synthesis_schema_sha256": "7e201d88236b17ceb7f4e78951ac5d5f6799d40623ed996889218c2d451a5bfd",
    "synthesis_entailment_response_schema_sha256": "4928615ebfa2183019fee5257db130356d1973a10ae1570662ed61286f479b84",
}
FROZEN_RUNTIME_FILES = {
    "qc_clean/core/llm/llm_handler.py": "2a7dde85e53cfa78c5c331bc7d9a8f623d774526f5352222ef4b67282d6b1e5f",
    "qc_clean/core/pipeline/pipeline_engine.py": "c9128df19477e9540bd11304a474626c4cb46f34e93aaa5a5c67d12d653206ba",
    "qc_clean/core/pipeline/stages/synthesis.py": "dd167edbe4221e362e64bf64d9cd32e060d9326cb7693487e84b2fa340fe157f",
    "qc_clean/schemas/analysis_schemas.py": "3a9741e27e294dc37064ab8678d537ef4b1965e63f2c90b66ba676f01722330a",
}


def _trace_rows() -> list[dict[str, Any]]:
    connection = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [
            dict(row)
            for row in connection.execute(
                """
                SELECT logical_call_id, model, task, messages, prompt_tokens,
                       completion_tokens, reasoning_tokens, total_tokens, cost,
                       retry_count, error, execution_path
                  FROM llm_calls WHERE trace_id = ? ORDER BY id
                """,
                (TRACE_ID,),
            )
        ]
    finally:
        connection.close()


def _clean_head() -> str:
    if subprocess.run(["git", "diff", "--quiet"], cwd=ROOT).returncode:
        raise ValueError("tracked_worktree_dirty")
    return subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout.strip()


def _attempt_events() -> list[dict[str, Any]]:
    connection = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    connection.row_factory = sqlite3.Row
    try:
        return [
            dict(row)
            for row in connection.execute(
                """SELECT logical_call_id, attempt_ordinal, event_type,
                          failure_class, recovery_decision, execution_error_type
                     FROM structured_attempt_events WHERE trace_id = ? ORDER BY id""",
                (TRACE_ID,),
            )
        ]
    finally:
        connection.close()


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


async def execute(execution_manifest: Path) -> dict[str, Any]:
    if _trace_rows():
        raise ValueError("trace_not_fresh")
    for name in ("receipt.json", "failure.json", "dynamic_verifier_prompt.json"):
        if (OUTPUT / name).exists():
            raise FileExistsError(f"existing_output:{name}")
    runtime_commit = _clean_head()
    manifest = json.loads(execution_manifest.read_bytes())
    if manifest != {
        "allowed_head": runtime_commit,
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    }:
        raise ValueError("execution_manifest_drift")
    material = build_material()
    material["record"]["synthesis_entailment_response_schema_sha256"] = hashlib.sha256(
        canonical_json(SynthesisEntailmentResponse.model_json_schema())
    ).hexdigest()
    if any(material["record"].get(key) != value for key, value in FROZEN_MATERIAL.items()):
        raise ValueError("frozen_material_drift")
    if any(
        hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != expected
        for path, expected in FROZEN_RUNTIME_FILES.items()
    ):
        raise ValueError("frozen_runtime_drift")
    state = material["state"]
    before = canonical_json(state.model_dump(mode="json"))
    context = PipelineContext(
        model_name=MODEL,
        model_justification="Plan #329 minimal integrated synthesis canary",
        phase1_json=material["contexts"]["phase1_json"],
        phase2_json=material["contexts"]["phase2_json"],
        phase3_json=material["contexts"]["phase3_json"],
        task_prefix="qualitative_coding",
        trace_id=TRACE_ID,
        max_budget=SYNTHESIS_BUDGET,
        llm_timeout_seconds=TIMEOUT_SECONDS,
        llm_max_retries=0,
        llm_max_output_tokens=SYNTHESIS_OUTPUT_TOKENS,
        require_native_json_schema=True,
        synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
            enabled=True,
            model_name=MODEL,
            model_justification="Plan #329 independent semantic review",
            max_budget=VERIFIER_BUDGET,
            max_output_tokens=VERIFIER_OUTPUT_TOKENS,
            timeout_seconds=TIMEOUT_SECONDS,
        ),
    )

    original_extract = LLMHandler.extract_structured

    async def intercept_verifier_prompt(
        handler: LLMHandler, prompt: str, response_model: type, **options: Any
    ) -> Any:
        if options.get("task") == "qualitative_coding.synthesis_entailment":
            tokens = len(tiktoken.get_encoding("o200k_base").encode(prompt))
            if tokens > VERIFIER_PROMPT_TOKEN_CEILING:
                raise ValueError(f"verifier_prompt_token_ceiling:{tokens}")
            (OUTPUT / "dynamic_verifier_prompt.json").write_bytes(
                canonical_json({"sha256": _sha256(prompt), "tokens_o200k": tokens})
            )
        return await original_extract(handler, prompt, response_model, **options)

    LLMHandler.extract_structured = intercept_verifier_prompt
    result = None
    error = None
    try:
        result = await SynthesisStage().execute(state, context)
    except Exception as exc:  # Records intentional semantic/unavailable outcomes.
        error = f"{type(exc).__name__}: {exc}"
    finally:
        LLMHandler.extract_structured = original_extract

    calls = _trace_rows()
    events = _attempt_events()
    receipt: dict[str, Any] = {
        "schema_version": 1,
        "plan": 329,
        "runtime_commit": runtime_commit,
        "trace_id": TRACE_ID,
        "provider_call_count": len(calls),
        "calls": [
            {
                key: call[key]
                for key in (
                    "model", "task", "prompt_tokens", "completion_tokens",
                    "reasoning_tokens", "total_tokens", "cost", "retry_count", "error",
                )
            }
            for call in calls
        ],
        "combined_cost_usd": sum(float(call["cost"] or 0) for call in calls),
        "structured_attempt_events": events,
        "input_state_unchanged": canonical_json(state.model_dump(mode="json")) == before,
        "dynamic_verifier_prompt": (
            json.loads((OUTPUT / "dynamic_verifier_prompt.json").read_bytes())
            if (OUTPUT / "dynamic_verifier_prompt.json").exists()
            else None
        ),
    }
    if error or len(calls) != 2 or result is None:
        receipt.update({"decision": "reject-run", "failure": error or "call_cardinality"})
        (OUTPUT / "failure.json").write_bytes(canonical_json(receipt))
        return receipt
    if (
        [call["task"] for call in calls]
        != ["qualitative_coding.synthesis", "qualitative_coding.synthesis_entailment"]
        or any(call["retry_count"] != 0 for call in calls)
        or any(call["execution_path"] != "native_schema" for call in calls)
        or [
            (event["logical_call_id"], event["attempt_ordinal"], event["event_type"])
            for event in events
        ] != [
            (call["logical_call_id"], 0, event_type)
            for call in calls
            for event_type in ("started", "received", "validated")
        ]
        or receipt["combined_cost_usd"] > COMBINED_CEILING
        or receipt["dynamic_verifier_prompt"] is None
    ):
        raise ValueError("successful_canary_contract_failure")
    receipt["decision"] = "two_call_runtime_observed"
    (OUTPUT / "receipt.json").write_bytes(canonical_json(receipt))
    return receipt


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--execution-manifest", type=Path)
    args = parser.parse_args()
    if not args.execute or args.execution_manifest is None:
        raise SystemExit("Refusing provider call without --execute")
    print(json.dumps(asyncio.run(execute(args.execution_manifest)), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
