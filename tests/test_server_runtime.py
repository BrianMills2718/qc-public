from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]


def _runtime_environment(tmp_path: Path, **overrides: str) -> dict[str, str]:
    environment = os.environ.copy()
    environment.pop("LLM_CLIENT_DB_PATH", None)
    environment.pop("LLM_CLIENT_PROJECT", None)
    environment["QC_PROJECTS_DIR"] = str(tmp_path / "projects")
    environment.update(overrides)
    return environment


def test_server_defaults_observability_to_qc_project_storage(tmp_path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import os, start_server; "
            "print(os.environ['LLM_CLIENT_DB_PATH']); "
            "print(os.environ['LLM_CLIENT_PROJECT'])",
        ],
        cwd=ROOT,
        env=_runtime_environment(tmp_path),
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == [
        str(tmp_path / "projects" / "llm_observability.db"),
        "qualitative_coding",
    ]


def test_server_preserves_explicit_observability_configuration(tmp_path) -> None:
    explicit_database = tmp_path / "traces" / "explicit.db"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import os, start_server; "
            "print(os.environ['LLM_CLIENT_DB_PATH']); "
            "print(os.environ['LLM_CLIENT_PROJECT'])",
        ],
        cwd=ROOT,
        env=_runtime_environment(
            tmp_path,
            LLM_CLIENT_DB_PATH=str(explicit_database),
            LLM_CLIENT_PROJECT="explicit-project",
        ),
        check=True,
        capture_output=True,
        text=True,
    )

    assert result.stdout.splitlines() == [str(explicit_database), "explicit-project"]
