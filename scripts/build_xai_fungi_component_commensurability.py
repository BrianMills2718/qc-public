#!/usr/bin/env python3
"""Build the zero-call Plan #291 component commensurability bundle."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.xai_fungi_component_commensurability import (
    build_xai_fungi_component_commensurability,
    write_xai_fungi_component_commensurability_bundle,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build Plan #291 XAI-FUNGI component commensurability"
    )
    parser.add_argument("failure_localization_bundle")
    parser.add_argument("output_dir")
    args = parser.parse_args(argv)
    try:
        package = build_xai_fungi_component_commensurability(
            args.failure_localization_bundle
        )
        report = write_xai_fungi_component_commensurability_bundle(
            package, args.output_dir
        )
    except (OSError, ValueError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
