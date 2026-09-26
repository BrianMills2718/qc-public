"""Executable Open Science public-comparator demo.

Human coding is persisted beside, never inside, the source-only project.  The
pipeline can therefore run without access to the comparison labels; comparison
becomes available only after a terminal completed run.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.open_science_end_to_end_comparison import (
    ExactRegionComparison,
    compare_exact_regions,
)
from qc_clean.core.open_science_interview_comparator import (
    CSV_MD5,
    TRANSCRIPT_MD5S,
    TRANSCRIPT_IDS,
    ZENODO_METADATA_SHA256,
    ZENODO_VERSION_DOI,
    HumanAnalysisPackage,
    build_open_science_interview_comparator,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.core.pipeline.pipeline_engine import PipelineContext
from qc_clean.core.pipeline.pipeline_factory import create_pipeline
from qc_clean.schemas.domain import (
    DEFAULT_EXECUTION_MODEL,
    PipelineStatus,
    ProjectState,
)


logger = logging.getLogger(__name__)

DEMO_PROJECT_ID = "open-science-demo-a14-a16-a22-v1"
DEMO_TRANSCRIPT_IDS = ("A14", "A16", "A22")
DEMO_SELECTION_RULE = (
    "Three shortest released English transcripts by character count: A14, A16, A22"
)
DEMO_EXPECTED_COUNTS = {
    "document_count": 3,
    "input_annotation_count": 73,
    "human_category_count": 25,
    "accepted_application_count": 73,
    "exclusion_count": 0,
}
DEFAULT_DEMO_DIR = Path.home() / ".qc_open_science_demo"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OpenScienceDemoRunRequest(_StrictModel):
    model_name: str = Field(default=DEFAULT_EXECUTION_MODEL, min_length=1)
    model_justification: str | None = None
    reasoning_effort: Literal["none", "low", "medium", "high"] = "none"
    exhaustive_coding: Literal[True] = True
    max_budget: float = Field(default=0.50, gt=0)
    budget_reservation: float = Field(default=0.05, gt=0)


class OpenScienceDemoManifest(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: Literal[DEMO_PROJECT_ID] = DEMO_PROJECT_ID
    zenodo_version_doi: Literal[ZENODO_VERSION_DOI] = ZENODO_VERSION_DOI
    dataset_rights: Literal["CC BY-SA 4.0"] = "CC BY-SA 4.0"
    transcript_ids: list[str]
    selection_rule: str
    segment_count: int = Field(ge=1)
    human_application_count: int = Field(ge=1)
    human_category_count: int = Field(ge=1)
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    corpus_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    human_package_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    human_analysis_present_in_state: Literal[False] = False
    claim_boundary: list[str]


class OpenScienceDemoUsage(_StrictModel):
    trace_id: str
    call_count: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    reasoning_tokens: int = Field(ge=0)
    total_cost_usd: float = Field(ge=0)
    error_count: int = Field(ge=0)
    retry_count: int = Field(ge=0)


class OpenScienceDemoRunRecord(_StrictModel):
    schema_version: Literal[1] = 1
    request: OpenScienceDemoRunRequest
    trace_id: str = Field(min_length=1)
    started_at: datetime
    analysis_condition: Literal[
        "whole_segment_pipeline",
        "participant_focus_packet47",
        "participant_focus_packet47_recovery_recomparison",
    ] = "whole_segment_pipeline"


class OpenScienceDemoStatus(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: Literal[DEMO_PROJECT_ID] = DEMO_PROJECT_ID
    status: Literal["not_prepared", "ready", "running", "failed", "completed"]
    current_phase: str | None = None
    error: str | None = None
    manifest: OpenScienceDemoManifest | None = None
    run_request: OpenScienceDemoRunRequest | None = None
    code_count: int = Field(default=0, ge=0)
    application_count: int = Field(default=0, ge=0)
    observed_usage: OpenScienceDemoUsage | None = None
    analysis_condition: Literal[
        "whole_segment_pipeline",
        "participant_focus_packet47",
        "participant_focus_packet47_recovery_recomparison",
    ] | None = None


OpenScienceWalkthroughStepId = Literal[
    "public_sample",
    "run_or_load",
    "compare_regions",
    "real_analysis",
    "real_review",
    "advanced_workspace",
    "sourced_writeup",
    "missing_evidence_check",
]


class _OpenScienceWalkthroughStepBase(_StrictModel):
    order: int = Field(ge=1)
    step_id: OpenScienceWalkthroughStepId
    title: str
    description: str
    data_basis: Literal["real_public_corpus", "synthetic_fixture", "failure_boundary"]


class OpenScienceAvailableWalkthroughStep(_OpenScienceWalkthroughStepBase):
    availability: Literal["available"]
    route: str = Field(min_length=1)
    action_label: str = Field(min_length=1)
    limitation: None = None


class OpenScienceUnavailableWalkthroughStep(_OpenScienceWalkthroughStepBase):
    availability: Literal["unavailable"]
    route: None = None
    action_label: None = None
    limitation: str = Field(min_length=1)


OpenScienceWalkthroughStep = Annotated[
    OpenScienceAvailableWalkthroughStep | OpenScienceUnavailableWalkthroughStep,
    Field(discriminator="availability"),
]


class OpenScienceIntegratedWalkthroughRead(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: Literal[DEMO_PROJECT_ID] = DEMO_PROJECT_ID
    demo_status: Literal["not_prepared", "ready", "running", "failed", "completed"]
    steps: list[OpenScienceWalkthroughStep]
    claim_boundary: list[str]


class OpenScienceHumanCategoryRead(_StrictModel):
    code_id: str
    name: str
    application_count: int = Field(ge=0)
    overlapping_application_count: int = Field(ge=0)
    exact_boundary_application_count: int = Field(ge=0)


class OpenScienceSystemCodeRead(_StrictModel):
    code_id: str
    name: str
    description: str
    application_count: int = Field(ge=0)


class OpenScienceComparisonRead(_StrictModel):
    schema_version: Literal[1] = 1
    project_id: Literal[DEMO_PROJECT_ID] = DEMO_PROJECT_ID
    manifest: OpenScienceDemoManifest
    run_request: OpenScienceDemoRunRequest
    analysis_condition: Literal[
        "whole_segment_pipeline",
        "participant_focus_packet47",
        "participant_focus_packet47_recovery_recomparison",
    ] = "whole_segment_pipeline"
    comparison: ExactRegionComparison
    human_categories: list[OpenScienceHumanCategoryRead]
    system_codes: list[OpenScienceSystemCodeRead]
    claim_boundary: list[str]


class OpenScienceEvidenceRead(_StrictModel):
    schema_version: Literal[1] = 1
    side: Literal["human", "system"]
    record_id: str
    code_id: str
    code_name: str
    document_id: str
    document_name: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    quote_text: str
    quote_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


def _demo_dir(path: Path | None = None) -> Path:
    if path is not None:
        root = path
    else:
        root = Path(os.environ.get("QC_OPEN_SCIENCE_DEMO_DIR", DEFAULT_DEMO_DIR))
    root.mkdir(parents=True, exist_ok=True)
    return root


def _write_json(path: Path, payload: Any) -> None:
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    temporary.replace(path)


def _read_model(path: Path, model_type: type[BaseModel]) -> BaseModel:
    return model_type.model_validate_json(path.read_text(encoding="utf-8"))


def prepare_open_science_demo(
    source_dir: Path,
    metadata_json: Path,
    *,
    expected_metadata_sha256: str = ZENODO_METADATA_SHA256,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> OpenScienceDemoManifest:
    """Build and persist the fixed sample from already downloaded public files."""
    selected_checksums = {
        f"{transcript_id}.txt": TRANSCRIPT_MD5S[f"{transcript_id}.txt"]
        for transcript_id in DEMO_TRANSCRIPT_IDS
    }
    bundle = build_open_science_interview_comparator(
        source_dir,
        metadata_json,
        project_id=DEMO_PROJECT_ID,
        project_name="Open Science live comparison demo",
        selection_rule=DEMO_SELECTION_RULE,
        expected_metadata_sha256=expected_metadata_sha256,
        expected_csv_md5=CSV_MD5,
        expected_transcript_md5s=selected_checksums,
        transcript_ids=DEMO_TRANSCRIPT_IDS,
        allowed_csv_transcript_ids=TRANSCRIPT_IDS,
        expected_doi=ZENODO_VERSION_DOI,
        expected_counts=DEMO_EXPECTED_COUNTS,
    )
    state = ProjectState.model_validate(bundle.project_state)
    human = HumanAnalysisPackage.model_validate(bundle.human_analysis)
    if human.project_id != state.id:
        raise ValueError("Open Science demo project identity drift")
    if any(
        key in json.dumps(state.model_dump(mode="json"), sort_keys=True)
        for key in [code.id for code in human.human_codes]
    ):
        raise ValueError("Human code identifiers leaked into source-only project state")

    root = _demo_dir(demo_dir)
    manifest = OpenScienceDemoManifest(
        transcript_ids=list(DEMO_TRANSCRIPT_IDS),
        selection_rule=DEMO_SELECTION_RULE,
        segment_count=len(state.segments),
        human_application_count=len(human.applications),
        human_category_count=len(human.human_codes),
        source_state_sha256=human.project_state_sha256,
        corpus_sha256=human.corpus_sha256,
        human_package_sha256=_sha256_json(human.model_dump(mode="json")),
        claim_boundary=[
            "Public single-author comparator; no human-human agreement is available.",
            "Exact-region overlap is not label validity, methodological validity, representativeness, parity, or SOTA evidence.",
            "Public release means model-training contamination is not ruled out.",
        ],
    )
    state.config.model_name = DEFAULT_EXECUTION_MODEL
    state.config.extra.update(
        {
            "open_science_demo": True,
            "open_science_demo_manifest_sha256": _sha256_json(
                manifest.model_dump(mode="json")
            ),
            "human_analysis_present_in_state": False,
        }
    )
    (store or ProjectStore()).save(state)
    _write_json(root / "human_analysis.json", human.model_dump(mode="json"))
    _write_json(root / "manifest.json", manifest.model_dump(mode="json"))
    for run_filename in ("run_record.json", "run_request.json"):
        run_path = root / run_filename
        if run_path.exists():
            run_path.unlink()
    return manifest


async def run_open_science_demo(
    request: OpenScienceDemoRunRequest,
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> ProjectState:
    """Run the real pipeline on the prepared source-only state."""
    project_store = store or ProjectStore()
    state = project_store.load(DEMO_PROJECT_ID)
    root = _demo_dir(demo_dir)
    _load_manifest(root)
    if state.pipeline_status == PipelineStatus.RUNNING:
        raise RuntimeError("Open Science demo is already running")
    if state.pipeline_status == PipelineStatus.COMPLETED:
        raise RuntimeError("Open Science demo already completed; prepare it again to rerun")
    if state.pipeline_status not in {PipelineStatus.PENDING, PipelineStatus.FAILED}:
        raise RuntimeError(
            f"Open Science demo cannot start from {state.pipeline_status.value}"
        )
    if state.pipeline_status == PipelineStatus.FAILED:
        raise RuntimeError("Prepare the Open Science demo again before retrying a failed run")

    run_record = OpenScienceDemoRunRecord(
        request=request,
        trace_id=f"qualitative_coding/demo/{state.id}/{uuid4().hex}",
        started_at=datetime.now(UTC),
    )
    _write_json(root / "run_record.json", run_record.model_dump(mode="json"))

    async def save_callback(updated: ProjectState) -> None:
        project_store.save(updated)

    pipeline = create_pipeline(
        methodology=state.config.methodology.value,
        on_stage_complete=save_callback,
        enable_human_review=False,
        enable_abductive_synthesis=False,
    )
    checkpoint = (
        project_store.projects_dir
        / ".checkpoints"
        / f"{state.id}.thematic_coverage.json"
    )
    context = PipelineContext(
        model_name=request.model_name,
        model_justification=request.model_justification,
        reasoning_effort=request.reasoning_effort,
        trace_id=run_record.trace_id,
        exhaustive_coding=True,
        exhaustive_checkpoint_file=str(checkpoint),
        max_budget=request.max_budget,
        budget_reservation=request.budget_reservation,
    )
    try:
        result = await pipeline.run(state, context)
    except Exception:
        project_store.save(state)
        raise
    project_store.save(result)
    return result


def install_signed_off_participant_focus_demo(
    execution_dir: Path,
    *,
    signoff_receipt: Path,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> ProjectState:
    """Install the signed-off Packet 4.7 candidate on the existing demo ID."""

    from qc_clean.core.open_science_participant_focus_execution import (
        verify_packet47_execution_artifacts,
        verify_packet47_signoff_receipt,
    )

    result = verify_packet47_execution_artifacts(execution_dir)
    receipt = verify_packet47_signoff_receipt(
        execution_dir,
        signoff_receipt,
        verified_result=result,
    )
    if result.proposed_decision != "nominate_integration":
        raise ValueError("Packet 4.7 result does not nominate integration")
    candidate_path = execution_dir / "candidate_state.json"
    if hashlib.sha256(candidate_path.read_bytes()).hexdigest() != (
        result.candidate_state_sha256
    ):
        raise ValueError("Packet 4.7 candidate state digest mismatch")
    candidate = ProjectState.model_validate_json(candidate_path.read_bytes())
    if candidate.id != DEMO_PROJECT_ID:
        raise ValueError("Packet 4.7 candidate project identity mismatch")
    root = _demo_dir(demo_dir)
    manifest = _load_manifest(root)
    human_path = root / "human_analysis.json"
    if hashlib.sha256(human_path.read_bytes()).hexdigest() != (
        result.preflight.human_package_sha256
    ):
        raise ValueError("Packet 4.7 demo human package identity mismatch")
    if _sha256_json(candidate.corpus.model_dump(mode="json")) != (
        manifest.corpus_sha256
    ):
        raise ValueError("Packet 4.7 demo corpus identity mismatch")
    candidate.pipeline_status = PipelineStatus.COMPLETED
    candidate.current_phase = "participant_focus_application"
    candidate.config.model_name = result.preflight.model_name
    candidate.config.extra.update(
        {
            "open_science_demo": True,
            "open_science_analysis_condition": "participant_focus_packet47",
            "open_science_reasoning_effort": result.preflight.reasoning_effort,
            "open_science_packet47_signoff": receipt.verdict,
            "open_science_packet47_signoff_sha256": hashlib.sha256(
                signoff_receipt.read_bytes()
            ).hexdigest(),
            "open_science_packet47_result_sha256": hashlib.sha256(
                (execution_dir / "result.json").read_bytes()
            ).hexdigest(),
            "human_analysis_present_in_state": False,
        }
    )
    project_store = store or ProjectStore()
    project_store.save(candidate)
    first_call_at = datetime.fromisoformat(
        result.ledger.calls[0].timestamp.replace("Z", "+00:00")
    )
    run_record = OpenScienceDemoRunRecord(
        request=OpenScienceDemoRunRequest(
            model_name=result.preflight.model_name,
            reasoning_effort=result.preflight.reasoning_effort,
            max_budget=result.preflight.max_budget_usd,
            budget_reservation=result.preflight.budget_reservation_usd,
        ),
        trace_id=result.preflight.trace_id,
        started_at=first_call_at,
        analysis_condition="participant_focus_packet47",
    )
    _write_json(root / "run_record.json", run_record.model_dump(mode="json"))
    _write_json(
        root / "participant_focus_result.json",
        result.model_dump(mode="json"),
    )
    return candidate


def install_recovered_participant_focus_recomparison(
    recovery_dir: Path,
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
    observability_db: Path | None = None,
) -> ProjectState:
    """Install verified historical system state for a newly bound human-package readout.

    This is deliberately not restoration of the original Packet 4.7 comparison:
    its exact human package is unavailable. The installer verifies the surviving
    execution receipt, binds the retained system state to the freshly rebuilt
    public human package, and labels the resulting comparison as a new,
    zero-LLM recovery readout.
    """
    from qc_clean.core.open_science_participant_focus_execution import (
        DEFAULT_OBSERVABILITY_DB,
        Packet47ExecutionResult,
        verify_packet47_recovery_evidence,
    )

    verified_recovery = verify_packet47_recovery_evidence(
        recovery_dir,
        observability_db=(observability_db or DEFAULT_OBSERVABILITY_DB),
    )
    installed = ProjectState.model_validate_json(
        (recovery_dir / "installed_state.json").read_bytes()
    )
    result = Packet47ExecutionResult.model_validate_json(
        (recovery_dir / "original_result.json").read_bytes()
    )
    if installed.id != DEMO_PROJECT_ID:
        raise ValueError("packet47_recovery_project_identity_mismatch")
    if len(installed.code_applications) != verified_recovery.installed_application_count:
        raise ValueError("packet47_recovery_application_count_mismatch")
    if installed.pipeline_status != PipelineStatus.COMPLETED:
        raise ValueError("packet47_recovery_state_not_completed")
    if installed.config.extra.get("open_science_analysis_condition") != (
        verified_recovery.analysis_condition
    ):
        raise ValueError("packet47_recovery_analysis_condition_mismatch")
    if installed.config.extra.get("open_science_packet47_result_sha256") != (
        _sha256_file(recovery_dir / "original_result.json")
    ):
        raise ValueError("packet47_recovery_result_digest_mismatch")

    root = _demo_dir(demo_dir)
    manifest = _load_manifest(root)
    human_path = root / "human_analysis.json"
    human = _load_human(root)
    if _sha256_json(installed.corpus.model_dump(mode="json")) != manifest.corpus_sha256:
        raise ValueError("packet47_recovery_demo_corpus_mismatch")
    if human.corpus_sha256 != manifest.corpus_sha256:
        raise ValueError("packet47_recovery_human_corpus_mismatch")
    if _sha256_json(human.model_dump(mode="json")) != manifest.human_package_sha256:
        raise ValueError("packet47_recovery_human_package_digest_mismatch")
    if len(human.applications) != manifest.human_application_count:
        raise ValueError("packet47_recovery_human_application_count_mismatch")

    current_human_sha256 = _sha256_file(human_path)
    installed.config.extra.update(
        {
            "open_science_analysis_condition": "participant_focus_packet47_recovery_recomparison",
            "open_science_recovery_manifest_sha256": _sha256_file(
                recovery_dir / "recovery_manifest.json"
            ),
            "open_science_original_human_package_sha256": result.preflight.human_package_sha256,
            "open_science_recomparison_human_package_sha256": current_human_sha256,
            "open_science_recomparison_kind": "post_hoc_recovery_readout",
        }
    )
    first_call_at = datetime.fromisoformat(
        result.ledger.calls[0].timestamp.replace("Z", "+00:00")
    )
    run_record = OpenScienceDemoRunRecord(
        request=OpenScienceDemoRunRequest(
            model_name=result.preflight.model_name,
            reasoning_effort=result.preflight.reasoning_effort,
            max_budget=result.preflight.max_budget_usd,
            budget_reservation=result.preflight.budget_reservation_usd,
        ),
        trace_id=result.preflight.trace_id,
        started_at=first_call_at,
        analysis_condition="participant_focus_packet47_recovery_recomparison",
    )
    _write_json(root / "run_record.json", run_record.model_dump(mode="json"))
    _write_json(
        root / "recovery_recomparison.json",
        {
            "schema_version": 1,
            "kind": "post_hoc_recovery_readout",
            "recovery_manifest_sha256": installed.config.extra[
                "open_science_recovery_manifest_sha256"
            ],
            "original_human_package_sha256": result.preflight.human_package_sha256,
            "recomparison_human_package_sha256": current_human_sha256,
            "claim_boundary": [
                "The historical system state is verified from the Packet 4.7 recovery receipt.",
                "This comparison uses a newly rebuilt public human package and is not a byte-identical replay of the original Packet 4.7 readout.",
                "No LLM call occurs during installation or comparison.",
            ],
        },
    )
    project_store = store or ProjectStore()
    project_store.save(installed)
    return installed


def open_science_demo_status(
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
    active_error: str | None = None,
) -> OpenScienceDemoStatus:
    project_store = store or ProjectStore()
    root = _demo_dir(demo_dir)
    try:
        manifest = _load_manifest(root)
        state = project_store.load(DEMO_PROJECT_ID)
    except (FileNotFoundError, ValueError):
        return OpenScienceDemoStatus(status="not_prepared", error=active_error)
    run_record = _load_run_record(root)
    request = run_record.request if run_record is not None else None
    status_map = {
        PipelineStatus.PENDING: "ready",
        PipelineStatus.RUNNING: "running",
        PipelineStatus.FAILED: "failed",
        PipelineStatus.COMPLETED: "completed",
    }
    status = status_map.get(state.pipeline_status, "failed")
    phase_error = active_error
    if status == "completed" and run_record is not None:
        try:
            _verify_open_science_demo_binding(
                state=state,
                manifest=manifest,
                human=_load_human(root),
                root=root,
                run_record=run_record,
            )
        except (FileNotFoundError, ValueError) as exc:
            status = "failed"
            phase_error = f"Comparison integrity failed: {exc}"
    if status == "failed" and phase_error is None:
        failures = [
            phase.error_message
            for phase in state.phase_results
            if phase.status == PipelineStatus.FAILED and phase.error_message
        ]
        phase_error = failures[-1] if failures else "Pipeline failed"
    return OpenScienceDemoStatus(
        status=status,
        current_phase=state.current_phase,
        error=phase_error,
        manifest=manifest,
        run_request=request,
        code_count=len(state.codebook.codes),
        application_count=len(state.code_applications),
        observed_usage=(
            _observed_demo_usage(run_record.trace_id)
            if run_record is not None
            else None
        ),
        analysis_condition=(
            run_record.analysis_condition if run_record is not None else None
        ),
    )


def open_science_integrated_walkthrough(
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> OpenScienceIntegratedWalkthroughRead:
    """Project the canonical real-to-synthetic demo path from actual state."""
    project_store = store or ProjectStore()
    status = open_science_demo_status(store=project_store, demo_dir=demo_dir)
    real_complete = status.status == "completed"
    has_real_codes = real_complete and status.code_count > 0
    has_real_evidence = False
    if real_complete and status.application_count > 0:
        from qc_clean.core.analysis_projection import (
            AnalysisProjectionError,
            project_matrix,
        )

        try:
            real_matrix = project_matrix(project_store.load(DEMO_PROJECT_ID))
        except FileNotFoundError:
            pass
        except AnalysisProjectionError as error:
            # The demo project exists but failed a source-integrity check
            # (e.g. an anchor hash/offset mismatch). Still degrade this step
            # to "unavailable" rather than raising out of the walkthrough
            # projection, but never let that look identical to the
            # legitimate "no evidence yet" case with no signal at all.
            logger.warning(
                "Open Science demo project %s failed real-evidence integrity check: %s",
                DEMO_PROJECT_ID,
                error,
            )
        else:
            has_real_evidence = (
                real_matrix.totals.verified_count > 0
                and real_matrix.totals.unanchored_count == 0
            )

    try:
        reviewer = project_store.load("reviewer-demo")
    except FileNotFoundError:
        reviewer = None
    has_reviewer_workspace = bool(
        reviewer is not None
        and reviewer.code_applications
        and reviewer.segments
        and reviewer.claims
        and reviewer.code_relationships
        and reviewer.analysis_subject_configuration is not None
    )
    has_reviewer_writeup = bool(
        reviewer is not None
        and reviewer.synthesis is not None
        and reviewer.synthesis.propositions
    )

    def step(
        order: int,
        step_id: OpenScienceWalkthroughStepId,
        title: str,
        description: str,
        data_basis: Literal[
            "real_public_corpus", "synthetic_fixture", "failure_boundary"
        ],
        available: bool,
        route: str,
        action_label: str,
        limitation: str,
    ) -> OpenScienceWalkthroughStep:
        common = {
            "order": order,
            "step_id": step_id,
            "title": title,
            "description": description,
            "data_basis": data_basis,
        }
        if available:
            return OpenScienceAvailableWalkthroughStep(
                **common,
                availability="available",
                route=route,
                action_label=action_label,
            )
        return OpenScienceUnavailableWalkthroughStep(
            **common,
            availability="unavailable",
            limitation=limitation,
        )

    return OpenScienceIntegratedWalkthroughRead(
        demo_status=status.status,
        steps=[
            step(
                1,
                "public_sample",
                "Verify the public sample",
                "Inspect source, rights, frozen selection, and comparison limits.",
                "real_public_corpus",
                status.manifest is not None,
                "/demo/open-science#sourcePanel",
                "Inspect sample",
                "Prepare the Open Science sample first.",
            ),
            step(
                2,
                "run_or_load",
                "Run or inspect the completed analysis",
                "The source-only run remains sealed from the human comparison package.",
                "real_public_corpus",
                status.status in {"ready", "running", "completed"},
                "/demo/open-science#runPanel",
                "Open run",
                "Prepare the Open Science sample first.",
            ),
            step(
                3,
                "compare_regions",
                "Compare exact source regions",
                "Inspect overlap diagnostics and step into exact human or system evidence.",
                "real_public_corpus",
                real_complete,
                "/demo/open-science#comparePanel",
                "Open comparison",
                "Complete or load the source-only run before opening human comparison.",
            ),
            step(
                4,
                "real_analysis",
                "Inspect the real codebook and evidence",
                "Open the real project's code-by-document matrix and exact applications.",
                "real_public_corpus",
                has_real_codes and has_real_evidence,
                f"/graph/{DEMO_PROJECT_ID}?view=matrix",
                "Open real analysis",
                "The completed project needs active codes and exact applications.",
            ),
            step(
                5,
                "real_review",
                "Review the real coding objects",
                "Inspect real generated codes and applications without implying human agreement.",
                "real_public_corpus",
                has_real_codes,
                f"/review/{DEMO_PROJECT_ID}?mode=codes",
                "Open real review",
                "The completed project needs a generated codebook.",
            ),
            step(
                6,
                "advanced_workspace",
                "Exercise the advanced research workflow",
                "Cases, saved queries, sequence, relationships, claims, and disconfirmation use the deterministic reviewer fixture.",
                "synthetic_fixture",
                has_reviewer_workspace,
                "/graph/reviewer-demo?view=walkthrough",
                "Open fixture walkthrough",
                "Build reviewer-demo in this project store to enable the advanced workflow.",
            ),
            step(
                7,
                "sourced_writeup",
                "Read and download the sourced analysis",
                "Every published proposition cites exact analytic quotations; unsupported analysis remains separate.",
                "synthetic_fixture",
                has_reviewer_writeup,
                "/graph/reviewer-demo?view=writeup",
                "Open sourced write-up",
                "Build reviewer-demo with canonical synthesis propositions first.",
            ),
            step(
                8,
                "missing_evidence_check",
                "Observe a fail-loud evidence boundary",
                "Request an absent exact record and confirm that no substitute evidence appears.",
                "failure_boundary",
                real_complete,
                "/demo/open-science/evidence/system/missing-walkthrough-record",
                "Run missing-record check",
                "Complete or load the real analysis before checking its evidence boundary.",
            ),
        ],
        claim_boundary=[
            "Real public-corpus and synthetic-fixture results are separate projects and are never aggregated.",
            "The real comparator demonstrates bounded source execution, not empirical validity or superiority.",
            "Synthetic fixtures demonstrate workflow capability, not real-corpus findings.",
        ],
    )


def open_science_demo_comparison(
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> OpenScienceComparisonRead:
    project_store = store or ProjectStore()
    root = _demo_dir(demo_dir)
    manifest = _load_manifest(root)
    run_record = _load_run_record(root)
    if run_record is None:
        raise RuntimeError("Open Science demo has not been run")
    request = run_record.request
    state = project_store.load(DEMO_PROJECT_ID)
    if state.pipeline_status != PipelineStatus.COMPLETED:
        raise RuntimeError("Comparison is available only after the pipeline completes")
    human = _load_human(root)
    _verify_open_science_demo_binding(
        state=state,
        manifest=manifest,
        human=human,
        root=root,
        run_record=run_record,
    )
    comparison = ExactRegionComparison.model_validate(compare_exact_regions(state, human))
    human_names = {code.id: code.name for code in human.human_codes}
    system_counts = {
        code.id: sum(
            application.code_id == code.id for application in state.code_applications
        )
        for code in state.codebook.codes
    }
    return OpenScienceComparisonRead(
        manifest=manifest,
        run_request=request,
        analysis_condition=run_record.analysis_condition,
        comparison=comparison,
        human_categories=[
            OpenScienceHumanCategoryRead(
                **row.model_dump(),
                name=human_names[row.code_id],
            )
            for row in comparison.human_category_rows
        ],
        system_codes=[
            OpenScienceSystemCodeRead(
                code_id=code.id,
                name=code.name,
                description=code.description,
                application_count=system_counts[code.id],
            )
            for code in state.codebook.codes
        ],
        claim_boundary=manifest.claim_boundary,
    )


def open_science_demo_evidence(
    side: Literal["human", "system"],
    record_id: str,
    *,
    store: ProjectStore | None = None,
    demo_dir: Path | None = None,
) -> OpenScienceEvidenceRead:
    project_store = store or ProjectStore()
    root = _demo_dir(demo_dir)
    manifest = _load_manifest(root)
    state = project_store.load(DEMO_PROJECT_ID)
    human = _load_human(root)
    run_record = _load_run_record(root)
    if run_record is None:
        raise RuntimeError("Open Science demo has not been run")
    _verify_open_science_demo_binding(
        state=state,
        manifest=manifest,
        human=human,
        root=root,
        run_record=run_record,
    )
    documents = {document.id: document for document in state.corpus.documents}
    if side == "human":
        rows = {application.id: application for application in human.applications}
        codes = {code.id: code.name for code in human.human_codes}
        try:
            row = rows[record_id]
        except KeyError as exc:
            raise KeyError(f"Unknown human comparison record: {record_id}") from exc
        quote_hash = row.quote_sha256
    else:
        rows = {application.id: application for application in state.code_applications}
        codes = {code.id: code.name for code in state.codebook.codes}
        try:
            row = rows[record_id]
        except KeyError as exc:
            raise KeyError(f"Unknown system comparison record: {record_id}") from exc
        if row.start_char is None or row.end_char is None or row.quote_hash is None:
            raise ValueError(f"System comparison record is not source-anchored: {record_id}")
        quote_hash = row.quote_hash
    document = documents.get(row.doc_id)
    if document is None:
        raise ValueError(f"Comparison record references unknown document: {row.doc_id}")
    quote = document.content[row.start_char : row.end_char]
    actual_hash = hashlib.sha256(quote.encode("utf-8")).hexdigest()
    if quote != row.quote_text or actual_hash != quote_hash:
        raise ValueError(f"Comparison record source integrity failed: {record_id}")
    return OpenScienceEvidenceRead(
        side=side,
        record_id=record_id,
        code_id=row.code_id,
        code_name=codes[row.code_id],
        document_id=document.id,
        document_name=document.name,
        start_char=row.start_char,
        end_char=row.end_char,
        quote_text=quote,
        quote_sha256=actual_hash,
    )


def _load_manifest(root: Path) -> OpenScienceDemoManifest:
    return OpenScienceDemoManifest.model_validate(
        _read_model(root / "manifest.json", OpenScienceDemoManifest)
    )


def _load_human(root: Path) -> HumanAnalysisPackage:
    return HumanAnalysisPackage.model_validate(
        _read_model(root / "human_analysis.json", HumanAnalysisPackage)
    )


def _load_run_record(root: Path) -> OpenScienceDemoRunRecord | None:
    record_path = root / "run_record.json"
    if record_path.exists():
        return OpenScienceDemoRunRecord.model_validate(
            _read_model(record_path, OpenScienceDemoRunRecord)
        )
    legacy_path = root / "run_request.json"
    if not legacy_path.exists():
        return None
    request = OpenScienceDemoRunRequest.model_validate(
        _read_model(legacy_path, OpenScienceDemoRunRequest)
    )
    return OpenScienceDemoRunRecord(
        request=request,
        trace_id=f"qualitative_coding/demo/{DEMO_PROJECT_ID}",
        started_at=datetime.fromtimestamp(legacy_path.stat().st_mtime, tz=UTC),
    )


def _verify_open_science_demo_binding(
    *,
    state: ProjectState,
    manifest: OpenScienceDemoManifest,
    human: HumanAnalysisPackage,
    root: Path,
    run_record: OpenScienceDemoRunRecord,
) -> None:
    """Fail closed if a published comparison no longer matches its bound inputs."""
    if _sha256_json(state.corpus.model_dump(mode="json")) != manifest.corpus_sha256:
        raise ValueError("open_science_demo_corpus_digest_mismatch")
    if human.corpus_sha256 != manifest.corpus_sha256:
        raise ValueError("open_science_demo_human_corpus_digest_mismatch")
    if _sha256_json(human.model_dump(mode="json")) != manifest.human_package_sha256:
        raise ValueError("open_science_demo_human_package_digest_mismatch")
    if run_record.analysis_condition != "participant_focus_packet47_recovery_recomparison":
        return

    current_human_digest = _sha256_file(root / "human_analysis.json")
    expected_human_digest = state.config.extra.get(
        "open_science_recomparison_human_package_sha256"
    )
    if expected_human_digest != current_human_digest:
        raise ValueError("packet47_recovery_human_package_digest_mismatch")
    recovery_record = json.loads(
        (root / "recovery_recomparison.json").read_text(encoding="utf-8")
    )
    if not isinstance(recovery_record, dict):
        raise ValueError("packet47_recovery_recomparison_record_invalid")
    if recovery_record.get("recomparison_human_package_sha256") != current_human_digest:
        raise ValueError("packet47_recovery_recomparison_digest_mismatch")
    recovery_manifest_digest = state.config.extra.get(
        "open_science_recovery_manifest_sha256"
    )
    if recovery_record.get("recovery_manifest_sha256") != recovery_manifest_digest:
        raise ValueError("packet47_recovery_manifest_digest_mismatch")


def _sha256_json(payload: Any) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _observed_demo_usage(trace_id: str) -> OpenScienceDemoUsage | None:
    path = Path(
        os.environ.get(
            "LLM_OBSERVABILITY_DB",
            Path.home() / "projects" / "data" / "llm_observability.db",
        )
    )
    if not path.is_file():
        return None
    try:
        with sqlite3.connect(path) as connection:
            row = connection.execute(
                """
                SELECT COUNT(*), COALESCE(SUM(prompt_tokens), 0),
                       COALESCE(SUM(completion_tokens), 0),
                       COALESCE(SUM(reasoning_tokens), 0),
                       COALESCE(SUM(cost), 0),
                       COALESCE(SUM(CASE WHEN error IS NULL THEN 0 ELSE 1 END), 0),
                       COALESCE(SUM(retry_count), 0)
                FROM llm_calls
                WHERE trace_id = ?
                """,
                (trace_id,),
            ).fetchone()
    except (OSError, sqlite3.Error):
        return None
    if row is None or int(row[0]) == 0:
        return None
    return OpenScienceDemoUsage(
        trace_id=trace_id,
        call_count=int(row[0]),
        prompt_tokens=int(row[1]),
        completion_tokens=int(row[2]),
        reasoning_tokens=int(row[3]),
        total_cost_usd=float(row[4]),
        error_count=int(row[5]),
        retry_count=int(row[6]),
    )
