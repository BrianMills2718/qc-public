#!/usr/bin/env python3
"""Finalize a complete human sanitizer response into a strict run request."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from pydantic import ValidationError

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.sanitization import SanitizationError
from qc_clean.core.sanitization_review import (
    SanitizationReviewResponseV1,
    finalize_sanitization_review,
)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for strict review-response finalization."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", help="Restricted review workspace")
    parser.add_argument("response", help="Completed sanitization review response JSON")
    parser.add_argument("--output", required=True, help="Final sanitizer run request JSON")
    parser.add_argument("--producer-commit", required=True, help="Producer commit or label")
    parser.add_argument(
        "--generation-command",
        required=True,
        help="Command that will generate the local-only package",
    )
    args = parser.parse_args(argv)

    try:
        response = SanitizationReviewResponseV1.model_validate_json(
            Path(args.response).read_text(encoding="utf-8")
        )
        request = finalize_sanitization_review(
            review_workspace=args.workspace,
            response=response,
            output_path=args.output,
            producer_commit=args.producer_commit,
            generation_command=args.generation_command,
        )
    except (OSError, ValidationError, SanitizationError) as exc:
        code = exc.code if isinstance(exc, SanitizationError) else "invalid_response"
        print(json.dumps({
            "status": "fail",
            "code": code,
            "message": str(exc),
        }), file=sys.stderr)
        return 1

    print(json.dumps({
        "status": "pass",
        "package_type": request.package_type,
        "document_count": len(request.sources),
        "candidate_count": len(request.candidates),
        "decision_count": len(request.decisions),
        "reviewer": response.reviewer,
        "output": args.output,
        "next_gate": "sanitize_run",
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
