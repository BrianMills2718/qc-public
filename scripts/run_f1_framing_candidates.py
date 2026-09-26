#!/usr/bin/env python3
"""Run the real F1 candidate-coding stage from explicit governed inputs."""

from __future__ import annotations

import argparse
import asyncio
from pathlib import Path
import subprocess
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.f1_framing_inputs import load_f1_inputs
from qc_clean.core.f1_framing_runner import run_f1_candidates


def _parser() -> argparse.ArgumentParser:
    """Build an explicit CLI; no sibling-repository paths are assumed."""

    parser = argparse.ArgumentParser()
    parser.add_argument("--source-packet", type=Path, required=True)
    parser.add_argument("--study-specification", type=Path, required=True)
    parser.add_argument("--source-windows", type=Path, required=True)
    parser.add_argument("--theory-artifact", type=Path, required=True)
    parser.add_argument("--prompt", type=Path, default=Path("qc_clean/prompts/f1_framing.yaml"))
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="openrouter/deepseek/deepseek-v4-flash")
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--max-budget-usd", type=float, default=3.0)
    return parser


def main() -> int:
    """Resolve exact inputs, run candidates, and write a content-free package."""

    args = _parser().parse_args()
    inputs = load_f1_inputs(
        source_packet_path=args.source_packet,
        study_specification_path=args.study_specification,
        source_windows_path=args.source_windows,
        theory_artifact_path=args.theory_artifact,
    )
    code_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()
    package = asyncio.run(
        run_f1_candidates(
            inputs=inputs,
            prompt_path=args.prompt,
            model=args.model,
            code_commit=code_commit,
            trace_id=args.trace_id,
            max_budget_usd=args.max_budget_usd,
            run_id=args.run_id,
        )
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(package.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(
        f"wrote {len(package.candidates)} candidates to {args.output}; "
        f"cost=${package.cash_cost_usd:.6f}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
