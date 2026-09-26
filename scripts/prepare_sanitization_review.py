#!/usr/bin/env python3
"""Prepare a deterministic restricted sanitizer review packet."""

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
    SanitizationReviewRequestV1,
    prepare_sanitization_review,
)


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for review-packet preparation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("request", help="Strict sanitization_review_request JSON")
    parser.add_argument("--workspace", required=True, help="Restricted review workspace")
    args = parser.parse_args(argv)

    try:
        payload = json.loads(Path(args.request).read_text(encoding="utf-8"))
        request = SanitizationReviewRequestV1.model_validate(payload)
        packet = prepare_sanitization_review(request, workspace=args.workspace)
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
        "state": packet.state,
        "document_count": len(packet.documents),
        "candidate_count": packet.candidate_count,
        "workspace": args.workspace,
        "next_gate": "human_decisions_required",
        "caveat": packet.caveats[1],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
