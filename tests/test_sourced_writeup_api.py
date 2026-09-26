"""HTTP contract tests for the source-cited analytic write-up."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.plugins.api.api_server import QCAPIServer
from scripts.build_reviewer_demo import _demo_state


def _client(monkeypatch, tmp_path) -> TestClient:
    ProjectStore(projects_dir=tmp_path).save(_demo_state())
    monkeypatch.setattr(
        "qc_clean.core.persistence.project_store.DEFAULT_PROJECTS_DIR",
        tmp_path,
    )
    server = QCAPIServer(config={"background_processing_enabled": False})
    server._app = FastAPI()
    server._register_default_endpoints()
    return TestClient(server._app)


def test_sourced_writeup_api_returns_exact_citations_without_mutating_state(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    project_path = tmp_path / "reviewer-demo.json"
    before = project_path.read_bytes()

    response = client.get("/projects/reviewer-demo/analysis/sourced-writeup")

    assert response.status_code == 200
    payload = response.json()
    assert payload["counts"] == {
        "sourced_sections": 6,
        "unresolved_propositions": 1,
        "unique_citations": 12,
    }
    assert payload["sections"][0]["proposition_id"] == "finding:visibility"
    assert payload["sections"][0]["citation_markers"] == ["Q1", "Q2", "Q3"]
    assert payload["citations"][0]["application_id"] == "A_VISIBILITY_AVERY"
    assert payload["unresolved"][0]["proposition_id"] == "pattern:unresolved-balance"
    assert project_path.read_bytes() == before


def test_sourced_writeup_api_distinguishes_missing_unavailable_and_corrupt(
    monkeypatch,
    tmp_path,
):
    client = _client(monkeypatch, tmp_path)
    assert client.get("/projects/missing/analysis/sourced-writeup").status_code == 404

    store = ProjectStore(projects_dir=tmp_path)
    state = store.load("reviewer-demo")
    state.synthesis = None
    store.save(state)
    assert (
        client.get("/projects/reviewer-demo/analysis/sourced-writeup").status_code
        == 422
    )

    state = _demo_state()
    state.code_applications[0].quote_hash = "0" * 64
    store.save(state)
    assert (
        client.get("/projects/reviewer-demo/analysis/sourced-writeup").status_code
        == 409
    )
