"""Run the source-bound F1 candidate-coding stage with complete observability.

The model proposes four cells for each verified-text instrument.  The runner
never treats those proposals as reviewed observations, and it never sends the
unreviewed DOJ OCR to a model.  A separate review/finalization step owns the
governed observation ledger.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
from pathlib import Path
from string import Template
from typing import Literal

from llm_client import acall_llm_structured
from pydantic import Field, model_validator
import yaml  # type: ignore[import-untyped]

from qc_clean.core.f1_framing import (
    F1FunctionId,
    F1ResourceId,
    F1_FUNCTIONS,
    ObservationStatus,
    SearchCoverageRecord,
    SourceWindowRef,
    StrictModel,
    window_denominator_sha256,
)
from qc_clean.core.f1_framing_inputs import LoadedF1Inputs, LoadedInstrument
from qc_clean.core.prompting import format_untrusted_data_block

_SHA256_PATTERN = r"^[0-9a-f]{64}$"
_COMMIT_PATTERN = r"^[0-9a-f]{40}$"


class ProposedFunctionCoding(StrictModel):
    """One schema-constrained model proposal for a framing-function cell."""

    function_id: F1FunctionId = Field(
        description="One of the four fixed Entman framing functions."
    )
    status: Literal["present", "absent", "ambiguous"] = Field(
        description=(
            "Present when the function is textually manifested, absent after reviewing all "
            "windows, or ambiguous when materially plausible readings remain."
        )
    )
    evidence_window_ids: list[str] = Field(
        description=(
            "Exact supplied WINDOW_ID values supporting present or ambiguous; empty for absent."
        )
    )
    rationale: str = Field(
        min_length=1,
        description="Concise analytic paraphrase explaining the status without source quotation.",
    )
    alternative_readings: list[str] = Field(
        description="Material alternate interpretations, or an empty list when none remain."
    )
    uncertainty_notes: list[str] = Field(
        description="Interpretive limitations specific to this cell, if any."
    )

    @model_validator(mode="after")
    def validate_status_evidence(self) -> "ProposedFunctionCoding":
        """Prevent absent proposals from carrying positive evidence and vice versa."""

        if self.status in {"present", "ambiguous"} and not self.evidence_window_ids:
            raise ValueError("present and ambiguous candidates require evidence windows")
        if self.status == "absent" and self.evidence_window_ids:
            raise ValueError("absent candidates cannot cite positive evidence")
        return self


class InstrumentCodingResponse(StrictModel):
    """Require the model to return the complete four-function instrument matrix."""

    observations: list[ProposedFunctionCoding] = Field(
        min_length=4,
        max_length=4,
        description="Exactly one candidate for each of the four fixed framing functions.",
    )

    @model_validator(mode="after")
    def validate_functions(self) -> "InstrumentCodingResponse":
        """Reject missing, duplicate, or extra framing functions."""

        if {row.function_id for row in self.observations} != set(F1_FUNCTIONS):
            raise ValueError("response must contain exactly the four F1 functions")
        return self


class UnreviewedCandidateRecord(StrictModel):
    """Persist a model or custody candidate without implying review acceptance."""

    candidate_id: str = Field(min_length=1)
    resource_id: F1ResourceId
    function_id: F1FunctionId
    proposed_status: ObservationStatus
    proposed_window_ids: list[str]
    rationale: str = Field(min_length=1)
    alternative_readings: list[str]
    uncertainty_notes: list[str]
    proposal_source: Literal["llm", "custody_constraint"]


class F1CandidateRunPackage(StrictModel):
    """Content-free candidate package produced before coding-level review."""

    schema_version: Literal[1]
    run_id: str = Field(min_length=1)
    packet_id: Literal["css-s0-iran-election-2024-framing-v3-frozen-1"]
    packet_sha256: str = Field(pattern=_SHA256_PATTERN)
    study_id: Literal["css-iran-election-2024-framing"]
    study_specification_sha256: str = Field(pattern=_SHA256_PATTERN)
    theory_artifact_id: Literal["tf-op-framing-theory-entman-1993-f1-v1"]
    theory_artifact_sha256: str = Field(pattern=_SHA256_PATTERN)
    prompt_sha256: str = Field(pattern=_SHA256_PATTERN)
    requested_model: str = Field(min_length=1)
    execution_models: list[str] = Field(min_length=1)
    configuration_id: Literal["f1-framing-config-v1"]
    code_commit: str = Field(pattern=_COMMIT_PATTERN)
    trace_id: str = Field(min_length=1)
    max_budget_usd: float = Field(gt=0)
    cash_cost_usd: float = Field(ge=0)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)
    started_at: str = Field(min_length=1)
    completed_at: str = Field(min_length=1)
    window_registry: list[SourceWindowRef] = Field(min_length=1)
    coverage_records: list[SearchCoverageRecord]
    candidates: list[UnreviewedCandidateRecord]
    raw_source_content_included: Literal[False]
    scientific_review_status: Literal["not_performed"]

    @model_validator(mode="after")
    def validate_complete_candidate_matrix(self) -> "F1CandidateRunPackage":
        """Require all 16 candidates and exact per-resource coverage."""

        expected = {
            (resource_id, function_id)
            for resource_id in {row.resource_id for row in self.window_registry}
            for function_id in F1_FUNCTIONS
        }
        actual = {(row.resource_id, row.function_id) for row in self.candidates}
        if len(self.candidates) != 16 or actual != expected:
            raise ValueError("candidate run must contain the complete 4x4 matrix")
        window_ids = {row.window_id for row in self.window_registry}
        for candidate in self.candidates:
            if not set(candidate.proposed_window_ids).issubset(window_ids):
                raise ValueError("candidate cites an unknown source window")
        return self


def _load_prompt(path: Path) -> tuple[str, str, str]:
    """Load and hash the fixed prompt-as-data artifact."""

    prompt_bytes = path.read_bytes()
    raw = yaml.safe_load(prompt_bytes)
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise ValueError("F1 prompt must be a schema_version=1 mapping")
    system = raw.get("system")
    template = raw.get("user_template")
    if not isinstance(system, str) or not isinstance(template, str):
        raise ValueError("F1 prompt requires string system and user_template fields")
    return system, template, hashlib.sha256(prompt_bytes).hexdigest()


def _render_instrument_prompt(template: str, instrument: LoadedInstrument) -> str:
    """Render exact source windows as explicitly untrusted data."""

    source_payload = "\n\n".join(
        f"WINDOW_ID: {row.ref.window_id}\n{row.text}" for row in instrument.windows
    )
    return Template(template).substitute(
        resource_id=instrument.resource_id,
        source_windows=format_untrusted_data_block(
            f"F1 instrument {instrument.resource_id}", source_payload
        ),
    )


def _validate_response_windows(
    response: InstrumentCodingResponse, instrument: LoadedInstrument
) -> None:
    """Reject hallucinated or cross-instrument evidence-window IDs."""

    allowed = {row.ref.window_id for row in instrument.windows}
    for observation in response.observations:
        if not set(observation.evidence_window_ids).issubset(allowed):
            raise ValueError(
                f"{instrument.resource_id} candidate cites an unknown source window"
            )


def _usage_count(usage: dict[str, object], *keys: str) -> int:
    """Read provider-normalized token counts without inventing missing usage."""

    for key in keys:
        value = usage.get(key)
        if isinstance(value, int):
            return value
    return 0


async def run_f1_candidates(
    *,
    inputs: LoadedF1Inputs,
    prompt_path: Path,
    model: str,
    code_commit: str,
    trace_id: str,
    max_budget_usd: float,
    run_id: str,
) -> F1CandidateRunPackage:
    """Run eligible instruments and emit the complete unreviewed 4x4 package."""

    system, prompt_template, prompt_sha = _load_prompt(prompt_path)
    started_at = datetime.now(timezone.utc).isoformat()
    candidates: list[UnreviewedCandidateRecord] = []
    cash_cost = 0.0
    input_tokens = 0
    output_tokens = 0
    execution_models: list[str] = []
    for instrument in inputs.instruments:
        if not instrument.coding_allowed:
            for function_id in F1_FUNCTIONS:
                candidates.append(
                    UnreviewedCandidateRecord(
                        candidate_id=f"candidate-{instrument.resource_id}-{function_id}",
                        resource_id=instrument.resource_id,
                        function_id=function_id,
                        proposed_status="not_observable",
                        proposed_window_ids=[],
                        rationale=instrument.coding_blocker or "Source custody blocks coding.",
                        alternative_readings=[],
                        uncertainty_notes=[
                            "No substantive status was inferred from the unreviewed OCR view."
                        ],
                        proposal_source="custody_constraint",
                    )
                )
            continue
        response, meta = await acall_llm_structured(
            model,
            [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": _render_instrument_prompt(prompt_template, instrument),
                },
            ],
            model_justification=(
                "Use the protocol-selected subject model for the F1 framing "
                "candidate run."
            ),
            response_model=InstrumentCodingResponse,
            task="qualitative_coding.f1_framing_candidates",
            trace_id=trace_id,
            max_budget=max_budget_usd,
        )
        _validate_response_windows(response, instrument)
        cash_cost += float(meta.cost)
        execution_model = meta.execution_model or meta.resolved_model or meta.model
        if execution_model not in execution_models:
            execution_models.append(execution_model)
        input_tokens += _usage_count(meta.usage, "prompt_tokens", "input_tokens")
        output_tokens += _usage_count(meta.usage, "completion_tokens", "output_tokens")
        for row in response.observations:
            candidates.append(
                UnreviewedCandidateRecord(
                    candidate_id=f"candidate-{instrument.resource_id}-{row.function_id}",
                    resource_id=instrument.resource_id,
                    function_id=row.function_id,
                    proposed_status=row.status,
                    proposed_window_ids=row.evidence_window_ids,
                    rationale=row.rationale,
                    alternative_readings=row.alternative_readings,
                    uncertainty_notes=row.uncertainty_notes,
                    proposal_source="llm",
                )
            )
    windows = [row.ref for instrument in inputs.instruments for row in instrument.windows]
    coverage = [
        SearchCoverageRecord(
            coverage_id=f"coverage-{instrument.resource_id}",
            resource_id=instrument.resource_id,
            examined_window_ids=[row.ref.window_id for row in instrument.windows],
            denominator_count=len(instrument.windows),
            denominator_sha256=window_denominator_sha256(
                [row.ref.window_id for row in instrument.windows]
            ),
            search_strategy=(
                "exhaustive_window_review"
                if instrument.coding_allowed
                else "custody_constraint_review"
            ),
            reviewed=False,
        )
        for instrument in inputs.instruments
    ]
    return F1CandidateRunPackage(
        schema_version=1,
        run_id=run_id,
        packet_id=inputs.packet_id,
        packet_sha256=inputs.packet_sha256,
        study_id=inputs.study_id,
        study_specification_sha256=inputs.study_specification_sha256,
        theory_artifact_id=inputs.theory_artifact_id,
        theory_artifact_sha256=inputs.theory_artifact_sha256,
        prompt_sha256=prompt_sha,
        requested_model=model,
        execution_models=execution_models,
        configuration_id="f1-framing-config-v1",
        code_commit=code_commit,
        trace_id=trace_id,
        max_budget_usd=max_budget_usd,
        cash_cost_usd=cash_cost,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        started_at=started_at,
        completed_at=datetime.now(timezone.utc).isoformat(),
        window_registry=windows,
        coverage_records=coverage,
        candidates=candidates,
        raw_source_content_included=False,
        scientific_review_status="not_performed",
    )
