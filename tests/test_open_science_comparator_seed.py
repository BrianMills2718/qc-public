from __future__ import annotations

from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import ProjectState
from scripts.seed_open_science_comparator import PROJECT_ID, seed


def test_seed_installs_project_from_gz_snapshot(tmp_path) -> None:
    installed = seed(tmp_path / "projects")

    assert installed == [PROJECT_ID]
    assert ProjectStore(tmp_path / "projects").load(PROJECT_ID).id == PROJECT_ID


def test_seed_is_idempotent_and_preserves_existing_projects(tmp_path) -> None:
    store = ProjectStore(tmp_path / "projects")
    own_project = ProjectState(name="Keep this project")
    store.save(own_project)

    seed(tmp_path / "projects")
    installed_again = seed(tmp_path / "projects")

    assert installed_again == []
    assert store.load(own_project.id).name == "Keep this project"
    assert store.exists(PROJECT_ID)
