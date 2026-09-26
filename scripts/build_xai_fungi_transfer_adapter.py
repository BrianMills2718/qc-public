#!/usr/bin/env python3
"""Build the pinned local XAI-FUNGI transfer-substrate bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_transfer_adapter import (
    build_xai_fungi_transfer_bundle,
    write_xai_fungi_transfer_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build the pinned XAI-FUNGI transfer-substrate bundle"
    )
    parser.add_argument(
        "source_dir", help="Directory containing the six pinned release files"
    )
    parser.add_argument("output_dir", help="New local output directory")
    args = parser.parse_args(argv)
    try:
        bundle = build_xai_fungi_transfer_bundle(args.source_dir)
        report = write_xai_fungi_transfer_bundle(bundle, args.output_dir)
    except ValueError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
