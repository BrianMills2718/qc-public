#!/usr/bin/env python3
"""Build the zero-call Plan #292 token/cost attribution bundle."""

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
    build_xai_fungi_token_cost_attribution,
    write_xai_fungi_token_cost_attribution_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build Plan #292 cost attribution")
    parser.add_argument("source_bundle")
    parser.add_argument("preflight")
    parser.add_argument("system_bundle")
    parser.add_argument("comparison_bundle")
    parser.add_argument("inference_checkpoint")
    parser.add_argument("semantic_checkpoint")
    parser.add_argument("observability_db")
    parser.add_argument("output_dir")
    args = parser.parse_args(argv)
    try:
        package = build_xai_fungi_token_cost_attribution(
            args.source_bundle,
            args.preflight,
            args.system_bundle,
            args.comparison_bundle,
            args.inference_checkpoint,
            args.semantic_checkpoint,
            args.observability_db,
        )
        report = write_xai_fungi_token_cost_attribution_bundle(
            package, args.output_dir
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
