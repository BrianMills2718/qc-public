#!/usr/bin/env python3
"""Complete strict-schema controls and one disclosed v11 semantic observation."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from llm_client import acall_llm_structured

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.core.theory_extraction_ir import (
    CoreTheoryExtractionIR,
    compile_theory_extraction,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ReferenceComponent,
    RelationComponent,
    TheoryVersion,
)
from scripts.run_theory_core_schema_canary import (
    MODEL,
    _git,
    _json,
    _receipt,
    _sha256,
    _sha256_bytes,
    _write,
)


SOURCE = (
    "In the same bounded episode, surface compliance is present while reflective "
    "learning is absent. That asserted configuration contributes to continued "
    "intervention."
)
CONCEPT_KEYS = (
    "bounded_episode",
    "surface_compliance",
    "reflective_learning",
    "continued_intervention",
)
TRACE_ID = "qualitative_coding/theory-semantic-contract-v11-development/encoder"
PROTOCOL_FILENAME = "development_protocol.json"
SCHEMA_FILENAME = "response_schema.json"
PROVIDER_SCHEMA_FILENAME = "provider_response_schema.json"
PROMPT_FILENAME = "development_prompt.txt"
RUN_FILENAME = "development_run_summary.json"
IMPLEMENTATION_FREEZE_COMMIT = "9745b0691bd668e2be6bc48f6052bb249fecfe71"
PRIOR_V10_RESULT = Path(
    "docs/benchmarks/neutral_theory_semantic_contract_v10_2026_08_05/"
    "development_run_summary.json"
)
PRIOR_V10_PROTOCOL = Path(
    "docs/benchmarks/neutral_theory_semantic_contract_v10_2026_08_05/"
    "development_protocol.json"
)


def ref(key: str, **extra: Any) -> dict[str, Any]:
    return {"node_type": "reference", "referent_key": key, **extra}


def characterizes(property_key: str, polarity: str) -> dict[str, Any]:
    return {
        "node_type": "relation",
        "predicate": "characterizes",
        "relation_family": "descriptive",
        "polarity": polarity,
        "participants": [
            {"role": "subject", "node": ref("bounded_episode")},
            {"role": "property", "node": ref(property_key)},
        ],
    }


def occurs_in(process_key: str, polarity: str) -> dict[str, Any]:
    return {
        "node_type": "relation",
        "predicate": "occurs_in",
        "relation_family": "descriptive",
        "polarity": polarity,
        "participants": [
            {"role": "process", "node": ref(process_key)},
            {"role": "episode", "node": ref("bounded_episode")},
        ],
    }


def development_ir() -> CoreTheoryExtractionIR:
    return CoreTheoryExtractionIR.model_validate(
        {
            "theory_id": "semantic_contract_development_control",
            "version": "1",
            "status": "draft",
            "vocabulary_namespace": "core",
            "authoritative_sources": ["disclosed_semantic_contract_control"],
            "concepts": [
                {"key": key, "label": key.replace("_", " ")} for key in CONCEPT_KEYS
            ],
            "propositions": [
                {
                    "key": "scoped_states",
                    "authoritative_statement": SOURCE.split(". ")[0] + ".",
                    "epistemic_status": "asserted",
                    "root": {
                        "node_type": "collection",
                        "collection_kind": "conjunction",
                        "semantic_force": "assertoric_all",
                        "ordered": False,
                        "minimum_satisfied": 2,
                        "members": [
                            {
                                "role": "asserted_state",
                                "node": characterizes("surface_compliance", "positive"),
                            },
                            {
                                "role": "asserted_state",
                                "node": occurs_in("reflective_learning", "negative"),
                            },
                        ],
                    },
                },
                {
                    "key": "configuration_contribution",
                    "authoritative_statement": (
                        "That asserted configuration contributes to continued intervention."
                    ),
                    "epistemic_status": "asserted",
                    "root": {
                        "node_type": "relation",
                        "predicate": "contributes_to",
                        "relation_family": "directional",
                        "participants": [
                            {
                                "role": "contributor",
                                "node": ref(
                                    "scoped_states",
                                    referent_kind="proposition",
                                    proposition_denotation="asserted_configuration",
                                    version_scope="same_theory_version",
                                ),
                            },
                            {
                                "role": "outcome",
                                "node": ref("continued_intervention"),
                            },
                        ],
                    },
                },
            ],
        }
    )


def semantic_failures(version: TheoryVersion) -> list[str]:
    failures: list[str] = []
    first = version.propositions[0]
    by_id = {component.id: component for component in first.components}
    root = by_id[first.root_component_ref]
    if not isinstance(root, CollectionComponent):
        failures.append("scoped states are not grouped")
    else:
        observed: set[
            tuple[str, tuple[tuple[str, str | None], ...], str | None]
        ] = set()
        for member in root.members:
            relation = by_id[member.component_ref]
            if not isinstance(relation, RelationComponent):
                continue
            participants = tuple(
                sorted(
                    (
                        link.role.term,
                        by_id[link.component_ref].referent_ref
                        if isinstance(by_id[link.component_ref], ReferenceComponent)
                        else None,
                    )
                    for link in relation.participants
                )
            )
            observed.add(
                (
                    relation.predicate.term,
                    participants,
                    relation.polarity.term if relation.polarity else None,
                )
            )
        required = {
            (
                "characterizes",
                (("property", "surface_compliance"), ("subject", "bounded_episode")),
                "positive",
            ),
            (
                "occurs_in",
                (("episode", "bounded_episode"), ("process", "reflective_learning")),
                "negative",
            ),
        }
        if observed != required:
            failures.append("scoped positive state/non-occurrence pair is not exact")

    second = version.propositions[1]
    by_id = {component.id: component for component in second.components}
    root = by_id[second.root_component_ref]
    proposition_refs = [
        component
        for component in by_id.values()
        if isinstance(component, ReferenceComponent)
        and component.referent_kind == "proposition"
    ]
    expected_version = "semantic_contract_development_control_v1"
    if (
        not isinstance(root, RelationComponent)
        or root.predicate.term != "contributes_to"
    ):
        failures.append("configuration contribution relation is missing")
    if len(proposition_refs) != 1 or (
        proposition_refs[0].referent_ref,
        proposition_refs[0].proposition_denotation,
        proposition_refs[0].theory_version_ref,
    ) != ("scoped_states", "asserted_configuration", expected_version):
        failures.append("proposition denotation/version pin is not exact")
    return failures


def harmless_equivalent(version: TheoryVersion) -> TheoryVersion:
    """Change bookkeeping and unordered presentation without changing meaning."""

    data = version.model_dump(mode="json")
    for proposition_index, proposition in enumerate(data["propositions"], start=1):
        id_map = {
            component["id"]: f"equivalent_{proposition_index}_{index}"
            for index, component in enumerate(proposition["components"], start=1)
        }
        proposition["root_component_ref"] = id_map[proposition["root_component_ref"]]
        for component in proposition["components"]:
            component["id"] = id_map[component["id"]]
            for field in ("participants", "members", "operands"):
                for link in component.get(field, []):
                    link["component_ref"] = id_map[link["component_ref"]]
            for field in ("target_ref", "source_ref", "condition_ref", "result_ref"):
                if component.get(field) in id_map:
                    component[field] = id_map[component[field]]
            if (
                component.get("component_type") == "collection"
                and component.get("semantic_force", {}).get("term") == "assertoric_all"
            ):
                component["members"].reverse()
        proposition["components"].reverse()
    return TheoryVersion.model_validate(data)


def corrupt(version: TheoryVersion) -> TheoryVersion:
    data = version.model_dump(mode="json")
    for component in data["propositions"][0]["components"]:
        predicate = component.get("predicate")
        if predicate and predicate["term"] == "occurs_in":
            participants = component["participants"]
            process_ref = next(
                item
                for item in data["propositions"][0]["components"]
                if item["id"]
                == next(
                    link["component_ref"]
                    for link in participants
                    if link["role"]["term"] == "process"
                )
            )
            if process_ref["referent_ref"] == "reflective_learning":
                component["polarity"]["term"] = "positive"
    return TheoryVersion.model_validate(data)


def _provider_schema_keyword_paths(schema: dict[str, Any]) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    forbidden = {
        "oneOf",
        "allOf",
        "prefixItems",
        "not",
        "dependentRequired",
        "dependentSchemas",
        "if",
        "then",
        "else",
    }

    def visit(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            for key, child in value.items():
                if key in forbidden:
                    found.setdefault(key, []).append("/".join((*path, key)))
                visit(child, (*path, key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, (*path, str(index)))

    visit(schema, ())
    return found


def _provider_schema_object_failures(schema: dict[str, Any]) -> list[str]:
    failures: list[str] = []

    def visit(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            location = "/".join(path) or "<root>"
            if value.get("type") == "object":
                if value.get("additionalProperties") is not False:
                    failures.append(f"{location}: object is not closed")
                properties = set(value.get("properties", {}))
                required = set(value.get("required", []))
                if required != properties:
                    failures.append(f"{location}: required fields do not match properties")
            for key, child in value.items():
                visit(child, (*path, key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, (*path, str(index)))

    visit(schema, ())
    return failures


def _provider_schema_leaf_failures(schema: dict[str, Any]) -> list[str]:
    failures: list[str] = []

    def visit(value: Any, path: tuple[str, ...]) -> None:
        if isinstance(value, dict):
            location = "/".join(path) or "<root>"
            if "const" in value and "type" not in value:
                failures.append(f"{location}: const has no explicit type")
            if "enum" in value and "type" not in value:
                failures.append(f"{location}: enum has no explicit type")
            for index, branch in enumerate(value.get("anyOf", [])):
                if not isinstance(branch, dict) or not any(
                    key in branch for key in ("$ref", "type", "anyOf")
                ):
                    failures.append(
                        f"{location}/anyOf/{index}: branch has no supported type boundary"
                    )
            for key, child in value.items():
                visit(child, (*path, key))
        elif isinstance(value, list):
            for index, child in enumerate(value):
                visit(child, (*path, str(index)))

    visit(schema, ())
    return failures


def provider_response_schema() -> dict[str, Any]:
    """Return the exact strict schema passed by the approved Codex transport."""

    from llm_client.sdk.agents_codex import _strict_codex_output_schema

    return _strict_codex_output_schema(CoreTheoryExtractionIR)


def preflight() -> dict[str, Any]:
    ir = development_ir()
    compiled = compile_theory_extraction(ir)
    failures = semantic_failures(compiled)
    corruption_failures = semantic_failures(corrupt(compiled))
    equivalence_failures = semantic_failures(harmless_equivalent(compiled))
    schema = CoreTheoryExtractionIR.model_json_schema()
    provider_schema = provider_response_schema()
    provider_keyword_failures = _provider_schema_keyword_paths(provider_schema)
    provider_object_failures = _provider_schema_object_failures(provider_schema)
    provider_leaf_failures = _provider_schema_leaf_failures(provider_schema)
    provider_root_valid = (
        provider_schema.get("type") == "object" and "anyOf" not in provider_schema
    )
    return {
        "passed": (
            not failures
            and not equivalence_failures
            and bool(corruption_failures)
            and not provider_keyword_failures
            and not provider_object_failures
            and not provider_leaf_failures
            and provider_root_valid
        ),
        "semantic_failures": failures,
        "corruption_failures": corruption_failures,
        "equivalence_failures": equivalence_failures,
        "positive_equivalence_controls": [
            "component IDs may change",
            "component order may change",
            "unordered assertoric_all member order may change",
        ],
        "provider_schema_keyword_failures": provider_keyword_failures,
        "provider_schema_object_failures": provider_object_failures,
        "provider_schema_leaf_failures": provider_leaf_failures,
        "provider_schema_root_valid": provider_root_valid,
        "provider_schema_sha256": _sha256_bytes(
            (_json(provider_schema) + "\n").encode("utf-8")
        ),
        "proposition_reference_fields_exposed": all(
            field in schema["$defs"]["ExtractedReference"]["properties"]
            for field in ("proposition_denotation", "version_scope")
        ),
    }


def response_schema() -> dict[str, Any]:
    return CoreTheoryExtractionIR.model_json_schema()


def build_prompt(guide: str) -> str:
    task = {
        "source": SOURCE,
        "canonical_concept_keys": list(CONCEPT_KEYS),
        "theory_id": "semantic_contract_development_control",
        "authoritative_source_id": "disclosed_semantic_contract_control",
        "required_meaning_units": [
            "surface compliance positively characterizes bounded_episode",
            "reflective learning explicitly does not occur in the same bounded_episode via negative occurs_in",
            "the two states are co-instantiated assertions, not a descriptive bundle",
            "the asserted configuration contributes to continued intervention",
            "the cross-proposition reference denotes asserted_configuration in the same theory version",
        ],
    }
    return f"""You are testing an executable semantic extraction boundary. Extract the supplied statement into one CoreTheoryExtractionIR.

