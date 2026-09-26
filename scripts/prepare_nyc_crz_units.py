#!/usr/bin/env python3
"""Replay the frozen NYC hearing corpus into a content-free unit receipt."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qc_clean.core.nyc_crz_transcript import (  # noqa: E402
    build_source_units,
    write_source_unit_receipt,
)

DEFAULT_CORPUS_RECEIPT = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "benchmarks"
    / "nyc_crz_describe_v1_2026_08_14"
    / "corpus_receipt.json"
)
DEFAULT_OUTPUT = DEFAULT_CORPUS_RECEIPT.with_name("source_unit_receipt.json")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cache-dir", type=Path, required=True)
    parser.add_argument(
        "--corpus-receipt", type=Path, default=DEFAULT_CORPUS_RECEIPT
    )
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    _, receipt = build_source_units(
        args.cache_dir, corpus_receipt_path=args.corpus_receipt
    )
    write_source_unit_receipt(receipt, args.output)
    print(
        f"validated {receipt.total_printed_line_atoms} printed-line atoms "
        f"across {receipt.total_pages} pages -> {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
