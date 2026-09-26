#!/usr/bin/env python3
"""Measure run-to-run stability of the NYC CRZ canary coverage stage.

The canary receipt reports one positive page count and an internally consistent
decision_set_sha256, which reads as authoritative. Two canary runs over the
identical byte-verified corpus, same model and batch size, disagreed (109 and
116 positive pages), so a single count is one sample rather than a property of
the corpus.

This runs the frozen-codebook application N times over one built corpus and
reports the per-run count plus which pages are stable across every run. It
makes live provider calls and writes only to the given output path; it produces
evidence about the benchmark and does not modify any receipt.
"""

from __future__ import annotations

import argparse
import asyncio
import datetime
import json
import pathlib

from qc_clean.core.nyc_crz_describe import (
    _prompt_prefix,
    build_page_corpus,
    load_protocol,
)
from qc_clean.core.thematic_coverage import run_frozen_codebook_application_async


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache-dir", type=pathlib.Path, required=True)
    parser.add_argument("--protocol", type=pathlib.Path, required=True)
    parser.add_argument("--source-unit-receipt", type=pathlib.Path, required=True)
    parser.add_argument("--output", type=pathlib.Path, required=True)
    parser.add_argument("--checkpoint-dir", type=pathlib.Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-justification", required=True)
    parser.add_argument("--runs", type=int, default=2)
    parser.add_argument("--batch-size", type=int, default=24)
    parser.add_argument("--max-budget", type=float, required=True)
    parser.add_argument("--budget-reservation", type=float, required=True)
    return parser


async def _one_run(corpus, protocol, args, label: str) -> dict:
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    trace_id = f"nyc-crz-coverage-stability-{label}-{stamp}"
    checkpoint = args.checkpoint_dir / f"stability_cov_{label}_{stamp}.json"
    coverage = await run_frozen_codebook_application_async(
        corpus.units,
        codebook=protocol.codebook(),
        source_sha256=corpus.source_unit_receipt.atom_set_sha256,
        model_name=args.model,
        model_justification=args.model_justification,
        trace_id=trace_id,
        max_budget=args.max_budget,
        budget_reservation=args.budget_reservation,
        checkpoint_file=checkpoint,
        policy_sha256=protocol.protocol_sha256,
        batch_size=args.batch_size,
        application_prompt_prefix=_prompt_prefix(protocol),
        num_retries=0,
        require_native_json_schema=True,
    )
    positives = sorted(item.unit_id for item in coverage.decisions if item.code_ids)
    return {
        "label": label,
        "trace_id": trace_id,
        "positive_count": len(positives),
        "decision_count": len(coverage.decisions),
        "positives": positives,
    }


async def main() -> int:
    args = _parser().parse_args()
    if args.runs < 2:
        raise ValueError("stability needs at least two runs")
    args.checkpoint_dir.mkdir(parents=True, exist_ok=True)
    protocol = load_protocol(args.protocol)
    corpus = build_page_corpus(
        args.cache_dir, source_unit_receipt_path=args.source_unit_receipt
    )
    print(f"corpus built: {len(corpus.units)} page units", flush=True)

    results = []
    for index in range(args.runs):
        label = f"r{index + 1}"
        result = await _one_run(corpus, protocol, args, label)
        print(
            f"{label}: {result['positive_count']} positive of "
            f"{result['decision_count']} ({result['trace_id']})",
            flush=True,
        )
        results.append(result)

    sets = [set(item["positives"]) for item in results]
    stable = set.intersection(*sets)
    union = set().union(*sets)
    counts = [item["positive_count"] for item in results]
    payload = {
        "schema_version": "qc.nyc_crz_coverage_stability.v1",
        "model_name": args.model,
        "batch_size": args.batch_size,
        "run_count": args.runs,
        "page_unit_count": len(corpus.units),
        "positive_counts": counts,
        "positive_count_min": min(counts),
        "positive_count_max": max(counts),
        "stable_positive_count": len(stable),
        "any_run_positive_count": len(union),
        "unstable_positive_count": len(union - stable),
        "unstable_pages": sorted(union - stable),
        "runs": [
            {k: v for k, v in item.items() if k != "positives"} for item in results
        ],
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print()
    print(f"counts per run: {counts}")
    print(f"stable across all runs: {len(stable)}")
    print(f"positive in at least one run: {len(union)}")
    print(f"unstable pages: {len(union - stable)}")
    print(f"wrote {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
