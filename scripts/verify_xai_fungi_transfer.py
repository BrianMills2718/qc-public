#!/usr/bin/env python3
"""Verify a complete Plan #289 XAI-FUNGI system bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_transfer_execution import (
    verify_xai_fungi_system_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Plan #289 system bundle")
    parser.add_argument("system_bundle")
    parser.add_argument("source_bundle")
    parser.add_argument("preflight_dir")
    parser.add_argument("--checkpoint")
    args = parser.parse_args(argv)
    try:
        report = verify_xai_fungi_system_bundle(
            args.system_bundle,
            args.source_bundle,
            args.preflight_dir,
            args.checkpoint,
        )
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
