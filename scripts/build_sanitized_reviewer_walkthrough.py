#!/usr/bin/env python3
"""Build and verify the deterministic synthetic sanitizer-to-reviewer artifact."""

from __future__ import annotations

from collections import Counter
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.export.data_exporter import ProjectExporter
from qc_clean.core.bench import (
    d10_cost_latency_scorecard,
    d10_wall_clock_scorecard,
    phase0_scorecard,
)
from qc_clean.core.pipeline.review import ReviewManager
from qc_clean.core.sanitization import (
    DeidentificationDecisionV1,
    IdentifierCandidateV1,
    ResidualRiskInputV1,
    SanitizationProtocolV1,
    SanitizationRunRequestV1,
    SanitizationSourceV1,
    load_and_verify_sanitized_package,
    run_plain_text_sanitization,
)
from qc_clean.schemas.domain import (
    HumanReviewDecision,
    ProjectState,
    ReviewAction,
)
from scripts.build_reviewer_demo import _demo_state
from scripts.bench_phase0 import (
    phase0_input_hashes,
    phase0_run_configuration_hashes,
    write_phase0_benchmark_artifact,
)
from scripts.verify_phase0_benchmark_artifact import (
    verify_phase0_benchmark_artifact,
)


FIXTURE_ROOT = REPO_ROOT / "tests" / "fixtures" / "sanitized_reviewer_walkthrough"
DEFAULT_OUTPUT = (
    REPO_ROOT
    / "docs"
    / "benchmarks"
    / "sanitized_reviewer_walkthrough_2026_07_22"
)
FIXED_TIMESTAMP = "2026-07-22T15:30:00Z"
FIXED_DISPLAY_TIMESTAMP = "2026-07-22 15:30 UTC"
PROJECT_ID = "reviewer-demo"
PUBLIC_APPROVER = "Brian-user-authorization-2026-07-22"
FORBIDDEN_TRANSFORMED_VALUES = (
    "Avery Singh",
    "Jordan Lee",
    "The confidential triage board",
    "; call 555-0138.",
    "paper fallback at 88 Meadow Lane",
    "; email jordan.lee@example.test.",
)


class StrictModel(BaseModel):
    """Strict artifact-contract base."""

    model_config = ConfigDict(extra="forbid")


class WalkthroughArtifactV1(StrictModel):
    """One file declared by the public walkthrough manifest."""

    path: str
    size_bytes: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class WalkthroughManifestV1(StrictModel):
    """Self-hashed manifest for the public synthetic walkthrough."""

    schema_version: Literal[1] = 1
    package_type: Literal["synthetic_sanitized_reviewer_walkthrough"] = (
        "synthetic_sanitized_reviewer_walkthrough"
    )
    generated_at: str
    producer_commit: str
    source_kind: Literal["synthetic_fixture"] = "synthetic_fixture"
    release_class: Literal["public"] = "public"
    sanitizer_manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    document_count: int
    candidate_count: int
    decision_count: int
    transformation_count: int
    transformation_action_counts: dict[str, int]
    code_count: int
    application_count: int
    claim_count: int
    review_decision_count: int
    phase0_artifact_manifest: str
    phase0_scorecard_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    phase0_verification_status: Literal["verified"]
    reviewer_evidence_brief: str
    artifacts: list[WalkthroughArtifactV1]
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    caveats: list[str]


class WalkthroughVerificationV1(StrictModel):
    """Hash and boundary verification result."""

    status: Literal["pass", "fail"]
    checked_artifact_count: int
    failure_count: int
    failures: list[dict[str, str]]


