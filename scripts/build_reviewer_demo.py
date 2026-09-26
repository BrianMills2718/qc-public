#!/usr/bin/env python3
"""Build a deterministic reviewer demo packet for qualitative_coding.

The packet is intentionally synthetic and LLM-free. It demonstrates the local
software surfaces that Brian can inspect before any live-data or live-model
review: project state, exports, API/review/graph snapshots, and Phase 0
structural scorecard artifacts.
"""

from __future__ import annotations

import argparse
from contextlib import redirect_stdout
from datetime import datetime
import hashlib
import io
import json
import os
from pathlib import Path
import sys
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.export.data_exporter import ProjectExporter
from qc_clean.core.calibration import (
    calibration_readout,
    freeze_calibration_run,
    open_assisted_review,
    record_assisted_review,
    record_blind_decision,
)
from qc_clean.core.codebook_diff import codebook_version_diff
from qc_clean.core.codebook_groups import set_mutually_exclusive_groups
from qc_clean.core.codebook_policy import (
    apply_codebook_seed_merge_review,
    codebook_sha256,
    decide_codebook_proposal,
    prepare_codebook_seed_merge_review,
    record_codebook_proposals,
    resolve_codebook_seed_merge_item,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.core.evidence_collections import add_member, add_memo, create_collection
from qc_clean.core.process_tracing_handoff import write_process_tracing_handoff_package
from qc_clean.plugins.api.api_server import QCAPIServer
from qc_clean.schemas.attribute_analysis import (
    AnalysisSubjectConfiguration,
    AttributeOption,
    CaseDocumentMembership,
    CaseRecord,
    CategoricalAttributeDefinition,
    ConcreteAttributeAssignment,
    DeclarationProvenance,
    WholeDocumentScope,
)
from qc_clean.schemas.domain import (
    AbductiveCandidateExplanation,
    AnalyticClaim,
    AnalysisMemo,
    AnalysisPhaseResult,
    CausalInterpretationStatus,
    ClaimAdjudicationStatus,
    ClaimAnchor,
    ClaimKind,
    ClaimRelationship,
    ClaimScope,
    ClaimSupportStatus,
    Code,
    CodeApplication,
    CodeRelationship,
    Codebook,
    CodebookApplicationMode,
    CodebookPolicy,
    CodebookProposalDecisionRequest,
    CodebookSeedConflictAction,
    CodebookSeedKind,
    CodebookSeedCompositionRequest,
    CodebookSeedMergeResolutionRequest,
    CodebookSeedMergeReviewCreateRequest,
    CodebookSeedRecord,
    CodebookSeedRequest,
    CodebookSemanticConflictCandidate,
    Corpus,
    CorpusScope,
    Document,
    DomainEntityRelationship,
    Entity,
    Methodology,
    MutuallyExclusiveCodeGroup,
    MutuallyExclusiveGroupsRequest,
    NewCodePolicy,
    ObservedPattern,
    ObservedPatternKind,
    PipelineStatus,
    ProjectConfig,
    ProjectState,
    Provenance,
    Recommendation,
    Segment,
    Synthesis,
    SynthesisProposition,
    AssistedCalibrationReviewRequest,
    CalibrationRunRequest,
    HumanCodingDecisionRequest,
    ManualCodingDisposition,
)
from scripts import bench_phase0


PROJECT_ID = "reviewer-demo"
SEED_REVIEW_PROJECT_ID = "reviewer-demo-seed-merge"
DEFAULT_OUTPUT_DIR = Path("test_output/reviewer_demo")
DEMO_CAVEAT = (
    "Deterministic reviewer demo built from synthetic, hand-authored fixture "
    "state; not methodological validity evidence and not SOTA evidence."
)


def build_reviewer_demo(output_dir: Path | str = DEFAULT_OUTPUT_DIR) -> dict[str, Any]:
    """Build the reviewer demo packet and return its manifest payload."""
    output_dir = Path(output_dir)
    projects_dir = output_dir / "projects"
    transcripts_dir = output_dir / "transcripts"
    exports_dir = output_dir / "exports"
    snapshots_dir = output_dir / "api_snapshots"
    benchmark_dir = output_dir / "benchmark_artifacts"
    handoff_dir = output_dir / "handoff"
    workbench_dir = output_dir / "workbench"

    for directory in [
        output_dir,
        projects_dir,
        transcripts_dir,
        exports_dir,
        snapshots_dir,
        benchmark_dir,
        handoff_dir,
        workbench_dir,
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    state = _demo_state()
    collection = create_collection(
        state,
        name="Visibility coordination evidence",
        description="Synthetic retained evidence for the Packet 3 walkthrough.",
    )
    add_member(state, collection_id=collection.id, record_id="A_VISIBILITY_AVERY")
    add_memo(
        state,
        collection_id=collection.id,
        title="Coordination memo",
        content="The retained excerpt supports a bounded coordination observation.",
    )
    calibration, hierarchy = _attach_workbench_examples(state)
    seed_review_state, seed_review = _seed_merge_demo_state()
    _write_fixture_transcripts(state, transcripts_dir)

    store = ProjectStore(projects_dir=projects_dir)
    project_state_path = store.save(state)
    seed_review_project_state_path = store.save(seed_review_state)

    exporter = ProjectExporter()
    json_export = Path(
        exporter.export_json(
            state,
            str(exports_dir / "reviewer-demo-export.json"),
        )
    )
    markdown_export = Path(
        exporter.export_markdown(
            state,
            str(exports_dir / "reviewer-demo-report.md"),
        )
    )

    snapshots = _write_api_snapshots(projects_dir, snapshots_dir)
    process_tracing_handoff = handoff_dir / "process_tracing_handoff.json"
    write_process_tracing_handoff_package(state, process_tracing_handoff)
    scorecard, benchmark_manifest = _write_scorecard_artifacts(
        projects_dir,
        output_dir,
        benchmark_dir,
    )

    workbench = _write_workbench_artifacts(
        workbench_dir,
        state,
        seed_review,
        calibration,
        hierarchy,
        seed_review_project_state_path,
    )

    readme = output_dir / "README.md"
    self_review = output_dir / "SELF_REVIEW.md"
    _write_readme(readme, output_dir, projects_dir)
    _write_self_review(self_review)

    manifest = {
        "schema_version": 1,
        "project_id": state.id,
        "generated_at": datetime.now().isoformat(),
        "caveat": DEMO_CAVEAT,
        "output_dir": str(output_dir),
        "projects_dir": str(projects_dir),
        "readme": str(readme),
        "self_review": str(self_review),
        "project_state": str(project_state_path),
        "markdown_export": str(markdown_export),
        "json_export": str(json_export),
        "scorecard": str(scorecard),
        "benchmark_manifest": str(benchmark_manifest),
        "process_tracing_handoff": str(process_tracing_handoff),
        "workbench": workbench,
        **snapshots,
    }
    manifest_path = output_dir / "packet_manifest.json"
    _write_json(manifest_path, manifest)
    manifest["packet_manifest"] = str(manifest_path)
    return manifest


def _seed_merge_demo_state() -> tuple[ProjectState, dict[str, Any]]:
    """Build one applied Packet 4 review through the real shared service."""
    state = ProjectState(
        id=SEED_REVIEW_PROJECT_ID,
        name="Reviewer Demo: Applied Seed Conflict",
        config=ProjectConfig(model_name="deterministic-fixture-no-llm"),
    )
    human_codebook = Codebook(codes=[Code(
        id="JOB_INSECURITY",
        name="Job insecurity",
        definition="Fear that work will become unstable or disappear.",
        level=0,
    )])
    imported_codebook = Codebook(codes=[Code(
        id="AUTOMATION_ANXIETY",
        name="Automation anxiety",
        definition="Concern that automation will threaten employment.",
        level=0,
    )])
    request = CodebookSeedMergeReviewCreateRequest(
        composition=CodebookSeedCompositionRequest(seeds=[
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="fixture-human-seed",
                    kind=CodebookSeedKind.HUMAN,
                    actor=Provenance.HUMAN,
                    source_label="Synthetic researcher-authored seed",
                    codebook_sha256=codebook_sha256(human_codebook),
                ),
                codebook=human_codebook,
            ),
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="fixture-imported-seed",
                    kind=CodebookSeedKind.IMPORTED_NATIVE,
                    actor=Provenance.HUMAN,
                    source_label="Synthetic imported seed",
                    codebook_sha256=codebook_sha256(imported_codebook),
                ),
                codebook=imported_codebook,
            ),
        ]),
        semantic_candidates=[CodebookSemanticConflictCandidate(
            left_seed_id="fixture-human-seed",
            left_code_id="JOB_INSECURITY",
            right_seed_id="fixture-imported-seed",
            right_code_id="AUTOMATION_ANXIETY",
            detector_id="deterministic-reviewer-demo-fixture-v1",
            rationale="Both codes describe automation-related employment insecurity.",
        )],
    )
    prepared = prepare_codebook_seed_merge_review(state, request)
    item = prepared.review.items[0]
    resolved = resolve_codebook_seed_merge_item(
        state,
        prepared.review.id,
        item.id,
        CodebookSeedMergeResolutionRequest(
            action=CodebookSeedConflictAction.MERGE_INTO_NEW,
            actor="synthetic-researcher",
            rationale="Use one explicit umbrella code while retaining both seed references.",
            replacement_code=Code(
                id="AUTOMATION_INSECURITY",
                name="Automation insecurity",
                definition="Employment insecurity attributed to automation.",
                level=0,
            ),
            source_to_result_code_ids={
                "fixture-human-seed:JOB_INSECURITY": "AUTOMATION_INSECURITY",
                "fixture-imported-seed:AUTOMATION_ANXIETY": "AUTOMATION_INSECURITY",
            },
        ),
    )
    applied = apply_codebook_seed_merge_review(state, resolved.review.id)
    return state, applied.model_dump(mode="json")


