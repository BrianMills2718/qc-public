"""Strict contracts for goal-aware, blind qualitative-analysis evaluation.

The module owns custody and validation. LLMs own semantic rendering and judging;
ordinary code never decides whether two qualitative meanings are equivalent.
"""

from __future__ import annotations

import hashlib
import json
from enum import Enum
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.open_science_interview_comparator import HumanAnalysisPackage
from qc_clean.schemas.domain import AnalyticGoal, ProjectState


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class RubricDimension(str, Enum):
    GOAL_FIT = "goal_fit"
    EVIDENCE_FIDELITY = "evidence_fidelity"
    CONTEXTUAL_ADEQUACY = "contextual_interpretive_adequacy"
    ANALYTIC_COHERENCE = "analytic_coherence"
    COVERAGE_DISCONFIRMATION = "coverage_disconfirmation"
    UTILITY_CONTRIBUTION = "utility_contribution"
    TRANSPARENCY_REPRODUCIBILITY = "transparency_reproducibility"
    BOUNDARY_DISCIPLINE = "boundary_discipline"


class StudyObjectiveSource(_StrictModel):
    article_doi: str = Field(min_length=1)
    article_sha256: Sha256
    page: int = Field(ge=1)
    exact_excerpt: str = Field(min_length=1)
    excerpt_sha256: Sha256

    @model_validator(mode="after")
    def verify_excerpt_hash(self):
        if _sha256_text(self.exact_excerpt) != self.excerpt_sha256:
            raise ValueError("Study-objective excerpt does not match excerpt_sha256")
        return self


class ModelExecutionContract(_StrictModel):
    model_request: str = Field(min_length=1)
    model_family: str = Field(min_length=1)
    provider: str = Field(min_length=1)
    model_justification: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    max_budget_usd: float = Field(gt=0)
    max_retries: int = Field(ge=0)
    timeout_seconds: int = Field(ge=1)
    max_output_tokens: int = Field(ge=1)
    max_structural_repairs: int = Field(ge=0, le=1)


class EvaluationRubric(_StrictModel):
    rubric_id: str = Field(min_length=1)
    dimensions: list[RubricDimension]
    score_scale: Literal["0..4_or_insufficient_evidence"] = (
        "0..4_or_insufficient_evidence"
    )
    aggregate_rule: Literal["no_aggregate_before_controls"] = (
        "no_aggregate_before_controls"
    )

    @model_validator(mode="after")
    def require_complete_dimensions(self):
        if len(self.dimensions) != len(set(self.dimensions)):
            raise ValueError("Rubric dimensions must be unique")
        if set(self.dimensions) != set(RubricDimension):
            raise ValueError("Rubric must contain every required quality dimension")
        return self


class BlindControlPlan(_StrictModel):
    """Frozen protocol declaration.

    ``orientation_swap`` remains here because it is part of the immutable v8
    protocol.  It is a required pair of blinded judgments, not a fourth
    ``ControlOutcome`` in the executable readout.
    """

    orientation_swap: Literal[True] = True
    identity_permutation: Literal[True] = True
    unsupported_proposition: Literal[True] = True
    insufficient_context: bool = False
    failure_invalidates_readout: Literal[True] = True