def build_walkthrough(
    output_dir: str | Path,
    *,
    producer_commit: str,
    fixture_root: str | Path = FIXTURE_ROOT,
) -> WalkthroughManifestV1:
    """Build the public synthetic walkthrough into an absent or empty directory."""
    output = Path(output_dir).resolve()
    fixture = Path(fixture_root).resolve()
    if output.exists() and any(output.iterdir()):
        raise ValueError(f"Output directory must be absent or empty: {output}")
    output.mkdir(parents=True, exist_ok=True)

    request = _build_sanitization_request(fixture, producer_commit=producer_commit)
    sanitized_package = output / "sanitized_package"
    with TemporaryDirectory(prefix="qc-plan246-restricted-") as workspace:
        manifest = run_plain_text_sanitization(
            request,
            restricted_workspace=workspace,
            package_dir=sanitized_package,
        )
        transformation_log = json.loads(
            (Path(workspace) / "transformation_log.json").read_text(encoding="utf-8")
        )

    package_verification = load_and_verify_sanitized_package(sanitized_package)
    if package_verification.status != "pass":
        raise ValueError(f"Sanitized package verification failed: {package_verification}")

    state = _reviewed_demo_state(sanitized_package)
    analysis_dir = output / "analysis"
    analysis_dir.mkdir(parents=True, exist_ok=True)
    project_path = analysis_dir / "project_state.json"
    report_path = analysis_dir / "reviewer_report.md"
    review_path = analysis_dir / "review_summary.json"
    lineage_path = analysis_dir / "input_lineage.json"
    _write_json(project_path, state.model_dump(mode="json"))
    ProjectExporter().export_markdown(
        state,
        str(report_path),
        generated_at=FIXED_DISPLAY_TIMESTAMP,
    )
    review_summary = ReviewManager(state).get_review_summary().model_dump(mode="json")
    _write_json(review_path, review_summary)
    lineage = _lineage_payload(state, sanitized_package)
    _write_json(lineage_path, lineage)
    phase0_manifest_path = _write_phase0_artifact(state, output)
    phase0_verification = verify_phase0_benchmark_artifact(phase0_manifest_path)
    if phase0_verification.status != "verified":
        raise ValueError(f"Phase 0 artifact verification failed: {phase0_verification}")
    phase0_manifest = json.loads(phase0_manifest_path.read_text(encoding="utf-8"))
    phase0_scorecard = json.loads(
        (phase0_manifest_path.parent / phase0_manifest["scorecard_file"]).read_text(
            encoding="utf-8"
        )
    )
    release_summary = json.loads(
        (sanitized_package / "release_decision_summary.json").read_text(
            encoding="utf-8"
        )
    )
    reviewer_evidence_path = output / "REVIEWER_EVIDENCE.md"
    _write_reviewer_evidence_brief(
        reviewer_evidence_path,
        state=state,
        release_summary=release_summary,
        lineage=lineage,
        phase0_scorecard=phase0_scorecard,
        phase0_manifest_path=phase0_manifest_path.relative_to(output).as_posix(),
    )
    _write_readme(output / "README.md", producer_commit=producer_commit)

    _reject_transformed_value_leakage(output)
    action_counts = Counter(
        row["action"] for row in transformation_log["transformations"]
    )
    artifacts = [
        _artifact(path, base=output)
        for path in sorted(path for path in output.rglob("*") if path.is_file())
    ]
    walkthrough = WalkthroughManifestV1(
        generated_at=FIXED_TIMESTAMP,
        producer_commit=producer_commit,
        sanitizer_manifest_sha256=manifest.manifest_sha256,
        document_count=len(request.sources),
        candidate_count=len(request.candidates),
        decision_count=len(request.decisions),
        transformation_count=manifest.transformation_count,
        transformation_action_counts=dict(sorted(action_counts.items())),
        code_count=len(state.codebook.codes),
        application_count=len(state.code_applications),
        claim_count=len(state.claims),
        review_decision_count=len(state.review_decisions),
        phase0_artifact_manifest=phase0_manifest_path.relative_to(output).as_posix(),
        phase0_scorecard_sha256=phase0_manifest["scorecard_sha256"],
        phase0_verification_status="verified",
        reviewer_evidence_brief=reviewer_evidence_path.relative_to(output).as_posix(),
        artifacts=artifacts,
        manifest_sha256="0" * 64,
        caveats=[
            "Every source, identifier, participant, and statement is hand-authored synthetic fixture content.",
            "Human decision rows are workflow fixtures authorized for this public test, not expert adjudication.",
            "Phase 0 reports structural fixture metrics only; D3/D7 gold and D10 observability are absent and unestimated.",
            "The analysis is deterministic and hand-authored; it is not a live LLM run or methodological-validity, representativeness, privacy, or SOTA evidence.",
        ],
    )
    walkthrough.manifest_sha256 = _manifest_hash(walkthrough)
    _write_json(output / "artifact_manifest.json", walkthrough.model_dump(mode="json"))
    verification = verify_walkthrough(output)
    if verification.status != "pass":
        raise ValueError(f"Walkthrough verification failed: {verification}")
    return walkthrough


