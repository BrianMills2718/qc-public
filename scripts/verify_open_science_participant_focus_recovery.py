#!/usr/bin/env python3
"""Verify a surviving-evidence recovery package for Plan #333 Packet 4.7."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_participant_focus_execution import (
    DEFAULT_OBSERVABILITY_DB,
    verify_packet47_recovery_evidence,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("recovery_dir", type=Path)
    parser.add_argument(
        "--observability-db",
        type=Path,
        default=DEFAULT_OBSERVABILITY_DB,
    )
    args = parser.parse_args()
    manifest = verify_packet47_recovery_evidence(
        args.recovery_dir.resolve(),
        observability_db=args.observability_db.resolve(),
    )
    print("Packet 4.7 surviving evidence verified")
    print(f"  trace rows: {len(manifest.trace_rows)}")
    print(f"  installed applications: {manifest.installed_application_count}")
    print("  limitation: original candidate/model artifact bytes remain unavailable")


if __name__ == "__main__":
    main()
