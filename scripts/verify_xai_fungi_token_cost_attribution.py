#!/usr/bin/env python3
"""Verify and reproduce a Plan #292 token/cost attribution bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_token_cost_attribution import (
    verify_xai_fungi_token_cost_attribution_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Verify Plan #292 cost attribution")
    parser.add_argument("bundle")
    parser.add_argument("source_bundle")
    parser.add_argument("preflight")
    parser.add_argument("system_bundle")
    parser.add_argument("comparison_bundle")
    parser.add_argument("inference_checkpoint")
    parser.add_argument("semantic_checkpoint")
    parser.add_argument("observability_db")
    args = parser.parse_args(argv)
    try:
        report = verify_xai_fungi_token_cost_attribution_bundle(
            args.bundle,
            source_bundle_dir=args.source_bundle,
            preflight_dir=args.preflight,
            system_bundle_dir=args.system_bundle,
            comparison_bundle_dir=args.comparison_bundle,
            inference_checkpoint_file=args.inference_checkpoint,
            semantic_checkpoint_file=args.semantic_checkpoint,
            observability_db=args.observability_db,
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
