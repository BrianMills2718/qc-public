#!/usr/bin/env python3
"""Install a signed-off Packet 4.7 result on the existing Open Science demo."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_demo import (
    install_recovered_participant_focus_recomparison,
    install_signed_off_participant_focus_demo,
)
from qc_clean.core.open_science_participant_focus_execution import DEFAULT_OBSERVABILITY_DB
from qc_clean.core.persistence.project_store import ProjectStore


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--execution-dir", type=Path)
    source.add_argument("--recovery-dir", type=Path)
    parser.add_argument("--projects-dir", type=Path, required=True)
    parser.add_argument("--demo-dir", type=Path, required=True)
    parser.add_argument("--signoff-receipt", type=Path)
    parser.add_argument("--observability-db", type=Path, default=DEFAULT_OBSERVABILITY_DB)
    args = parser.parse_args()
    if args.recovery_dir is not None:
        state = install_recovered_participant_focus_recomparison(
            args.recovery_dir.resolve(),
            store=ProjectStore(args.projects_dir.resolve()),
            demo_dir=args.demo_dir.resolve(),
            observability_db=args.observability_db.resolve(),
        )
        print(f"Installed recovered participant-focus recomparison: {state.id}")
    else:
        if args.signoff_receipt is None:
            parser.error("--signoff-receipt is required with --execution-dir")
        state = install_signed_off_participant_focus_demo(
            args.execution_dir.resolve(),
            signoff_receipt=args.signoff_receipt.resolve(),
            store=ProjectStore(args.projects_dir.resolve()),
            demo_dir=args.demo_dir.resolve(),
        )
        print(f"Installed signed-off participant-focus result: {state.id}")
    print(f"  applications: {len(state.code_applications)}")
    print(f"  projects: {args.projects_dir.resolve()}")
    print(f"  comparison: {args.demo_dir.resolve()}")


if __name__ == "__main__":
    main()
