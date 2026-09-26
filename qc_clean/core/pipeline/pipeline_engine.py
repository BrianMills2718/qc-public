"""
Pipeline engine: composable stage-based analysis pipeline.

Replaces the monolithic _process_analysis with an orchestrator that runs
stages sequentially, pauses at human-review checkpoints, and saves state
after each stage.
"""

from __future__ import annotations

import json
import logging
import uuid
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Annotated, Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_client import ObservabilityContentPolicy, OpenRouterRoutePolicyV1
from qc_clean.schemas.domain import (
    AnalysisPhaseResult,
    FrozenAnalyticGoal,
    Methodology,
    PipelineStatus,
    ProjectState,
)

logger = logging.getLogger(__name__)
DEFAULT_EXECUTION_MODEL = "openrouter/deepseek/deepseek-v4-flash"

_RESUME_CONTEXT_KEY = "pipeline_resume_context"
_RESUME_FIELDS = ("phase1_json", "phase2_json", "phase3_json")


class SynthesisEntailmentVerifierConfig(BaseModel):
    """Explicit, default-disabled configuration for semantic synthesis review."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = False
    model_name: Optional[str] = None
    model_justification: Optional[str] = None
    max_budget: Optional[float] = Field(default=None, gt=0)
    max_output_tokens: Optional[int] = Field(default=None, ge=1)
    timeout_seconds: int = Field(default=180, ge=1)

    @model_validator(mode="after")
    def validate_enabled_contract(self):
        active_values = {
            "model_name": self.model_name,
            "model_justification": self.model_justification,
            "max_budget": self.max_budget,
            "max_output_tokens": self.max_output_tokens,
        }
        if self.enabled:
            missing = [
                name
                for name, value in active_values.items()
                if value is None or (isinstance(value, str) and not value.strip())
            ]
            if missing:
                raise ValueError(
                    "Enabled synthesis entailment verification requires "
                    + ", ".join(missing)
                )
        elif any(value is not None for value in active_values.values()):
            raise ValueError(
                "Disabled synthesis entailment verification cannot carry "
                "verifier-only settings"
            )
        return self


def persist_pipeline_context(state: ProjectState, ctx: "PipelineContext", *fields: str) -> None:
    """Persist validated derived-stage JSON for an opt-in failed-run resume."""
    stored = state.config.extra.setdefault(_RESUME_CONTEXT_KEY, {})
    if not isinstance(stored, dict):
        raise RuntimeError("Persisted pipeline resume context is invalid")
    for field in fields:
        if field not in _RESUME_FIELDS:
            raise ValueError(f"Unsupported pipeline resume field: {field}")
        value = getattr(ctx, field)
        if not isinstance(value, str) or not value:
            raise RuntimeError(f"Cannot persist missing pipeline resume field: {field}")
        stored[field] = value


def load_pipeline_context(state: ProjectState, *fields: str) -> dict[str, str]:
    """Load only requested persisted context fields, failing closed on drift."""
    stored = state.config.extra.get(_RESUME_CONTEXT_KEY, {})
    if not isinstance(stored, dict):
        raise RuntimeError("Persisted pipeline resume context is invalid")
    result: dict[str, str] = {}
    for field in fields:
        if field not in _RESUME_FIELDS:
            raise ValueError(f"Unsupported pipeline resume field: {field}")
        value = stored.get(field)
        if not isinstance(value, str) or not value:
            raise RuntimeError(
                f"Failed-run resume requires persisted {field}; rerun from an earlier stage."
            )
        result[field] = value
    return result


class PipelineContext(BaseModel):
    """Typed configuration for pipeline execution.

    Input fields are set by the caller. Inter-stage fields are populated
    by upstream stages and consumed by downstream stages.

    ``model_config`` uses ``extra="forbid"`` so that constructing with a
    misspelled field name raises immediately.
    """

    model_config = ConfigDict(extra="forbid")

    # --- Input fields (set by caller) ---
    model_name: str = DEFAULT_EXECUTION_MODEL
    model_justification: Optional[str] = Field(
        default=None,
        description="Required shared-client reason when model_name is not the default.",
    )
    reasoning_effort: Literal["none", "low", "medium", "high"] = Field(
        default="none",
        description="Explicit reasoning effort for model routes that require it.",
    )
    budget_reservation: float = Field(
        default=0.0, ge=0.0,
        description="Conservative per-call spend reserved before provider dispatch.",
    )
    disconfirmation_model_name: Optional[str] = Field(
        default=None,
        description="Optional model override for negative-case disconfirmation interpretation. "
        "Falls back to model_name when unset.",
    )
    disconfirmation_model_justification: Optional[str] = Field(
        default=None,
        description=(
            "Required shared-client reason when disconfirmation_model_name "
            "selects a non-default model."
        ),
    )
    interviews: List[Dict[str, Any]] = Field(default_factory=list)
    exhaustive_coding: bool = Field(
        default=False,
        description="Thematic coding: if True, discover a frozen codebook and "
        "render a decision on EVERY segment (coded / no_code) through bounded, "
        "checkpointed, fail-closed application batches. Opt-in; default keeps "
        "the cheaper example-quote behavior.",
    )
    exhaustive_checkpoint_file: Optional[str] = Field(
        default=None,
        description=(
            "Internal checkpoint path for two-pass exhaustive thematic coding. "
            "The trusted CLI confines this beneath the selected project store."
        ),
    )
    narrow_evidence_coding: bool = Field(
        default=False,
        description=(
            "After exhaustive decisions freeze, select exact supporting subspans "
            "for each positive code application. Opt-in and invalid without "
            "exhaustive_coding."
        ),
    )
    narrow_evidence_checkpoint_file: Optional[str] = Field(
        default=None,
        description=(
            "Internal checkpoint path for opt-in narrow evidence selection. "
            "The trusted CLI confines this beneath the selected project store."
        ),
    )
    narrow_evidence_max_concurrency: int = Field(
        default=1,
        ge=1,
        le=5,
        description="Maximum independent narrow-evidence batches to run at once.",
    )
    exhaustive_allow_model_switch_for_testing: bool = Field(
        default=False,
        description=(
            "Testing-only escape hatch: permit exhaustive application batches to "
            "resume from a checkpoint created with a different model. The "
            "original discovery model and every application model remain recorded."
        ),
    )
    thematic_discovery_strategy: Literal[
        "whole_corpus", "partitioned_qca_consolidation"
    ] = Field(
        default="whole_corpus",
        description=(
            "Discovery topology for exhaustive thematic/QCA coding. The partitioned "
            "strategy covers every whole document in bounded groups and consolidates "
            "candidate taxonomies semantically before application."
        ),
    )
    thematic_discovery_max_chars: int = Field(
        default=80_000,
        ge=1,
        description="Maximum source characters in one partitioned discovery group.",
    )
    thematic_discovery_max_concurrency: int = Field(
        default=3,
        ge=1,
        le=5,
        description=(
            "Maximum independent partitioned discovery groups to analyze at once. "
            "Semantic consolidation remains sequential."
        ),
    )
    thematic_application_batch_size: int = Field(
        default=24,
        ge=1,
        description=(
            "Maximum primary coding units in one exhaustive thematic application "
            "request. Recorded in the frozen coverage checkpoint."
        ),
    )
    thematic_application_max_concurrency: int = Field(
        default=3,
        ge=1,
        le=5,
        description=(
            "Maximum independent frozen-codebook application requests to run "
            "at once. Discovery, comparison, codebook evolution, evidence "
            "selection, and synthesis remain sequential."
        ),
    )
    thematic_application_semantic_repairs: int = Field(
        default=0,
        ge=0,
        le=1,
        description=(
            "Explicit complete-response repair calls allowed per exhaustive thematic "
            "application batch after semantic contract validation fails."
        ),
    )
    thematic_discovery_max_structural_repairs: int = Field(
        default=0,
        ge=0,
        le=1,
        description="Explicit semantic structural-repair calls allowed per discovery output.",
    )
    perspective_max_concurrency: int = Field(default=1, ge=1, le=5)
    irr_prompt_suffix: str = ""
    task_prefix: str = Field(
        default="qualitative_coding",
        description="Observability task namespace for LLM calls.",
    )
    trace_id: str = Field(
        default_factory=lambda: f"qualitative_coding/{uuid.uuid4().hex[:12]}",
        description="Trace ID shared across LLM calls for one pipeline run.",
    )
    frozen_analytic_goal: Optional[FrozenAnalyticGoal] = Field(
        default=None,
        description="Run-owned analytic-goal snapshot, bound by AnalysisPipeline.",
    )
    max_budget: float = Field(
        default=5.0,
        description="Maximum allowed LLM spend in dollars for this pipeline trace.",
    )
    llm_timeout_seconds: Optional[int] = Field(
        default=None,
        ge=0,
        description=(
            "Optional per-attempt LLM timeout. Unset preserves the shared-client "
            "default; zero explicitly disables its request deadline."
        ),
    )
    llm_stage_timeout_seconds: Dict[str, Annotated[int, Field(ge=0)]] = Field(
        default_factory=dict,
        description=(
            "Optional per-stage LLM timeout overrides. A stage-specific value "
            "takes precedence over llm_timeout_seconds."
        ),
    )
    downstream_corpus_mode: Literal["full_corpus", "grounded_evidence_digest"] = (
        "full_corpus"
    )
    downstream_evidence_max_chars: int = Field(default=160_000, ge=1_000)
    llm_max_retries: Optional[int] = Field(
        default=None,
        ge=0,
        description=(
            "Optional retry count for each LLM call. Unset preserves the QC "
            "handler default; zero permits exactly one attempt."
        ),
    )
    llm_max_output_tokens: Optional[int] = Field(
        default=None,
        ge=1,
        description=(
            "Optional maximum output tokens for each LLM call. Unset preserves "
            "the shared-client/provider default."
        ),
    )
    llm_stage_max_output_tokens: Dict[str, Annotated[int, Field(ge=1)]] = Field(
        default_factory=dict,
        description=(
            "Optional per-stage output-token overrides. A stage-specific value "
            "takes precedence over llm_max_output_tokens."
        ),
    )
    require_native_json_schema: bool = Field(
        default=False,
        description=(
            "Fail structured calls rather than fall back from native JSON schema. "
            "Disabled preserves the current client policy."
        ),
    )
    openrouter_route_policy: Optional[OpenRouterRoutePolicyV1] = Field(
        default=None,
        description=(
            "Optional typed OpenRouter routing constraints forwarded to every "
            "pipeline LLM call."
        ),
    )
    observability_content_policy: Optional[ObservabilityContentPolicy] = Field(
        default=None,
        description=(
            "Optional durable call-content policy forwarded to every pipeline "
            "LLM call. Unset preserves full diagnostics."
        ),
    )
    synthesis_entailment_verifier: SynthesisEntailmentVerifierConfig = Field(
        default_factory=SynthesisEntailmentVerifierConfig,
        description=(
            "Opt-in separately configured semantic verifier for synthesis "
            "candidates. Disabled preserves the current synthesis path."
        ),
    )
    prompt_overrides: Dict[str, str] = Field(
        default_factory=dict,
        description="Stage-name -> prompt text. Overrides the default prompt for that stage.",
    )
    disconfirmation_max_targets: int = Field(
        default=50,
        description="Maximum live claim-ledger targets shown to retrieval-first disconfirmation.",
    )
    disconfirmation_candidates_per_claim: int = Field(
        default=5,
        description="Maximum retrieved source passages per claim target for disconfirmation.",
    )
    disconfirmation_retrieval_mode: str = Field(
        default="lexical_bm25",
        description=(
            "Disconfirmation retrieval mode. 'lexical_bm25' keeps deterministic "
            "BM25/query-expansion retrieval; 'embedding_hybrid' adds embedding "
            "cosine similarity and requires disconfirmation_embedding_model."
        ),
    )
    disconfirmation_bm25_k1: float = Field(
        default=1.2,
        gt=0,
        description="BM25 k1 term-frequency saturation parameter for disconfirmation retrieval.",
    )
    disconfirmation_bm25_b: float = Field(
        default=0.75,
        ge=0,
        le=1,
        description="BM25 b length-normalization parameter for disconfirmation retrieval.",
    )
    disconfirmation_contrary_cue_weight: float = Field(
        default=1.25,
        ge=0,
        description="Score boost per contradiction/exception cue in disconfirmation retrieval.",
    )
    disconfirmation_query_expansions: Dict[str, List[str]] = Field(
        default_factory=dict,
        description=(
            "Optional trigger term -> expansion terms for disconfirmation retrieval. "
            "When empty, the retriever uses its deterministic default expansions."
        ),
    )
    disconfirmation_expanded_term_weight: float = Field(
        default=0.5,
        ge=0,
        description=(
            "BM25 weight multiplier for query-expansion term matches in "
            "disconfirmation retrieval; 0 disables expansion matches."
        ),
    )
    disconfirmation_embedding_model: Optional[str] = Field(
        default=None,
        description=(
            "Embedding model for opt-in embedding_hybrid disconfirmation retrieval. "
            "Unset is valid for lexical_bm25 and fails loudly for embedding_hybrid."
        ),
    )
    disconfirmation_embedding_dimensions: Optional[int] = Field(
        default=None,
        gt=0,
        description="Optional embedding vector dimensions when the configured provider supports it.",
    )
    disconfirmation_semantic_weight: float = Field(
        default=1.0,
        ge=0,
        description="Weight multiplier applied to embedding cosine similarity in hybrid retrieval.",
    )
    disconfirmation_min_semantic_similarity: float = Field(
        default=0.0,
        ge=-1.0,
        le=1.0,
        description=(
            "Minimum cosine similarity for semantic-only candidates in "
            "embedding_hybrid disconfirmation retrieval."
        ),
    )

    # --- Inter-stage: thematic pipeline ---
    phase1_json: Optional[str] = None
    phase2_json: Optional[str] = None
    phase3_json: Optional[str] = None

    # --- Inter-stage: GT pipeline ---
    gt_open_codes: Optional[List[Any]] = None
    gt_open_codes_text: Optional[str] = None
    gt_axial_relationships: Optional[List[Any]] = None
    gt_axial_text: Optional[str] = None
    gt_core_categories: Optional[List[Any]] = None
    gt_core_text: Optional[str] = None

    def require(self, field: str, stage_name: str) -> str:
        """Get a required field value, raising if the upstream stage didn't populate it.

        This prevents downstream stages from silently running with empty data
        when an upstream stage was skipped or failed.
        """
        value = getattr(self, field, None)
        if not value:
            raise RuntimeError(
                f"Stage '{stage_name}' requires '{field}' but it is missing. "
                f"The upstream stage that produces this value may have been skipped or failed."
            )
        return value

    def llm_call_options(self, stage_name: str) -> Dict[str, Any]:
        """Build shared llm_client observability kwargs for a pipeline stage."""
        options = {
            "task": f"{self.task_prefix}.{stage_name}",
            "trace_id": self.trace_id,
            "max_budget": self.max_budget,
            "budget_reservation": self.budget_reservation,
            "reasoning_effort": self.reasoning_effort,
        }
        timeout_seconds = self.llm_stage_timeout_seconds.get(
            stage_name, self.llm_timeout_seconds
        )
        if timeout_seconds is not None:
            options["timeout"] = timeout_seconds
        if self.llm_max_retries is not None:
            options["num_retries"] = self.llm_max_retries
        max_output_tokens = self.llm_stage_max_output_tokens.get(
            stage_name, self.llm_max_output_tokens
        )
        if max_output_tokens is not None:
            options["max_tokens"] = max_output_tokens
        if self.require_native_json_schema:
            options["require_native_json_schema"] = True
        if self.openrouter_route_policy is not None:
            options["openrouter_route_policy"] = self.openrouter_route_policy
        if self.observability_content_policy is not None:
            options["observability_content_policy"] = (
                self.observability_content_policy
            )
        return options

    def downstream_corpus_text(
        self,
        state: ProjectState,
        *,
        label_prefix: str = "Interview",
        document_ids: set[str] | None = None,
    ) -> str:
        """Render full source text or a bounded digest of exact coded evidence."""
        from qc_clean.core.prompting import (
            format_untrusted_data_block,
            format_untrusted_documents,
        )

        selected_documents = [
            document
            for document in state.corpus.documents
            if document_ids is None or document.id in document_ids
        ]
        if self.downstream_corpus_mode == "full_corpus":
            return format_untrusted_documents(
                selected_documents, label_prefix=label_prefix
            )
        selected_applications = [
            application
            for application in state.code_applications
            if document_ids is None or application.doc_id in document_ids
        ]
        if not selected_applications:
            raise RuntimeError(
                "Grounded downstream corpus mode requires completed code applications"
            )

        code_names = {code.id: code.name for code in state.codebook.codes}
        applications_by_doc: dict[str, list[Any]] = {
            document.id: [] for document in selected_documents
        }
        for application in selected_applications:
            if application.doc_id in applications_by_doc:
                applications_by_doc[application.doc_id].append(application)
        for applications in applications_by_doc.values():
            applications.sort(
                key=lambda item: (
                    item.start_char if item.start_char is not None else -1,
                    item.end_char if item.end_char is not None else -1,
                    item.code_id,
                    item.id,
                )
            )
            by_code: dict[str, list[Any]] = {}
            for application in applications:
                by_code.setdefault(application.code_id, []).append(application)
            applications[:] = [
                application
                for position in range(max(map(len, by_code.values()), default=0))
                for code_id in sorted(by_code)
                if position < len(by_code[code_id])
                for application in (by_code[code_id][position],)
            ]

        lines = [
            "Grounded evidence digest derived from completed thematic coding.",
            "Every evidence row is an exact source quote with document, speaker, code, and offsets.",
        ]
        for index, document in enumerate(selected_documents, start=1):
            speakers = ", ".join(document.detected_speakers) or "unknown"
            lines.append(
                f"DOCUMENT {index}: {document.name} | document_id={document.id} | "
                f"detected_speakers={speakers}"
            )

        cursors = {document.id: 0 for document in selected_documents}
        while True:
            added = False
            for document in selected_documents:
                applications = applications_by_doc[document.id]
                cursor = cursors[document.id]
                if cursor >= len(applications):
                    continue
                application = applications[cursor]
                cursors[document.id] += 1
                row = (
                    f"EVIDENCE document_id={document.id} "
                    f"code_id={application.code_id} "
                    f"code_name={json.dumps(code_names.get(application.code_id, 'unknown'))} "
                    f"speaker={json.dumps(application.speaker or 'unknown')} "
                    f"offsets={application.start_char}:{application.end_char} "
                    f"exact_quote={json.dumps(application.quote_text, ensure_ascii=False)}"
                )
                candidate_length = sum(len(line) + 1 for line in lines) + len(row)
                if candidate_length <= self.downstream_evidence_max_chars:
                    lines.append(row)
                    added = True
            if not added:
                break
        evidence_rows = sum(line.startswith("EVIDENCE ") for line in lines)
        if evidence_rows == 0:
            raise RuntimeError("Grounded downstream corpus digest contains no evidence rows")
        lines.insert(
            2,
            f"Included {evidence_rows} of {len(selected_applications)} exact evidence applications.",
        )
        logger.info(
            "Built grounded downstream evidence digest: included=%d total=%d "
            "payload_chars=%d max_chars=%d",
            evidence_rows,
            len(selected_applications),
            sum(len(line) + 1 for line in lines),
            self.downstream_evidence_max_chars,
        )
        return format_untrusted_data_block("Grounded thematic evidence digest", "\n".join(lines))

    def apply_analytic_goal(self, prompt: str) -> str:
        """Prefix the exact frozen goal without changing legacy goal-free prompts."""
        if self.frozen_analytic_goal is None:
            return prompt
        from qc_clean.core.analytic_goal import analytic_goal_prompt_block

        return analytic_goal_prompt_block(self.frozen_analytic_goal) + "\n\n" + prompt

    def synthesis_entailment_call_options(self) -> Dict[str, Any]:
        """Return the dedicated, zero-retry verifier call contract."""
        config = self.synthesis_entailment_verifier
        if not config.enabled:
            raise RuntimeError("Synthesis entailment verification is disabled")
        assert config.max_budget is not None
        assert config.max_output_tokens is not None
        if config.max_budget > self.max_budget:
            raise ValueError(
                "Synthesis entailment verifier budget cannot exceed the "
                "pipeline per-call budget"
            )
        options = {
            "task": f"{self.task_prefix}.synthesis_entailment",
            "trace_id": self.trace_id,
            "max_budget": config.max_budget,
            "timeout": config.timeout_seconds,
            "max_tokens": config.max_output_tokens,
            "num_retries": 0,
        }
        if self.require_native_json_schema:
            options["require_native_json_schema"] = True
        if self.openrouter_route_policy is not None:
            options["openrouter_route_policy"] = self.openrouter_route_policy
        if self.observability_content_policy is not None:
            options["observability_content_policy"] = (
                self.observability_content_policy
            )
        return options


class PipelineStage(ABC):
    """Abstract base class for a single analysis stage."""

    @abstractmethod
    def name(self) -> str:
        """Human-readable stage name (used as phase key)."""
        ...

    @abstractmethod
    async def execute(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        """
        Run this stage, mutating and returning *state*.

        Implementations should update ``state`` in-place (add codes, entities,
        etc.) and return the same object.
        """
        ...

    def can_execute(self, state: ProjectState) -> bool:
        """Return True if preconditions for this stage are met."""
        return True

    def requires_human_review(self) -> bool:
        """Return True if pipeline should pause after this stage."""
        return False


class AnalysisPipeline:
    """
    Orchestrator that runs a sequence of PipelineStage objects.

    * Runs stages sequentially.
    * Records an AnalysisPhaseResult for each stage.
    * Pauses when a stage declares ``requires_human_review()``.
    * Calls an optional ``on_stage_complete`` callback after each stage
      (useful for persistence / progress reporting).
    """

    def __init__(
        self,
        stages: List[PipelineStage],
        on_stage_complete=None,
        on_stage_started=None,
    ):
        self.stages = stages
        self.on_stage_complete = on_stage_complete  # async callable(state)
        self.on_stage_started = on_stage_started  # async callable(state)

    async def run(
        self,
        state: ProjectState,
        ctx: PipelineContext | Dict[str, Any],
        resume_from: Optional[str] = None,
    ) -> ProjectState:
        """
        Execute the pipeline.

        Parameters
        ----------
        state : ProjectState
            The project being analyzed.
        config : dict
            Runtime configuration (model name, etc.).
        resume_from : str, optional
            If set, skip stages up to and including this one
            (used to resume after a human-review pause).

        Returns the (mutated) ProjectState.
        """
        if not isinstance(ctx, PipelineContext):
            ctx = PipelineContext.model_validate(ctx)
        self._bind_analytic_goal(state, ctx, resume_from=resume_from)
        state.pipeline_status = PipelineStatus.RUNNING
        skipping = resume_from is not None

        # Validate resume_from matches a known stage
        if resume_from is not None:
            known_stages = {s.name() for s in self.stages}
            if resume_from not in known_stages:
                raise ValueError(
                    f"Invalid resume_from '{resume_from}'. "
                    f"Known stages: {', '.join(sorted(known_stages))}"
                )

        for stage in self.stages:
            # Handle resume: skip stages already completed
            if skipping:
                if stage.name() == resume_from:
                    skipping = False
                logger.info("Skipping already-completed stage: %s", stage.name())
                continue

            # Check preconditions
            if not stage.can_execute(state):
                logger.info("Skipping stage %s (preconditions not met)", stage.name())
                phase_result = AnalysisPhaseResult(
                    phase_name=stage.name(),
                    status=PipelineStatus.SKIPPED,
                )
                state.add_phase_result(phase_result)
                continue

            # Execute
            state.current_phase = stage.name()
            phase_result = AnalysisPhaseResult(
                phase_name=stage.name(),
                status=PipelineStatus.RUNNING,
                started_at=datetime.now().isoformat(),
            )
            state.add_phase_result(phase_result)
            logger.info("Starting stage: %s", stage.name())
            if self.on_stage_started:
                await self.on_stage_started(state)

            try:
                state = await stage.execute(state, ctx)
                phase_result.status = PipelineStatus.COMPLETED
                phase_result.completed_at = datetime.now().isoformat()
                state.add_phase_result(phase_result)
                logger.info("Completed stage: %s", stage.name())
            except Exception as exc:
                phase_result.status = PipelineStatus.FAILED
                metadata_only = (
                    ctx.observability_content_policy is not None
                    and ctx.observability_content_policy.mode == "metadata_only"
                )
                phase_result.error_message = (
                    type(exc).__name__ if metadata_only else str(exc)
                )
                phase_result.completed_at = datetime.now().isoformat()
                state.add_phase_result(phase_result)
                state.pipeline_status = PipelineStatus.FAILED
                if metadata_only:
                    logger.error(
                        "Stage %s failed: error_type=%s "
                        "(docs=%d, codes=%d, applications=%d)",
                        stage.name(),
                        type(exc).__name__,
                        state.corpus.num_documents,
                        len(state.codebook.codes),
                        len(state.code_applications),
                    )
                else:
                    logger.error(
                        "Stage %s failed: %s "
                        "(docs=%d, codes=%d, applications=%d)",
                        stage.name(),
                        exc,
                        state.corpus.num_documents,
                        len(state.codebook.codes),
                        len(state.code_applications),
                    )
                if self.on_stage_complete:
                    try:
                        await self.on_stage_complete(state)
                    except Exception:
                        logger.exception(
                            "Could not persist failed state for stage %s",
                            stage.name(),
                        )
                raise

            # Post-stage callback (e.g. save state)
            if self.on_stage_complete:
                await self.on_stage_complete(state)

            # Pause for human review if required
            if stage.requires_human_review():
                state.pipeline_status = PipelineStatus.PAUSED_FOR_REVIEW
                state.current_phase = stage.name()
                logger.info("Paused for human review after stage: %s", stage.name())
                return state

        # All stages complete
        state.pipeline_status = PipelineStatus.COMPLETED
        state.current_phase = None
        state.touch()
        return state

    @staticmethod
    def _bind_analytic_goal(
        state: ProjectState,
        ctx: PipelineContext,
        *,
        resume_from: Optional[str],
    ) -> None:
        """Freeze a new goal or fail closed when a resumed run's goal drifted."""
        from qc_clean.core.analytic_goal import analytic_goal_sha256, freeze_analytic_goal

        active = state.config.analytic_goal
        if active is not None:
            allowed_profiles = (
                {"grounded_theory_inspired"}
                if state.config.methodology == Methodology.GROUNDED_THEORY
                else {"thematic_framework", "qualitative_content_analysis"}
            )
            if active.analytic_profile not in allowed_profiles:
                raise ValueError(
                    "Analytic goal profile does not match project methodology: "
                    f"expected one of {sorted(allowed_profiles)}, "
                    f"got {active.analytic_profile}"
                )
        if resume_from is None:
            if active is None:
                state.last_run_analytic_goal = None
                ctx.frozen_analytic_goal = None
            else:
                receipt = freeze_analytic_goal(active, trace_id=ctx.trace_id)
                state.last_run_analytic_goal = receipt
                ctx.frozen_analytic_goal = receipt.model_copy(deep=True)
            return

        receipt = state.last_run_analytic_goal
        if receipt is None and active is None:
            ctx.frozen_analytic_goal = None
            return
        if receipt is None or active is None:
            raise RuntimeError(
                "Cannot resume pipeline: active analytic goal and frozen run goal differ"
            )
        if analytic_goal_sha256(active) != receipt.goal_sha256:
            raise RuntimeError(
                "Cannot resume pipeline: active analytic goal changed after the run started"
            )
        ctx.trace_id = receipt.trace_id
        ctx.frozen_analytic_goal = receipt.model_copy(deep=True)
