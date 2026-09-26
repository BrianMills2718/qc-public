#!/usr/bin/env python3
"""Verify and reproduce a local XAI-FUNGI transfer unit preflight."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.transfer_unit_projection import (
    verify_xai_fungi_transfer_preflight,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify and reproduce an XAI-FUNGI transfer unit preflight"
    )
    parser.add_argument("preflight_dir", help="Local preflight directory")
    parser.add_argument("source_bundle", help="Verified local Plan #287 bundle")
    args = parser.parse_args(argv)
    try:
        report = verify_xai_fungi_transfer_preflight(
            args.preflight_dir, args.source_bundle
        )
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