def _attach_workbench_examples(state: ProjectState) -> tuple[dict[str, Any], dict[str, Any]]:
    """Exercise existing policy, hierarchy, manual, and calibration services."""
    seed = CodebookSeedRecord(
        id="reviewer-demo-policy-seed",
        kind=CodebookSeedKind.HUMAN,
        actor=Provenance.HUMAN,
        source_label="Synthetic workbench seed",
        codebook_sha256=codebook_sha256(state.codebook),
    )
    state.config.codebook_policy = CodebookPolicy(
        seeds=[seed],
        new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
        application_mode=CodebookApplicationMode.EXHAUSTIVE,
    )
    set_mutually_exclusive_groups(
        state,
        MutuallyExclusiveGroupsRequest(groups=[MutuallyExclusiveCodeGroup(
            id="visibility-stance",
            name="Visibility stance",
            code_ids=["C_VISIBILITY", "C_MONITORING"],
        )]),
    )
    hierarchy = codebook_version_diff(state, from_version=1)
    # These applications are deterministic fixture outputs, so regenerate their
    # codebook binding after the structural group change. Real projects retain
    # the stale guard until their coding pipeline has actually rerun.
    for application in state.code_applications:
        application.codebook_version = state.codebook.version
    state.stale_recode_required = False
    proposal = record_codebook_proposals(
        state,
        [Code(
            id="C_REJECTED_METRIC",
            name="Metric fixation",
            definition="Treating visibility metrics as adequate evidence by themselves.",
            level=0,
        )],
        trace_id="reviewer-demo/rejected-proposal",
        model_name="deterministic-fixture-no-llm",
    )[0]
    decide_codebook_proposal(
        state,
        proposal.id,
        CodebookProposalDecisionRequest(
            action="reject",
            rationale="Synthetic reviewer keeps the narrower fixture codebook.",
        ),
    )
    model_application = state.code_applications[0].model_copy(deep=True)
    segment = next(
        item for item in state.segments
        if item.doc_id == model_application.doc_id
        and model_application.start_char >= item.start_char
        and model_application.end_char <= item.end_char
    )
    run = freeze_calibration_run(
        state,
        CalibrationRunRequest(
            name="Synthetic blind-versus-assisted fixture",
            segment_ids=[segment.id],
            model_name="deterministic-fixture-no-llm",
            model_applications=[model_application],
        ),
    )
    record_blind_decision(
        state,
        run.id,
        HumanCodingDecisionRequest(
            doc_id=model_application.doc_id,
            start_char=model_application.start_char,
            end_char=model_application.end_char,
            code_ids=[model_application.code_id],
            disposition=ManualCodingDisposition.APPLIED,
            actor="synthetic-researcher",
            rationale="Blind fixture decision uses only the source span.",
            codebook_version=state.codebook.version,
        ),
    )
    open_assisted_review(state, run.id)
    record_assisted_review(
        state,
        run.id,
        AssistedCalibrationReviewRequest(
            model_application_id=model_application.id,
            action="accept",
            actor="synthetic-researcher",
            rationale="Fixture agreement after blind coding is complete.",
        ),
    )
    return calibration_readout(state, run.id), hierarchy


def _write_workbench_artifacts(
    workbench_dir: Path,
    state: ProjectState,
    seed_review: dict[str, Any],
    calibration: dict[str, Any],
    hierarchy: dict[str, Any],
    seed_review_project_state_path: Path,
) -> dict[str, str]:
    """Write the required Packet 5 inspection artifacts with explicit caveats."""
    seed_merge_review_path = workbench_dir / "seed_merge_review.json"
    codebook_policy_path = workbench_dir / "codebook_policy.json"
    coding_layers_path = workbench_dir / "coding_layers.json"
    calibration_path = workbench_dir / "calibration_readout.json"
    hierarchy_path = workbench_dir / "hierarchy_readout.json"
    walkthrough_path = workbench_dir / "WORKBENCH_DEMO.md"
    _write_json(seed_merge_review_path, seed_review)
    _write_json(codebook_policy_path, {
        "policy": state.config.codebook_policy.model_dump(mode="json"),
        "selected_model": state.config.model_name,
        "caveat": "Synthetic fixture configuration; model selection is not provider availability evidence.",
    })
    _write_json(coding_layers_path, {
        "model_applications": [item.model_dump(mode="json") for item in state.code_applications],
        "human_decisions": [item.model_dump(mode="json") for item in state.human_coding_decisions],
        "rejected_proposals": [
            item.model_dump(mode="json") for item in state.pending_codebook_proposals
            if item.status.value == "rejected"
        ],
        "caveat": "Synthetic model and human layers are separate fixture records, not quality evidence.",
    })
    _write_json(calibration_path, calibration)
    _write_json(hierarchy_path, hierarchy)
    walkthrough_path.write_text(
        "\n".join([
            "# Integrated Workbench Demo",
            "",
            DEMO_CAVEAT,
            "",
            "1. Inspect `seed_merge_review.json`: the real merge service preserved both seed snapshots and applied one explicit resolution.",
            "2. Inspect `codebook_policy.json`: policy and selected fixture-model identity are explicit.",
            "3. Inspect `coding_layers.json`: model applications, one separate human decision, and one rejected proposal are distinct records.",
            "4. Inspect `calibration_readout.json`: blind fidelity and assisted correction burden remain separate and caveated.",
            "5. Inspect `hierarchy_readout.json`: mutually exclusive group mutation produced version/stale-impact accounting without recoding.",
            "6. Inspect the packet's existing claim/negative-case snapshots and semantic-rejection evidence; they remain safeguards, not validity evidence.",
            "",
            "## Browser",
            "",
            f"- Seed-conflict review: http://localhost:8002/review/{SEED_REVIEW_PROJECT_ID}",
            f"- Integrated coding/review surfaces: http://localhost:8002/review/{PROJECT_ID}",
            "",
            "This is a no-credential, synthetic walkthrough. It does not demonstrate live-model quality, usability, human parity, validity, or SOTA.",
            "",
        ]),
        encoding="utf-8",
    )
    return {
        "seed_merge_review": str(seed_merge_review_path),
        "seed_review_project_state": str(seed_review_project_state_path),
        "codebook_policy": str(codebook_policy_path),
        "coding_layers": str(coding_layers_path),
        "calibration_readout": str(calibration_path),
        "hierarchy_readout": str(hierarchy_path),
        "walkthrough": str(walkthrough_path),
    }