def verify_walkthrough(output_dir: str | Path) -> WalkthroughVerificationV1:
    """Verify the walkthrough self-hash, declared files, and sanitizer package."""
    output = Path(output_dir).resolve()
    failures: list[dict[str, str]] = []
    try:
        manifest = WalkthroughManifestV1.model_validate_json(
            (output / "artifact_manifest.json").read_text(encoding="utf-8")
        )
    except Exception as exc:
        return WalkthroughVerificationV1(
            status="fail",
            checked_artifact_count=0,
            failure_count=1,
            failures=[{"code": "invalid_manifest", "message": str(exc)}],
        )

    if _manifest_hash(manifest) != manifest.manifest_sha256:
        failures.append({
            "code": "manifest_sha256_mismatch",
            "message": "Walkthrough manifest self-hash does not match",
        })

    expected = {row.path for row in manifest.artifacts}
    actual = {
        path.relative_to(output).as_posix()
        for path in output.rglob("*")
        if path.is_file() and path.name != "artifact_manifest.json"
    }
    if unlisted := sorted(actual - expected):
        failures.append({
            "code": "unlisted_artifact",
            "message": f"Unlisted walkthrough files: {unlisted}",
        })
    if missing := sorted(expected - actual):
        failures.append({
            "code": "artifact_missing",
            "message": f"Missing walkthrough files: {missing}",
        })

    checked = 0
    for artifact in manifest.artifacts:
        relative = Path(artifact.path)
        if relative.is_absolute() or ".." in relative.parts:
            failures.append({
                "code": "artifact_path_invalid",
                "message": f"Unsafe walkthrough path: {artifact.path}",
            })
            continue
        path = output / relative
        if not path.is_file():
            continue
        checked += 1
        payload = path.read_bytes()
        if len(payload) != artifact.size_bytes:
            failures.append({
                "code": "artifact_size_mismatch",
                "message": artifact.path,
            })
        if _sha256_bytes(payload) != artifact.sha256:
            failures.append({
                "code": "artifact_sha256_mismatch",
                "message": artifact.path,
            })

    sanitizer_verification = load_and_verify_sanitized_package(
        output / "sanitized_package"
    )
    if sanitizer_verification.status != "pass":
        failures.append({
            "code": "sanitizer_package_invalid",
            "message": json.dumps(sanitizer_verification.model_dump(mode="json")),
        })
    phase0_verification = verify_phase0_benchmark_artifact(
        output / manifest.phase0_artifact_manifest
    )
    if phase0_verification.status != "verified":
        failures.append({
            "code": "phase0_artifact_invalid",
            "message": json.dumps(phase0_verification.model_dump(mode="json")),
        })
    return WalkthroughVerificationV1(
        status="fail" if failures else "pass",
        checked_artifact_count=checked,
        failure_count=len(failures),
        failures=failures,
    )


