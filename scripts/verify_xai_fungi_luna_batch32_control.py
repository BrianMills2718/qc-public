#!/usr/bin/env python3
"""Verify a local Plan #294 Luna batch-32 control bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_luna_batch32_control import (
    verify_luna_batch32_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Plan #294 Luna batch-32 control")
    parser.add_argument("bundle_dir")
    args = parser.parse_args(argv)
    try:
        report = verify_luna_batch32_bundle(args.bundle_dir)
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
