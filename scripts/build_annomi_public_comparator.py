#!/usr/bin/env python3
"""Build a local D3 public-comparator bundle from pinned AnnoMI CSV files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.annomi_public_comparator import (
    ANNOMI_FULL_SHA256,
    ANNOMI_SIMPLE_SHA256,
    build_annomi_public_comparator,
    write_annomi_public_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the pinned AnnoMI ten-rater D3 public comparator"
    )
    parser.add_argument("full_csv", help="Path to AnnoMI-full.csv")
    parser.add_argument("simple_csv", help="Path to AnnoMI-simple.csv")
    parser.add_argument("output_dir", help="New output directory")
    parser.add_argument(
        "--transcript-id",
        action="append",
        dest="transcript_ids",
        help=(
            "Explicit single-rater transcript ID to include; repeat for each ID. "
            "Omit to preserve the seven-dialogue ten-rater default."
        ),
    )
    args = parser.parse_args(argv)
    try:
        bundle = build_annomi_public_comparator(
            args.full_csv,
            args.simple_csv,
            expected_full_sha256=ANNOMI_FULL_SHA256,
            expected_simple_sha256=ANNOMI_SIMPLE_SHA256,
            transcript_ids=args.transcript_ids,
        )
        report = write_annomi_public_comparator_bundle(bundle, args.output_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps({"status": "ok", **report}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