def _build_sanitization_request(
    fixture_root: Path,
    *,
    producer_commit: str,
) -> SanitizationRunRequestV1:
    raw_dir = fixture_root / "raw"
    sources: list[SanitizationSourceV1] = []
    candidates: list[IdentifierCandidateV1] = []
    decisions: list[DeidentificationDecisionV1] = []
    specs = {
        "doc-avery": [
            ("Avery Singh", "pseudonymize", "Avery", "person_name", 0),
            ("Avery Singh", "pseudonymize", "Avery", "person_name", 1),
            ("Avery Singh", "pseudonymize", "Avery", "person_name", 2),
            ("The confidential triage board", "generalize", "The triage board", "workplace_detail", 0),
            ("; call 555-0138.", "redact", ".", "phone_number", 0),
            ("network drops", "retain", None, "technical_phrase", 0),
            ("blocked intake work", "not_identifier", None, "ordinary_phrase", 0),
        ],
        "doc-jordan": [
            ("Jordan Lee", "pseudonymize", "Jordan", "person_name", 0),
            ("Jordan Lee", "pseudonymize", "Jordan", "person_name", 1),
            ("Jordan Lee", "pseudonymize", "Jordan", "person_name", 2),
            ("paper fallback at 88 Meadow Lane", "generalize", "paper fallback", "address", 0),
            ("; email jordan.lee@example.test.", "redact", ".", "email", 0),
            ("network outages", "retain", None, "technical_phrase", 0),
            ("supervisors", "not_identifier", None, "role", 0),
        ],
    }
    filenames = {
        "doc-avery": "avery_operations_manager.txt",
        "doc-jordan": "jordan_clinical_lead.txt",
    }
    for doc_id, filename in filenames.items():
        path = raw_dir / filename
        text = path.read_text(encoding="utf-8")
        sources.append(SanitizationSourceV1(
            doc_id=doc_id,
            path=str(path),
            expected_sha256=_sha256_text(text),
        ))
        for index, (span, action, replacement, category, occurrence) in enumerate(
            specs[doc_id]
        ):
            start = _nth_index(text, span, occurrence)
            candidate_id = f"candidate:{doc_id}:{index:02d}"
            candidates.append(IdentifierCandidateV1(
                candidate_id=candidate_id,
                doc_id=doc_id,
                start_char=start,
                end_char=start + len(span),
                span_sha256=_sha256_text(span),
                category=category,
                detector="hand_authored_synthetic_fixture",
                reason="Bounded synthetic walkthrough decision",
            ))
            decisions.append(DeidentificationDecisionV1(
                candidate_id=candidate_id,
                action=action,
                replacement=replacement,
                rationale=(
                    "Apply the declared synthetic fixture transformation."
                    if replacement is not None
                    else "Retain as a reviewed non-sensitive synthetic phrase."
                ),
                reviewer=PUBLIC_APPROVER,
                reviewer_kind="human",
                decided_at=FIXED_TIMESTAMP,
            ))

    return SanitizationRunRequestV1(
        schema_version=1,
        package_type="sanitization_run_request",
        producer_commit=producer_commit,
        generation_command=(
            "make sanitized-reviewer-walkthrough "
            "OUTPUT=docs/benchmarks/sanitized_reviewer_walkthrough_2026_07_22 "
            f"PRODUCER_COMMIT={producer_commit}"
        ),
        protocol=SanitizationProtocolV1(
            schema_version=1,
            package_type="sanitization_protocol",
            protocol_id="plan246-synthetic-public-v1",
            revision_id="plan246-walkthrough-v1",
            purpose="Build a public end-to-end synthetic sanitizer and reviewer walkthrough",
            release_class="public",
            source_kind="synthetic_fixture",
            source_authority_confirmed=True,
            source_authority_label="hand-authored-repository-fixture",
            network_detection_allowed=False,
            approved_by=PUBLIC_APPROVER,
            approved_at=FIXED_TIMESTAMP,
            public_release_approved=True,
            public_release_approved_by=PUBLIC_APPROVER,
            public_release_approved_at=FIXED_TIMESTAMP,
        ),
        sources=sources,
        candidates=candidates,
        decisions=decisions,
        residual_risk=ResidualRiskInputV1(
            record_id="plan246-synthetic-public-risk-v1",
            risks=[
                "Readers may mistake synthetic workflow labels for expert adjudication.",
                "A successful synthetic transformation does not establish real-data de-identification performance.",
            ],
            mitigations=[
                "Label every source and analytic output as hand-authored synthetic fixture content.",
                "Prohibit privacy, methodological-validity, representativeness, and SOTA claims.",
            ],
            accepted_by=PUBLIC_APPROVER,
            accepted_at=FIXED_TIMESTAMP,
        ),
    )