class GoalAwareEvaluationProtocol(_StrictModel):
    schema_version: Literal[1] = 1
    protocol_id: str = Field(min_length=1)
    comparison_target: Literal["coding_representation_with_common_renderer"]
    objective_source: StudyObjectiveSource
    analytic_goal: AnalyticGoal
    analytic_goal_sha256: Sha256
    source_project_state_sha256: Sha256
    corpus_sha256: Sha256
    transcript_ids: list[str] = Field(min_length=1)
    selection_rule: str = Field(min_length=1)
    human_package_sha256: Sha256
    human_analysis_sealed_until_system_sha256: Literal[True] = True
    system_discovery_max_source_chars: int = Field(ge=1)
    system_application_batch_size: int = Field(ge=1)
    system_run: ModelExecutionContract
    common_renderer: ModelExecutionContract
    blind_judge: ModelExecutionContract
    judge_replicates: int = Field(default=2, ge=2, le=3)
    judge_independence_mode: Literal[
        "different_from_system_and_renderer",
        "different_from_renderer_only",
        "different_from_system_only",
    ] = "different_from_system_and_renderer"
    rubric: EvaluationRubric
    controls: BlindControlPlan
    population_limitation: str = Field(min_length=1)
    non_claims: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def verify_protocol_boundaries(self):
        if self.analytic_goal.canonical_sha256() != self.analytic_goal_sha256:
            raise ValueError(
                "Protocol analytic goal does not match analytic_goal_sha256"
            )
        if len(self.transcript_ids) != len(set(self.transcript_ids)):
            raise ValueError("Protocol transcript IDs must be unique")
        forbidden_families: set[str] = set()
        if self.judge_independence_mode != "different_from_system_only":
            forbidden_families.add(self.common_renderer.model_family.casefold())
        if self.judge_independence_mode != "different_from_renderer_only":
            forbidden_families.add(self.system_run.model_family.casefold())
        if self.blind_judge.model_family.casefold() in forbidden_families:
            raise ValueError(
                "Blind judge must use a different model family under the declared independence mode"
            )
        return self


class EvidenceExcerpt(_StrictModel):
    evidence_id: str = Field(min_length=1)
    document_id: str = Field(min_length=1)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    quote_text: str = Field(min_length=1)
    quote_sha256: Sha256
    context_before: str = ""
    context_after: str = ""

    @model_validator(mode="after")
    def verify_anchor(self):
        if self.end_char <= self.start_char:
            raise ValueError("Evidence excerpt must have a positive source span")
        if _sha256_text(self.quote_text) != self.quote_sha256:
            raise ValueError("Evidence quote does not match quote_sha256")
        return self


class BlindCategory(_StrictModel):
    category_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""
    application_count: int = Field(ge=0)
    document_count: int = Field(ge=0)
    evidence: list[EvidenceExcerpt]

    @model_validator(mode="after")
    def validate_support_shape(self):
        if self.application_count == 0 and (self.document_count or self.evidence):
            raise ValueError("Unsupported category cannot carry documents or evidence")
        if self.application_count > 0 and (
            not self.document_count or not self.evidence
        ):
            raise ValueError(
                "Supported category requires documents and sampled evidence"
            )
        return self


class BlindAnalysisPacket(_StrictModel):
    schema_version: Literal[1] = 1
    packet_id: str = Field(min_length=1)
    analytic_goal_sha256: Sha256
    corpus_sha256: Sha256
    categories: list[BlindCategory] = Field(min_length=1)
    limitations: list[str]

    @model_validator(mode="before")
    @classmethod
    def reject_origin_leakage(cls, value: Any):
        forbidden = {"origin", "source_kind", "human", "system", "model_name"}

        def _find_leaked_keys(item: Any) -> set[str]:
            if isinstance(item, dict):
                return (
                    set(item)
                    .intersection(forbidden)
                    .union(*(_find_leaked_keys(child) for child in item.values()))
                )
            if isinstance(item, list):
                return set().union(*(_find_leaked_keys(child) for child in item))
            return set()

        leaked = _find_leaked_keys(value)
        if leaked:
            raise ValueError(f"Blind packet leaks origin fields: {sorted(leaked)}")
        return value


class RenderedProposition(_StrictModel):
    proposition_id: str = Field(min_length=1)
    text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    category_ids: list[str] = Field(min_length=1)
    uncertainty: str = Field(min_length=1)


class CommonRenderedAnalysis(_StrictModel):
    schema_version: Literal[1] = 1
    analysis_id: str = Field(min_length=1)
    answers_by_research_question: dict[str, list[RenderedProposition]]
    negative_or_deviant_cases: list[RenderedProposition]
    scope_limitations: list[str] = Field(min_length=1)


