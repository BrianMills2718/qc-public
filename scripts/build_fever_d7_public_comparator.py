#!/usr/bin/env python3
"""Build a local D7 public-comparator bundle from pinned FEVER files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.fever_d7_public_comparator import (
    build_fever_d7_public_comparator,
    write_fever_d7_public_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the pinned FEVER public-development D7 transfer comparator"
    )
    parser.add_argument("wiki_zip", help="Path to official fever_wiki_pages.zip")
    parser.add_argument("claims_dev_jsonl", help="Path to official fever_dev.jsonl")
    parser.add_argument("output_dir", help="New output directory")
    args = parser.parse_args(argv)

    try:
        bundle = build_fever_d7_public_comparator(
            args.wiki_zip,
            args.claims_dev_jsonl,
        )
        report = write_fever_d7_public_comparator_bundle(bundle, args.output_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps({"status": "ok", **report}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
