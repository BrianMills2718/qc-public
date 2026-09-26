from __future__ import annotations

from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.plugins.api.api_server import (
    OPEN_SCIENCE_COMPARATOR_PROJECT_ID,
    QCAPIServer,
)
from scripts.seed_open_science_comparator import seed


def _workspace_client(monkeypatch, tmp_path) -> tuple[QCAPIServer, TestClient]:
    monkeypatch.setenv("QC_PROJECTS_DIR", str(tmp_path / "projects"))
    server = QCAPIServer(config={"enable_docs": False})
    server._start_workspace_pipeline = Mock()
    server._app = FastAPI(docs_url=None)
    server._register_default_endpoints()
    return server, TestClient(server._app)


def test_manuscript_route_returns_precomputed_manuscript(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get(
        f"/projects/{OPEN_SCIENCE_COMPARATOR_PROJECT_ID}/analysis/manuscript"
    )

    assert response.status_code == 200
    body = response.json()
    assert body["title"]
    assert body["markdown"]


def test_human_comparison_route_returns_precomputed_comparison(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get(
        f"/projects/{OPEN_SCIENCE_COMPARATOR_PROJECT_ID}/analysis/human-comparison"
    )

    assert response.status_code == 200
    body = response.json()
    assert len(body["research_questions"]) == 3
    assert body["judges"]


def test_manuscript_route_404s_for_other_projects(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get("/projects/reviewer-demo/analysis/manuscript")

    assert response.status_code == 404


def test_human_comparison_route_404s_for_other_projects(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get("/projects/reviewer-demo/analysis/human-comparison")

    assert response.status_code == 404


def test_graph_page_exposes_comparator_tabs(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    seed(tmp_path / "projects")

    response = client.get(f"/graph/{OPEN_SCIENCE_COMPARATOR_PROJECT_ID}")

    assert response.status_code == 200
    assert 'data-view="manuscript"' in response.text
    assert 'data-view="human_comparison"' in response.text
    assert '"manuscript"' in response.text
    assert '"human_comparison"' in response.text
