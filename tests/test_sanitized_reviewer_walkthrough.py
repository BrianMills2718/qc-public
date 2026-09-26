"""Tests for the public synthetic sanitizer-to-reviewer walkthrough."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess
import sys

from scripts.build_sanitized_reviewer_walkthrough import (
    FORBIDDEN_TRANSFORMED_VALUES,
    build_walkthrough,
    verify_walkthrough,
)
from scripts.bench_phase0 import sha256_jsonable
from scripts.verify_phase0_benchmark_artifact import (
    verify_phase0_benchmark_artifact,
)


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_walkthrough_binds_mixed_sanitization_to_reviewed_analysis(tmp_path):
    output = tmp_path / "walkthrough"

    manifest = build_walkthrough(output, producer_commit="test-producer")

    assert manifest.release_class == "public"
    assert manifest.source_kind == "synthetic_fixture"
    assert manifest.document_count == 2
    assert manifest.candidate_count == 14
    assert manifest.decision_count == 14
    assert manifest.transformation_count == 10
    assert manifest.transformation_action_counts == {
        "generalize": 2,
        "pseudonymize": 6,
        "redact": 2,
    }
    assert manifest.application_count == 6
    assert manifest.claim_count == 4
    assert manifest.review_decision_count == 4
    assert manifest.phase0_verification_status == "verified"
    assert manifest.reviewer_evidence_brief == "REVIEWER_EVIDENCE.md"

    lineage = json.loads(
        (output / "analysis" / "input_lineage.json").read_text(encoding="utf-8")
    )
    project = json.loads(
        (output / "analysis" / "project_state.json").read_text(encoding="utf-8")
    )
    release = json.loads(
        (output / "sanitized_package" / "release_decision_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert lineage["all_exact_byte_matches"] is True
    assert all(row["exact_byte_match"] for row in lineage["documents"])
    assert len(project["review_decisions"]) == 4
    assert release["decision"] == "public_approved"
    assert release["source_kind"] == "synthetic_fixture"
    assert verify_walkthrough(output).status == "pass"

    phase0_manifest_path = output / manifest.phase0_artifact_manifest
    phase0_manifest = json.loads(phase0_manifest_path.read_text(encoding="utf-8"))
    scorecard = json.loads(
        (phase0_manifest_path.parent / phase0_manifest["scorecard_file"]).read_text(
            encoding="utf-8"
        )
    )
    assert verify_phase0_benchmark_artifact(phase0_manifest_path).status == "verified"
    assert phase0_manifest["input_hashes"]["project_state_sha256"] == (
        sha256_jsonable(project)
    )
    assert scorecard["grounding"]["anchored_verified"] == 6
    assert scorecard["grounding"]["grounding_rate"] == 1.0
    assert scorecard["coverage"]["examined_rate"] == 1.0
    assert scorecard["claim_anchor_coverage"]["anchored_rate"] == 1.0
    assert scorecard["application_validity_d3"]["status"] == "not_available"
    assert scorecard["disconfirmation_d7"]["status"] == "not_available"
    assert scorecard["wall_clock_d10"]["status"] == "not_available"
    assert scorecard["cost_latency_d10"]["status"] == "not_available"

    brief = (output / manifest.reviewer_evidence_brief).read_text(encoding="utf-8")
    assert "14 reviewed candidates: 10 transformed and 4 retained" in brief
    assert "`doc-avery`" in brief
    assert "`A_VISIBILITY_AVERY`" in brief
    assert "`claim_visibility_only_positive`" in brief
    assert "`review-claim-positive`" in brief
    assert "is `revised` after decision" in brief
    assert "ClaimAdjudicationStatus" not in brief
    assert "6/6 verified application anchors" in brief
    assert "6/6 examined; 6/6 coded synthetic segments" in brief
    assert "4/4 structurally anchored claims" in brief
    assert "D3 application validity: `not_available`" in brief
    assert "D7 disconfirmation: `not_available`" in brief
    assert "D10 wall-clock: `not_available`" in brief
    assert "D10 cost/latency: `not_available`" in brief
    assert "not model-quality evidence" in brief
    assert any(
        artifact.path == manifest.reviewer_evidence_brief
        for artifact in manifest.artifacts
    )

    public_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in output.rglob("*")
        if path.is_file()
    )
    assert not any(value in public_text for value in FORBIDDEN_TRANSFORMED_VALUES)


def test_walkthrough_regeneration_is_byte_identical(tmp_path):
    first = tmp_path / "first"
    second = tmp_path / "second"
    build_walkthrough(first, producer_commit="test-producer")
    build_walkthrough(second, producer_commit="test-producer")

    first_files = {
        path.relative_to(first): path.read_bytes()
        for path in first.rglob("*")
        if path.is_file()
    }
    second_files = {
        path.relative_to(second): path.read_bytes()
        for path in second.rglob("*")
        if path.is_file()
    }
    assert first_files == second_files


def test_walkthrough_verifier_rejects_tampering(tmp_path):
    output = tmp_path / "walkthrough"
    build_walkthrough(output, producer_commit="test-producer")
    (output / "analysis" / "reviewer_report.md").write_text(
        "tampered",
        encoding="utf-8",
    )

    verification = verify_walkthrough(output)

    assert verification.status == "fail"
    assert {failure["code"] for failure in verification.failures} == {
        "artifact_size_mismatch",
        "artifact_sha256_mismatch",
    }


def test_walkthrough_verifier_rejects_nested_phase0_tampering(tmp_path):
    output = tmp_path / "walkthrough"
    manifest = build_walkthrough(output, producer_commit="test-producer")
    phase0_manifest = json.loads(
        (output / manifest.phase0_artifact_manifest).read_text(encoding="utf-8")
    )
    scorecard = (
        output
        / manifest.phase0_artifact_manifest
    ).parent / phase0_manifest["scorecard_file"]
    scorecard.write_text("{}", encoding="utf-8")

    verification = verify_walkthrough(output)

    assert verification.status == "fail"
    assert "phase0_artifact_invalid" in {
        failure["code"] for failure in verification.failures
    }


def test_top_level_cli_builds_and_verifies_walkthrough(tmp_path):
    output = tmp_path / "walkthrough"
    build_result = subprocess.run(
        [
            sys.executable,
            "qc_cli.py",
            "build-sanitized-reviewer-walkthrough",
            "--output",
            str(output),
            "--producer-commit",
            "test-producer",
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    verify_result = subprocess.run(
        [
            sys.executable,
            "qc_cli.py",
            "verify-sanitized-reviewer-walkthrough",
            str(output),
        ],
        cwd=REPO_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert build_result.returncode == 0, build_result.stderr
    assert verify_result.returncode == 0, verify_result.stderr
    assert json.loads(build_result.stdout)["status"] == "pass"
    assert json.loads(verify_result.stdout)["status"] == "pass"