def _demo_state(document_contents: dict[str, str] | None = None) -> ProjectState:
    """Construct a synthetic but review-rich project state."""
    default_contents = {
        "doc-avery": (
            "Avery: The triage board helps us see blocked intake work.\n"
            "Avery: It also makes some staff feel watched when every pause is visible.\n"
            "Avery: When the network drops, the paper board keeps the shift moving.\n"
        ),
        "doc-jordan": (
            "Jordan: The board helped nurses coordinate handoffs during rushes.\n"
            "Jordan: We still keep a paper fallback because network outages stop the board.\n"
            "Jordan: Staff accept the tool when supervisors use it to unblock work, not to score people.\n"
        ),
        "doc-morgan": (
            "Morgan: A single queue makes delayed referrals visible before patients call back.\n"
            "Morgan: Front desk staff enter the same status twice in the board and scheduling system.\n"
            "Morgan: Clear ownership helps us coordinate referrals across clinic teams.\n"
            "Morgan: We switch to printed lists when the board is unavailable.\n"
        ),
        "doc-riley": (
            "Riley: The audit dashboard exposes incomplete fields before the morning review.\n"
            "Riley: Staff worry that supervisors will use timestamps to rank individual performance.\n"
            "Riley: Weekly outage drills make the paper fallback easier to use.\n"
            "Riley: Shared definitions help clinical and administrative teams coordinate.\n"
        ),
    }
    if document_contents is not None and not set(document_contents).issubset(default_contents):
        raise ValueError(
            "document_contents contains an unknown reviewer-demo document ID"
        )
    contents = {**default_contents, **(document_contents or {})}
    doc_avery = Document(
        id="doc-avery",
        name="avery_operations_manager.txt",
        content=contents["doc-avery"],
        detected_speakers=["Avery"],
        metadata={"fixture": "reviewer_demo", "role": "operations_manager"},
    )
    doc_jordan = Document(
        id="doc-jordan",
        name="jordan_clinical_lead.txt",
        content=contents["doc-jordan"],
        detected_speakers=["Jordan"],
        metadata={"fixture": "reviewer_demo", "role": "clinical_lead"},
    )
    doc_morgan = Document(
        id="doc-morgan",
        name="morgan_front_desk_coordinator.txt",
        content=contents["doc-morgan"],
        detected_speakers=["Morgan"],
        metadata={"fixture": "reviewer_demo", "role": "front_desk_coordinator"},
    )
    doc_riley = Document(
        id="doc-riley",
        name="riley_quality_analyst.txt",
        content=contents["doc-riley"],
        detected_speakers=["Riley"],
        metadata={"fixture": "reviewer_demo", "role": "quality_analyst"},
    )
    documents = [doc_avery, doc_jordan, doc_morgan, doc_riley]

    codes = [
        Code(
            id="C_WORKFLOW_CHANGE",
            name="Workflow Change",
            description="Parent category for coordination, visibility, and workload effects.",
            definition="Organizational effects of introducing the shared board.",
            mention_count=0,
            confidence=0.90,
            provenance=Provenance.SYSTEM,
        ),
        Code(
            id="C_VISIBILITY",
            name="Workflow Visibility",
            description="Shared board visibility helps staff locate blocked work.",
            definition="References to seeing, coordinating, or unblocking work.",
            parent_id="C_WORKFLOW_CHANGE",
            level=1,
            mention_count=3,
            confidence=0.91,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "The triage board helps us see blocked intake work.",
                "The board helped nurses coordinate handoffs during rushes.",
            ],
            reasoning="Synthetic fixture code used to exercise anchored applications.",
        ),
        Code(
            id="C_COORDINATION",
            name="Coordination Support",
            description="Shared information helps staff coordinate handoffs and ownership.",
            definition="References to coordinating handoffs, referrals, or blocked work.",
            parent_id="C_WORKFLOW_CHANGE",
            level=1,
            mention_count=4,
            confidence=0.89,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "The board helped nurses coordinate handoffs during rushes.",
                "Clear ownership helps us coordinate referrals across clinic teams.",
            ],
            reasoning="Synthetic fixture code used to exercise derived and asserted links.",
        ),
        Code(
            id="C_WORKLOAD",
            name="Administrative Workload",
            description="The board can add duplicate entry or maintenance work.",
            definition="References to duplicate entry, overhead, or added administrative effort.",
            parent_id="C_WORKFLOW_CHANGE",
            level=1,
            mention_count=1,
            confidence=0.86,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "enter the same status twice",
            ],
            reasoning="Synthetic fixture code used to exercise a workflow cost.",
        ),
        Code(
            id="C_GOVERNANCE_RESILIENCE",
            name="Governance and Resilience",
            description="Parent category for monitoring, data quality, and fallback concerns.",
            definition="Controls and recovery practices shaping safe, reliable board use.",
            mention_count=0,
            confidence=0.88,
            provenance=Provenance.SYSTEM,
        ),
        Code(
            id="C_MONITORING",
            name="Monitoring Concern",
            description="Visibility can feel like surveillance or performance scoring.",
            definition="References to feeling watched, scored, or monitored.",
            parent_id="C_GOVERNANCE_RESILIENCE",
            level=1,
            mention_count=3,
            confidence=0.84,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "some staff feel watched when every pause is visible",
                "not to score people",
            ],
            reasoning="Synthetic fixture code used to exercise contrary evidence.",
        ),
        Code(
            id="C_FALLBACK",
            name="Fallback Workarounds",
            description="Paper backups remain necessary when the digital board fails.",
            definition="References to fallback processes during outages.",
            parent_id="C_GOVERNANCE_RESILIENCE",
            level=1,
            mention_count=4,
            confidence=0.88,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "the paper board keeps the shift moving",
                "paper fallback because network outages stop the board",
            ],
            reasoning="Synthetic fixture code used to exercise scope-bound claims.",
        ),
        Code(
            id="C_DATA_QUALITY",
            name="Data Quality Limits",
            description="Incomplete or duplicated fields can make the shared view misleading.",
            definition="References to missing, stale, incomplete, or duplicated operational data.",
            parent_id="C_GOVERNANCE_RESILIENCE",
            level=1,
            mention_count=2,
            confidence=0.87,
            provenance=Provenance.SYSTEM,
            example_quotes=[
                "enter the same status twice",
                "The audit dashboard exposes incomplete fields",
            ],
            reasoning="Synthetic fixture code used to exercise qualified visibility claims.",
        ),
    ]

    applications = [
        _application(
            "A_VISIBILITY_AVERY",
            "C_VISIBILITY",
            doc_avery,
            "The triage board helps us see blocked intake work.",
            "Avery",
            0.92,
        ),
        _application(
            "A_COORDINATION_AVERY",
            "C_COORDINATION",
            doc_avery,
            "The triage board helps us see blocked intake work.",
            "Avery",
            0.88,
        ),
        _application(
            "A_VISIBILITY_JORDAN",
            "C_VISIBILITY",
            doc_jordan,
            "The board helped nurses coordinate handoffs during rushes.",
            "Jordan",
            0.89,
        ),
        _application(
            "A_COORDINATION_JORDAN",
            "C_COORDINATION",
            doc_jordan,
            "The board helped nurses coordinate handoffs during rushes.",
            "Jordan",
            0.91,
        ),
        _application(
            "A_VISIBILITY_MORGAN",
            "C_VISIBILITY",
            doc_morgan,
            "A single queue makes delayed referrals visible before patients call back.",
            "Morgan",
            0.90,
        ),
        _application(
            "A_MONITORING_AVERY",
            "C_MONITORING",
            doc_avery,
            "some staff feel watched when every pause is visible",
            "Avery",
            0.86,
        ),
        _application(
            "A_MONITORING_JORDAN",
            "C_MONITORING",
            doc_jordan,
            "not to score people",
            "Jordan",
            0.80,
        ),
        _application(
            "A_MONITORING_RILEY",
            "C_MONITORING",
            doc_riley,
            "Staff worry that supervisors will use timestamps to rank individual performance.",
            "Riley",
            0.91,
        ),
        _application(
            "A_FALLBACK_AVERY",
            "C_FALLBACK",
            doc_avery,
            "the paper board keeps the shift moving",
            "Avery",
            0.87,
        ),
        _application(
            "A_FALLBACK_JORDAN",
            "C_FALLBACK",
            doc_jordan,
            "paper fallback because network outages stop the board",
            "Jordan",
            0.90,
        ),
        _application(
            "A_FALLBACK_MORGAN",
            "C_FALLBACK",
            doc_morgan,
            "We switch to printed lists when the board is unavailable.",
            "Morgan",
            0.86,
        ),
        _application(
            "A_FALLBACK_RILEY",
            "C_FALLBACK",
            doc_riley,
            "Weekly outage drills make the paper fallback easier to use.",
            "Riley",
            0.88,
        ),
        _application(
            "A_WORKLOAD_MORGAN",
            "C_WORKLOAD",
            doc_morgan,
            "Front desk staff enter the same status twice in the board and scheduling system.",
            "Morgan",
            0.92,
        ),
        _application(
            "A_DATA_MORGAN",
            "C_DATA_QUALITY",
            doc_morgan,
            "Front desk staff enter the same status twice in the board and scheduling system.",
            "Morgan",
            0.88,
        ),
        _application(
            "A_COORDINATION_MORGAN",
            "C_COORDINATION",
            doc_morgan,
            "Clear ownership helps us coordinate referrals across clinic teams.",
            "Morgan",
            0.90,
        ),
        _application(
            "A_DATA_RILEY",
            "C_DATA_QUALITY",
            doc_riley,
            "The audit dashboard exposes incomplete fields before the morning review.",
            "Riley",
            0.93,
        ),
        _application(
            "A_COORDINATION_RILEY",
            "C_COORDINATION",
            doc_riley,
            "Shared definitions help clinical and administrative teams coordinate.",
            "Riley",
            0.89,
        ),
    ]

    segments = _segments_for_documents(documents)
    app_by_id = {app.id: app for app in applications}
    observed_patterns = [
        ObservedPattern(
            id="pattern:reviewer_demo:consensus_code:C_VISIBILITY",
            source_stage="cross_interview",
            pattern_kind=ObservedPatternKind.CONSENSUS_CODE,
            summary=(
                "Workflow visibility appears in three of four synthetic transcripts "
                "as a coordination aid."
            ),
            code_ids=["C_VISIBILITY"],
            doc_ids=["doc-avery", "doc-jordan", "doc-morgan"],
            application_ids=[
                "A_VISIBILITY_AVERY",
                "A_VISIBILITY_JORDAN",
                "A_VISIBILITY_MORGAN",
            ],
            support_anchors=[
                _anchor_from_application(app_by_id["A_VISIBILITY_AVERY"]),
                _anchor_from_application(app_by_id["A_VISIBILITY_JORDAN"]),
                _anchor_from_application(app_by_id["A_VISIBILITY_MORGAN"]),
            ],
            strength=0.75,
            count=3,
            total=4,
            metadata={"denominator": "documents_with_code_applications"},
            causal_interpretation_status=(
                CausalInterpretationStatus.CANDIDATE_EXPLANATION_GENERATED
            ),
            created_by=Provenance.SYSTEM,
        ),
        ObservedPattern(
            id="pattern:reviewer_demo:consensus_code:C_FALLBACK",
            source_stage="cross_interview",
            pattern_kind=ObservedPatternKind.CONSENSUS_CODE,
            summary=(
                "Fallback workaround talk appears in all four synthetic transcripts."
            ),
            code_ids=["C_FALLBACK"],
            doc_ids=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
            application_ids=[
                "A_FALLBACK_AVERY",
                "A_FALLBACK_JORDAN",
                "A_FALLBACK_MORGAN",
                "A_FALLBACK_RILEY",
            ],
            support_anchors=[
                _anchor_from_application(app_by_id["A_FALLBACK_AVERY"]),
                _anchor_from_application(app_by_id["A_FALLBACK_JORDAN"]),
                _anchor_from_application(app_by_id["A_FALLBACK_MORGAN"]),
                _anchor_from_application(app_by_id["A_FALLBACK_RILEY"]),
            ],
            strength=1.0,
            count=4,
            total=4,
            metadata={"denominator": "documents_with_code_applications"},
            causal_interpretation_status=(
                CausalInterpretationStatus.CANDIDATE_EXPLANATION_GENERATED
            ),
            created_by=Provenance.SYSTEM,
        ),
        ObservedPattern(
            id="pattern:reviewer_demo:code_co_occurrence:C_VISIBILITY:C_MONITORING",
            source_stage="cross_interview",
            pattern_kind=ObservedPatternKind.CODE_CO_OCCURRENCE,
            summary=(
                "Visibility and monitoring concern co-occur in the fixture, "
                "creating a tension for interpretation."
            ),
            code_ids=["C_VISIBILITY", "C_MONITORING"],
            doc_ids=["doc-avery", "doc-jordan"],
            application_ids=[
                "A_VISIBILITY_AVERY",
                "A_VISIBILITY_JORDAN",
                "A_MONITORING_AVERY",
                "A_MONITORING_JORDAN",
            ],
            support_anchors=[
                _anchor_from_application(app_by_id["A_VISIBILITY_AVERY"]),
                _anchor_from_application(app_by_id["A_MONITORING_AVERY"]),
                _anchor_from_application(app_by_id["A_MONITORING_JORDAN"]),
            ],
            count=2,
            total=4,
            metadata={"denominator": "documents_with_both_codes"},
            causal_interpretation_status=(
                CausalInterpretationStatus.CANDIDATE_EXPLANATION_GENERATED
            ),
            created_by=Provenance.SYSTEM,
        ),
    ]
    abductive_explanations = [
        AbductiveCandidateExplanation(
            id="abductive:reviewer_demo:coordination_control_tension",
            source_stage="abductive_synthesis",
            source_pattern_ids=[
                "pattern:reviewer_demo:consensus_code:C_VISIBILITY",
                "pattern:reviewer_demo:code_co_occurrence:C_VISIBILITY:C_MONITORING",
            ],
            explanation_text=(
                "The board may help coordination when visibility is framed as "
                "unblocking work, but create resistance when the same visibility "
                "is interpreted as monitoring."
            ),
            mechanism_summary=(
                "Shared visibility changes adoption through a framing mechanism: "
                "coordination support versus performance surveillance."
            ),
            rival_explanations=[
                "The monitoring concern may be a generic workplace concern rather than board-specific.",
                "Differences between roles may explain the tension without a single mechanism.",
            ],
            observable_implications=[
                "Future interviews should show stronger acceptance where supervisors use the board to unblock work.",
                "Cases with scoring language should show more monitoring concern.",
            ],
            evidence_gaps=[
                "No direct process trace yet shows how supervisors used board data.",
                "The fixture has only four synthetic transcripts and no follow-up observations.",
            ],
            confidence=0.42,
            created_by=Provenance.SYSTEM,
        ),
        AbductiveCandidateExplanation(
            id="abductive:reviewer_demo:fallback_resilience",
            source_stage="abductive_synthesis",
            source_pattern_ids=[
                "pattern:reviewer_demo:consensus_code:C_FALLBACK",
            ],
            explanation_text=(
                "Fallback practices may be part of adoption rather than a sign "
                "that the digital board failed."
            ),
            mechanism_summary=(
                "Operational resilience depends on switching between digital "
                "coordination and paper backup during outages."
            ),
            rival_explanations=[
                "Fallback talk could indicate low trust in the digital tool.",
            ],
            observable_implications=[
                "Teams with explicit fallback routines should recover faster from outages.",
            ],
            evidence_gaps=[
                "No outage timeline or operational metric is included in the fixture.",
            ],
            confidence=0.35,
            created_by=Provenance.SYSTEM,
        ),
    ]

    claims = [
        AnalyticClaim(
            id="claim_visibility_coordination",
            claim_kind=ClaimKind.SYNTHESIS_FINDING,
            source_stage="synthesis",
            claim_text=(
                "In this synthetic fixture, the board is framed as useful "
                "for making blocked work and handoffs visible."
            ),
            scope=ClaimScope(
                corpus_level=True,
                doc_ids=["doc-avery", "doc-jordan", "doc-morgan"],
                code_ids=["C_VISIBILITY"],
                application_ids=[
                    "A_VISIBILITY_AVERY",
                    "A_VISIBILITY_JORDAN",
                    "A_VISIBILITY_MORGAN",
                ],
                participant_names=["Avery", "Jordan", "Morgan"],
            ),
            origin_object_type="synthesis",
            origin_object_id="fixture_finding_visibility",
            supporting_anchors=[
                _anchor_from_application(app_by_id["A_VISIBILITY_AVERY"]),
                _anchor_from_application(app_by_id["A_VISIBILITY_JORDAN"]),
                _anchor_from_application(app_by_id["A_VISIBILITY_MORGAN"]),
            ],
            support_status=ClaimSupportStatus.SUPPORTED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
        AnalyticClaim(
            id="claim_visibility_only_positive",
            claim_kind=ClaimKind.CROSS_CASE,
            source_stage="cross_interview",
            claim_text=(
                "A simple positive-efficiency interpretation is incomplete "
                "because one participant describes visibility as feeling watched."
            ),
            scope=ClaimScope(
                corpus_level=True,
                claim_ids=["claim_visibility_coordination"],
                doc_ids=["doc-avery", "doc-jordan"],
                code_ids=["C_VISIBILITY", "C_MONITORING"],
                application_ids=["A_VISIBILITY_AVERY", "A_MONITORING_AVERY"],
            ),
            origin_object_type="memo",
            origin_object_id="M_CROSS_CASE",
            supporting_anchors=[_anchor_from_application(app_by_id["A_VISIBILITY_AVERY"])],
            contrary_anchors=[_anchor_from_application(app_by_id["A_MONITORING_AVERY"])],
            support_status=ClaimSupportStatus.MIXED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
        AnalyticClaim(
            id="claim_fallback_resilience",
            claim_kind=ClaimKind.SYNTHESIS_FINDING,
            source_stage="synthesis",
            claim_text=(
                "All four synthetic participants describe fallback practices "
                "as part of keeping work moving during outages."
            ),
            scope=ClaimScope(
                corpus_level=True,
                doc_ids=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
                code_ids=["C_FALLBACK"],
                application_ids=[
                    "A_FALLBACK_AVERY",
                    "A_FALLBACK_JORDAN",
                    "A_FALLBACK_MORGAN",
                    "A_FALLBACK_RILEY",
                ],
            ),
            origin_object_type="synthesis",
            origin_object_id="fixture_finding_fallback",
            supporting_anchors=[
                _anchor_from_application(app_by_id["A_FALLBACK_AVERY"]),
                _anchor_from_application(app_by_id["A_FALLBACK_JORDAN"]),
                _anchor_from_application(app_by_id["A_FALLBACK_MORGAN"]),
                _anchor_from_application(app_by_id["A_FALLBACK_RILEY"]),
            ],
            support_status=ClaimSupportStatus.SUPPORTED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
        AnalyticClaim(
            id="claim_negative_case_monitoring",
            claim_kind=ClaimKind.NEGATIVE_CASE,
            source_stage="negative_case",
            claim_text=(
                "Monitoring concern is a negative case against treating "
                "workflow visibility as purely coordination support."
            ),
            scope=ClaimScope(
                corpus_level=True,
                claim_ids=["claim_visibility_coordination"],
                doc_ids=["doc-avery"],
                code_ids=["C_MONITORING"],
                application_ids=["A_MONITORING_AVERY"],
            ),
            origin_object_type="negative_case",
            origin_object_id="fixture_negative_case_monitoring",
            contrary_anchors=[_anchor_from_application(app_by_id["A_MONITORING_AVERY"])],
            support_status=ClaimSupportStatus.MIXED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
        AnalyticClaim(
            id="claim_data_quality_qualifies_visibility",
            claim_kind=ClaimKind.SYNTHESIS_FINDING,
            source_stage="synthesis",
            claim_text=(
                "The shared view can be operationally useful while remaining "
                "limited by missing or duplicated status data."
            ),
            scope=ClaimScope(
                corpus_level=True,
                doc_ids=["doc-morgan", "doc-riley"],
                code_ids=["C_VISIBILITY", "C_DATA_QUALITY"],
                application_ids=[
                    "A_VISIBILITY_MORGAN",
                    "A_DATA_MORGAN",
                    "A_DATA_RILEY",
                ],
            ),
            origin_object_type="synthesis",
            origin_object_id="fixture_finding_data_quality",
            supporting_anchors=[
                _anchor_from_application(app_by_id["A_VISIBILITY_MORGAN"]),
                _anchor_from_application(app_by_id["A_DATA_RILEY"]),
            ],
            contrary_anchors=[
                _anchor_from_application(app_by_id["A_DATA_MORGAN"]),
            ],
            support_status=ClaimSupportStatus.MIXED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
        AnalyticClaim(
            id="claim_duplicate_entry_workload",
            claim_kind=ClaimKind.CROSS_CASE,
            source_stage="cross_interview",
            claim_text=(
                "Duplicate status entry appears as an administrative cost in "
                "one synthetic role."
            ),
            scope=ClaimScope(
                corpus_level=True,
                doc_ids=["doc-morgan"],
                code_ids=["C_WORKLOAD", "C_DATA_QUALITY"],
                application_ids=[
                    "A_WORKLOAD_MORGAN",
                    "A_DATA_MORGAN",
                ],
            ),
            origin_object_type="memo",
            origin_object_id="M_CROSS_CASE",
            supporting_anchors=[
                _anchor_from_application(app_by_id["A_WORKLOAD_MORGAN"]),
            ],
            support_status=ClaimSupportStatus.SUPPORTED,
            adjudication_status=ClaimAdjudicationStatus.PENDING,
            created_by=Provenance.SYSTEM,
        ),
    ]

    return ProjectState(
        id=PROJECT_ID,
        name="Reviewer Demo: Shift Coordination",
        config=ProjectConfig(
            methodology=Methodology.THEMATIC_ANALYSIS,
            model_name="deterministic-fixture-no-llm",
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(
            phenomenon="Use of a shared triage board in clinic shift coordination",
            population="Synthetic clinic operations stakeholders",
            sampling_frame="Four hand-authored fixture transcripts for software review only",
            inclusion_criteria=["Synthetic transcript created for demo review"],
            exclusion_criteria=["Real patient, staff, or private operational data"],
            notes=(
                "This scope exists to exercise report-boundary surfaces; it "
                "does not support population generalization."
            ),
        ),
        codebook=Codebook(
            methodology=Methodology.THEMATIC_ANALYSIS.value,
            created_by=Provenance.SYSTEM,
            codes=codes,
        ),
        code_applications=applications,
        segments=segments,
        code_relationships=[
            CodeRelationship(
                id="REL_VISIBILITY_MONITORING",
                source_code_id="C_VISIBILITY",
                target_code_id="C_MONITORING",
                relationship_type="tension_with",
                strength=0.72,
                evidence=["some staff feel watched when every pause is visible"],
                evidence_application_ids=[
                    "A_VISIBILITY_AVERY",
                    "A_MONITORING_AVERY",
                    "A_MONITORING_RILEY",
                ],
                conditions=["Visibility is used for performance scoring"],
                consequences=["Coordination benefits may be interpreted as surveillance"],
            ),
            CodeRelationship(
                id="REL_FALLBACK_VISIBILITY",
                source_code_id="C_FALLBACK",
                target_code_id="C_VISIBILITY",
                relationship_type="qualifies",
                strength=0.66,
                evidence=["paper fallback because network outages stop the board"],
                evidence_application_ids=[
                    "A_FALLBACK_JORDAN",
                    "A_VISIBILITY_JORDAN",
                ],
                conditions=["Network outage"],
                consequences=["Digital coordination requires backup process"],
            ),
            CodeRelationship(
                id="REL_VISIBILITY_COORDINATION",
                source_code_id="C_VISIBILITY",
                target_code_id="C_COORDINATION",
                relationship_type="supports",
                strength=0.81,
                evidence=["The board helped nurses coordinate handoffs during rushes."],
                evidence_application_ids=[
                    "A_VISIBILITY_JORDAN",
                    "A_COORDINATION_JORDAN",
                    "A_VISIBILITY_AVERY",
                    "A_COORDINATION_AVERY",
                ],
                conditions=["Shared status is visible across roles"],
                consequences=["Handoffs and blocked work can be coordinated"],
            ),
            CodeRelationship(
                id="REL_WORKLOAD_DATA",
                source_code_id="C_WORKLOAD",
                target_code_id="C_DATA_QUALITY",
                relationship_type="reinforces",
                strength=0.74,
                evidence=["Front desk staff enter the same status twice in the board and scheduling system."],
                evidence_application_ids=[
                    "A_WORKLOAD_MORGAN",
                    "A_DATA_MORGAN",
                ],
                conditions=["Status must be entered in multiple systems"],
                consequences=["Duplicated work can also create inconsistent data"],
            ),
            CodeRelationship(
                id="REL_DATA_VISIBILITY",
                source_code_id="C_DATA_QUALITY",
                target_code_id="C_VISIBILITY",
                relationship_type="limits",
                strength=0.78,
                evidence=["The audit dashboard exposes incomplete fields before the morning review."],
                evidence_application_ids=[
                    "A_VISIBILITY_MORGAN",
                    "A_DATA_RILEY",
                ],
                conditions=["Source fields are missing or stale"],
                consequences=["Visible status may not reflect operational reality"],
            ),
        ],
        entities=[
            Entity(
                id="E_TRIAGE_BOARD",
                name="Triage board",
                entity_type="tool",
                description="Synthetic shared board used in the fixture.",
                doc_ids=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
            ),
            Entity(
                id="E_PAPER_BOARD",
                name="Paper fallback",
                entity_type="process",
                description="Synthetic backup process during outages.",
                doc_ids=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
            ),
            Entity(
                id="E_INTAKE_QUEUE",
                name="Intake queue",
                entity_type="process",
                description="Queue of referrals and intake work represented by the board.",
                doc_ids=["doc-avery", "doc-morgan"],
            ),
            Entity(
                id="E_SCHEDULING_SYSTEM",
                name="Scheduling system",
                entity_type="technology",
                description="Second system that can require duplicate status entry.",
                doc_ids=["doc-morgan"],
            ),
            Entity(
                id="E_AUDIT_DASHBOARD",
                name="Audit dashboard",
                entity_type="tool",
                description="Quality view used to identify incomplete fields.",
                doc_ids=["doc-riley"],
            ),
            Entity(
                id="E_SUPERVISORS",
                name="Supervisors",
                entity_type="organization",
                description="Management role associated with unblocking and monitoring concerns.",
                doc_ids=["doc-jordan", "doc-riley"],
            ),
        ],
        entity_relationships=[
            DomainEntityRelationship(
                id="ER_BOARD_FALLBACK",
                entity_1_id="E_TRIAGE_BOARD",
                entity_2_id="E_PAPER_BOARD",
                relationship_type="requires_backup",
                strength=0.76,
                supporting_evidence=[
                    "paper fallback because network outages stop the board",
                ],
            ),
            DomainEntityRelationship(
                id="ER_BOARD_QUEUE",
                entity_1_id="E_TRIAGE_BOARD",
                entity_2_id="E_INTAKE_QUEUE",
                relationship_type="represents",
                strength=0.88,
                supporting_evidence=["The triage board helps us see blocked intake work."],
            ),
            DomainEntityRelationship(
                id="ER_BOARD_SCHEDULING",
                entity_1_id="E_TRIAGE_BOARD",
                entity_2_id="E_SCHEDULING_SYSTEM",
                relationship_type="duplicates_status_with",
                strength=0.71,
                supporting_evidence=["enter the same status twice in the board and scheduling system"],
            ),
            DomainEntityRelationship(
                id="ER_AUDIT_BOARD",
                entity_1_id="E_AUDIT_DASHBOARD",
                entity_2_id="E_TRIAGE_BOARD",
                relationship_type="checks",
                strength=0.82,
                supporting_evidence=["exposes incomplete fields before the morning review"],
            ),
            DomainEntityRelationship(
                id="ER_SUPERVISORS_BOARD",
                entity_1_id="E_SUPERVISORS",
                entity_2_id="E_TRIAGE_BOARD",
                relationship_type="governs_use_of",
                strength=0.77,
                supporting_evidence=["supervisors use it to unblock work, not to score people"],
            ),
        ],
        synthesis=Synthesis(
            executive_summary=(
                "This deterministic fixture shows how the software represents "
                "codes, anchored applications, claim scope, contrary evidence, "
                "and review surfaces. It is not a live analysis result."
            ),
            propositions=[
                SynthesisProposition(
                    id="finding:visibility",
                    kind="key_finding",
                    text="Workflow visibility is represented across three synthetic roles.",
                    supporting_application_ids=[
                        "A_VISIBILITY_AVERY",
                        "A_VISIBILITY_JORDAN",
                        "A_VISIBILITY_MORGAN",
                    ],
                    supporting_code_ids=["C_VISIBILITY"],
                ),
                SynthesisProposition(
                    id="finding:monitoring",
                    kind="key_finding",
                    text="Monitoring concern challenges a simple efficiency-only reading.",
                    supporting_application_ids=[
                        "A_MONITORING_AVERY",
                        "A_MONITORING_JORDAN",
                        "A_MONITORING_RILEY",
                    ],
                    supporting_code_ids=["C_MONITORING"],
                ),
                SynthesisProposition(
                    id="finding:fallback",
                    kind="key_finding",
                    text="Fallback workarounds appear across all four synthetic roles.",
                    supporting_application_ids=[
                        "A_FALLBACK_AVERY",
                        "A_FALLBACK_JORDAN",
                        "A_FALLBACK_MORGAN",
                        "A_FALLBACK_RILEY",
                    ],
                    supporting_code_ids=["C_FALLBACK"],
                ),
                SynthesisProposition(
                    id="finding:data-quality",
                    kind="key_finding",
                    text="Data completeness and duplicate entry qualify the value of visibility.",
                    supporting_application_ids=[
                        "A_DATA_MORGAN",
                        "A_DATA_RILEY",
                    ],
                    supporting_code_ids=["C_DATA_QUALITY"],
                ),
                SynthesisProposition(
                    id="pattern:visibility-monitoring",
                    kind="cross_cutting_pattern",
                    text="Visibility is both a coordination aid and a potential monitoring concern.",
                    supporting_application_ids=[
                        "A_VISIBILITY_AVERY",
                        "A_MONITORING_AVERY",
                    ],
                    supporting_code_ids=["C_VISIBILITY", "C_MONITORING"],
                ),
                SynthesisProposition(
                    id="pattern:digital-fallback",
                    kind="cross_cutting_pattern",
                    text="Digital workflows remain dependent on non-digital fallback processes.",
                    supporting_application_ids=[
                        "A_FALLBACK_AVERY",
                        "A_FALLBACK_JORDAN",
                    ],
                    supporting_code_ids=["C_FALLBACK"],
                ),
                SynthesisProposition(
                    id="pattern:unresolved-balance",
                    kind="cross_cutting_pattern",
                    text=(
                        "Visible status can improve coordination while increasing "
                        "monitoring and data-quality concerns."
                    ),
                    supporting_code_ids=[
                        "C_VISIBILITY",
                        "C_COORDINATION",
                        "C_MONITORING",
                        "C_DATA_QUALITY",
                    ],
                ),
            ],
            recommendations=[
                Recommendation(
                    title="Review monitoring claims before external use",
                    description=(
                        "The mixed-support claim should be inspected by a human "
                        "reviewer before any report language is reused."
                    ),
                    priority="high",
                    supporting_themes=["Monitoring Concern", "Workflow Visibility"],
                )
            ],
            confidence_assessment={
                "fixture_confidence": "deterministic",
                "live_llm_run": False,
                "validity_claim": "none",
            },
        ),
        memos=[
            AnalysisMemo(
                id="M_CROSS_CASE",
                memo_type="cross_case",
                title="Synthetic Cross-Case Memo",
                content=(
                    "Three roles describe useful visibility, while the fixture "
                    "also includes monitoring, workload, and data-quality concerns."
                ),
                code_refs=["C_VISIBILITY", "C_MONITORING", "C_WORKLOAD", "C_DATA_QUALITY"],
                doc_refs=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
                created_by=Provenance.SYSTEM,
            ),
            AnalysisMemo(
                id="M_NEGATIVE_CASE",
                memo_type="negative_case",
                title="Synthetic Negative Case Memo",
                content=(
                    "The 'feel watched' passage is a bounded contrary anchor "
                    "against an efficiency-only interpretation."
                ),
                code_refs=["C_MONITORING"],
                doc_refs=["doc-avery"],
                created_by=Provenance.SYSTEM,
            ),
            AnalysisMemo(
                id="M_ABDUCTIVE_CANDIDATES",
                memo_type="methodological",
                title="Synthetic Abductive Candidate Memo",
                content=(
                    "The abductive candidates in this packet are hand-authored "
                    "software fixtures. They demonstrate candidate-explanation "
                    "storage and read surfaces only, not causal proof."
                ),
                code_refs=["C_VISIBILITY", "C_MONITORING", "C_FALLBACK"],
                doc_refs=["doc-avery", "doc-jordan", "doc-morgan", "doc-riley"],
                created_by=Provenance.SYSTEM,
            ),
        ],
        observed_patterns=observed_patterns,
        abductive_explanations=abductive_explanations,
        claims=claims,
        claim_relationships=[
            ClaimRelationship(
                id="CLAIM_REL_MONITORING_CONTRAST",
                source_stage="negative_case",
                source_claim_id="claim_visibility_only_positive",
                target_claim_id="claim_visibility_coordination",
                relationship_type="contrasts",
                rationale="Monitoring evidence challenges an efficiency-only interpretation.",
            ),
            ClaimRelationship(
                id="CLAIM_REL_DATA_QUALIFIES",
                source_stage="synthesis",
                source_claim_id="claim_data_quality_qualifies_visibility",
                target_claim_id="claim_visibility_coordination",
                relationship_type="elaborates",
                rationale="Data quality limits qualify what visible status can support.",
            ),
            ClaimRelationship(
                id="CLAIM_REL_WORKLOAD_ELABORATES",
                source_stage="cross_interview",
                source_claim_id="claim_duplicate_entry_workload",
                target_claim_id="claim_data_quality_qualifies_visibility",
                relationship_type="elaborates",
                rationale="Duplicate entry supplies one mechanism for inconsistent status data.",
            ),
        ],
        phase_results=[
            _phase("Ingest"),
            _phase("Thematic Coding"),
            _phase("Perspective Analysis"),
            _phase("Relationship Mapping"),
            _phase("Synthesis"),
            _phase("Cross-Interview"),
            _phase("Negative Case"),
        ],
        current_phase="Negative Case",
        pipeline_status=PipelineStatus.COMPLETED,
        data_warnings=[DEMO_CAVEAT],
        analysis_subject_configuration=_analysis_subject_configuration(),
    )


def _analysis_subject_configuration() -> AnalysisSubjectConfiguration:
    """Return the canonical four-case role-family comparison fixture."""
    provenance = DeclarationProvenance(
        source_kind="fixture",
        source_label="Reviewer Demo Packet 6a fixture",
        created_at="2026-07-25T00:00:00",
    )
    cases = [
        CaseRecord(
            id=f"case-{name.lower()}",
            label=name,
            kind="participant",
            provenance=provenance,
        )
        for name in ("Avery", "Jordan", "Morgan", "Riley")
    ]
    memberships = [
        CaseDocumentMembership(
            id=f"membership-{case.id.removeprefix('case-')}",
            case_id=case.id,
            document_id=f"doc-{case.id.removeprefix('case-')}",
            scope=WholeDocumentScope(),
            provenance=provenance,
        )
        for case in cases
    ]
    definition = CategoricalAttributeDefinition(
        id="role-family",
        name="Role family",
        subject_kind="case",
        case_kind="participant",
        sensitivity="ordinary",
        comparison_allowed=True,
        source_description="Hand-authored reviewer-demo grouping",
        provenance=provenance,
        options=(
            AttributeOption(id="coordination-lead", label="Coordination lead"),
            AttributeOption(id="support-role", label="Support role"),
        ),
    )
    assignments = [
        ConcreteAttributeAssignment(
            attribute_id=definition.id,
            subject_kind="case",
            subject_id=case.id,
            value=(
                "coordination-lead"
                if case.label in {"Avery", "Jordan"}
                else "support-role"
            ),
            provenance=provenance,
        )
        for case in cases
    ]
    return AnalysisSubjectConfiguration(
        revision=1,
        cases=cases,
        memberships=memberships,
        attribute_definitions=[definition],
        attribute_assignments=assignments,
    )


def _application(
    app_id: str,
    code_id: str,
    doc: Document,
    quote: str,
    speaker: str,
    confidence: float,
) -> CodeApplication:
    """Create an anchored code application from an exact quote."""
    start, end, digest = _quote_span(doc, quote)
    return CodeApplication(
        id=app_id,
        code_id=code_id,
        doc_id=doc.id,
        quote_text=quote,
        speaker=speaker,
        start_char=start,
        end_char=end,
        quote_hash=digest,
        confidence=confidence,
        applied_by=Provenance.SYSTEM,
    )


def _anchor_from_application(app: CodeApplication) -> ClaimAnchor:
    """Convert a code application into a claim anchor."""
    return ClaimAnchor(
        doc_id=app.doc_id,
        start_char=app.start_char,
        end_char=app.end_char,
        quote_text=app.quote_text,
        quote_hash=app.quote_hash,
        code_application_id=app.id,
    )


def _quote_span(doc: Document, quote: str) -> tuple[int, int, str]:
    """Return exact span offsets and SHA-256 hash for a quote."""
    start = doc.content.index(quote)
    end = start + len(quote)
    digest = hashlib.sha256(doc.content[start:end].encode("utf-8")).hexdigest()
    return start, end, digest


def _segments_for_documents(documents: list[Document]) -> list[Segment]:
    """Create one segment per non-empty transcript line."""
    segments: list[Segment] = []
    for doc in documents:
        cursor = 0
        index = 0
        for raw_line in doc.content.splitlines(keepends=True):
            line = raw_line.rstrip("\n")
            start = cursor
            end = start + len(line)
            cursor += len(raw_line)
            if not line.strip():
                continue
            speaker = line.split(":", 1)[0] if ":" in line else ""
            segments.append(
                Segment(
                    id=f"SEG_{doc.id}_{index}",
                    doc_id=doc.id,
                    index=index,
                    start_char=start,
                    end_char=end,
                    speaker=speaker,
                    text=line,
                    decision="coded",
                )
            )
            index += 1
    return segments


def _phase(name: str) -> AnalysisPhaseResult:
    """Create a completed phase result for the fixture run ledger."""
    return AnalysisPhaseResult(
        phase_name=name,
        status=PipelineStatus.COMPLETED,
        input_summary={"fixture": True},
        output_summary={"demo": "deterministic"},
        metadata={"live_llm_call": False},
    )


def _write_fixture_transcripts(state: ProjectState, transcripts_dir: Path) -> None:
    """Write the synthetic transcript files used by the packet."""
    for doc in state.corpus.documents:
        (transcripts_dir / doc.name).write_text(doc.content, encoding="utf-8")


def _write_api_snapshots(projects_dir: Path, snapshots_dir: Path) -> dict[str, str]:
    """Write JSON snapshots from the same API routes used by browser surfaces."""
    previous_projects_dir = os.environ.get("QC_PROJECTS_DIR")
    os.environ["QC_PROJECTS_DIR"] = str(projects_dir)
    try:
        server = QCAPIServer(config={"background_processing_enabled": False})
        server._app = FastAPI()
        server._register_default_endpoints()
        client = TestClient(server._app)

        endpoints = {
            "project_snapshot": f"/projects/{PROJECT_ID}",
            "scope_snapshot": f"/projects/{PROJECT_ID}/scope",
            "claims_snapshot": f"/projects/{PROJECT_ID}/claims?limit=2&offset=0",
            "claims_page_2_snapshot": f"/projects/{PROJECT_ID}/claims?limit=2&offset=2",
            "patterns_snapshot": f"/projects/{PROJECT_ID}/patterns?limit=5&offset=0",
            "abductive_snapshot": (
                f"/projects/{PROJECT_ID}/abductive-explanations?limit=5&offset=0"
            ),
            "review_summary_snapshot": f"/projects/{PROJECT_ID}/review",
            "review_codes_snapshot": f"/projects/{PROJECT_ID}/review/codes",
            "review_claims_snapshot": f"/projects/{PROJECT_ID}/review/claims?limit=2&offset=0",
            "review_negative_cases_snapshot": (
                f"/projects/{PROJECT_ID}/review/negative-cases?limit=2&offset=0"
            ),
            "review_relationships_snapshot": (
                f"/projects/{PROJECT_ID}/review/relationships?limit=2&offset=0"
            ),
            "review_abductive_candidates_snapshot": (
                f"/projects/{PROJECT_ID}/review/abductive-candidates?limit=5&offset=0"
            ),
            "graph_codes_snapshot": f"/projects/{PROJECT_ID}/graph/codes",
            "graph_entities_snapshot": f"/projects/{PROJECT_ID}/graph/entities",
            "analysis_matrix_snapshot": f"/projects/{PROJECT_ID}/analysis/matrix?layer=model",
            "analysis_visibility_avery_evidence_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/evidence?code_id=C_VISIBILITY"
                "&document_id=doc-avery&layer=model"
            ),
            "analysis_visibility_theme_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/themes/C_VISIBILITY?layer=model"
            ),
            "analysis_attention_snapshot": f"/projects/{PROJECT_ID}/analysis/attention",
            "analysis_cooccurrence_snapshot": f"/projects/{PROJECT_ID}/analysis/cooccurrence",
            "analysis_asserted_relationships_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/code-relationships"
            ),
            "analysis_asserted_relationship_evidence_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/code-relationships/"
                "REL_VISIBILITY_COORDINATION/evidence"
            ),
            "analysis_saved_queries_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/saved-queries"
            ),
            "analysis_subjects_snapshot": (
                f"/projects/{PROJECT_ID}/analysis-subjects"
            ),
            "analysis_avery_source_sequence_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/sequence"
                "?document_id=doc-avery&layer=model"
            ),
            "analysis_sourced_writeup_snapshot": (
                f"/projects/{PROJECT_ID}/analysis/sourced-writeup"
            ),
            "evidence_collections_snapshot": f"/projects/{PROJECT_ID}/evidence-collections",
        }
        snapshots: dict[str, str] = {}
        for key, endpoint in endpoints.items():
            response = client.get(endpoint)
            response.raise_for_status()
            path = snapshots_dir / f"{key}.json"
            _write_json(path, response.json())
            snapshots[key] = str(path)
        comparison_payload = {
            "subject_kind": "case",
            "attribute_definition_id": "role-family",
            "code_id": "C_VISIBILITY",
            "layer": "model",
            "measure": "subject_prevalence",
            "missing_policy": "include_as_groups",
        }
        comparison_response = client.post(
            f"/projects/{PROJECT_ID}/analysis/attribute-comparisons",
            json=comparison_payload,
        )
        comparison_response.raise_for_status()
        comparison_path = snapshots_dir / "analysis_attribute_comparison_snapshot.json"
        _write_json(comparison_path, comparison_response.json())
        snapshots["analysis_attribute_comparison_snapshot"] = str(comparison_path)
        evidence_response = client.post(
            f"/projects/{PROJECT_ID}/analysis/attribute-comparisons/evidence",
            json={
                **comparison_payload,
                "group_key": {
                    "kind": "categorical_option",
                    "option_id": "coordination-lead",
                },
                "limit": 50,
                "offset": 0,
            },
        )
        evidence_response.raise_for_status()
        evidence_path = snapshots_dir / "analysis_attribute_evidence_snapshot.json"
        _write_json(evidence_path, evidence_response.json())
        snapshots["analysis_attribute_evidence_snapshot"] = str(evidence_path)
        return snapshots
    finally:
        if previous_projects_dir is None:
            os.environ.pop("QC_PROJECTS_DIR", None)
        else:
            os.environ["QC_PROJECTS_DIR"] = previous_projects_dir


