#!/usr/bin/env python3
"""Attach the verified Plan #339 comparison to a public example package."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.public_demo import (  # noqa: E402
    verify_public_example,
    write_public_comparison_package,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--example-root", type=Path, required=True)
    parser.add_argument("--protocol", type=Path, required=True)
    parser.add_argument("--super-analysis", type=Path, required=True)
    parser.add_argument("--researcher-analysis", type=Path, required=True)
    parser.add_argument("--terra-readout", type=Path, required=True)
    parser.add_argument("--gemini-readout", type=Path, required=True)
    args = parser.parse_args()

    comparison = write_public_comparison_package(
        args.example_root,
        protocol_path=args.protocol,
        super_analysis_path=args.super_analysis,
        researcher_analysis_path=args.researcher_analysis,
        terra_readout_path=args.terra_readout,
        gemini_readout_path=args.gemini_readout,
    )
    verification = verify_public_example(args.example_root)
    print(
        json.dumps(
            {
                "comparison": comparison.model_dump(mode="json"),
                "verification": verification.model_dump(mode="json"),
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
