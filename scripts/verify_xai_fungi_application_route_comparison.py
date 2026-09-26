#!/usr/bin/env python3
"""Verify a local Plan #293 XAI-FUNGI route-comparison bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_application_route_comparison import (
    verify_route_comparison_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify Plan #293 XAI-FUNGI application route comparison"
    )
    parser.add_argument("bundle_dir")
    args = parser.parse_args(argv)
    try:
        report = verify_route_comparison_bundle(args.bundle_dir)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
