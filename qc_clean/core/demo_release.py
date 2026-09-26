"""Credential-free local demo release manifest and verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.analysis_projection import project_matrix
from qc_clean.core.sourced_writeup import project_sourced_writeup
from qc_clean.schemas.domain import ProjectState


DEMO_PROJECT_ID = "reviewer-demo"
DEMO_ENTRY_PATH = "/demo"
DEMO_OPTIONAL_LIVE_PATH = "/demo/open-science"
DEMO_RELEASE_MANIFEST = "demo_release.json"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class DemoReleaseManifest(_StrictModel):
    schema_version: Literal[1] = 1
    release_type: Literal["qualitative_coding.local_demo"] = (
        "qualitative_coding.local_demo"
    )
    project_id: Literal["reviewer-demo"] = DEMO_PROJECT_ID
    fixture_basis: Literal["synthetic_hand_authored"] = "synthetic_hand_authored"
    credentials_required: Literal[False] = False
    network_required: Literal[False] = False
    entry_path: Literal["/demo"] = DEMO_ENTRY_PATH
    optional_live_path: Literal["/demo/open-science"] = DEMO_OPTIONAL_LIVE_PATH
    projects_dir: Literal["projects"] = "projects"
    project_state_path: Literal["projects/reviewer-demo.json"] = (
        "projects/reviewer-demo.json"
    )
    packet_manifest_path: Literal["packet_manifest.json"] = "packet_manifest.json"
    project_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    packet_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DemoReleaseVerification(_StrictModel):
    schema_version: Literal[1] = 1
    status: Literal["passed"] = "passed"
    project_id: Literal["reviewer-demo"] = DEMO_PROJECT_ID
    document_count: int = Field(ge=1)
    code_count: int = Field(ge=1)
    application_count: int = Field(ge=1)
    sourced_section_count: int = Field(ge=1)
    citation_count: int = Field(ge=1)
    project_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    packet_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DemoReleaseError(ValueError):
    """Raised when a prepared demo release is missing or inconsistent."""


def write_demo_release_manifest(output_dir: Path) -> DemoReleaseManifest:
    """Write a strict hash-bound manifest for an already-built reviewer packet."""
    root = output_dir.resolve()
    project_state = root / "projects" / f"{DEMO_PROJECT_ID}.json"
    packet_manifest = root / "packet_manifest.json"
    for path in (project_state, packet_manifest):
        if not path.is_file():
            raise DemoReleaseError(f"Demo release input is missing: {path}")
    manifest = DemoReleaseManifest(
        project_state_sha256=_sha256_file(project_state),
        packet_manifest_sha256=_sha256_file(packet_manifest),
    )
    _write_json(root / DEMO_RELEASE_MANIFEST, manifest.model_dump(mode="json"))
    return manifest


def verify_demo_release(output_dir: Path) -> DemoReleaseVerification:
    """Verify release identity, hashes, typed state, and core read projections."""
    root = output_dir.resolve()
    manifest_path = root / DEMO_RELEASE_MANIFEST
    if not manifest_path.is_file():
        raise DemoReleaseError(
            f"Demo release is not prepared at {root}; run `make demo-reset`."
        )
    try:
        manifest = DemoReleaseManifest.model_validate_json(
            manifest_path.read_bytes()
        )
    except ValueError as error:
        raise DemoReleaseError(f"Demo release manifest is invalid: {error}") from error

    project_path = _release_path(root, manifest.project_state_path)
    packet_path = _release_path(root, manifest.packet_manifest_path)
    _require_hash(
        project_path,
        manifest.project_state_sha256,
        "project state",
    )
    _require_hash(
        packet_path,
        manifest.packet_manifest_sha256,
        "packet manifest",
    )
    try:
        state = ProjectState.model_validate_json(project_path.read_bytes())
    except ValueError as error:
        raise DemoReleaseError(f"Demo project state is invalid: {error}") from error
    if state.id != manifest.project_id:
        raise DemoReleaseError(
            f"Demo project identity mismatch: {state.id!r} != {manifest.project_id!r}"
        )
    if state.analysis_subject_configuration is None:
        raise DemoReleaseError("Demo project lacks its case/attribute configuration")
    if not state.segments or not state.claims or not state.code_relationships:
        raise DemoReleaseError(
            "Demo project lacks required sequence, claim, or relationship objects"
        )

    try:
        matrix = project_matrix(state)
        writeup = project_sourced_writeup(state)
    except ValueError as error:
        raise DemoReleaseError(
            f"Demo project cannot produce its canonical analysis: {error}"
        ) from error
    if matrix.totals.unanchored_count:
        raise DemoReleaseError("Demo project contains unanchored model evidence")
    if matrix.totals.verified_count != len(state.code_applications):
        raise DemoReleaseError(
            "Demo matrix does not account for every model application"
        )

    return DemoReleaseVerification(
        document_count=len(state.corpus.documents),
        code_count=len([code for code in state.codebook.codes if not code.deprecated]),
        application_count=len(state.code_applications),
        sourced_section_count=writeup.counts.sourced_sections,
        citation_count=writeup.counts.unique_citations,
        project_state_sha256=manifest.project_state_sha256,
        packet_manifest_sha256=manifest.packet_manifest_sha256,
    )


def _release_path(root: Path, relative_value: str) -> Path:
    relative = Path(relative_value)
    if relative.is_absolute():
        raise DemoReleaseError(f"Demo release path must be relative: {relative_value}")
    resolved = (root / relative).resolve()
    if not resolved.is_relative_to(root):
        raise DemoReleaseError(f"Demo release path escapes its root: {relative_value}")
    if not resolved.is_file():
        raise DemoReleaseError(f"Demo release file is missing: {relative_value}")
    return resolved


def _require_hash(path: Path, expected: str, label: str) -> None:
    observed = _sha256_file(path)
    if observed != expected:
        raise DemoReleaseError(
            f"Demo {label} hash mismatch: expected {expected}, got {observed}"
        )


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, payload: dict) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)
