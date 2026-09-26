"""Tests for staged sanitizer review-packet preparation."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest
from pydantic import ValidationError

from qc_clean.core.sanitization import SanitizationError
from qc_clean.core.sanitization_review import (
    SanitizationReviewResponseV1,
    SanitizationReviewRequestV1,
    finalize_sanitization_review,
    prepare_sanitization_review,
)


REPO_ROOT = Path(__file__).resolve().parents[1]
TEXT = (
    "NASA ORAL HISTORY PROJECT\n"
    "INTERVIEW WITH ALICE RIVERA\n"
    "August 23, 2012\n"
    "Contact alice@example.com or 555-0101.\n"
)


def _sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _payload(source: Path) -> dict:
    return {
        "schema_version": 1,
        "package_type": "sanitization_review_request",
        "protocol": {
            "schema_version": 1,
            "package_type": "sanitization_protocol",
            "protocol_id": "review-protocol-1",
            "revision_id": "review-revision-1",
            "purpose": "Prepare synthetic candidates for human review",
            "release_class": "local_only",
            "source_authority_confirmed": True,
            "source_authority_label": "synthetic-fixture-author",
            "network_detection_allowed": False,
            "approved_by": "human-source-authority",
            "approved_at": "2026-07-22T12:00:00Z",
        },
        "sources": [{
            "doc_id": "interview-1",
            "path": str(source),
            "expected_sha256": _sha256(TEXT.encode("utf-8")),
        }],
        "detectors": ["interviewee_name", "title_date", "email", "phone"],
    }


def test_review_request_forbids_extra_fields(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    payload = _payload(source)
    payload["unexpected"] = True

    with pytest.raises(ValidationError):
        SanitizationReviewRequestV1.model_validate(payload)


def test_prepare_review_packet_has_pending_human_decisions(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    workspace = tmp_path / "workspace"

    packet = prepare_sanitization_review(
        SanitizationReviewRequestV1.model_validate(_payload(source)),
        workspace=workspace,
    )

    assert packet.state == "decisions_in_review"
    assert packet.candidate_count == 4
    assert {candidate.category for candidate in packet.candidates} == {
        "email",
        "interviewee_name",
        "phone",
        "title_date",
    }
    assert all(len(candidate.span_sha256) == 64 for candidate in packet.candidates)
    assert all(candidate.quote_text in candidate.context for candidate in packet.candidates)
    template = json.loads((workspace / "decision_template.json").read_text(encoding="utf-8"))
    assert len(template["decisions"]) == 4
    assert all(row["action"] is None for row in template["decisions"])
    assert all(row["reviewer"] is None for row in template["decisions"])
    assert (workspace / "normalized_sources" / "interview-1.txt").read_text(
        encoding="utf-8"
    ) == TEXT
    assert source.read_text(encoding="utf-8") == TEXT


def test_prepare_review_rejects_source_hash_drift(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    payload = _payload(source)
    payload["sources"][0]["expected_sha256"] = "0" * 64

    with pytest.raises(SanitizationError) as exc_info:
        prepare_sanitization_review(
            SanitizationReviewRequestV1.model_validate(payload),
            workspace=tmp_path / "workspace",
        )

    assert exc_info.value.code == "source_hash_mismatch"


def test_top_level_cli_prepares_review_packet(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    request = tmp_path / "request.json"
    request.write_text(json.dumps(_payload(source)), encoding="utf-8")
    workspace = tmp_path / "workspace"

    result = subprocess.run(
        [
            sys.executable,
            "qc_cli.py",
            "sanitize-prepare-review",
            str(request),
            "--workspace",
            str(workspace),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["candidate_count"] == 4
    assert (workspace / "review_packet.json").exists()


def _response_payload(workspace: Path) -> dict:
    template = json.loads((workspace / "decision_template.json").read_text(encoding="utf-8"))
    return {
        "schema_version": 1,
        "package_type": "sanitization_review_response",
        "review_packet_sha256": template["review_packet_sha256"],
        "reviewer": "Brian",
        "reviewer_kind": "human",
        "reviewed_at": "2026-07-22T13:00:00Z",
        "decisions": [
            {
                "candidate_id": row["candidate_id"],
                "action": "retain",
                "replacement": None,
                "rationale": "Retain synthetic public-style title metadata for testing",
            }
            for row in template["decisions"]
        ],
        "residual_risk": {
            "record_id": "review-risk-1",
            "risks": ["Deterministic detectors are incomplete"],
            "mitigations": ["Package remains local-only"],
            "accepted_by": "Brian",
            "accepted_at": "2026-07-22T13:00:00Z",
        },
    }


def test_finalize_review_requires_complete_bound_human_decisions(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    workspace = tmp_path / "review"
    prepare_sanitization_review(
        SanitizationReviewRequestV1.model_validate(_payload(source)),
        workspace=workspace,
    )
    response = SanitizationReviewResponseV1.model_validate(_response_payload(workspace))

    request = finalize_sanitization_review(
        review_workspace=workspace,
        response=response,
        output_path=tmp_path / "run_request.json",
        producer_commit="test-producer",
        generation_command="synthetic-finalization-test",
    )

    assert len(request.candidates) == 4
    assert len(request.decisions) == 4
    assert all(decision.reviewer == "Brian" for decision in request.decisions)
    assert all(decision.action == "retain" for decision in request.decisions)
    assert request.sources[0].expected_sha256 == (
        json.loads((workspace / "review_packet.json").read_text(encoding="utf-8"))
        ["documents"][0]["normalized_sha256"]
    )


def test_finalize_review_refuses_to_overwrite_recorded_response(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    workspace = tmp_path / "review"
    prepare_sanitization_review(
        SanitizationReviewRequestV1.model_validate(_payload(source)),
        workspace=workspace,
    )
    response = SanitizationReviewResponseV1.model_validate(_response_payload(workspace))
    finalize_sanitization_review(
        review_workspace=workspace,
        response=response,
        output_path=tmp_path / "first_run_request.json",
        producer_commit="test-producer",
        generation_command="synthetic-finalization-test",
    )

    with pytest.raises(SanitizationError) as exc_info:
        finalize_sanitization_review(
            review_workspace=workspace,
            response=response,
            output_path=tmp_path / "second_run_request.json",
            producer_commit="test-producer",
            generation_command="synthetic-finalization-test",
        )

    assert exc_info.value.code == "output_not_empty"
    assert not (tmp_path / "second_run_request.json").exists()


@pytest.mark.parametrize(
    ("mutate", "expected_code"),
    [
        (lambda payload: payload.update(review_packet_sha256="0" * 64), "review_packet_hash_mismatch"),
        (lambda payload: payload["decisions"].pop(), "candidate_unresolved"),
        (lambda payload: payload["decisions"].append(dict(payload["decisions"][0])), "decision_conflict"),
        (lambda payload: payload["decisions"][0].update(candidate_id="missing"), "decision_source_mismatch"),
    ],
)
def test_finalize_review_fails_closed_on_response_drift(
    tmp_path,
    mutate,
    expected_code,
):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    workspace = tmp_path / "review"
    prepare_sanitization_review(
        SanitizationReviewRequestV1.model_validate(_payload(source)),
        workspace=workspace,
    )
    payload = _response_payload(workspace)
    mutate(payload)

    with pytest.raises(SanitizationError) as exc_info:
        finalize_sanitization_review(
            review_workspace=workspace,
            response=SanitizationReviewResponseV1.model_validate(payload),
            output_path=tmp_path / "run_request.json",
            producer_commit="test-producer",
            generation_command="synthetic-finalization-test",
        )

    assert exc_info.value.code == expected_code


def test_top_level_cli_finalizes_review_response(tmp_path):
    source = tmp_path / "interview.txt"
    source.write_text(TEXT, encoding="utf-8")
    workspace = tmp_path / "review"
    prepare_sanitization_review(
        SanitizationReviewRequestV1.model_validate(_payload(source)),
        workspace=workspace,
    )
    response_path = tmp_path / "response.json"
    response_path.write_text(json.dumps(_response_payload(workspace)), encoding="utf-8")
    output = tmp_path / "run_request.json"

    result = subprocess.run(
        [
            sys.executable,
            "qc_cli.py",
            "sanitize-finalize-review",
            str(workspace),
            str(response_path),
            "--output",
            str(output),
            "--producer-commit",
            "test-producer",
            "--generation-command",
            "synthetic-finalization-test",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["decision_count"] == 4
    assert output.exists()