Use every supplied canonical concept key exactly once in the concept inventory. Use vocabulary_namespace `core`, version `1`, status `draft`, and the supplied identifiers. Preserve the positive state and scoped non-occurrence structurally: use negative `occurs_in` with `process` and `episode` roles for absent reflective learning, never negative `characterizes`. A proposition reference must declare what the referenced proposition denotes and pin it to the same theory version. Apply the guide literally. Do not invent component IDs, graph links, root references, or vocabulary declarations; deterministic code owns them. Return invalid output rather than weakening, strengthening, causalizing, or hiding meaning in labels.

{format_untrusted_data_block("Neutral theory encoding guide", guide)}

{format_untrusted_data_block("Disclosed v11 development control", _json(task))}
"""


def expected_protocol(
    repo_root: Path, artifact_dir: Path, max_budget: float
) -> dict[str, Any]:
    guide_path = repo_root / "docs/THEORY_ENCODING_GUIDE.md"
    prompt = build_prompt(guide_path.read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "stage": "executable_semantic_contract_v11_development_canary",
        "claim": (
            "The v11 model-facing contract can preserve a co-instantiated positive "
            "state and scoped non-occurrence plus an explicitly denoted, same-version "
            "proposition reference without repair."
        ),
        "decision": "request independent sign-off before held-out design, or revise",
        "unit_of_analysis": "one disclosed synthetic semantic-contract control",
        "implementation_freeze_commit": IMPLEMENTATION_FREEZE_COMMIT,
        "harness_sha256": _sha256(
            repo_root / "scripts/run_theory_semantic_contract_v11_canary.py"
        ),
        "compiler_sha256": _sha256(repo_root / "qc_clean/core/theory_extraction_ir.py"),
        "carrier_sha256": _sha256(
            repo_root / "qc_clean/core/theory_model_prototype.py"
        ),
        "guide_sha256": _sha256(guide_path),
        "prompt_sha256": _sha256_bytes(prompt.encode("utf-8")),
        "response_schema_sha256": _sha256(artifact_dir / SCHEMA_FILENAME),
        "provider_response_schema_sha256": _sha256(
            artifact_dir / PROVIDER_SCHEMA_FILENAME
        ),
        "source_sha256": _sha256_bytes(SOURCE.encode("utf-8")),
        "prior_v10_result_sha256": _sha256(repo_root / PRIOR_V10_RESULT),
        "prior_v10_protocol_sha256": _sha256(repo_root / PRIOR_V10_PROTOCOL),
        "model": MODEL,
        "trace_id": TRACE_ID,
        "max_budget": max_budget,
        "maximum_calls": 1,
        "retries": 0,
        "positive_control": (
            "hand-authored v11 IR compiles and scores after harmless component-ID, "
            "component-order, and unordered assertoric_all member-order changes"
        ),
        "negative_control": "negative occurs_in polarity changed to positive fails scoring",
        "continue_rule": (
            "exact provider-schema preflight, schema parse without repair, exact "
            "semantic score, corruption rejection, complete receipt, deterministic "
            "compilation and replay"
        ),
        "failure_rule": "any readiness, call, parse, score, custody, or replay failure blocks progression",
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
    with TemporaryDirectory(prefix="qc_theory_semantic_v11_") as workdir:
        parsed, receipt = await acall_llm_structured(
            MODEL,
            messages,
            response_model=CoreTheoryExtractionIR,
            model_justification=(
                "The model owns source interpretation; typed contracts own semantic "
                "constraints and deterministic code owns graph construction."
            ),
            reasoning_effort="medium",
            model_reasoning_effort="medium",
            task="qualitative_coding.theory_semantic_contract_v11.development",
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
    if json.loads(protocol_path.read_text()) != expected_protocol(
        repo_root, artifact_dir, max_budget
    ):
        raise ValueError("Frozen v11 protocol does not match execution")
    if json.loads(
        (artifact_dir / PROVIDER_SCHEMA_FILENAME).read_text()
    ) != provider_response_schema():
        raise ValueError("Frozen provider schema does not match the Codex transport")
    readiness = preflight()
    if not readiness["passed"]:
        raise ValueError(f"V11 preflight failed: {readiness}")
    prompt = build_prompt((repo_root / "docs/THEORY_ENCODING_GUIDE.md").read_text())
    try:
        extracted, receipt = await _call(prompt, max_budget)
        compiled = compile_theory_extraction(extracted)
        failures = semantic_failures(compiled)
        corruption_failures = (
            semantic_failures(corrupt(compiled)) if not failures else []
        )
        equivalence_failures = (
            semantic_failures(harmless_equivalent(compiled)) if not failures else []
        )
        passed = not failures and not equivalence_failures and bool(corruption_failures)
        result = {
            "schema_version": 1,
            "status": "completed",
            "protocol_sha256": _sha256(protocol_path),
            "response_schema_sha256": _sha256(artifact_dir / SCHEMA_FILENAME),
            "provider_response_schema_sha256": _sha256(
                artifact_dir / PROVIDER_SCHEMA_FILENAME
            ),
            "executed_revision": _git(repo_root, "rev-parse", "HEAD"),
            "trace_id": TRACE_ID,
            "preflight": readiness,
            "extracted_ir": extracted.model_dump(mode="json"),
            "compiled_theory": compiled.model_dump(mode="json"),
            "semantic_failures": failures,
            "corruption_failures": corruption_failures,
            "equivalence_failures": equivalence_failures,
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
            "provider_response_schema_sha256": _sha256(
                artifact_dir / PROVIDER_SCHEMA_FILENAME
            ),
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
    result = json.loads((artifact_dir / RUN_FILENAME).read_text())
    if result["protocol_sha256"] != _sha256(protocol_path):
        raise ValueError("Result is not bound to the frozen protocol")
    if result["response_schema_sha256"] != _sha256(artifact_dir / SCHEMA_FILENAME):
        raise ValueError("Result is not bound to the frozen response schema")
    if result["provider_response_schema_sha256"] != _sha256(
        artifact_dir / PROVIDER_SCHEMA_FILENAME
    ):
        raise ValueError("Result is not bound to the frozen provider schema")
    if json.loads(
        (artifact_dir / PROVIDER_SCHEMA_FILENAME).read_text()
    ) != provider_response_schema():
        raise ValueError("Frozen provider schema does not replay")
    if result["status"] != "completed":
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
    equivalence_failures = (
        semantic_failures(harmless_equivalent(compiled)) if not failures else []
    )
    passed = not failures and not equivalence_failures and bool(corruption_failures)
    decision = "request_independent_signoff" if passed else "revise_before_heldout"
    if (failures, corruption_failures, equivalence_failures, passed, decision) != (
        result["semantic_failures"],
        result["corruption_failures"],
        result["equivalence_failures"],
        result["passed"],
        result["decision"],
    ):
        raise ValueError("Saved semantic decision does not replay")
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
        _write(
            artifact_dir / PROVIDER_SCHEMA_FILENAME,
            _json(provider_response_schema()) + "\n",
        )
        protocol = expected_protocol(repo_root, artifact_dir, args.max_budget)
        _write(artifact_dir / PROTOCOL_FILENAME, _json(protocol) + "\n")
        print(_json(protocol))
    elif args.action == "preflight":
        result = preflight()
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
