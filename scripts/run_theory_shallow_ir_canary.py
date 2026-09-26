#!/usr/bin/env python3
"""Run the frozen development canary for the shallow theory extraction IR."""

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

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.core.theory_extraction_ir import (
    ExtractedConcept,
    ExtractedParticipant,
    ExtractedProposition,
    ExtractedReference,
    ExtractedRelation,
    TheoryExtractionIR,
    compile_theory_extraction,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ReferenceComponent,
    RelationComponent,
    TheoryVersion,
)


MODEL = "codex/gpt-5.6-terra"
TRACE_PREFIX = "qualitative_coding/theory-shallow-ir-v3-development"
PROTOCOL_FILENAME = "development_protocol_v2.json"
PROMPT_FILENAME = "development_prompt_v2.txt"
RUN_FILENAME = "development_run_summary_v2.json"
SOURCE = (
    "Perceived severity and perceived vulnerability together constitute threat "
    "appraisal. Maladaptive-response rewards inhibit threat appraisal."
)
CONCEPT_KEYS = (
    "perceived_severity",
    "perceived_vulnerability",
    "maladaptive_rewards",
    "threat_appraisal",
)


def development_positive_ir() -> TheoryExtractionIR:
    """Return the disclosed hand-authored positive control for harness tests."""

    def ref(key: str) -> ExtractedReference:
        return ExtractedReference(referent_key=key)

    return TheoryExtractionIR(
        theory_id="pmt_development_control",
        version="1",
        authoritative_sources=["disclosed_pmt_development_control"],
        vocabulary_namespace="core",
        concepts=[
            ExtractedConcept(key=key, label=key.replace("_", " "))
            for key in CONCEPT_KEYS
        ],
        propositions=[
            ExtractedProposition(
                key="threat_appraisal_claim",
                authoritative_statement=SOURCE,
                epistemic_status="theoretical",
                root=ExtractedRelation(
                    predicate="constitutes",
                    relation_family="constitutive",
                    participants=[
                        ExtractedParticipant(
                            role="constituent", node=ref("perceived_severity")
                        ),
                        ExtractedParticipant(
                            role="constituent", node=ref("perceived_vulnerability")
                        ),
                        ExtractedParticipant(
                            role="constituted", node=ref("threat_appraisal")
                        ),
                    ],
                ),
            ),
            ExtractedProposition(
                key="maladaptive_rewards_claim",
                authoritative_statement=SOURCE,
                epistemic_status="theoretical",
                root=ExtractedRelation(
                    predicate="inhibits",
                    relation_family="directional",
                    participants=[
                        ExtractedParticipant(
                            role="influence", node=ref("maladaptive_rewards")
                        ),
                        ExtractedParticipant(
                            role="process", node=ref("threat_appraisal")
                        ),
                    ],
                ),
            ),
        ],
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


def build_prompt(guide: str) -> str:
    task = {
        "source": SOURCE,
        "canonical_concept_keys": list(CONCEPT_KEYS),
        "theory_id": "pmt_development_control",
        "authoritative_source_id": "disclosed_pmt_development_control",
    }
    return f"""You are testing a shallow semantic extraction boundary. Extract the supplied theory statement into one TheoryExtractionIR.

You own only semantic decisions: concepts, proposition wording, predicates, relation families, participant roles, grouping, expressions, and qualifiers attached directly to the semantic node they constrain. Do not invent component IDs, graph links, roots, or vocabulary declarations; the schema has no such fields and deterministic code owns them.

Use every supplied canonical concept key exactly once in the concept inventory. Use vocabulary_namespace `core`, version `1`, status `draft`, and the supplied identifiers. Apply the guide literally. Do not strengthen, weaken, causalize, or hide meaning in labels. Return an invalid output rather than inventing meaning.

{format_untrusted_data_block("Neutral theory encoding guide", guide)}

{format_untrusted_data_block("Disclosed development control", _json(task))}
"""


def semantic_failures(version: TheoryVersion) -> list[str]:
    components = [
        component
        for proposition in version.propositions
        for component in proposition.components
    ]
    by_id = {component.id: component for component in components}

    def referents(component_id: str) -> set[str]:
        component = by_id[component_id]
        if isinstance(component, ReferenceComponent):
            return {component.referent_ref}
        if isinstance(component, CollectionComponent):
            return set().union(
                *(referents(member.component_ref) for member in component.members)
            )
        if isinstance(component, RelationComponent):
            return set().union(
                *(referents(link.component_ref) for link in component.participants)
            )
        return set()

    required = {
        "constitutes": {
            "referents": {
                "perceived_severity",
                "perceived_vulnerability",
                "threat_appraisal",
            },
            "roles": {"constituent", "constituted"},
        },
        "inhibits": {
            "referents": {"maladaptive_rewards", "threat_appraisal"},
            "roles": {"influence", "process"},
        },
    }
    failures: list[str] = []
    for predicate, expectation in required.items():
        matches = [
            component
            for component in components
            if isinstance(component, RelationComponent)
            and component.predicate.namespace == "core"
            and component.predicate.term == predicate
            and referents(component.id) == expectation["referents"]
            and {link.role.term for link in component.participants}
            == expectation["roles"]
        ]
        if not matches:
            failures.append(f"missing recursive semantic relation: {predicate}")
    return failures


def corrupt(version: TheoryVersion) -> TheoryVersion:
    data = version.model_dump(mode="json")
    changed = False
    for proposition in data["propositions"]:
        for component in proposition["components"]:
            predicate = component.get("predicate")
            if predicate and predicate["term"] == "inhibits":
                predicate["term"] = "promotes"
                changed = True
    if not changed:
        raise ValueError("Development output lacks the corruption target")
    return TheoryVersion.model_validate(data)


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
) -> tuple[TheoryExtractionIR, dict[str, Any]]:
    messages = [
        {
            "role": "system",
            "content": "You are a precise theory-methodology researcher.",
        },
        {"role": "user", "content": prompt},
    ]
    with TemporaryDirectory(prefix="qc_theory_shallow_ir_") as workdir:
        parsed, receipt = await acall_llm_structured(
            MODEL,
            messages,
            response_model=TheoryExtractionIR,
            model_justification=(
                "The model interprets source theory semantics; deterministic code "
                "owns graph construction, validation, scoring, and decisions."
            ),
            reasoning_effort="medium",
            model_reasoning_effort="medium",
            task="qualitative_coding.theory_shallow_ir.development",
            trace_id=f"{TRACE_PREFIX}/encoder",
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


def expected_protocol(
    repo_root: Path, artifact_dir: Path, max_budget: float
) -> dict[str, Any]:
    guide_path = repo_root / "docs/THEORY_ENCODING_GUIDE.md"
    prompt = build_prompt(guide_path.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "stage": "disclosed_development_canary",
        "compiler_freeze_commit": "9c22754a",
        "external_review_commit": "9a7dccb6",
        "amendment": "recursive semantic scorer after attempt 1 exposed role and nesting mismatch",
        "supersedes_protocol_sha256": _sha256(
            artifact_dir / "development_protocol.json"
        ),
        "attempt_1_result_sha256": _sha256(
            artifact_dir / "development_run_summary.json"
        ),
        "harness_sha256": _sha256(
            repo_root / "scripts/run_theory_shallow_ir_canary.py"
        ),
        "compiler_sha256": _sha256(repo_root / "qc_clean/core/theory_extraction_ir.py"),
        "carrier_sha256": _sha256(
            repo_root / "qc_clean/core/theory_model_prototype.py"
        ),
        "guide_sha256": _sha256(guide_path),
        "prompt_sha256": _sha256_bytes(prompt.encode("utf-8")),
        "source_sha256": _sha256_bytes(SOURCE.encode("utf-8")),
        "model": MODEL,
        "trace_id": f"{TRACE_PREFIX}/encoder",
        "max_budget": max_budget,
        "maximum_calls": 1,
        "retries": 0,
        "continue_rule": "parsed IR, compiled carrier, exact semantic contract, and corruption rejection all pass",
        "failure_rule": "any call, parse, compile, semantic, custody, or corruption failure invalidates the development canary",
        "heldout_selected": False,
    }


async def run(repo_root: Path, artifact_dir: Path, max_budget: float) -> dict[str, Any]:
    protocol_path = artifact_dir / PROTOCOL_FILENAME
    stored = json.loads(protocol_path.read_text(encoding="utf-8"))
    if stored != expected_protocol(repo_root, artifact_dir, max_budget):
        raise ValueError("Frozen development protocol does not match execution")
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
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "trace_id": f"{TRACE_PREFIX}/encoder",
            "extracted_ir": extracted.model_dump(mode="json"),
            "compiled_theory": compiled.model_dump(mode="json"),
            "semantic_failures": failures,
            "corruption_failures": corruption_failures,
            "receipt": receipt,
            "passed": passed,
            "decision": "freeze_harness_then_select_fresh_case"
            if passed
            else "revise_before_heldout",
        }
    except Exception as exc:
        result = {
            "schema_version": 1,
            "status": "invalid_before_scoring",
            "protocol_sha256": _sha256(protocol_path),
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "trace_id": f"{TRACE_PREFIX}/encoder",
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
    result = json.loads((artifact_dir / RUN_FILENAME).read_text())
    if result["protocol_sha256"] != _sha256(protocol_path):
        raise ValueError("Development result is not bound to this protocol")
    if result["status"] != "completed":
        if result["passed"] or result["decision"] != "revise_before_heldout":
            raise ValueError("Invalid canary cannot authorize heldout selection")
        return {
            "passed": False,
            "decision": result["decision"],
            "status": result["status"],
        }
    extracted = TheoryExtractionIR.model_validate(result["extracted_ir"])
    compiled = compile_theory_extraction(extracted)
    if compiled.model_dump(mode="json") != result["compiled_theory"]:
        raise ValueError("Compiled carrier does not replay")
    failures = semantic_failures(compiled)
    corruption_failures = semantic_failures(corrupt(compiled)) if not failures else []
    passed = not failures and bool(corruption_failures)
    expected = (
        "freeze_harness_then_select_fresh_case" if passed else "revise_before_heldout"
    )
    if (
        failures != result["semantic_failures"]
        or corruption_failures != result["corruption_failures"]
    ):
        raise ValueError("Development scoring does not replay")
    if result["passed"] != passed or result["decision"] != expected:
        raise ValueError("Development decision does not replay")
    return {"passed": passed, "decision": expected, "status": result["status"]}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--max-budget", type=float, default=0.5)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    artifact_dir = args.artifact_dir.resolve()
    if args.action == "prepare":
        protocol = expected_protocol(repo_root, artifact_dir, args.max_budget)
        _write(artifact_dir / PROTOCOL_FILENAME, _json(protocol) + "\n")
        print(_json(protocol))
    elif args.action == "run":
        result = asyncio.run(run(repo_root, artifact_dir, args.max_budget))
        print(_json({"passed": result["passed"], "decision": result["decision"]}))
    else:
        print(_json(verify(artifact_dir)))


if __name__ == "__main__":
    main()