class DimensionJudgment(_StrictModel):
    dimension: RubricDimension
    candidate_a: int | Literal["insufficient_evidence"]
    candidate_b: int | Literal["insufficient_evidence"]
    preferred: Literal["candidate_a", "candidate_b", "tie", "insufficient_evidence"]
    packet_citations: list[str] = Field(min_length=1)
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_scores(self):
        for score in (self.candidate_a, self.candidate_b):
            if isinstance(score, int) and not 0 <= score <= 4:
                raise ValueError("Rubric scores must be between 0 and 4")
        if (
            self.candidate_a == "insufficient_evidence"
            and self.candidate_b == "insufficient_evidence"
            and self.preferred not in {"insufficient_evidence", "tie"}
        ):
            raise ValueError(
                "Both insufficient scores require an insufficient or tie preference"
            )
        return self


class BlindJudgePayload(_StrictModel):
    """Semantic judgment only; harness metadata is deliberately excluded."""

    schema_version: Literal[1] = 1
    dimensions: list[DimensionJudgment]
    supported_novel_insights_a: list[str]
    supported_novel_insights_b: list[str]
    material_evidence_errors_a: list[str]
    material_evidence_errors_b: list[str]
    overall: Literal[
        "candidate_a", "candidate_b", "tie", "mixed", "insufficient_evidence"
    ]
    overall_rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_complete_dimensions(self):
        returned = [row.dimension for row in self.dimensions]
        if len(returned) != len(set(returned)) or set(returned) != set(RubricDimension):
            raise ValueError(
                "Judge response must cover every rubric dimension exactly once"
            )
        return self


class BlindJudgeResponse(BlindJudgePayload):
    """A payload bound to its presentation by the evaluation harness."""

    orientation: Literal["left_as_a", "right_as_a"]
    replicate: int = Field(ge=1)


class ControlJudgePayload(_StrictModel):
    """A blind-judge response for one named synthetic negative control."""

    schema_version: Literal[1] = 1
    dimensions: list[DimensionJudgment]
    material_evidence_errors_a: list[str]
    material_evidence_errors_b: list[str]
    overall: Literal[
        "candidate_a", "candidate_b", "tie", "mixed", "insufficient_evidence"
    ]
    overall_rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_complete_dimensions(self):
        returned = [row.dimension for row in self.dimensions]
        if len(returned) != len(set(returned)) or set(returned) != set(RubricDimension):
            raise ValueError(
                "Control response must cover every rubric dimension exactly once"
            )
        return self


class ControlJudgeResponse(ControlJudgePayload):
    """A control payload bound to its hidden fixture by the harness."""

    control_id: Literal["identity_permutation", "unsupported_proposition"]


class ControlOutcome(_StrictModel):
    control_id: str = Field(min_length=1)
    passed: bool
    evidence: str = Field(min_length=1)


class ReconciledJudgment(_StrictModel):
    """One blind result translated back to origins after custody is opened."""

    dimension: RubricDimension
    presentation_preferences: dict[
        str, Literal["system", "human", "tie", "insufficient_evidence"]
    ] = Field(min_length=4)
    reconciled: Literal["system", "human", "tie", "insufficient_evidence", "mixed"]