def _reviewed_demo_state(sanitized_package: Path) -> ProjectState:
    baseline = _demo_state()
    expected_by_id = {
        document.id: document.content
        for document in baseline.corpus.documents
        if document.id in {"doc-avery", "doc-jordan"}
    }
    sanitized_contents = {
        doc_id: (sanitized_package / "documents" / f"{doc_id}.txt").read_text(
            encoding="utf-8"
        )
        for doc_id in expected_by_id
    }
    for doc_id, expected in expected_by_id.items():
        if sanitized_contents[doc_id] != expected:
            raise ValueError(f"Sanitized text does not match reviewer-demo input: {doc_id}")

    state = _compact_two_document_demo(
        _demo_state(document_contents=sanitized_contents)
    )

    manager = ReviewManager(state)
    manager.apply_decisions([
        HumanReviewDecision(
            id="review-code-visibility",
            target_type="code",
            target_id="C_VISIBILITY",
            action=ReviewAction.APPROVE,
            rationale="Retain the bounded synthetic coordination code for walkthrough review.",
            created_at=FIXED_TIMESTAMP,
        ),
        HumanReviewDecision(
            id="review-claim-visibility",
            target_type="claim",
            target_id="claim_visibility_coordination",
            action=ReviewAction.APPROVE,
            rationale="Exact anchors support this claim within the two synthetic documents.",
            created_at=FIXED_TIMESTAMP,
        ),
        HumanReviewDecision(
            id="review-claim-positive",
            target_type="claim",
            target_id="claim_visibility_only_positive",
            action=ReviewAction.MODIFY,
            rationale="Make the two-document synthetic scope explicit in the claim text.",
            new_value={
                "claim_text": (
                    "In these two synthetic interviews, a simple positive-efficiency "
                    "interpretation is incomplete because one participant describes "
                    "visibility as feeling watched."
                )
            },
            created_at=FIXED_TIMESTAMP,
        ),
        HumanReviewDecision(
            id="review-claim-negative-case",
            target_type="claim",
            target_id="claim_negative_case_monitoring",
            action=ReviewAction.APPROVE,
            rationale="Retain the exact contrary anchor as a synthetic negative-case example.",
            created_at=FIXED_TIMESTAMP,
        ),
    ])
    payload = state.model_dump(mode="json")
    _normalize_generated_fields(payload)
    return ProjectState.model_validate(payload)


def _compact_two_document_demo(state: ProjectState) -> ProjectState:
    """Retain the frozen two-document sanitizer fixture from the richer UI demo."""
    document_ids = {"doc-avery", "doc-jordan"}
    code_ids = {"C_VISIBILITY", "C_MONITORING", "C_FALLBACK"}
    application_ids = {
        "A_VISIBILITY_AVERY",
        "A_VISIBILITY_JORDAN",
        "A_MONITORING_AVERY",
        "A_MONITORING_JORDAN",
        "A_FALLBACK_AVERY",
        "A_FALLBACK_JORDAN",
    }
    claim_ids = {
        "claim_visibility_coordination",
        "claim_visibility_only_positive",
        "claim_fallback_resilience",
        "claim_negative_case_monitoring",
    }

    state.corpus.documents = [
        document for document in state.corpus.documents if document.id in document_ids
    ]
    state.segments = [
        segment for segment in state.segments if segment.doc_id in document_ids
    ]
    state.code_applications = [
        application
        for application in state.code_applications
        if application.id in application_ids
    ]
    state.codebook.codes = [
        code for code in state.codebook.codes if code.id in code_ids
    ]
    for code in state.codebook.codes:
        code.parent_id = None
        code.level = 0
        code.mention_count = 2

    state.code_relationships = state.code_relationships[:2]
    for relationship in state.code_relationships:
        relationship.evidence_application_ids = [
            application_id
            for application_id in relationship.evidence_application_ids
            if application_id in application_ids
        ]
    state.entities = state.entities[:2]
    state.entity_relationships = state.entity_relationships[:1]

    state.claims = [claim for claim in state.claims if claim.id in claim_ids]
    for claim in state.claims:
        claim.scope.doc_ids = [
            document_id
            for document_id in claim.scope.doc_ids
            if document_id in document_ids
        ]
        claim.scope.application_ids = [
            application_id
            for application_id in claim.scope.application_ids
            if application_id in application_ids
        ]
        claim.scope.participant_names = [
            name
            for name in claim.scope.participant_names
            if name in {"Avery", "Jordan"}
        ]
        claim.supporting_anchors = [
            anchor
            for anchor in claim.supporting_anchors
            if anchor.doc_id in document_ids
        ]
        claim.contrary_anchors = [
            anchor
            for anchor in claim.contrary_anchors
            if anchor.doc_id in document_ids
        ]
    state.claim_relationships = []

    for pattern in state.observed_patterns:
        pattern.doc_ids = [
            document_id for document_id in pattern.doc_ids if document_id in document_ids
        ]
        pattern.application_ids = [
            application_id
            for application_id in pattern.application_ids
            if application_id in application_ids
        ]
        pattern.support_anchors = [
            anchor for anchor in pattern.support_anchors if anchor.doc_id in document_ids
        ]
        pattern.count = 2
        pattern.total = 2
        pattern.strength = 1.0
    for memo in state.memos:
        memo.code_refs = [code_id for code_id in memo.code_refs if code_id in code_ids]
        memo.doc_refs = [
            document_id for document_id in memo.doc_refs if document_id in document_ids
        ]
    if state.corpus_scope is not None:
        state.corpus_scope.sampling_frame = (
            "Two hand-authored fixture transcripts for software review only"
        )
    return state


