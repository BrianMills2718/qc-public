#!/usr/bin/env python3
"""Verify a local Open Science interview comparator bundle."""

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
    verify_open_science_interview_comparator_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify a local Open Science interview comparator bundle"
    )
    parser.add_argument("bundle_dir", help="Comparator bundle directory")
    args = parser.parse_args(argv)
    try:
        report = verify_open_science_interview_comparator_bundle(args.bundle_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
