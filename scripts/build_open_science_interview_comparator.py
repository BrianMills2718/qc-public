#!/usr/bin/env python3
"""Build the pinned local Open Science interview comparator bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_interview_comparator import (
    build_open_science_interview_comparator,
    write_open_science_interview_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the pinned Open Science interview comparator bundle"
    )
    parser.add_argument("source_dir", help="Directory containing A02-A26 TXT files and coded CSV")
    parser.add_argument("metadata_json", help="Pinned Zenodo record metadata JSON")
    parser.add_argument("output_dir", help="New local output directory")
    args = parser.parse_args(argv)
    try:
        bundle = build_open_science_interview_comparator(
            args.source_dir, args.metadata_json
        )
        report = write_open_science_interview_comparator_bundle(bundle, args.output_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