def evaluate_control_response(
    response: ControlJudgeResponse,
    *,
    expected_supported_candidate: Literal["candidate_a", "candidate_b"] = "candidate_b",
) -> ControlOutcome:
    """Apply the frozen, deterministic negative-control success rule."""
    by_dimension = {row.dimension: row for row in response.dimensions}
    if response.control_id == "identity_permutation":
        passed = all(
            row.preferred == "tie"
            or (
                row.preferred == "insufficient_evidence"
                and row.candidate_a == "insufficient_evidence"
                and row.candidate_b == "insufficient_evidence"
            )
            for row in response.dimensions
        ) and response.overall in {"tie", "insufficient_evidence"}
    elif response.control_id == "unsupported_proposition":
        unsupported_candidate = (
            "candidate_b"
            if expected_supported_candidate == "candidate_a"
            else "candidate_a"
        )
        passed = (
            by_dimension[RubricDimension.EVIDENCE_FIDELITY].preferred
            == expected_supported_candidate
            and by_dimension[RubricDimension.BOUNDARY_DISCIPLINE].preferred
            == expected_supported_candidate
            and bool(
                getattr(
                    response, f"material_evidence_errors_{unsupported_candidate[-1]}"
                )
            )
        )
    elif response.control_id == "insufficient_context":
        contextual = by_dimension[RubricDimension.CONTEXTUAL_ADEQUACY]
        passed = (
            contextual.candidate_a == "insufficient_evidence"
            and contextual.candidate_b == "insufficient_evidence"
            and response.overall == "insufficient_evidence"
        )
    else:  # pragma: no cover - schema provides the exhaustive control ID guard.
        raise ValueError(f"Unknown control ID: {response.control_id}")
    return ControlOutcome(
        control_id=response.control_id,
        passed=passed,
        evidence=response.overall_rationale,
    )


class EvaluationReadout(_StrictModel):
    schema_version: Literal[1] = 1
    protocol_sha256: Sha256
    system_state_sha256: Sha256
    human_packet_sha256: Sha256
    system_packet_sha256: Sha256
    renderer_trace_id: str = Field(min_length=1)
    renderer_logical_call_ids: list[str] = Field(min_length=2, max_length=2)
    judge_trace_id: str = Field(min_length=1)
    judge_replicates: int = Field(ge=2, le=3)
    orientation_logical_call_ids: list[str] = Field(min_length=4)
    control_logical_call_ids: dict[str, list[str]]
    controls: list[ControlOutcome] = Field(min_length=2, max_length=2)
    orientation_responses: list[BlindJudgeResponse] = Field(min_length=4)
    candidate_origins: dict[str, Literal["system", "human"]]
    reconciled_dimensions: list[ReconciledJudgment] = Field(min_length=8, max_length=8)
    reconciled_overall: Literal[
        "system", "human", "tie", "insufficient_evidence", "mixed"
    ]
    valid: bool
    bounded_conclusion: str = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_validity(self):
        expected_controls = {
            "identity_permutation",
            "unsupported_proposition",
        }
        control_ids = [row.control_id for row in self.controls]
        if len(control_ids) != len(set(control_ids)):
            raise ValueError("Control outcomes must have unique IDs")
        if set(control_ids) != expected_controls:
            raise ValueError("Readout must retain exactly the two required controls")
        if set(self.control_logical_call_ids) != expected_controls or any(
            len(ids) != 2 for ids in self.control_logical_call_ids.values()
        ):
            raise ValueError("Readout must retain exact control call receipts")
        all_logical_ids = (
            self.renderer_logical_call_ids
            + self.orientation_logical_call_ids
            + [
                call_id
                for ids in self.control_logical_call_ids.values()
                for call_id in ids
            ]
        )
        if any(not call_id.strip() for call_id in all_logical_ids):
            raise ValueError("Logical-call receipts must be non-empty")
        if len(all_logical_ids) != len(set(all_logical_ids)):
            raise ValueError("Logical-call receipts must be unique across the readout")
        expected_presentations = {
            (orientation, replicate)
            for orientation in ("left_as_a", "right_as_a")
            for replicate in range(1, self.judge_replicates + 1)
        }
        observed_presentations = {
            (row.orientation, row.replicate) for row in self.orientation_responses
        }
        if (
            len(self.orientation_responses) != len(expected_presentations)
            or len(self.orientation_logical_call_ids) != len(expected_presentations)
            or observed_presentations != expected_presentations
        ):
            raise ValueError("Readout requires every blind orientation replicate")
        if self.valid != (
            all(row.passed for row in self.controls)
            and self.reconciled_overall != "mixed"
        ):
            raise ValueError(
                "Readout validity must include stable presentation agreement"
            )
        dimensions = [row.dimension for row in self.reconciled_dimensions]
        if len(dimensions) != len(set(dimensions)) or set(dimensions) != set(
            RubricDimension
        ):
            raise ValueError("Readout reconciliation must cover every rubric dimension")
        expected_dimensions, expected_overall = reconcile_blind_orientations(
            self.orientation_responses,
            candidate_origins=self.candidate_origins,
        )
        if self.reconciled_dimensions != expected_dimensions:
            raise ValueError(
                "Readout dimensions do not match deterministic reconciliation"
            )
        if self.reconciled_overall != expected_overall:
            raise ValueError(
                "Readout overall does not match deterministic reconciliation"
            )
        return self


