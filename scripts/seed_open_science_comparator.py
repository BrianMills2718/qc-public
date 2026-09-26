#!/usr/bin/env python3
"""Install the precomputed Open Science interview-comparator project into an
existing workspace. Idempotent: does nothing if already installed."""
from __future__ import annotations
import argparse, gzip, sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import ProjectState

PROJECT_ID = "open-science-interview-comparator-v1"
SOURCE_GZ = REPO_ROOT / "public_demo_assets" / "open_science" / "project_state.json.gz"

def seed(projects_dir: Path) -> list[str]:
    projects_dir = projects_dir.resolve()
    projects_dir.mkdir(parents=True, exist_ok=True)
    if (projects_dir / f"{PROJECT_ID}.json").exists():
        return []
    raw = gzip.decompress(SOURCE_GZ.read_bytes())
    state = ProjectState.model_validate_json(raw)
    if state.id != PROJECT_ID:
        raise RuntimeError(f"Unexpected project id in snapshot: {state.id}")
    ProjectStore(projects_dir).save(state)
    return [PROJECT_ID]

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--projects-dir", required=True, type=Path)
    args = parser.parse_args()
    installed = seed(args.projects_dir)
    print("installed=" + ",".join(installed) if installed else "already-installed")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
