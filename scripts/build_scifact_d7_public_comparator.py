#!/usr/bin/env python3
"""Build a local D7 public-comparator bundle from pinned SciFact files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.scifact_d7_public_comparator import (
    build_scifact_d7_public_comparator,
    write_scifact_d7_public_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the pinned SciFact public-development D7 comparator"
    )
    parser.add_argument("corpus_jsonl", help="Path to official corpus.jsonl")
    parser.add_argument("claims_dev_jsonl", help="Path to official claims_dev.jsonl")
    parser.add_argument("output_dir", help="New output directory")
    args = parser.parse_args(argv)

    try:
        bundle = build_scifact_d7_public_comparator(
            args.corpus_jsonl,
            args.claims_dev_jsonl,
        )
        report = write_scifact_d7_public_comparator_bundle(bundle, args.output_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps({"status": "ok", **report}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
