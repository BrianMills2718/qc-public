#!/usr/bin/env python3
"""Run Plan #278's zero-call fixed-budget sparse-selection diagnostic."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from qc_clean.core.open_science_end_to_end_comparison import compare_exact_regions
from qc_clean.core.open_science_sparse_selection import (
    select_character_budgeted_lexical_applications,
    select_lexical_applications,
)
from qc_clean.schemas.domain import ProjectState


def _read(path: Path) -> dict[str, Any]:
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _write_new(path: Path, value: Any) -> None:
    serialized = json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    with path.open("x", encoding="utf-8") as handle:
        handle.write(serialized)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("human", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--budget", type=int, default=20)
    parser.add_argument("--preserve-baseline-lengths", action="store_true")
    args = parser.parse_args()
    names = ("selection.json", "comparisons.json", "manifest.json")
    collisions = [name for name in names if (args.output / name).exists()]
    if collisions:
        raise FileExistsError(f"Sparse-selection output already exists: {collisions}")
    state_payload, human = _read(args.state), _read(args.human)
    state = ProjectState.model_validate(state_payload)
    if args.preserve_baseline_lengths:
        if args.budget != len(state.code_applications):
            parser.error("--budget must equal baseline application count in length mode")
        selection = select_character_budgeted_lexical_applications(
            state, state.code_applications
        )
    else:
        selection = select_lexical_applications(state, budget=args.budget)
    candidate_payload = state.model_dump(mode="json")
    candidate_payload["code_applications"] = selection["applications"]
    candidate = ProjectState.model_validate(candidate_payload)
    comparisons = {
        "baseline": compare_exact_regions(state, human),
        "candidate": compare_exact_regions(candidate, human),
    }
    manifest = {
        "schema_version": 1,
        "method": selection["method"],
        "budget": args.budget,
        "model_calls": 0,
        "cost_usd": 0.0,
        "state_sha256": hashlib.sha256(args.state.read_bytes()).hexdigest(),
        "human_sha256": hashlib.sha256(args.human.read_bytes()).hexdigest(),
    }
    args.output.mkdir(parents=True, exist_ok=True)
    _write_new(args.output / "selection.json", selection)
    _write_new(args.output / "comparisons.json", comparisons)
    _write_new(args.output / "manifest.json", manifest)


if __name__ == "__main__":
    main()
