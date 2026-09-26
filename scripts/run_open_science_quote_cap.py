#!/usr/bin/env python3
"""Run the frozen Plan #280 paired quote-cap ablation."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import math
from pathlib import Path
from typing import Any

from qc_clean.core.open_science_end_to_end_comparison import compare_exact_regions
from qc_clean.core.open_science_quote_cap import (
    build_quote_cap_prompts,
    run_quote_cap_pair_async,
)


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _write_new(path: Path, value: Any) -> None:
    serialized = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(serialized)


async def _run(args: argparse.Namespace) -> None:
    names = (
        "prompts.json", "default_two.json", "expanded_five.json",
        "comparisons.json", "manifest.json",
    )
    collisions = [name for name in names if (args.output / name).exists()]
    if collisions:
        raise FileExistsError(f"Quote-cap output already exists: {collisions}")
    source = _read(args.source_state)
    prompts = build_quote_cap_prompts(source, protocol_seed=args.protocol_seed)
    args.output.mkdir(parents=True, exist_ok=True)
    _write_new(args.output / "prompts.json", prompts)

    def checkpoint(variant: str, result: dict[str, Any]) -> None:
        _write_new(args.output / f"{variant}.json", result)

    run = await run_quote_cap_pair_async(
        source, model_name=args.model, trace_id=args.trace_id,
        max_budget=args.max_budget, protocol_seed=args.protocol_seed,
        checkpoint=checkpoint,
    )
    # Gold is deliberately loaded only after both grounded model outputs exist.
    human = _read(args.human)
    comparisons = {
        variant: compare_exact_regions(result["state"], human)
        for variant, result in run["variants"].items()
    }
    manifest = {
        "schema_version": 1,
        "model_request": args.model,
        "trace_id": args.trace_id,
        "max_budget_usd": args.max_budget,
        "execution_order": run["execution_order"],
        "source_state_sha256": hashlib.sha256(args.source_state.read_bytes()).hexdigest(),
        "human_sha256": hashlib.sha256(args.human.read_bytes()).hexdigest(),
    }
    _write_new(args.output / "comparisons.json", comparisons)
    _write_new(args.output / "manifest.json", manifest)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source_state", type=Path)
    parser.add_argument("human", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--model", default="openrouter/deepseek/deepseek-v4-flash")
    parser.add_argument("--trace-id", default="qualitative_coding/open-science-quote-cap-v1")
    parser.add_argument("--max-budget", type=float, default=1.0)
    parser.add_argument("--protocol-seed", default="plan280-open-science-quote-cap-v1")
    args = parser.parse_args()
    if not math.isfinite(args.max_budget) or args.max_budget <= 0:
        parser.error("--max-budget must be finite and positive")
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