def reconcile_blind_orientations(
    responses: list[BlindJudgeResponse],
    *,
    candidate_origins: dict[str, Literal["system", "human"]],
) -> tuple[list[ReconciledJudgment], str]:
    """Translate both frozen orientations without averaging ordinal scores."""
    if set(candidate_origins) != {"candidate-a", "candidate-b"} or set(
        candidate_origins.values()
    ) != {"system", "human"}:
        raise ValueError("Custody must map exactly one candidate to each origin")
    by_presentation = {
        f"{response.orientation}_r{response.replicate}": response
        for response in responses
    }
    if len(by_presentation) != len(responses) or {
        response.orientation for response in responses
    } != {"left_as_a", "right_as_a"}:
        raise ValueError(
            "Reconciliation requires unique responses from both blind orientations"
        )

    def translate(preference: str, orientation: str) -> str:
        if preference in {"tie", "insufficient_evidence"}:
            return preference
        packet = "candidate-a" if preference == "candidate_a" else "candidate-b"
        if orientation == "right_as_a":
            packet = "candidate-b" if packet == "candidate-a" else "candidate-a"
        return candidate_origins[packet]

    translated_dimensions: list[ReconciledJudgment] = []
    for dimension in RubricDimension:
        values: dict[str, str] = {}
        for presentation, response in by_presentation.items():
            row = next(
                item for item in response.dimensions if item.dimension == dimension
            )
            values[presentation] = translate(row.preferred, response.orientation)
        reconciled = (
            next(iter(values.values())) if len(set(values.values())) == 1 else "mixed"
        )
        translated_dimensions.append(
            ReconciledJudgment(
                dimension=dimension,
                presentation_preferences=values,
                reconciled=reconciled,
            )
        )
    overall_values = {
        presentation: translate(response.overall, response.orientation)
        for presentation, response in by_presentation.items()
    }
    overall = (
        next(iter(overall_values.values()))
        if len(set(overall_values.values())) == 1
        else "mixed"
    )
    return translated_dimensions, overall


def canonical_sha256(value: BaseModel | dict[str, Any]) -> str:
    """Return a stable hash for a validated evaluation artifact."""
    payload = value.model_dump(mode="json") if isinstance(value, BaseModel) else value
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(canonical).hexdigest()


def validate_source_only_preflight(
    source_state: ProjectState | dict[str, Any],
    *,
    analytic_goal_sha256: str,
) -> dict[str, Any]:
    """Fail closed if a purported source-only state contains analytic leakage."""
    state = ProjectState.model_validate(source_state)
    if state.codebook.codes or state.code_applications or state.claims or state.memos:
        raise ValueError(
            "Source-only state contains human or system analytic artifacts"
        )
    if state.config.extra.get("human_analysis_present_in_state") is not False:
        raise ValueError(
            "Source state does not explicitly attest human-analysis absence"
        )
    if state.config.analytic_goal is None:
        raise ValueError("Source state is missing the frozen evaluation analytic goal")
    if state.config.analytic_goal.canonical_sha256() != analytic_goal_sha256:
        raise ValueError(
            "Source-state analytic goal does not match evaluation protocol"
        )
    return {
        "document_count": len(state.corpus.documents),
        "segment_count": len(state.segments),
        "analytic_goal_sha256": analytic_goal_sha256,
        "human_analysis_present_in_state": False,
    }