def _write_scorecard_artifacts(
    projects_dir: Path,
    output_dir: Path,
    benchmark_dir: Path,
) -> tuple[Path, Path]:
    """Run the deterministic Phase 0 scorecard into the demo packet."""
    scorecard = output_dir / "phase0_scorecard.json"
    stdout = io.StringIO()
    with redirect_stdout(stdout):
        exit_code = bench_phase0.main(
            [
                PROJECT_ID,
                "--projects-dir",
                str(projects_dir),
                "--output",
                str(scorecard),
                "--artifact-dir",
                str(benchmark_dir),
            ]
        )
    (output_dir / "phase0_stdout.json").write_text(stdout.getvalue(), encoding="utf-8")
    if exit_code != 0:
        raise RuntimeError(f"Phase 0 scorecard failed: {stdout.getvalue()}")

    manifests = sorted(benchmark_dir.glob("*/manifest.json"))
    if not manifests:
        raise RuntimeError("Phase 0 artifact manifest was not written")
    return scorecard, manifests[-1]


def _write_readme(readme: Path, output_dir: Path, projects_dir: Path) -> None:
    """Write the human walkthrough for the generated packet."""
    readme.write_text(
        "\n".join(
            [
                "# Reviewer Demo Packet",
                "",
                DEMO_CAVEAT,
                "",
                "## Generate",
                "",
                "```bash",
                f"make reviewer-demo OUTPUT={output_dir}",
                "```",
                "",
                "## Inspect From CLI",
                "",
                "```bash",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project show {PROJECT_ID}",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project claims {PROJECT_ID} --show-scope --show-anchors --limit 2",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project patterns {PROJECT_ID} --show-anchors --limit 5",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project abductive {PROJECT_ID} --limit 5",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project codebook seed-reviews {SEED_REVIEW_PROJECT_ID}",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py export-process-tracing-handoff {PROJECT_ID} --output {output_dir / 'handoff' / 'rerun_process_tracing_handoff.json'}",
                f"QC_PROJECTS_DIR={projects_dir} python qc_cli.py project export {PROJECT_ID} --format markdown --output-file {output_dir / 'exports' / 'rerun-report.md'}",
                "```",
                "",
                "## Plan #332 Workbench Route",
                "",
                "1. `workbench/seed_merge_review.json` — inspect the applied source-bound semantic conflict and its two retained seed snapshots.",
                "2. `workbench/codebook_policy.json` — inspect explicit codebook policy and the selected deterministic fixture-model identity.",
                "3. `workbench/coding_layers.json` — inspect separate model applications, human decisions, and one rejected proposal.",
                "4. `workbench/calibration_readout.json` — inspect blind fidelity separately from assisted correction burden.",
                "5. `workbench/hierarchy_readout.json` — inspect mutually exclusive group mutation, version diff, and stale impact.",
                "6. `api_snapshots/review_negative_cases_snapshot.json` and `api_snapshots/review_claims_snapshot.json` — inspect the existing semantic-rejection/negative-case safeguard and its source-linked review context.",
                "7. `exports/reviewer-demo-report.md`, `exports/reviewer-demo-export.json`, and `packet_manifest.json` — inspect the native exports, packet inventory, and caveats.",
                "8. `api_snapshots/analysis_matrix_snapshot.json` then `analysis_visibility_avery_evidence_snapshot.json` — start with direct counts, then inspect the exact retained source evidence for the selected cell.",
                "9. `api_snapshots/analysis_sourced_writeup_snapshot.json` — inspect the complete analytic write-up, exact quotations, stable citation markers, source hashes, and the proposition kept out of the narrative because it lacks exact support.",
                "",
                "## Inspect Browser Surfaces",
                "",
                "```bash",
                f"QC_PROJECTS_DIR={projects_dir} python start_server.py",
                "```",
                "",
                f"- Review UI: http://localhost:8002/review/{PROJECT_ID}",
                f"- Graph UI: http://localhost:8002/graph/{PROJECT_ID}",
                f"- Analysis matrix API: http://localhost:8002/projects/{PROJECT_ID}/analysis/matrix?layer=model",
                f"- Sourced write-up API: http://localhost:8002/projects/{PROJECT_ID}/analysis/sourced-writeup",
                f"- Claim API: http://localhost:8002/projects/{PROJECT_ID}/claims?limit=2&offset=0",
                f"- Observed Pattern API: http://localhost:8002/projects/{PROJECT_ID}/patterns?limit=5&offset=0",
                f"- Abductive Candidate API: http://localhost:8002/projects/{PROJECT_ID}/abductive-explanations?limit=5&offset=0",
                f"- Abductive Candidate Review API: http://localhost:8002/projects/{PROJECT_ID}/review/abductive-candidates?limit=5&offset=0",
                f"- Seed-conflict Review API: http://localhost:8002/projects/{SEED_REVIEW_PROJECT_ID}/codebook/seed-reviews",
                "",
                "## Full Analysis Workspace Walkthrough",
                "",
                "Use this route when showing the demo to someone else. Start at the Graph UI, then follow these steps in order.",
                "",
                "1. **Evidence Matrix** — leave the layer as `Model`. Confirm that counts are explicitly code-by-document records, not prevalence or causal claims. Click a nonzero `Workflow Visibility` cell and inspect its exact quote, document, offsets, and hash.",
                "2. **Theme profile** — in that evidence drawer choose **Open theme profile**. Check that linked claims, patterns, and relationships are present because they carry explicit `C_VISIBILITY` IDs; prose merely mentioning visibility must not create a link.",
                "3. **Attention** — open the Attention tab. Read the reason code before opening anything. Choose a claim item and use **Open review target**; the Review UI should open the Claims mode and visibly focus the exact card.",
                "4. **Relationship explorer** — open the Co-occurrence tab. First open derived `C_COORDINATION ↔ C_VISIBILITY` pair evidence. Then open asserted `C_VISIBILITY → C_COORDINATION` evidence. Both must show verified source records while remaining visibly distinct; neither is causal proof.",
                "5. **Saved Queries** — run a retained Boolean/proximity query and inspect its exact canonical source windows and contributing coding records.",
                "6. **Cases & Attributes** — inspect four explicitly declared participant cases and their whole-document memberships. Run `Role family` × `Workflow Visibility`; confirm `Coordination lead` is `2 / 2`, `Support role` is `1 / 2`, and each group opens exact subject/membership/segment/application evidence.",
                "7. **Write-up** — inspect the sourced narrative, then download its Markdown. Every analytic statement in the narrative must cite one or more exact quotations; verify a citation's speaker, document, offsets, code, application ID, and source hash. Confirm the unsupported proposition appears only under **Needs evidence**.",
                "8. **Code Hierarchy / Code Relationships / Entity Map / Claim Graph** — inspect each as a different view of stored objects. Hierarchy is parent-child structure; Relationships are asserted analytic links; Entity Map is extracted entities; Claim Graph is claim linkage. Do not treat any graph edge as proof without opening its evidence or review context.",
                "9. **Review UI** — return to the Review UI. Inspect Claims, Negative Cases, Relationships, and Abductive Candidates. Use decisions only if you intentionally want to mutate this local demo; simply viewing does not change state.",
                "10. **Evidence collections** — inspect `api_snapshots/evidence_collections_snapshot.json`. It contains one retained, source-verified excerpt and one researcher memo. This demonstrates lineage preservation, not an AI-generated conclusion.",
                "",
                "### Questions to ask during review",
                "",
                "- Can you tell what each number, edge, and warning means without assuming more than the UI says?",
                "- Can you reach exact supporting source material from every important aggregate you inspect?",
                "- Are derived co-occurrence and asserted relationships visibly distinct?",
                "- Are provisional claims, negative cases, and abductive candidates visibly framed as reviewable rather than established truth?",
                "- Is there any click that appears to make a semantic decision automatically or hides a source/integrity error? Report it as a defect.",
                "",
                "## Main Files",
                "",
                "- `SELF_REVIEW.md` - readiness critique and caveats",
                "- `exports/reviewer-demo-report.md` - Markdown report export",
                "- `exports/reviewer-demo-export.json` - full JSON export",
                "- `handoff/process_tracing_handoff.json` - QC-to-process-tracing handoff package",
                "- `api_snapshots/` - JSON snapshots from API/review/graph routes",
                "- `phase0_scorecard.json` - deterministic structural scorecard",
                "- `benchmark_artifacts/` - versioned Phase 0 artifact package",
                "- `workbench/WORKBENCH_DEMO.md` - integrated Plan #332 route and explicit caveats",
                "",
                "## Interpretation Boundary",
                "",
                "This packet demonstrates software behavior and review surfaces. "
                "It is not expert adjudication, held-out benchmark evidence, "
                "methodological validity evidence, or SOTA evidence.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _write_self_review(self_review: Path) -> None:
    """Write the self-review caveat that gates Brian handoff."""
    self_review.write_text(
        "\n".join(
            [
                "# Self Review",
                "",
                "## Ready For Brian Review",
                "",
                "- The packet is generated from an isolated synthetic project store.",
                "- CLI, API/review, graph, export, and Phase 0 scorecard artifacts are present.",
                "- Claim rows include scope plus supporting/contrary anchor details.",
                "- The fixture contains a negative-case claim for review-surface inspection.",
                "",
                "## Not Evidence",
                "",
                "- This is not methodological validity evidence.",
                "- This is not SOTA evidence.",
                "- This is not a live LLM pipeline run.",
                "- This is not expert adjudication or held-out D3/D7 benchmark evidence.",
                "- The synthetic claims are hand-authored to exercise software surfaces.",
                "",
                "## What To Review",
                "",
                "- Whether the output is understandable enough for a reviewer to inspect.",
                "- Whether claim scope, anchors, and contrary evidence are visible.",
                "- Whether the caveats prevent overclaiming.",
                "- Whether the next milestone should be a live LLM smoke run or a UI polish pass.",
                "",
            ]
        ),
        encoding="utf-8",
    )


def _write_json(path: Path, payload: Any) -> None:
    """Write JSON with stable formatting."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for reviewer demo packet generation."""
    parser = argparse.ArgumentParser(description="Build deterministic reviewer demo packet")
    parser.add_argument(
        "--output-dir",
        default=str(DEFAULT_OUTPUT_DIR),
        help="Directory for generated packet artifacts",
    )
    args = parser.parse_args(argv)

    manifest = build_reviewer_demo(Path(args.output_dir))
    print(json.dumps(manifest, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
