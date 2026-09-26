#!/usr/bin/env python3
"""Build the frozen CounselChat MITI D3 public comparator."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.counselchat_miti_public_comparator import (
    COUNSELCHAT_CSV_SHA256,
    build_counselchat_miti_public_comparator,
    write_counselchat_miti_public_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the frozen CounselChat MITI comparator"
    )
    parser.add_argument("source_csv", help="Path to the pinned MI Dataset.csv")
    parser.add_argument("output_dir", help="New output directory")
    args = parser.parse_args(argv)
    try:
        bundle = build_counselchat_miti_public_comparator(
            args.source_csv, expected_csv_sha256=COUNSELCHAT_CSV_SHA256
        )
        report = write_counselchat_miti_public_comparator_bundle(
            bundle, args.output_dir
        )
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps({"status": "ok", **report}, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