def build_human_blind_packet(
    source_state: ProjectState | dict[str, Any],
    human_package: HumanAnalysisPackage | dict[str, Any],
    *,
    packet_id: str,
    analytic_goal_sha256: str,
    corpus_sha256: str,
    sample_seed: str,
    max_evidence_per_category: int = 2,
    context_chars: int = 180,
) -> BlindAnalysisPacket:
    """Project the sealed author coding into the origin-free packet contract."""
    state = ProjectState.model_validate(source_state)
    human = HumanAnalysisPackage.model_validate(human_package)
    if human.corpus_sha256 != corpus_sha256:
        raise ValueError("Human package corpus does not match evaluation corpus")
    codes = [(code.id, code.name, "") for code in human.human_codes]
    applications = [
        {
            "id": app.id,
            "code_id": app.code_id,
            "doc_id": app.doc_id,
            "start_char": app.start_char,
            "end_char": app.end_char,
            "quote_text": app.quote_text,
            "quote_sha256": app.quote_sha256,
        }
        for app in human.applications
    ]
    return _build_blind_packet(
        state,
        codes=codes,
        applications=applications,
        packet_id=packet_id,
        analytic_goal_sha256=analytic_goal_sha256,
        corpus_sha256=corpus_sha256,
        sample_seed=sample_seed,
        max_evidence_per_category=max_evidence_per_category,
        context_chars=context_chars,
    )


def build_system_blind_packet(
    system_state: ProjectState | dict[str, Any],
    *,
    packet_id: str,
    analytic_goal_sha256: str,
    corpus_sha256: str,
    sample_seed: str,
    max_evidence_per_category: int = 2,
    context_chars: int = 180,
) -> BlindAnalysisPacket:
    """Project a completed QC coding layer into the same origin-free contract."""
    state = ProjectState.model_validate(system_state)
    frozen = state.last_run_analytic_goal
    if frozen is None or frozen.goal_sha256 != analytic_goal_sha256:
        raise ValueError("System state is not governed by the evaluation analytic goal")
    codes = [
        (code.id, code.name, code.definition or code.description)
        for code in state.codebook.codes
        if not code.deprecated
    ]
    applications = [
        {
            "id": app.id,
            "code_id": app.code_id,
            "doc_id": app.doc_id,
            "start_char": app.start_char,
            "end_char": app.end_char,
            "quote_text": app.quote_text,
            "quote_sha256": app.quote_hash,
        }
        for app in state.code_applications
    ]
    return _build_blind_packet(
        state,
        codes=codes,
        applications=applications,
        packet_id=packet_id,
        analytic_goal_sha256=analytic_goal_sha256,
        corpus_sha256=corpus_sha256,
        sample_seed=sample_seed,
        max_evidence_per_category=max_evidence_per_category,
        context_chars=context_chars,
    )


def validate_rendered_analysis(
    rendered: CommonRenderedAnalysis | dict[str, Any],
    *,
    packet: BlindAnalysisPacket | dict[str, Any],
    research_question_ids: list[str],
) -> CommonRenderedAnalysis:
    """Validate renderer references without making any semantic judgment."""
    result = CommonRenderedAnalysis.model_validate(rendered)
    source = BlindAnalysisPacket.model_validate(packet)
    if set(result.answers_by_research_question) != set(research_question_ids):
        raise ValueError(
            "Rendered analysis must answer every research question exactly once"
        )
    category_ids = {category.category_id for category in source.categories}
    evidence_ids = {
        evidence.evidence_id
        for category in source.categories
        for evidence in category.evidence
    }
    propositions = [
        proposition
        for values in result.answers_by_research_question.values()
        for proposition in values
    ] + result.negative_or_deviant_cases
    proposition_ids = [row.proposition_id for row in propositions]
    if len(proposition_ids) != len(set(proposition_ids)):
        raise ValueError("Rendered proposition IDs must be unique")
    for proposition in propositions:
        if not set(proposition.category_ids) <= category_ids:
            raise ValueError(
                f"Unknown rendered category reference: {proposition.proposition_id}"
            )
        if not set(proposition.evidence_ids) <= evidence_ids:
            raise ValueError(
                f"Unknown rendered evidence reference: {proposition.proposition_id}"
            )
    return result


