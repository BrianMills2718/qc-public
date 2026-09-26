#!/usr/bin/env python3
"""Run the frozen v5 canary for disambiguated theory collection ordering."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from llm_client import acall_llm_structured
from pydantic import TypeAdapter, ValidationError

from qc_clean.core.theory_extraction_ir import (
    CoreExtractedNode,
    CoreTheoryExtractionIR,
    compile_theory_extraction,
)
from scripts.run_theory_core_schema_canary import (
    MODEL,
    SOURCE,
    _git,
    _json,
    _receipt,
    _sha256,
    _sha256_bytes,
    _write,
    build_prompt,
    corrupt,
    development_positive_ir,
    semantic_failures,
)


TRACE_ID = "qualitative_coding/theory-core-schema-v5-development/encoder"
PROTOCOL_FILENAME = "development_protocol.json"
SCHEMA_FILENAME = "response_schema.json"
PROMPT_FILENAME = "development_prompt.txt"
RUN_FILENAME = "development_run_summary.json"
IMPLEMENTATION_FREEZE_COMMIT = "e110e5d3c196187a25b0e5b54f3a6cc8be40cf9a"
PRIOR_RESULT = Path(
    "docs/benchmarks/neutral_theory_core_schema_v4_2026_08_05/"
    "development_run_summary.json"
)


def response_schema() -> dict[str, Any]:
    return CoreTheoryExtractionIR.model_json_schema()


def inconsistent_unordered_collection() -> dict[str, Any]:
    return {
        "node_type": "collection",
        "collection_kind": "conjunction",
        "semantic_force": "jointly_required",
        "ordered": False,
        "minimum_satisfied": 2,
        "members": [
            {
                "role": "member",
                "order": 1,
                "node": {"node_type": "reference", "referent_key": "first"},
            },
            {
                "role": "member",
                "order": 2,
                "node": {"node_type": "reference", "referent_key": "second"},
            },
        ],
    }


def preflight(repo_root: Path) -> dict[str, Any]:
    positive = CoreTheoryExtractionIR.model_validate(
        development_positive_ir().model_dump(mode="json")
    )
    compiled = compile_theory_extraction(positive)
    positive_failures = semantic_failures(compiled)
    corruption_failures = semantic_failures(corrupt(compiled))

    ordering_rejected = False
    ordering_error = None
    try:
        TypeAdapter(CoreExtractedNode).validate_python(
            inconsistent_unordered_collection()
        )
    except ValidationError as exc:
        ordering_rejected = True
        ordering_error = str(exc)

    definitions = response_schema()["$defs"]
    unordered_member = definitions["CoreExtractedUnorderedCollectionMember"]
    ordered_member = definitions["CoreExtractedOrderedCollectionMember"]
    schema_disambiguates_ordering = (
        unordered_member["properties"]["order"]["const"] is None
        and ordered_member["properties"]["order"]["minimum"] == 1
    )
    prior = json.loads((repo_root / PRIOR_RESULT).read_text(encoding="utf-8"))
    prior_failure_bound = (
        prior["status"] == "invalid_before_scoring"
        and "Unordered collections cannot assign member order" in prior["error"]
    )
    ordering_failure_is_targeted = bool(
        ordering_error and "Input should be None" in ordering_error
    )
    passed = (
        not positive_failures
        and bool(corruption_failures)
        and ordering_rejected
        and ordering_failure_is_targeted
        and schema_disambiguates_ordering
        and prior_failure_bound
    )
    return {
        "passed": passed,
        "positive_failures": positive_failures,
        "corruption_failures": corruption_failures,
        "inconsistent_unordered_collection_rejected": ordering_rejected,
        "ordering_failure_is_targeted": ordering_failure_is_targeted,
        "schema_disambiguates_ordering": schema_disambiguates_ordering,
        "prior_v4_failure_bound": prior_failure_bound,
    }


def expected_protocol(
    repo_root: Path, artifact_dir: Path, max_budget: float
) -> dict[str, Any]:
    guide_path = repo_root / "docs/THEORY_ENCODING_GUIDE.md"
    prompt = build_prompt(guide_path.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "stage": "disambiguated_collection_schema_development_canary",
        "claim": (
            "The recursively typed core schema can elicit a valid ordered or "
            "unordered collection, compile the disclosed source without repair, "
            "and remain corruption-sensitive."
        ),
        "decision": (
            "request independent execution-based sign-off before held-out design, "
            "or revise the boundary"
        ),
        "unit_of_analysis": "one disclosed PMT theory statement",
        "baseline": "the frozen v4 invalid collection-ordering result",
        "implementation_freeze_commit": IMPLEMENTATION_FREEZE_COMMIT,
        "prior_failed_result_sha256": _sha256(repo_root / PRIOR_RESULT),
        "harness_sha256": _sha256(
            repo_root / "scripts/run_theory_core_schema_v5_canary.py"
        ),
        "compiler_sha256": _sha256(repo_root / "qc_clean/core/theory_extraction_ir.py"),
        "carrier_sha256": _sha256(
            repo_root / "qc_clean/core/theory_model_prototype.py"
        ),
        "guide_sha256": _sha256(guide_path),
        "prompt_sha256": _sha256_bytes(prompt.encode("utf-8")),
        "response_schema_sha256": _sha256(artifact_dir / SCHEMA_FILENAME),
        "source_sha256": _sha256_bytes(SOURCE.encode("utf-8")),
        "model": MODEL,
        "trace_id": TRACE_ID,
        "trace_contract": (
            "llm_client stores rendered messages, raw response, parsed response, "
            "model metadata, timing, usage, and errors under the exact trace ID"
        ),
        "max_budget": max_budget,
        "maximum_calls": 1,
        "retries": 0,
        "positive_control": "hand-authored canonical core IR compiles and scores",
        "negative_control": (
            "the v4 unordered collection with numbered members fails schema validation"
        ),
        "corruption_control": "inhibits-to-promotes mutation fails exact scoring",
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
    with TemporaryDirectory(prefix="qc_theory_core_schema_v5_") as workdir:
        parsed, receipt = await acall_llm_structured(
            MODEL,
            messages,
            response_model=CoreTheoryExtractionIR,
            model_justification=(
                "The model interprets source semantics; the typed schema owns "
                "canonical vocabulary and collection ordering states."
            ),
            reasoning_effort="medium",
            model_reasoning_effort="medium",
            task="qualitative_coding.theory_core_schema_v5.development",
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
        raise ValueError("Frozen v5 protocol does not match execution")
    readiness = preflight(repo_root)
    if not readiness["passed"]:
        raise ValueError(f"V5 preflight failed: {readiness}")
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
    decision = "request_independent_signoff" if passed else "revise_before_heldout"
    if (
        failures != result["semantic_failures"]
        or corruption_failures != result["corruption_failures"]
    ):
        raise ValueError("Saved semantic readout does not replay")
    if passed != result["passed"] or decision != result["decision"]:
        raise ValueError("Saved decision does not replay")
    return {"passed": passed, "decision": decision, "status": result["status"]}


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
