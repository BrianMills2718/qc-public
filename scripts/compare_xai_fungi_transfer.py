#!/usr/bin/env python3
"""Run frozen Plan #289 semantic and participant-prevalence comparison."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_transfer_comparison import (
    run_xai_fungi_transfer_comparison,
    write_xai_fungi_comparison_bundle,
)
from qc_clean.core.xai_fungi_transfer_execution import DEFAULT_OBSERVABILITY_DB


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run frozen Plan #289 XAI-FUNGI aggregate comparison"
    )
    parser.add_argument("system_bundle")
    parser.add_argument("source_bundle")
    parser.add_argument("preflight_dir")
    parser.add_argument("semantic_checkpoint")
    parser.add_argument("output_dir")
    parser.add_argument("--observability-db", default=str(DEFAULT_OBSERVABILITY_DB))
    args = parser.parse_args(argv)
    try:
        package = asyncio.run(
            run_xai_fungi_transfer_comparison(
                args.system_bundle,
                args.source_bundle,
                args.preflight_dir,
                args.semantic_checkpoint,
                observability_db=args.observability_db,
            )
        )
        report = write_xai_fungi_comparison_bundle(package, args.output_dir)
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