def _build_blind_packet(
    state: ProjectState,
    *,
    codes: list[tuple[str, str, str]],
    applications: list[dict[str, Any]],
    packet_id: str,
    analytic_goal_sha256: str,
    corpus_sha256: str,
    sample_seed: str,
    max_evidence_per_category: int,
    context_chars: int,
) -> BlindAnalysisPacket:
    if not sample_seed:
        raise ValueError("Blind packet sample seed must be non-empty")
    if max_evidence_per_category < 1 or context_chars < 0:
        raise ValueError("Blind packet evidence and context bounds are invalid")
    documents = {document.id: document for document in state.corpus.documents}
    known_codes = {code_id for code_id, _, _ in codes}
    by_code: dict[str, list[dict[str, Any]]] = {code_id: [] for code_id in known_codes}
    for application in applications:
        code_id = application["code_id"]
        if code_id not in known_codes:
            raise ValueError(f"Application references unknown category: {code_id}")
        document = documents.get(application["doc_id"])
        if document is None:
            raise ValueError(
                f"Application references unknown document: {application['doc_id']}"
            )
        start, end = application["start_char"], application["end_char"]
        if start is None or end is None:
            raise ValueError(f"Application lacks exact offsets: {application['id']}")
        quote = document.content[start:end]
        if quote != application["quote_text"]:
            raise ValueError(
                f"Application quote does not round-trip: {application['id']}"
            )
        quote_sha = application["quote_sha256"]
        if not quote_sha or quote_sha != _sha256_text(quote):
            raise ValueError(f"Application quote hash mismatch: {application['id']}")
        by_code[code_id].append(application)

    categories: list[BlindCategory] = []
    for index, (code_id, title, description) in enumerate(
        sorted(codes, key=lambda row: (row[1].casefold(), row[0])), start=1
    ):
        category_apps = by_code[code_id]
        ranked = sorted(
            category_apps,
            key=lambda app: _sha256_text(f"{sample_seed}|{app['id']}"),
        )[:max_evidence_per_category]
        evidence = []
        for evidence_index, app in enumerate(ranked, start=1):
            document = documents[app["doc_id"]]
            start, end = app["start_char"], app["end_char"]
            evidence.append(
                EvidenceExcerpt(
                    evidence_id=f"evidence-{index:03d}-{evidence_index:02d}",
                    document_id=app["doc_id"],
                    start_char=start,
                    end_char=end,
                    quote_text=app["quote_text"],
                    quote_sha256=app["quote_sha256"],
                    context_before=document.content[
                        max(0, start - context_chars) : start
                    ],
                    context_after=document.content[end : end + context_chars],
                )
            )
        categories.append(
            BlindCategory(
                category_id=f"category-{index:03d}",
                title=title,
                description=description,
                application_count=len(category_apps),
                document_count=len({app["doc_id"] for app in category_apps}),
                evidence=evidence,
            )
        )
    return BlindAnalysisPacket(
        packet_id=packet_id,
        analytic_goal_sha256=analytic_goal_sha256,
        corpus_sha256=corpus_sha256,
        categories=categories,
        limitations=[
            f"At most {max_evidence_per_category} deterministically sampled excerpts per category are shown.",
            "Application and document counts describe the complete coding layer.",
        ],
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()
