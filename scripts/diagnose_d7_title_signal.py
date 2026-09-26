#!/usr/bin/env python3
"""Write the pinned aggregate SciFact/FEVER title-signal diagnostic."""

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

from qc_clean.core.d7_title_signal_diagnostic import (
    diagnose_d7_title_signal,
    write_d7_title_signal_diagnostic,
)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Diagnose aggregate D7 claim-to-document-title signal without gold"
    )
    parser.add_argument("scifact_state", type=Path)
    parser.add_argument("fever_state", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)

    try:
        paths = {"scifact": args.scifact_state, "fever": args.fever_state}
        payloads = {key: _load_json(path) for key, path in paths.items()}
        hashes = {key: _sha256_file(path) for key, path in paths.items()}
        report = diagnose_d7_title_signal(
            payloads,
            input_file_sha256=hashes,
        )
        report_hash = write_d7_title_signal_diagnostic(report, args.output)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}))
        return 1
    print(
        json.dumps(
            {
                "status": "ok",
                "output": str(args.output),
                "report_sha256": report_hash,
                "nomination_status": report["nomination_status"],
            },
            indent=2,
            sort_keys=True,
        )
    )
    return 0


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


if __name__ == "__main__":
    raise SystemExit(main())
