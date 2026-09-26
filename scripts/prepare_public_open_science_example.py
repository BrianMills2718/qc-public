#!/usr/bin/env python3
"""Build or verify a standalone public Open Science example package."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path: sys.path.insert(0, str(REPO_ROOT))
from qc_clean.core.public_demo import verify_public_example, write_public_example_package
parser = argparse.ArgumentParser()
parser.add_argument("--output", type=Path, required=True)
parser.add_argument("--source-state", type=Path)
parser.add_argument("--comparison-from", type=Path)
parser.add_argument("--check", action="store_true")
args = parser.parse_args()
if args.check:
    if args.source_state or args.comparison_from:
        parser.error("--source-state and --comparison-from are invalid when checking")
    result = {"verification": verify_public_example(args.output).model_dump(mode="json")}
else:
    if not args.source_state: parser.error("--source-state is required when building")
    result = {"manifest": write_public_example_package(args.source_state, args.output, comparison_source=args.comparison_from).model_dump(mode="json"), "verification": verify_public_example(args.output).model_dump(mode="json")}
print(json.dumps(result, indent=2, sort_keys=True))
