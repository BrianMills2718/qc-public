#!/usr/bin/env python3
"""Write an aggregate-only D7 retrieval error-localization report."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Sequence

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.d7_error_localization import localize_d7_retrieval_errors


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Localize D7 retrieval errors without per-unit output"
    )
    parser.add_argument("gold", type=Path, help="Versioned D7 gold package")
    parser.add_argument("predictions", type=Path, help="D7 retrieval prediction package")
    parser.add_argument("output", type=Path, help="New aggregate JSON output file")
    parser.add_argument("--baseline-name", help="Baseline name for multi-baseline packages")
    args = parser.parse_args(argv)
    if args.output.exists():
        print(json.dumps({"status": "error", "error": f"Output already exists: {args.output}"}))
        return 1
    try:
        gold = _load_json(args.gold, "gold")
        predictions = _load_json(args.predictions, "predictions")
        report = localize_d7_retrieval_errors(
            gold,
            predictions,
            gold_file_sha256=_sha256_file(args.gold),
            prediction_file_sha256=_sha256_file(args.predictions),
            baseline_name=args.baseline_name,
        )
        encoded = (json.dumps(report, indent=2, sort_keys=True) + "\n").encode("utf-8")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(encoded)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(
        json.dumps(
            {
                "status": "ok",
                "output": str(args.output),
                "output_sha256": hashlib.sha256(encoded).hexdigest(),
                "report": report,
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def _load_json(path: Path, label: str) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Could not read D7 localization {label} file {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"D7 localization {label} file is not valid JSON: {exc}") from exc


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ValueError(f"Could not hash D7 localization input {path}: {exc}") from exc


if __name__ == "__main__":
    raise SystemExit(main())
