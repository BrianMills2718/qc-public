#!/usr/bin/env python3
"""Install the deterministic walkthrough projects into an existing workspace.

This is deliberately additive: user-created projects are never replaced, and
an existing walkthrough is left untouched. It makes the standalone workspace
deployment carry the same seeded reviewer walkthrough that ``make demo-reset``
uses locally.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.build_reviewer_demo import build_reviewer_demo


def seed(projects_dir: Path) -> list[str]:
    projects_dir = projects_dir.resolve()
    projects_dir.mkdir(parents=True, exist_ok=True)
    required_ids = ("reviewer-demo", "reviewer-demo-seed-merge")
    missing = [project_id for project_id in required_ids if not (projects_dir / f"{project_id}.json").exists()]
    if not missing:
        return []
    with tempfile.TemporaryDirectory(prefix="qc-reviewer-demo-") as temporary:
        fixture_root = Path(temporary)
        build_reviewer_demo(fixture_root)
        for project_id in missing:
            source = fixture_root / "projects" / f"{project_id}.json"
            if not source.is_file():
                raise RuntimeError(f"Reviewer fixture did not create {source}")
            shutil.copy2(source, projects_dir / source.name)
    return missing


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects-dir", required=True, type=Path)
    args = parser.parse_args()
    installed = seed(args.projects_dir)
    print("installed=" + ",".join(installed) if installed else "already-installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
