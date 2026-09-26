#!/usr/bin/env python3
"""Run the frozen local-only Plan #277 comparison after pipeline completion."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from qc_clean.core.llm.llm_handler import LLMHandler
from qc_clean.core.open_science_end_to_end_comparison import (
    SemanticJudgeResponse,
    build_dual_orientation_prompts,
    compare_exact_regions,
    lexical_baseline,
    validate_semantic_judge_response,
)


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _write_new(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(serialized)


def _semantic_inputs(
    state: dict[str, Any], human: dict[str, Any], article: dict[str, Any]
) -> dict[str, list[dict[str, str]]]:
    applications: dict[str, list[str]] = {}
    for app in human["applications"]:
        applications.setdefault(app["code_id"], []).append(app["quote_text"])
    human_items = []
    for code in human["human_codes"]:
        examples = sorted(applications.get(code["id"], []))[:3]
        bounded = [" ".join(value.split())[:240] for value in examples]
        human_items.append({
            "id": code["id"],
            "title": code["name"],
            "description": f"applications={len(applications.get(code['id'], []))}; examples={bounded}",
        })
    system_codes = [{
        "id": code["id"], "title": code["name"],
        "description": code.get("description") or code["name"],
    } for code in state["codebook"]["codes"]]
    system_findings = [{
        "id": f"system-finding-{index:02d}", "title": value, "description": value,
    } for index, value in enumerate(state["synthesis"]["key_findings"], start=1)]
    article_findings = [{
        "id": value["id"], "title": value["summary"], "description": value["summary"],
    } for value in article["findings"]]
    return {
        "system_codes": system_codes, "human_categories": human_items,
        "system_findings": system_findings, "article_findings": article_findings,
    }


async def _run(args: argparse.Namespace) -> None:
    output_names = (
        "exact_regions.json", "semantic_inputs.json", "semantic_prompts.json",
        "lexical_baseline.json", "semantic_responses.json", "manifest.json",
    )
    collisions = [name for name in output_names if (args.output / name).exists()]
    if collisions:
        raise FileExistsError(f"Comparison output already exists: {collisions}")
    state, human, article = _read(args.state), _read(args.human), _read(args.article)
    inputs = _semantic_inputs(state, human, article)
    exact = compare_exact_regions(state, human)
    code_prompts = build_dual_orientation_prompts(
        inputs["system_codes"], inputs["human_categories"],
        comparison_kind="code_category", protocol_seed=args.protocol_seed,
    )
    finding_prompts = build_dual_orientation_prompts(
        inputs["system_findings"], inputs["article_findings"],
        comparison_kind="published_finding", protocol_seed=args.protocol_seed,
    )
    lexical = {
        "code_category": lexical_baseline(inputs["system_codes"], inputs["human_categories"]),
        "published_finding": lexical_baseline(inputs["system_findings"], inputs["article_findings"]),
    }
    llm = LLMHandler(
        model_name=args.model,
        temperature=0.0,
        max_retries=0,
        model_justification=(
            "Use the selected semantic comparison model for this frozen "
            "open-science evaluation condition."
        ),
    )
    responses: dict[str, list[dict[str, Any]]] = {}
    for kind, prompts, left_key, right_key in (
        ("code_category", code_prompts, "system_codes", "human_categories"),
        ("published_finding", finding_prompts, "system_findings", "article_findings"),
    ):
        responses[kind] = []
        for record in prompts["records"]:
            left_as_a = record["orientation"] == "left_as_a"
            a = inputs[left_key] if left_as_a else inputs[right_key]
            b = inputs[right_key] if left_as_a else inputs[left_key]
            parsed = await llm.extract_structured(
                record["prompt"], SemanticJudgeResponse, max_tokens=10000,
                task="qualitative_coding.open_science_semantic_judge",
                trace_id=args.trace_id, max_budget=args.max_budget,
            )
            validated = validate_semantic_judge_response(
                parsed, item_a_ids=[x["id"] for x in a], item_b_ids=[x["id"] for x in b]
            )
            responses[kind].append({
                "orientation": record["orientation"],
                "prompt_sha256": record["prompt_sha256"], "response": validated,
            })
    manifest = {
        "schema_version": 1, "model_request": args.model,
        "trace_id": args.trace_id, "max_budget_usd": args.max_budget,
        "input_sha256": hashlib.sha256(json.dumps(inputs, sort_keys=True).encode()).hexdigest(),
    }
    _write_new(args.output / "exact_regions.json", exact)
    _write_new(args.output / "semantic_inputs.json", inputs)
    _write_new(args.output / "semantic_prompts.json", {
        "code_category": code_prompts, "published_finding": finding_prompts,
    })
    _write_new(args.output / "lexical_baseline.json", lexical)
    _write_new(args.output / "semantic_responses.json", responses)
    _write_new(args.output / "manifest.json", manifest)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("human", type=Path)
    parser.add_argument("article", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", default="openrouter/deepseek/deepseek-v4-flash")
    parser.add_argument("--max-budget", type=float, default=2.0)
    parser.add_argument("--trace-id", default="qualitative_coding/open-science-semantic-v1")
    parser.add_argument("--protocol-seed", default="plan277-open-science-semantic-v1")
    args = parser.parse_args()
    if not math.isfinite(args.max_budget) or args.max_budget <= 0:
        parser.error("--max-budget must be finite and positive")
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
