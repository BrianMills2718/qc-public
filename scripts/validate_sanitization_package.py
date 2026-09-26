#!/usr/bin/env python3
"""Validate a sanitized corpus package and its artifact hashes."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.sanitization import load_and_verify_sanitized_package


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for sanitized package verification."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", help="Sanitized corpus package directory")
    args = parser.parse_args(argv)

    report = load_and_verify_sanitized_package(args.package)
    stream = sys.stdout if report.status == "pass" else sys.stderr
    print(json.dumps(report.model_dump(mode="json"), indent=2), file=stream)
    return 0 if report.status == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
