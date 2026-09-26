"""Tests for the synthetic-first governed sanitization substrate."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError

from qc_clean.core.sanitization import (
    SanitizationError,
    SanitizationRunRequestV1,
    load_and_verify_sanitized_package,
    run_plain_text_sanitization,
    validate_state_transition,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _request_payload(raw_path: Path) -> dict:
    text = "Alice Rivera called 555-0101 about Project Kestrel."
    person = "Alice Rivera"
    phone = "555-0101"
    person_start = text.index(person)
    phone_start = text.index(phone)
    return {
        "schema_version": 1,
        "package_type": "sanitization_run_request",
        "producer_commit": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
        "generation_command": "synthetic-test",
        "protocol": {
            "schema_version": 1,
            "package_type": "sanitization_protocol",
            "protocol_id": "protocol-synthetic-1",
            "revision_id": "revision-1",
            "purpose": "Synthetic sanitizer contract test",
            "release_class": "local_only",
            "source_authority_confirmed": True,
            "source_authority_label": "synthetic-fixture-author",
            "network_detection_allowed": False,
            "approved_by": "human-reviewer-1",
            "approved_at": "2026-07-22T10:00:00Z",
        },
        "sources": [{
            "doc_id": "doc-1",
            "path": str(raw_path),
            "expected_sha256": _sha256_text(text),
        }],
        "candidates": [
            {
                "candidate_id": "candidate-person-1",
                "doc_id": "doc-1",
                "start_char": person_start,
                "end_char": person_start + len(person),
                "span_sha256": _sha256_text(person),
                "category": "person_name",
                "detector": "synthetic_fixture",
                "reason": "Direct identifier",
            },
            {
                "candidate_id": "candidate-phone-1",
                "doc_id": "doc-1",
                "start_char": phone_start,
                "end_char": phone_start + len(phone),
                "span_sha256": _sha256_text(phone),
                "category": "phone_number",
                "detector": "synthetic_fixture",
                "reason": "Direct identifier",
            },
        ],
        "decisions": [
            {
                "candidate_id": "candidate-person-1",
                "action": "pseudonymize",
                "replacement": "[PERSON]",
                "rationale": "Remove the synthetic direct identifier",
                "reviewer": "human-reviewer-1",
                "reviewer_kind": "human",
                "decided_at": "2026-07-22T10:05:00Z",
            },
            {
                "candidate_id": "candidate-phone-1",
                "action": "redact",
                "replacement": "[PHONE]",
                "rationale": "Remove the synthetic phone number",
                "reviewer": "human-reviewer-1",
                "reviewer_kind": "human",
                "decided_at": "2026-07-22T10:06:00Z",
            },
        ],
        "residual_risk": {
            "record_id": "risk-1",
            "risks": ["Project name remains as synthetic contextual detail"],
            "mitigations": ["Package remains local-only"],
            "accepted_by": "human-reviewer-1",
            "accepted_at": "2026-07-22T10:10:00Z",
        },
    }


def test_run_request_schema_forbids_extra_fields(tmp_path):
    raw_path = tmp_path / "raw.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    payload = _request_payload(raw_path)
    payload["unexpected"] = True

    with pytest.raises(ValidationError):
        SanitizationRunRequestV1.model_validate(payload)


def test_state_transition_rejects_skipped_human_gate():
    with pytest.raises(SanitizationError) as exc_info:
        validate_state_transition("candidates_ready", "sanitized_built")

    assert exc_info.value.code == "invalid_state_transition"


def test_synthetic_plain_text_round_trip_is_release_safe(tmp_path):
    raw_path = tmp_path / "restricted" / "interview.txt"
    raw_path.parent.mkdir()
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    workspace = tmp_path / "restricted-workspace"
    package_dir = tmp_path / "package"

    manifest = run_plain_text_sanitization(
        SanitizationRunRequestV1.model_validate(_request_payload(raw_path)),
        restricted_workspace=workspace,
        package_dir=package_dir,
    )

    sanitized = (package_dir / "documents" / "doc-1.txt").read_text(encoding="utf-8")
    assert sanitized == "[PERSON] called [PHONE] about Project Kestrel."
    assert manifest.release_class == "local_only"
    assert manifest.document_count == 1
    assert manifest.transformation_count == 2
    assert manifest.validation_status == "pass"
    assert load_and_verify_sanitized_package(package_dir).status == "pass"

    release_json = "\n".join(
        path.read_text(encoding="utf-8")
        for path in package_dir.glob("*.json")
    )
    assert "Alice Rivera" not in release_json
    assert "555-0101" not in release_json
    assert str(raw_path) not in release_json
    assert "restricted-workspace" not in release_json
    assert (workspace / "raw_inventory.json").exists()
    assert (workspace / "decision_log.json").exists()


def test_explicitly_approved_synthetic_source_can_build_public_package(tmp_path):
    raw_path = tmp_path / "synthetic.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    payload = _request_payload(raw_path)
    payload["protocol"].update({
        "release_class": "public",
        "source_kind": "synthetic_fixture",
        "public_release_approved": True,
        "public_release_approved_by": "human-release-approver",
        "public_release_approved_at": "2026-07-22T15:00:00Z",
    })

    manifest = run_plain_text_sanitization(
        SanitizationRunRequestV1.model_validate(payload),
        restricted_workspace=tmp_path / "workspace",
        package_dir=tmp_path / "package",
    )

    summary = json.loads(
        (tmp_path / "package" / "release_decision_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert manifest.release_class == "public"
    assert manifest.source_kind == "synthetic_fixture"
    assert summary["decision"] == "public_approved"
    assert summary["public_release_approved_by"] == "human-release-approver"
    assert load_and_verify_sanitized_package(tmp_path / "package").status == "pass"


@pytest.mark.parametrize(
    ("protocol_updates", "expected_code"),
    [
        (
            {
                "release_class": "public",
                "source_kind": "restricted",
                "public_release_approved": True,
                "public_release_approved_by": "human-release-approver",
                "public_release_approved_at": "2026-07-22T15:00:00Z",
            },
            "release_class_mismatch",
        ),
        (
            {
                "release_class": "public",
                "source_kind": "synthetic_fixture",
            },
            "release_approval_missing",
        ),
        (
            {
                "release_class": "controlled_review",
                "source_kind": "synthetic_fixture",
            },
            "release_class_mismatch",
        ),
    ],
)
def test_nonlocal_release_fails_without_narrow_synthetic_public_gate(
    tmp_path,
    protocol_updates,
    expected_code,
):
    raw_path = tmp_path / "synthetic.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    payload = _request_payload(raw_path)
    payload["protocol"].update(protocol_updates)

    with pytest.raises(SanitizationError) as exc_info:
        run_plain_text_sanitization(
            SanitizationRunRequestV1.model_validate(payload),
            restricted_workspace=tmp_path / "workspace",
            package_dir=tmp_path / "package",
        )

    assert exc_info.value.code == expected_code
    assert not (tmp_path / "package" / "manifest.json").exists()


@pytest.mark.parametrize(
    ("mutate", "expected_code"),
    [
        (lambda payload: payload["sources"][0].update(expected_sha256="0" * 64), "source_hash_mismatch"),
        (lambda payload: payload["decisions"].pop(), "candidate_unresolved"),
        (lambda payload: payload["decisions"].append(dict(payload["decisions"][0])), "decision_conflict"),
        (lambda payload: payload["candidates"][1].update(start_char=5), "invalid_or_overlapping_span"),
        (lambda payload: payload["protocol"].update(release_class="public"), "release_class_mismatch"),
    ],
)
def test_fail_closed_negative_controls(tmp_path, mutate, expected_code):
    raw_path = tmp_path / "raw.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    payload = _request_payload(raw_path)
    mutate(payload)

    with pytest.raises(SanitizationError) as exc_info:
        run_plain_text_sanitization(
            SanitizationRunRequestV1.model_validate(payload),
            restricted_workspace=tmp_path / "workspace",
            package_dir=tmp_path / "package",
        )

    assert exc_info.value.code == expected_code
    assert not (tmp_path / "package" / "manifest.json").exists()


def test_top_level_cli_runs_and_validates_synthetic_package(tmp_path):
    raw_path = tmp_path / "raw.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    request_path = tmp_path / "request.json"
    request_path.write_text(json.dumps(_request_payload(raw_path)), encoding="utf-8")
    workspace = tmp_path / "workspace"
    package_dir = tmp_path / "package"

    run_result = subprocess.run(
        [
            sys.executable,
            "qc_cli.py",
            "sanitize-run",
            str(request_path),
            "--workspace",
            str(workspace),
            "--output",
            str(package_dir),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    verify_result = subprocess.run(
        [sys.executable, "qc_cli.py", "validate-sanitization-package", str(package_dir)],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert run_result.returncode == 0, run_result.stderr
    assert verify_result.returncode == 0, verify_result.stderr
    assert json.loads(run_result.stdout)["status"] == "pass"
    assert json.loads(verify_result.stdout)["status"] == "pass"


def test_package_verifier_rejects_tampering_and_unlisted_files(tmp_path):
    raw_path = tmp_path / "raw.txt"
    raw_path.write_text(
        "Alice Rivera called 555-0101 about Project Kestrel.",
        encoding="utf-8",
    )
    package_dir = tmp_path / "package"
    run_plain_text_sanitization(
        SanitizationRunRequestV1.model_validate(_request_payload(raw_path)),
        restricted_workspace=tmp_path / "workspace",
        package_dir=package_dir,
    )

    sanitized_path = package_dir / "documents" / "doc-1.txt"
    sanitized_path.write_text("unapproved edit", encoding="utf-8")
    (package_dir / "unlisted.txt").write_text("unexpected", encoding="utf-8")

    report = load_and_verify_sanitized_package(package_dir)

    assert report.status == "fail"
    assert {failure["code"] for failure in report.failures} == {
        "artifact_sha256_mismatch",
        "artifact_size_mismatch",
        "unlisted_artifact",
    }


def test_committed_synthetic_fixture_reproduces_manifest(tmp_path):
    request_path = (
        REPO_ROOT
        / "tests"
        / "fixtures"
        / "sanitization_synthetic"
        / "request.json"
    )
    request = SanitizationRunRequestV1.model_validate_json(
        request_path.read_text(encoding="utf-8")
    )

    manifest = run_plain_text_sanitization(
        request,
        restricted_workspace=tmp_path / "workspace",
        package_dir=tmp_path / "package",
    )

    assert manifest.manifest_sha256 == (
        "42efda7d9a5a5535deb5271a230c85e09c138cb3d23c9038b6ef0e0335a95ed4"
    )