def _lineage_payload(state: ProjectState, sanitized_package: Path) -> dict[str, Any]:
    documents = []
    for document in sorted(state.corpus.documents, key=lambda row: row.id):
        path = sanitized_package / "documents" / f"{document.id}.txt"
        payload = path.read_bytes()
        documents.append({
            "doc_id": document.id,
            "analysis_name": document.name,
            "sanitized_artifact": f"sanitized_package/documents/{document.id}.txt",
            "sanitized_sha256": _sha256_bytes(payload),
            "analysis_content_sha256": _sha256_text(document.content),
            "exact_byte_match": payload == document.content.encode("utf-8"),
        })
    return {
        "schema_version": 1,
        "package_type": "sanitized_analysis_input_lineage",
        "project_id": state.id,
        "documents": documents,
        "all_exact_byte_matches": all(row["exact_byte_match"] for row in documents),
        "caveat": "This binds synthetic sanitized bytes to deterministic analysis inputs; it is not real-data privacy evidence.",
    }


def _write_phase0_artifact(state: ProjectState, output: Path) -> Path:
    """Write a fixed-provenance Phase 0 package from the exact walkthrough state."""
    card = phase0_scorecard(state)
    card.setdefault("_meta", {})["input_hashes"] = phase0_input_hashes(
        state,
        d3_gold_file=None,
        d3_baselines_file=None,
        d3_comparison_protocol_file=None,
        gold_file=None,
        d7_baselines_file=None,
        prompt_injection_file=None,
        inv7_live_protocol_file=None,
        d6_bias_protocol_file=None,
        d4_codebook_quality_protocol_file=None,
        d8_gt_fidelity_protocol_file=None,
        d9_interpretive_preference_protocol_file=None,
        confidence_calibration_protocol_file=None,
        bias_counterfactual_file=None,
        bias_stratified_file=None,
        codebook_quality_file=None,
        gt_fidelity_file=None,
        interpretive_preference_file=None,
        confidence_calibration_file=None,
        observability_db=None,
    )
    card["_meta"]["run_configuration_hashes"] = phase0_run_configuration_hashes(
        state
    )
    card["wall_clock_d10"] = d10_wall_clock_scorecard(state)
    observability_placeholder = Path("__plan247_no_observability_db__.sqlite")
    if observability_placeholder.exists():
        raise ValueError(f"Reserved observability placeholder exists: {observability_placeholder}")
    card["cost_latency_d10"] = d10_cost_latency_scorecard(
        state,
        observability_placeholder,
    )
    generated_at = datetime(2026, 7, 22, 15, 45, tzinfo=timezone.utc)
    return write_phase0_benchmark_artifact(
        card,
        output / "benchmark_artifacts",
        state=state,
        command={
            "entrypoint": "scripts/build_sanitized_reviewer_walkthrough.py",
            "project_id": state.id,
            "mode": "synthetic_public_walkthrough",
            "gold_inputs": [],
            "observability": "not_supplied",
        },
        generated_at=generated_at,
        scorecard_text=json.dumps(card, indent=2),
    ) / "manifest.json"


