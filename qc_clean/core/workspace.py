"""Browser workspace contracts backed by the canonical ProjectState store."""

from __future__ import annotations

import hashlib
from datetime import datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.ingestion import IngestedDocument
from qc_clean.schemas.domain import (
    AnalyticGoal,
    Corpus,
    CorpusScope,
    Document,
    Methodology,
    PipelineStatus,
    ProjectConfig,
    ProjectState,
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class WorkspaceProjectConfiguration(_StrictModel):
    """Browser-provided research contract for one durable project."""

    name: str = Field(default="Untitled qualitative analysis", min_length=1, max_length=160)
    analytic_goal: AnalyticGoal
    corpus_scope: CorpusScope = Field(default_factory=CorpusScope)


WorkspacePresetId = Literal["open_science_quick", "open_science_full"]


class WorkspaceCorpusPreset(_StrictModel):
    """One researcher-visible, licensed corpus option for the workspace."""

    preset_id: WorkspacePresetId
    title: str
    description: str
    document_count: int
    default_name: str
    default_question: str
    license_label: str


class WorkspacePhaseRead(_StrictModel):
    phase: str
    status: str
    error_message: str | None = None


class WorkspaceRetryPlan(_StrictModel):
    """Safe restart point and persisted context for a failed workspace run."""

    resume_from: str | None = None
    required_context_fields: tuple[str, ...] = ()


class WorkspaceProjectRead(_StrictModel):
    """Small browser read model projected from persisted project state."""

    project_id: str
    name: str
    methodology: Literal["default", "grounded_theory"]
    pipeline_status: str
    current_phase: str | None = None
    document_count: int
    total_characters: int
    code_count: int
    application_count: int
    claim_count: int
    phases: list[WorkspacePhaseRead]
    completed_phase_count: int
    total_phase_count: int
    elapsed_seconds: int
    started_at: str
    last_progress_at: str
    retry_available: bool = False
    retry_unavailable_reason: str | None = None
    updated_at: str


WORKSPACE_THEMATIC_DISCOVERY_MAX_CHARS = 80_000
WORKSPACE_THEMATIC_DISCOVERY_MAX_CONCURRENCY = 3
WORKSPACE_NARROW_EVIDENCE_MAX_CONCURRENCY = 3
WORKSPACE_LLM_TIMEOUT_SECONDS = 120
WORKSPACE_CORPUS_LLM_TIMEOUT_SECONDS = 300
WORKSPACE_CORPUS_LLM_MAX_OUTPUT_TOKENS = 16_000
WORKSPACE_DOWNSTREAM_EVIDENCE_MAX_CHARS = 50_000
WORKSPACE_CORPUS_LLM_STAGES = (
    "perspective",
    "perspective_document",
    "perspective_consolidation",
    "relationship",
    "synthesis",
    "synthesis_repair",
)
WORKSPACE_PERSPECTIVE_MAX_CONCURRENCY = 3
WORKSPACE_OPEN_SCIENCE_QUESTION = (
    "How do linguists define Open Science, develop awareness of its practices, "
    "and describe subdisciplinary conditions for applying it?"
)
WORKSPACE_CORPUS_PRESETS = (
    WorkspaceCorpusPreset(
        preset_id="open_science_quick",
        title="Open Science in linguistics — quick sample",
        description=(
            "Three released interviews for a fast end-to-end demonstration."
        ),
        document_count=3,
        default_name="Open Science quick sample",
        default_question=WORKSPACE_OPEN_SCIENCE_QUESTION,
        license_label="Released source corpus · CC BY-SA 4.0",
    ),
    WorkspaceCorpusPreset(
        preset_id="open_science_full",
        title="Open Science in linguistics — full corpus",
        description=(
            "All 25 released interviews for the representative-corpus workflow."
        ),
        document_count=25,
        default_name="Open Science full corpus",
        default_question=WORKSPACE_OPEN_SCIENCE_QUESTION,
        license_label="Released source corpus · CC BY-SA 4.0",
    ),
)
_RESOLVED_WORKSPACE_WARNING_PREFIXES = ("Workspace analysis failed:",)
_RESOLVED_WORKSPACE_WARNINGS = {
    "Analysis was interrupted by a server restart. Retry from the last persisted phase."
}


def clear_resolved_workspace_run_warnings(state: ProjectState) -> ProjectState:
    """Remove obsolete run-state alerts after a workspace finishes successfully."""
    if state.pipeline_status != PipelineStatus.COMPLETED:
        return state
    state.data_warnings = [
        warning
        for warning in state.data_warnings
        if warning not in _RESOLVED_WORKSPACE_WARNINGS
        and not warning.startswith(_RESOLVED_WORKSPACE_WARNING_PREFIXES)
    ]
    return state


def workspace_thematic_discovery_settings(state: ProjectState) -> tuple[str, int]:
    """Choose the bounded all-document discovery topology for a workspace corpus."""

    document_lengths = [len(document.content) for document in state.corpus.documents]
    maximum_document_chars = max(document_lengths, default=0)
    group_chars = max(WORKSPACE_THEMATIC_DISCOVERY_MAX_CHARS, maximum_document_chars)
    total_chars = sum(document_lengths)
    strategy = (
        "partitioned_qca_consolidation"
        if total_chars > group_chars
        else "whole_corpus"
    )
    return strategy, group_chars


def workspace_retry_plan(state: ProjectState) -> WorkspaceRetryPlan:
    """Return a safe retry plan for one failed default-method workspace run."""

    if state.pipeline_status != PipelineStatus.FAILED:
        raise ValueError("Only a failed analysis can be retried")
    if state.config.methodology == Methodology.GROUNDED_THEORY:
        raise ValueError(
            "Retry is not yet available for grounded-theory projects; create a new "
            "project to run this corpus again."
        )
    if state.current_phase in {"ingest", "thematic_coding"}:
        return WorkspaceRetryPlan()
    plans = {
        "perspective": WorkspaceRetryPlan(
            resume_from="thematic_coding",
            required_context_fields=("phase1_json",),
        ),
        "relationship": WorkspaceRetryPlan(
            resume_from="perspective",
            required_context_fields=("phase1_json", "phase2_json"),
        ),
        "synthesis": WorkspaceRetryPlan(
            resume_from="relationship",
            required_context_fields=("phase1_json", "phase2_json", "phase3_json"),
        ),
        "cross_interview": WorkspaceRetryPlan(
            resume_from="relationship",
            required_context_fields=("phase1_json", "phase2_json", "phase3_json"),
        ),
        "negative_case_analysis": WorkspaceRetryPlan(
            resume_from="synthesis",
            required_context_fields=("phase1_json", "phase2_json", "phase3_json"),
        ),
    }
    plan = plans.get(state.current_phase or "")
    if plan is None:
        raise ValueError("Retry is unavailable for the failed analysis phase")
    from qc_clean.core.pipeline.pipeline_engine import load_pipeline_context

    load_pipeline_context(state, *plan.required_context_fields)
    return plan


def create_workspace_project(
    configuration: WorkspaceProjectConfiguration,
    documents: list[IngestedDocument],
) -> ProjectState:
    """Create one canonical project without introducing a workspace store."""

    if not documents:
        raise ValueError("Upload at least one supported document")
    name = configuration.name.strip()
    if not name:
        raise ValueError("Project name must contain visible text")
    methodology = (
        Methodology.GROUNDED_THEORY
        if configuration.analytic_goal.analytic_profile == "grounded_theory_inspired"
        else Methodology.DEFAULT
    )
    return ProjectState(
        name=name,
        corpus=Corpus(
            documents=[
                Document(
                    id=f"document-{index}",
                    name=document.name,
                    content=document.content,
                    metadata=document.model_dump(
                        exclude={"name", "content"}, exclude_none=True
                    ),
                )
                for index, document in enumerate(documents, start=1)
            ]
        ),
        corpus_scope=configuration.corpus_scope.model_copy(deep=True),
        config=ProjectConfig(
            methodology=methodology,
            analytic_goal=configuration.analytic_goal.model_copy(deep=True),
            model_justification=(
                "Use the repository configured qualitative-analysis model for "
                "the researcher selected workspace workflow."
            ),
            extra={"workspace": True, "coding_mode": "open"},
        ),
    )


def create_workspace_preset_project(
    configuration: WorkspaceProjectConfiguration,
    preset_id: WorkspacePresetId,
    *,
    preset_root: Path | None = None,
) -> ProjectState:
    """Create a normal durable workspace project from a bundled source corpus."""
    preset = next(
        (item for item in WORKSPACE_CORPUS_PRESETS if item.preset_id == preset_id),
        None,
    )
    if preset is None:
        raise ValueError("Choose one of the available sample corpora")
    root = preset_root or (
        Path(__file__).resolve().parents[2] / "public_demo_assets" / "open_science"
    )
    from qc_clean.core.public_demo import PublicExampleError, load_public_example

    try:
        _manifest, source_state = load_public_example(root)
    except PublicExampleError as error:
        raise ValueError(f"Sample corpus is unavailable: {error}") from error
    source_documents = source_state.corpus.documents[: preset.document_count]
    if len(source_documents) != preset.document_count:
        raise ValueError("Sample corpus is incomplete")
    documents = [
        IngestedDocument(
            name=document.name,
            source_format=(
                Path(str(document.metadata.get("source_filename", document.name)))
                .suffix.removeprefix(".")
                or "txt"
            ),
            content=document.content,
            source_sha256=document.metadata.get(
                "source_file_sha256",
                hashlib.sha256(document.content.encode("utf-8")).hexdigest(),
            ),
            content_sha256=hashlib.sha256(document.content.encode("utf-8")).hexdigest(),
            byte_count=len(document.content.encode("utf-8")),
            character_count=len(document.content),
            warnings=[],
        )
        for document in source_documents
    ]
    project = create_workspace_project(configuration, documents)
    project.config.extra["workspace_preset"] = preset.preset_id
    project.config.extra["workspace_preset_license"] = preset.license_label
    return project


def project_workspace_read(state: ProjectState) -> WorkspaceProjectRead:
    """Project a persisted project into the stable browser workspace shape."""

    retry_available = False
    retry_unavailable_reason = None
    if state.pipeline_status == PipelineStatus.FAILED:
        try:
            workspace_retry_plan(state)
            retry_available = True
        except (RuntimeError, ValueError) as error:
            retry_unavailable_reason = str(error)

    from qc_clean.core.pipeline.pipeline_factory import create_pipeline

    terminal_statuses = {PipelineStatus.COMPLETED, PipelineStatus.SKIPPED}
    completed_phase_count = sum(
        phase.status in terminal_statuses for phase in state.phase_results
    )
    total_phase_count = len(
        create_pipeline(
            methodology=state.config.methodology.value,
            enable_human_review=False,
            enable_abductive_synthesis=False,
        ).stages
    )
    started_at = next(
        (
            phase.started_at
            for phase in state.phase_results
            if phase.started_at is not None
        ),
        state.created_at,
    )
    progress_timestamps = [state.created_at]
    for phase in state.phase_results:
        if phase.started_at:
            progress_timestamps.append(phase.started_at)
        if phase.completed_at:
            progress_timestamps.append(phase.completed_at)
    last_progress_at = max(progress_timestamps, key=datetime.fromisoformat)
    elapsed_end = (
        datetime.fromisoformat(last_progress_at)
        if state.pipeline_status in {PipelineStatus.COMPLETED, PipelineStatus.FAILED}
        else datetime.now()
    )
    elapsed_seconds = max(
        0, int((elapsed_end - datetime.fromisoformat(started_at)).total_seconds())
    )

    return WorkspaceProjectRead(
        project_id=state.id,
        name=state.name,
        methodology=state.config.methodology.value,
        pipeline_status=state.pipeline_status.value,
        current_phase=state.current_phase,
        document_count=state.corpus.num_documents,
        total_characters=sum(len(document.content) for document in state.corpus.documents),
        code_count=len(state.codebook.codes),
        application_count=len(state.code_applications),
        claim_count=len(state.claims),
        phases=[
            WorkspacePhaseRead(
                phase=phase.phase_name,
                status=phase.status.value,
                error_message=phase.error_message,
            )
            for phase in state.phase_results
        ],
        completed_phase_count=completed_phase_count,
        total_phase_count=total_phase_count,
        elapsed_seconds=elapsed_seconds,
        started_at=started_at,
        last_progress_at=last_progress_at,
        retry_available=retry_available,
        retry_unavailable_reason=retry_unavailable_reason,
        updated_at=state.updated_at,
    )
