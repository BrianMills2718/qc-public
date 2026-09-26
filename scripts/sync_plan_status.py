#!/usr/bin/env python3
"""Plan-index consistency check for the repo's active-plan tracking.

Why this is repo-local and not the shared `scripts/meta/sync_plan_status.py`:
the shared checker expects numbered `docs/plans/NN_name.md` files plus a
`## Gap Summary` table. This repo deliberately tracks only executable plans in
an `## Active Plans` table. Completed micro-plan records are archived
hash-bound evidence and are summarized by the historical evidence ledger.
Pointing the shared checker at this layout would match zero files and report a
vacuous green; this validator instead verifies every declared active plan.

Run: `python scripts/sync_plan_status.py --check` (used by `make docs-check`).
`--list` prints the parsed Completed rows.
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

PLANS_DIR = Path("docs/plans")
PLANS_INDEX = PLANS_DIR / "AGENTS.md"
HISTORICAL_LEDGER = Path("docs/HISTORICAL_EVIDENCE_LEDGER.md")
COMPLETED_DIR = PLANS_DIR / "completed"
VALIDATE_PLAN = Path("scripts/meta/validate_plan.py")

# `| Name | Outcome | `completed/FILE.md` |` — pull the record path out of the
# row. Tolerant of backticks and surrounding whitespace.
_RECORD_RE = re.compile(r"`?(completed/[^`|]+\.md)`?")
_ACTIVE_RECORD_RE = re.compile(r"`?([A-Z0-9][A-Z0-9_]*\.md)`?")


def _active_rows(index_text: str) -> list[tuple[str, str]]:
    """Return (row_text, plan_path) for each Active Plans table row."""
    rows: list[tuple[str, str]] = []
    in_active = False
    for line in index_text.splitlines():
        if line.startswith("## "):
            in_active = line.strip() == "## Active Plans"
            continue
        if not in_active or not line.lstrip().startswith("|"):
            continue
        m = _ACTIVE_RECORD_RE.search(line)
        if m:
            rows.append((line.strip(), m.group(1)))
    return rows


def check() -> list[str]:
    """Return a list of human-readable problems; empty means consistent."""
    if not PLANS_INDEX.exists():
        return [f"Missing plan index: {PLANS_INDEX}"]

    problems: list[str] = []
    active_rows = _active_rows(PLANS_INDEX.read_text(encoding="utf-8"))

    if not HISTORICAL_LEDGER.exists():
        problems.append(f"Missing historical evidence ledger: {HISTORICAL_LEDGER}")
    elif "## Historical Milestones" not in HISTORICAL_LEDGER.read_text(encoding="utf-8"):
        problems.append(f"Historical evidence ledger lacks milestone section: {HISTORICAL_LEDGER}")

    if COMPLETED_DIR.exists():
        for record_file in sorted(COMPLETED_DIR.glob("*.md")):
            problems.append(
                f"Completed micro-plan must be archived, not retained locally: {record_file}"
            )

    # Every active plan path must exist in docs/plans/.
    for _, record in active_rows:
        if not (PLANS_DIR / record).exists():
            problems.append(f"Active row references missing plan: {record}")

    return problems


def validate_active() -> list[str]:
    """Return validation failures for active plan files."""
    if not PLANS_INDEX.exists():
        return [f"Missing plan index: {PLANS_INDEX}"]
    if not VALIDATE_PLAN.exists():
        return [f"Missing plan validator: {VALIDATE_PLAN}"]

    rows = _active_rows(PLANS_INDEX.read_text(encoding="utf-8"))
    failures: list[str] = []
    for _, record in rows:
        plan_path = PLANS_DIR / record
        if not plan_path.exists():
            failures.append(f"Cannot validate missing active plan: {record}")
            continue
        result = subprocess.run(
            [sys.executable, str(VALIDATE_PLAN), "--plan-file", str(plan_path)],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            rendered = (result.stdout + result.stderr).strip()
            failures.append(
                f"Active plan validation failed for {record}\n{rendered}"
                if rendered else f"Active plan validation failed for {record}"
            )
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Fail (exit 1) on any inconsistency")
    parser.add_argument("--list", "-l", action="store_true", help="Print parsed Completed rows")
    parser.add_argument(
        "--validate-active",
        action="store_true",
        help="Validate each active plan file through scripts/meta/validate_plan.py",
    )
    args = parser.parse_args()

    if args.list:
        print(f"  historical-ledger: {HISTORICAL_LEDGER}")
        for _, record in _active_rows(PLANS_INDEX.read_text(encoding="utf-8")):
            print(f"  active: {record}")
        return 0

    problems = check()
    active_failures = validate_active() if args.validate_active else []
    if problems:
        print("Plan index inconsistencies:")
        for p in problems:
            print(f"  - {p}")
        return 1 if args.check or args.validate_active else 0
    if active_failures:
        print("Active plan validation failures:")
        for failure in active_failures:
            print(f"  - {failure}")
        return 1
    print("Active plan records and the historical evidence ledger are consistent.")
    if args.validate_active:
        print("All active plans passed validation.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
