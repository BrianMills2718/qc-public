#!/usr/bin/env python3
"""Reset or verify the credential-free local demo release."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.demo_release import (
    write_demo_release_manifest,
    verify_demo_release,
)
from scripts.build_reviewer_demo import build_reviewer_demo


DEFAULT_OUTPUT = Path("test_output/demo_release")


def prepare(output_dir: Path) -> dict:
    """Rebuild the owned fixture state and return its verified release report."""
    root = output_dir.resolve()
    build_reviewer_demo(root)
    manifest = write_demo_release_manifest(root)
    verification = verify_demo_release(root)
    return {
        "manifest": manifest.model_dump(mode="json"),
        "verification": verification.model_dump(mode="json"),
        "output_dir": str(root),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Verify an existing release without rebuilding it.",
    )
    args = parser.parse_args()
    if args.check:
        result = {
            "output_dir": str(args.output.resolve()),
            "verification": verify_demo_release(
                args.output
            ).model_dump(mode="json"),
        }
    else:
        result = prepare(args.output)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
