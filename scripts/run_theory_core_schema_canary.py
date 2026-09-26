#!/usr/bin/env python3
"""Run the frozen model-facing core-schema development canary."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from llm_client import acall_llm_structured
from pydantic import ValidationError

from qc_clean.core.theory_extraction_ir import (
    CoreTheoryExtractionIR,
    compile_theory_extraction,
)
from scripts.run_theory_shallow_ir_canary import (
    SOURCE,
    build_prompt,
    corrupt,
    development_positive_ir,
    semantic_failures,
)


MODEL = "codex/gpt-5.6-terra"
TRACE_ID = "qualitative_coding/theory-core-schema-v4-development/encoder"
PROTOCOL_FILENAME = "development_protocol.json"
SCHEMA_FILENAME = "response_schema.json"
PROMPT_FILENAME = "development_prompt.txt"
RUN_FILENAME = "development_run_summary.json"
IMPLEMENTATION_FREEZE_COMMIT = "4881fbed64aa84449a88a742a0a378e34172fa4c"
PRIOR_RESULT = Path(
    "docs/benchmarks/neutral_theory_shallow_ir_v3_2026_08_05/"
    "development_run_summary_v2.json"
)


def _json(value: object) -> str:
    return json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"Refusing to overwrite {path}")
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _git(repo_root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", *args],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def response_schema() -> dict[str, Any]:
    return CoreTheoryExtractionIR.model_json_schema()


def preflight(repo_root: Path) -> dict[str, Any]:
    positive = CoreTheoryExtractionIR.model_validate(
        development_positive_ir().model_dump(mode="json")
    )
    compiled = compile_theory_extraction(positive)
    positive_failures = semantic_failures(compiled)
    corruption_failures = semantic_failures(corrupt(compiled))

    prior = json.loads((repo_root / PRIOR_RESULT).read_text(encoding="utf-8"))
    prior_rejected = False
    prior_error = None
    try:
        CoreTheoryExtractionIR.model_validate(prior["extracted_ir"])
    except ValidationError as exc:
        prior_rejected = True
        prior_error = str(exc)

    prior_rejection_mentions_core_terms = bool(
        prior_error
        and ("core_constitutes" in prior_error or "core_inhibits" in prior_error)
    )
    passed = (
        not positive_failures
        and bool(corruption_failures)
        and prior_rejected
        and prior_rejection_mentions_core_terms
    )
    return {
        "passed": passed,
        "positive_failures": positive_failures,
        "corruption_failures": corruption_failures,
        "prior_noncanonical_output_rejected": prior_rejected,
        "prior_rejection_mentions_core_terms": prior_rejection_mentions_core_terms,
    }


def expected_protocol(
    repo_root: Path, artifact_dir: Path, max_budget: float
) -> dict[str, Any]:
    guide_path = repo_root / "docs/THEORY_ENCODING_GUIDE.md"
    prompt = build_prompt(guide_path.read_text(encoding="utf-8"))
    schema_path = artifact_dir / SCHEMA_FILENAME
    return {
        "schema_version": 1,
        "stage": "model_facing_core_schema_development_canary",
        "claim": (
            "The model-facing core schema can elicit canonical core terms, compile "
            "the disclosed source without repair, and remain corruption-sensitive."
        ),
        "decision": (
            "request independent sign-off before designing a fresh held-out case, "
            "or revise the boundary"
        ),
        "implementation_freeze_commit": IMPLEMENTATION_FREEZE_COMMIT,
        "prior_failed_result_sha256": _sha256(repo_root / PRIOR_RESULT),
        "harness_sha256": _sha256(
            repo_root / "scripts/run_theory_core_schema_canary.py"
        ),
        "compiler_sha256": _sha256(repo_root / "qc_clean/core/theory_extraction_ir.py"),
        "carrier_sha256": _sha256(
            repo_root / "qc_clean/core/theory_model_prototype.py"
        ),
        "guide_sha256": _sha256(guide_path),
        "prompt_sha256": _sha256_bytes(prompt.encode("utf-8")),
        "response_schema_sha256": _sha256(schema_path),
        "source_sha256": _sha256_bytes(SOURCE.encode("utf-8")),
        "model": MODEL,
        "trace_id": TRACE_ID,
        "max_budget": max_budget,
        "maximum_calls": 1,
        "retries": 0,
        "positive_control": "hand-authored canonical core IR compiles and scores",
        "negative_control": "the prior core-prefixed model output fails new schema validation",
        "corruption_control": "inhibits-to-promotes mutation fails exact semantic scoring",
        "continue_rule": (
            "schema parse without repair, canonical compiled carrier, exact semantic "
            "contract, corruption rejection, complete receipt, and deterministic replay"
        ),
        "failure_rule": (
            "any readiness, call, parse, compile, semantic, custody, corruption, or "
            "replay failure returns revise_before_heldout; no retry"
        ),
        "non_claims": [
            "representative theory coverage",
            "compiler generality",
            "adoption or migration readiness",
            "researcher utility",
            "quantitative-method readiness",
        ],
        "heldout_selected": False,
        "signoff_required_before_heldout_design": True,
    }


def _receipt(receipt: Any) -> dict[str, Any]:
    return {
        "model": receipt.model,
        "requested_model": receipt.requested_model,
        "resolved_model": receipt.resolved_model,
        "execution_model": receipt.execution_model,
        "logical_call_id": receipt.logical_call_id,
        "usage": receipt.usage,
        "cost": receipt.cost,
        "billing_mode": receipt.billing_mode,
        "marginal_cost": receipt.marginal_cost,
        "cost_source": receipt.cost_source,
        "finish_reason": receipt.finish_reason,
    }


async def _call(
    prompt: str, max_budget: float
) -> tuple[CoreTheoryExtractionIR, dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": "You are a precise theory-methodology researcher.",
        },
        {"role": "user", "content": prompt},
    ]
    with TemporaryDirectory(prefix="qc_theory_core_schema_") as workdir:
        parsed, receipt = await acall_llm_structured(
            MODEL,
            messages,
            response_model=CoreTheoryExtractionIR,
            model_justification=(
                "The model interprets source semantics; the typed core schema owns "
                "canonical vocabulary and deterministic code owns graph construction."
            ),
            reasoning_effort="medium",
            model_reasoning_effort="medium",
            task="qualitative_coding.theory_core_schema.development",
            trace_id=TRACE_ID,
            max_budget=max_budget,
            num_retries=0,
            timeout=900,
            max_tokens=8000,
            codex_transport="cli",
            working_directory=workdir,
            sandbox_mode="read-only",
            approval_policy="never",
            network_access_enabled=False,
            web_search_enabled=False,
            skip_git_repo_check=True,
        )
    return parsed, _receipt(receipt)


async def run(repo_root: Path, artifact_dir: Path, max_budget: float) -> dict[str, Any]:
    protocol_path = artifact_dir / PROTOCOL_FILENAME
    stored = json.loads(protocol_path.read_text(encoding="utf-8"))
    if stored != expected_protocol(repo_root, artifact_dir, max_budget):
        raise ValueError("Frozen core-schema protocol does not match execution")
    readiness = preflight(repo_root)
    if not readiness["passed"]:
        raise ValueError(f"Core-schema preflight failed: {readiness}")
    prompt = build_prompt((repo_root / "docs/THEORY_ENCODING_GUIDE.md").read_text())
    try:
        extracted, receipt = await _call(prompt, max_budget)
        compiled = compile_theory_extraction(extracted)
        failures = semantic_failures(compiled)
        corruption_failures = (
            semantic_failures(corrupt(compiled)) if not failures else []
        )
        passed = not failures and bool(corruption_failures)
        result = {
            "schema_version": 1,
            "status": "completed",
            "protocol_sha256": _sha256(protocol_path),
            "response_schema_sha256": _sha256(artifact_dir / SCHEMA_FILENAME),
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "trace_id": TRACE_ID,
            "preflight": readiness,
            "extracted_ir": extracted.model_dump(mode="json"),
            "compiled_theory": compiled.model_dump(mode="json"),
            "semantic_failures": failures,
            "corruption_failures": corruption_failures,
            "receipt": receipt,
            "passed": passed,
            "decision": "request_independent_signoff"
            if passed
            else "revise_before_heldout",
        }
    except Exception as exc:
        result = {
            "schema_version": 1,
            "status": "invalid_before_scoring",
            "protocol_sha256": _sha256(protocol_path),
            "response_schema_sha256": _sha256(artifact_dir / SCHEMA_FILENAME),
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "trace_id": TRACE_ID,
            "preflight": readiness,
            "error_type": type(exc).__name__,
            "error": str(exc),
            "passed": False,
            "decision": "revise_before_heldout",
        }
    _write(artifact_dir / PROMPT_FILENAME, prompt)
    _write(artifact_dir / RUN_FILENAME, _json(result) + "\n")
    return result


def verify(artifact_dir: Path) -> dict[str, Any]:
    protocol_path = artifact_dir / PROTOCOL_FILENAME
    result = json.loads((artifact_dir / RUN_FILENAME).read_text(encoding="utf-8"))
    if result["protocol_sha256"] != _sha256(protocol_path):
        raise ValueError("Result is not bound to the frozen protocol")
    if result["response_schema_sha256"] != _sha256(artifact_dir / SCHEMA_FILENAME):
        raise ValueError("Result is not bound to the frozen response schema")
    if result["status"] != "completed":
        if result["passed"] or result["decision"] != "revise_before_heldout":
            raise ValueError("Invalid run cannot authorize progression")
        return {
            "passed": False,
            "decision": result["decision"],
            "status": result["status"],
        }

    extracted = CoreTheoryExtractionIR.model_validate(result["extracted_ir"])
    compiled = compile_theory_extraction(extracted)
    if compiled.model_dump(mode="json") != result["compiled_theory"]:
        raise ValueError("Compiled carrier does not replay")
    failures = semantic_failures(compiled)
    corruption_failures = semantic_failures(corrupt(compiled)) if not failures else []
    passed = not failures and bool(corruption_failures)
    expected_decision = (
        "request_independent_signoff" if passed else "revise_before_heldout"
    )
    if (
        failures != result["semantic_failures"]
        or corruption_failures != result["corruption_failures"]
    ):
        raise ValueError("Saved semantic readout does not replay")
    if passed != result["passed"] or expected_decision != result["decision"]:
        raise ValueError("Saved decision does not replay")
    return {"passed": passed, "decision": expected_decision, "status": result["status"]}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=("prepare", "preflight", "run", "verify"))
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--max-budget", type=float, default=0.5)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    artifact_dir = args.artifact_dir.resolve()

    if args.action == "prepare":
        _write(artifact_dir / SCHEMA_FILENAME, _json(response_schema()) + "\n")
        protocol = expected_protocol(repo_root, artifact_dir, args.max_budget)
        _write(artifact_dir / PROTOCOL_FILENAME, _json(protocol) + "\n")
        print(_json(protocol))
    elif args.action == "preflight":
        result = preflight(repo_root)
        print(_json(result))
        if not result["passed"]:
            raise SystemExit(1)
    elif args.action == "run":
        result = asyncio.run(run(repo_root, artifact_dir, args.max_budget))
        print(_json({"decision": result["decision"], "passed": result["passed"]}))
        if not result["passed"]:
            raise SystemExit(1)
    else:
        result = verify(artifact_dir)
        print(_json(result))
        if not result["passed"]:
            raise SystemExit(1)


if __name__ == "__main__":
    main()
