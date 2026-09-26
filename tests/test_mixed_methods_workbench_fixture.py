"""Contract checks for the committed mixed-methods workbench QC fixture."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from qc_clean.core.process_tracing_handoff import (
    FORBIDDEN_PT_INFERENCE_FIELDS,
    HANDOFF_PACKAGE_TYPE,
    validate_process_tracing_handoff_payload,
)


FIXTURE_DIR = (
    Path(__file__).resolve().parents[1]
    / "docs"
    / "fixtures"
    / "mixed_methods_workbench"
)


def _all_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {
            nested_key
            for nested_value in value.values()
            for nested_key in _all_keys(nested_value)
        }
    if isinstance(value, list):
        return {
            nested_key
            for nested_value in value
            for nested_key in _all_keys(nested_value)
        }
    return set()


def test_committed_workbench_fixture_contract_and_manifest():
    package_path = FIXTURE_DIR / "qc_handoff_v1.json"
    package_bytes = package_path.read_bytes()
    package_payload = json.loads(package_bytes)
    manifest = json.loads((FIXTURE_DIR / "manifest.json").read_text(encoding="utf-8"))

    package = validate_process_tracing_handoff_payload(package_payload)
    package_sha256 = hashlib.sha256(package_bytes).hexdigest()

    assert package.schema_version == 1
    assert package.package_type == HANDOFF_PACKAGE_TYPE
    assert len(package.documents) == 3
    assert len(package.observed_patterns) == 37
    assert len(package.abductive_candidates) == 0
    assert len(package.analytic_claims) == 136
    assert len(package.anchors) == 660
    assert manifest["artifact"] == {
        "path": "qc_handoff_v1.json",
        "sha256": package_sha256,
    }
    assert manifest["source_project"]["id"] == package.project_id
    assert (
        manifest["source_project"]["state_sha256"]
        == package.provenance.project_state_sha256
    )
    assert manifest["producer"]["commit"] == (
        "a760aa78e5a4f3b484961f6c0c38638ad6cbb9fe"
    )
    assert "--generated-at" in manifest["producer"]["generation_command"]
    assert not (
        FORBIDDEN_PT_INFERENCE_FIELDS
        & (_all_keys(package_payload) | _all_keys(manifest))
    )


def test_workbench_fixture_readme_preserves_method_boundary():
    readme = (FIXTURE_DIR / "README.md").read_text(encoding="utf-8")

    assert "Do not import QC internal modules" in readme
    assert "Do not convert QC confidence" in readme
    assert "provisional hypotheses for review, not causal conclusions" in readme
    assert "No ignored project data, `.env`, API credential" in readme