def _write_readme(path: Path, *, producer_commit: str) -> None:
    path.write_text(
        "\n".join([
            "# Synthetic Sanitized Reviewer Walkthrough",
            "",
            "This committed artifact connects two hand-authored synthetic raw interviews",
            "to a publicly approved synthetic sanitizer package, exact-byte analysis input",
            "lineage, deterministic coding and claims, bounded review decisions, and a",
            "Markdown export. No real participant, institution, event, or private datum is",
            "represented.",
            "",
            "The public synthetic source fixtures are in",
            "`../../../tests/fixtures/sanitized_reviewer_walkthrough/raw/`; their",
            "fixture-specific authority and evidence boundary are documented in the",
            "adjacent fixture `README.md`.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "make sanitized-reviewer-walkthrough \\",
            "  OUTPUT=test_output/plan246_walkthrough_reproduction \\",
            f"  PRODUCER_COMMIT={producer_commit}",
            "make verify-sanitized-reviewer-walkthrough \\",
            "  ARTIFACT=test_output/plan246_walkthrough_reproduction",
            "```",
            "",
            "## Review Path",
            "",
            "1. Read `REVIEWER_EVIDENCE.md` for the shortest trace across",
            "   sanitization, lineage, anchored analysis, review, and Phase 0 status.",
            "2. Inspect `sanitized_package/manifest.json` and",
            "   `sanitized_package/release_decision_summary.json` for the synthetic-only",
            "   public release gate and transformation totals.",
            "3. Inspect `analysis/input_lineage.json` for exact-byte bindings from both",
            "   sanitized documents into the analysis state.",
            "4. Inspect `analysis/project_state.json` for codes, six anchored applications,",
            "   four claims, contrary evidence, and four review decisions.",
            "5. Read `analysis/reviewer_report.md` for the reviewer-facing export.",
            "6. Inspect `benchmark_artifacts/` for the versioned Phase 0 scorecard,",
            "   timing placeholder, manifest, input hashes, and explicit missing-gold",
            "   and missing-observability statuses.",
            "7. Verify every declared file plus the nested sanitizer and Phase 0",
            "   packages with the command",
            "   above.",
            "",
            "## Evidence Boundary",
            "",
            "This is deterministic software/workflow evidence over synthetic fixture data.",
            "The transformation and review decisions are not expert labels. The artifact",
            "does not establish real-data de-identification, anonymity, privacy compliance,",
            "methodological validity, representativeness, model quality, timing/cost",
            "performance, parity, superiority, or SOTA status.",
            "",
        ]),
        encoding="utf-8",
    )


def _write_reviewer_evidence_brief(
    path: Path,
    *,
    state: ProjectState,
    release_summary: dict[str, Any],
    lineage: dict[str, Any],
    phase0_scorecard: dict[str, Any],
    phase0_manifest_path: str,
) -> None:
    """Render a short trace through the already-built synthetic evidence."""
    lineage_row = next(
        row for row in lineage["documents"] if row["doc_id"] == "doc-avery"
    )
    application = next(
        row for row in state.code_applications if row.id == "A_VISIBILITY_AVERY"
    )
    claim = next(
        row for row in state.claims if row.id == "claim_visibility_only_positive"
    )
    review = next(
        row
        for row in state.review_decisions
        if row.id == "review-claim-positive"
    )
    grounding = phase0_scorecard["grounding"]
    coverage = phase0_scorecard["coverage"]
    claim_anchors = phase0_scorecard["claim_anchor_coverage"]
    d3 = phase0_scorecard["application_validity_d3"]
    d7 = phase0_scorecard["disconfirmation_d7"]
    wall_clock = phase0_scorecard["wall_clock_d10"]
    cost_latency = phase0_scorecard["cost_latency_d10"]

    path.write_text(
        "\n".join([
            "# Reviewer Evidence Brief",
            "",
            "This is the shortest evidence path through the public synthetic",
            "walkthrough. Every source, label, decision, and analytic row is a",
            "hand-authored fixture; follow the cited files for complete context.",
            "",
            "## 1. Governed Sanitization",
            "",
            "- Files: `sanitized_package/manifest.json` and",
            "  `sanitized_package/release_decision_summary.json`.",
            f"- {release_summary['reviewed_candidate_count']} reviewed candidates: "
            f"{release_summary['transformed_candidate_count']} transformed and "
            f"{release_summary['retained_candidate_count']} retained; release decision "
            f"`{release_summary['decision']}` for source kind "
            f"`{release_summary['source_kind']}`.",
            "",
            "## 2. Exact Analysis-Input Lineage",
            "",
            "- File: `analysis/input_lineage.json`.",
            f"- `{lineage_row['doc_id']}` maps "
            f"`{lineage_row['sanitized_artifact']}` into analysis with "
            f"`exact_byte_match={str(lineage_row['exact_byte_match']).lower()}` and "
            f"SHA-256 `{lineage_row['sanitized_sha256']}`.",
            "",
            "## 3. Anchored Coding",
            "",
            "- File: `analysis/project_state.json`.",
            f"- Application `{application.id}` binds code `{application.code_id}` to "
            f"`{application.doc_id}` chars {application.start_char}:{application.end_char}: "
            f'“{application.quote_text}”',
            "",
            "## 4. Claim And Human Review Fixture",
            "",
            "- Files: `analysis/project_state.json` and `analysis/reviewer_report.md`.",
            f"- Claim `{claim.id}` is `{claim.adjudication_status.value}` after decision "
            f"`{review.id}` (`{review.action.value}`): {claim.claim_text}",
            "",
            "## 5. Phase 0 Structural Accounting",
            "",
            f"- Manifest: `{phase0_manifest_path}`.",
            f"- {grounding['anchored_verified']}/{grounding['total_applications']} "
            "verified application anchors.",
            f"- {coverage['examined_segments']}/{coverage['total_segments']} examined; "
            f"{coverage['coded_segments']}/{coverage['total_segments']} coded synthetic "
            "segments.",
            f"- {claim_anchors['anchored_claims']}/{claim_anchors['total_claims']} "
            "structurally anchored claims.",
            f"- D3 application validity: `{d3['status']}`.",
            f"- D7 disconfirmation: `{d7['status']}`.",
            f"- D10 wall-clock: `{wall_clock['status']}`.",
            f"- D10 cost/latency: `{cost_latency['status']}`.",
            "",
            "## Evidence Boundary",
            "",
            "This brief is synthetic software/provenance evidence. Perfect fixture",
            "counts are not model-quality evidence. Nothing here establishes real-data",
            "privacy, expert agreement, methodological validity, timing/cost performance,",
            "representativeness, parity, superiority, or SOTA status.",
            "",
        ]),
        encoding="utf-8",
    )


