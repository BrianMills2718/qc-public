"""Credential-free demo release and recovery tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.demo_release import DemoReleaseError, verify_demo_release
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.plugins.api.api_server import QCAPIServer
from scripts.prepare_demo_release import prepare


def test_prepare_demo_release_writes_strict_verified_fixture(tmp_path: Path) -> None:
    result = prepare(tmp_path)

    assert result["manifest"]["entry_path"] == "/demo"
    assert result["manifest"]["credentials_required"] is False
    assert result["manifest"]["network_required"] is False
    assert result["verification"]["status"] == "passed"
    assert result["verification"]["document_count"] == 4
    assert result["verification"]["code_count"] == 8
    assert result["verification"]["application_count"] == 17
    assert result["verification"]["sourced_section_count"] == 6
    assert result["verification"]["citation_count"] == 12
    assert (tmp_path / "demo_release.json").is_file()


def test_demo_reset_restores_mutated_project_state(tmp_path: Path) -> None:
    prepare(tmp_path)
    store = ProjectStore(tmp_path / "projects")
    state = store.load("reviewer-demo")
    assert state.analysis_subject_configuration is not None
    state.analysis_subject_configuration.cases[0].label = "Mutated label"
    store.save(state)

    with pytest.raises(DemoReleaseError, match="project state hash mismatch"):
        verify_demo_release(tmp_path)

    prepare(tmp_path)
    restored = store.load("reviewer-demo")
    assert restored.analysis_subject_configuration is not None
    assert restored.analysis_subject_configuration.cases[0].label == "Avery"
    assert restored.saved_evidence_queries == []
    assert verify_demo_release(tmp_path).status == "passed"


def test_demo_release_rejects_malformed_manifest_and_hash_drift(
    tmp_path: Path,
) -> None:
    prepare(tmp_path)
    manifest_path = tmp_path / "demo_release.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["unexpected"] = True
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    with pytest.raises(DemoReleaseError, match="manifest is invalid"):
        verify_demo_release(tmp_path)

    prepare(tmp_path)
    project_path = tmp_path / "projects" / "reviewer-demo.json"
    project_path.write_bytes(project_path.read_bytes() + b"\n")
    with pytest.raises(DemoReleaseError, match="project state hash mismatch"):
        verify_demo_release(tmp_path)


def test_demo_release_rejects_path_escape(tmp_path: Path) -> None:
    prepare(tmp_path)
    manifest_path = tmp_path / "demo_release.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["project_state_path"] = "../outside.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")

    with pytest.raises(DemoReleaseError, match="manifest is invalid"):
        verify_demo_release(tmp_path)


def test_canonical_demo_route_is_stable_redirect() -> None:
    server = QCAPIServer(config={"background_processing_enabled": False})
    server._app = FastAPI()
    server._register_default_endpoints()
    client = TestClient(server._app)

    response = client.get("/demo", follow_redirects=False)

    assert response.status_code == 307
    assert response.headers["location"] == "/graph/reviewer-demo?view=walkthrough"

    asset = client.get("/demo/assets/cytoscape-3.30.4.min.js")
    assert asset.status_code == 200
    assert asset.headers["content-type"].startswith("text/javascript")
    assert b"cytoscape" in asset.content
