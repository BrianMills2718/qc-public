#!/usr/bin/env python3
"""Run fixed-codebook D3 predictions over an adapter-built comparator."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.fixed_codebook_d3_runner import (
    DEFAULT_PROMPT_PROFILE,
    OTHER_REFLECTION_PROMPT_PROFILE,
    run_fixed_codebook_d3_async,
    write_fixed_codebook_runner_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run bounded fixed-codebook D3 predictions")
    parser.add_argument("comparator_dir", type=Path)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", default="deepseek/deepseek-chat")
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--max-segments", type=int)
    parser.add_argument(
        "--trace-id", default="qualitative_coding/d3-fixed-codebook/annomi-v1"
    )
    parser.add_argument("--max-budget", type=float, default=1.0)
    parser.add_argument("--max-concurrency", type=int, default=8)
    parser.add_argument("--require-provider-parameters", action="store_true")
    parser.add_argument("--provider-only", action="append", default=[])
    parser.add_argument("--checkpoint-file", type=Path)
    parser.add_argument(
        "--prompt-profile",
        choices=[DEFAULT_PROMPT_PROFILE, OTHER_REFLECTION_PROMPT_PROFILE],
        default=DEFAULT_PROMPT_PROFILE,
    )
    args = parser.parse_args(argv)
    try:
        bundle = asyncio.run(
            run_fixed_codebook_d3_async(
                args.comparator_dir,
                model_name=args.model,
                batch_size=args.batch_size,
                max_segments=args.max_segments,
                trace_id=args.trace_id,
                max_budget=args.max_budget,
                prompt_profile=args.prompt_profile,
                max_concurrency=args.max_concurrency,
                require_provider_parameters=args.require_provider_parameters,
                provider_only=args.provider_only,
                checkpoint_file=args.checkpoint_file,
            )
        )
        report = write_fixed_codebook_runner_bundle(bundle, args.output_dir)
    except (ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps({"status": "ok", **report}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
