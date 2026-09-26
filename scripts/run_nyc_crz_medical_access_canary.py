#!/usr/bin/env python3
"""Preflight or execute the all-six-hearing NYC medical-access canary."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qc_clean.core.nyc_crz_describe import (  # noqa: E402
    DEFAULT_BATCH_SIZE,
    DEFAULT_MAX_APPLICATION_CALLS,
    DEFAULT_MAX_PROMPT_CHARS,
    build_page_corpus,
    load_protocol,
    preflight_canary,
    run_medical_access_canary_async,
    write_canary_receipt,
)
from qc_clean.core.nyc_crz_corpus import file_sha256  # noqa: E402
from qc_clean.core.nyc_crz_transcript import CORPUS_RECEIPT_SHA256  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[1]


def _portable_ref(path: Path) -> str:
    resolved = path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT).as_posix()
    except ValueError as exc:
        raise ValueError(f"Receipt authority path must be inside the repository: {path}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--corpus-receipt", type=Path, required=True)
    parser.add_argument("--source-unit-receipt", type=Path, required=True)
    parser.add_argument("--receipt-output", type=Path, required=True)
    parser.add_argument("--coverage-checkpoint", type=Path, required=True)
    parser.add_argument("--narrow-checkpoint", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-justification", required=True)
    parser.add_argument("--narrow-model")
    parser.add_argument("--narrow-model-justification")
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--max-budget", type=float, required=True)
    parser.add_argument("--budget-reservation", type=float, required=True)
    parser.add_argument("--batch-size", type=int, default=DEFAULT_BATCH_SIZE)
    parser.add_argument("--narrow-batch-size", type=int)
    parser.add_argument("--narrow-retries", type=int, default=0)
    parser.add_argument(
        "--max-prompt-chars", type=int, default=DEFAULT_MAX_PROMPT_CHARS
    )
    parser.add_argument(
        "--max-application-calls",
        type=int,
        default=DEFAULT_MAX_APPLICATION_CALLS,
    )
    parser.add_argument(
        "--preflight",
        action="store_true",
        help="Validate the exact corpus and rendered call bounds without a provider call.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    corpus_receipt_sha256 = file_sha256(args.corpus_receipt)
    if corpus_receipt_sha256 != CORPUS_RECEIPT_SHA256:
        raise ValueError("NYC CRZ corpus receipt digest mismatch")
    protocol = load_protocol(args.protocol)
    corpus = build_page_corpus(
        args.cache_dir,
        source_unit_receipt_path=args.source_unit_receipt,
    )
    preflight = preflight_canary(
        corpus,
        protocol,
        batch_size=args.batch_size,
        max_prompt_chars=args.max_prompt_chars,
        max_application_calls=args.max_application_calls,
    )
    if args.preflight:
        print(json.dumps(preflight.model_dump(mode="json"), indent=2, sort_keys=True))
        return 0
    if args.receipt_output.exists():
        raise ValueError(f"Refusing to overwrite receipt: {args.receipt_output}")
    result = asyncio.run(
        run_medical_access_canary_async(
            corpus,
            protocol,
            model_name=args.model,
            model_justification=args.model_justification,
            narrow_model_name=args.narrow_model,
            narrow_model_justification=args.narrow_model_justification,
            trace_id=args.trace_id,
            max_budget=args.max_budget,
            budget_reservation=args.budget_reservation,
            coverage_checkpoint=args.coverage_checkpoint,
            narrow_checkpoint=args.narrow_checkpoint,
            corpus_receipt_ref=_portable_ref(args.corpus_receipt),
            corpus_receipt_sha256=corpus_receipt_sha256,
            source_unit_receipt_ref=_portable_ref(args.source_unit_receipt),
            batch_size=args.batch_size,
            narrow_batch_size=args.narrow_batch_size,
            narrow_retries=args.narrow_retries,
            max_prompt_chars=args.max_prompt_chars,
            max_application_calls=args.max_application_calls,
        )
    )
    write_canary_receipt(result.receipt, args.receipt_output)
    print(
        json.dumps(
            {
                "receipt": str(args.receipt_output),
                "status": result.receipt.status,
                "page_unit_count": result.receipt.page_unit_count,
                "positive_page_count": result.receipt.positive_page_count,
                "evidence_span_count": result.receipt.evidence_span_count,
                "trace_id": result.receipt.trace_id,
            },
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
