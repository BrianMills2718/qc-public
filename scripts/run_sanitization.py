#!/usr/bin/env python3
"""Run one explicit governed plain-text sanitization request."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.sanitization import (
    SanitizationError,
    SanitizationRunRequestV1,
    run_plain_text_sanitization,
)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for one complete governed sanitization revision."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="Strict sanitization_run_request JSON file")
    parser.add_argument("--workspace", required=True, help="Restricted workspace directory")
    parser.add_argument("--output", required=True, help="Separate release package directory")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(Path(args.request).read_text(encoding="utf-8"))
        request = SanitizationRunRequestV1.model_validate(payload)
        manifest = run_plain_text_sanitization(
            request,
            restricted_workspace=args.workspace,
            package_dir=args.output,
        )
    except (OSError, json.JSONDecodeError, ValidationError, SanitizationError) as exc:
        code = exc.code if isinstance(exc, SanitizationError) else "invalid_request"
        print(json.dumps({
            "status": "fail",
            "code": code,
            "message": str(exc),
        }), file=sys.stderr)
        return 1

    print(json.dumps({
        "status": "pass",
        "package_type": manifest.package_type,
        "release_class": manifest.release_class,
        "document_count": manifest.document_count,
        "transformation_count": manifest.transformation_count,
        "manifest_sha256": manifest.manifest_sha256,
        "output": args.output,
        "caveat": manifest.caveats[0],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