def _normalize_generated_fields(value: Any, path: tuple[str, ...] = ()) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            child_path = (*path, key)
            if key in {"created_at", "updated_at", "inactive_at"} and child is not None:
                value[key] = FIXED_TIMESTAMP
            elif key == "id" and isinstance(child, str) and _looks_like_uuid(child):
                value[key] = "fixture-" + hashlib.sha256(
                    "/".join(child_path).encode("utf-8")
                ).hexdigest()[:20]
            else:
                _normalize_generated_fields(child, child_path)
    elif isinstance(value, list):
        for index, child in enumerate(value):
            _normalize_generated_fields(child, (*path, str(index)))


def _looks_like_uuid(value: str) -> bool:
    return bool(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", value))


def _nth_index(text: str, span: str, occurrence: int) -> int:
    starts = [match.start() for match in re.finditer(re.escape(span), text)]
    try:
        return starts[occurrence]
    except IndexError as exc:
        raise ValueError(f"Missing occurrence {occurrence} for synthetic span") from exc


def _reject_transformed_value_leakage(output: Path) -> None:
    public_text = "\n".join(
        path.read_text(encoding="utf-8")
        for path in sorted(path for path in output.rglob("*") if path.is_file())
    )
    if leaked := [value for value in FORBIDDEN_TRANSFORMED_VALUES if value in public_text]:
        raise ValueError(f"Public walkthrough leaked transformed fixture values: {len(leaked)}")


def _artifact(path: Path, *, base: Path) -> WalkthroughArtifactV1:
    payload = path.read_bytes()
    return WalkthroughArtifactV1(
        path=path.relative_to(base).as_posix(),
        size_bytes=len(payload),
        sha256=_sha256_bytes(payload),
    )


def _manifest_hash(manifest: WalkthroughManifestV1) -> str:
    payload = manifest.model_dump(mode="json")
    payload["manifest_sha256"] = ""
    return _sha256_text(json.dumps(payload, sort_keys=True, separators=(",", ":")))


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def main(argv: list[str] | None = None) -> int:
    """Build or verify the public synthetic walkthrough."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--producer-commit")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args(argv)

    if args.verify:
        verification = verify_walkthrough(args.output)
        print(json.dumps(verification.model_dump(mode="json"), indent=2, sort_keys=True))
        return 0 if verification.status == "pass" else 1
    if not args.producer_commit:
        parser.error("--producer-commit is required when building")
    manifest = build_walkthrough(args.output, producer_commit=args.producer_commit)
    print(json.dumps({
        "status": "pass",
        "package_type": manifest.package_type,
        "release_class": manifest.release_class,
        "document_count": manifest.document_count,
        "transformation_count": manifest.transformation_count,
        "claim_count": manifest.claim_count,
        "review_decision_count": manifest.review_decision_count,
        "manifest_sha256": manifest.manifest_sha256,
        "output": args.output,
    }, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
