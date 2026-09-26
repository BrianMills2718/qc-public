"""Bounded Packet 4.7b execution, accounting, and exact-region scoring."""

from __future__ import annotations

import hashlib
import json
import os
import sqlite3
from datetime import date
from pathlib import Path
from typing import Annotated, Any, Literal, Sequence

import httpx
from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_client import (
    inspect_openrouter_key_environment_v1,
    observe_openrouter_key_limit_v1,
)
from qc_clean.core.open_science_end_to_end_comparison import (
    ExactRegionComparison,
    compare_exact_regions,
)
from qc_clean.core.open_science_interview_comparator import HumanAnalysisPackage
from qc_clean.core.open_science_participant_focus_replay import (
    PACKET47_FROZEN_CONTRACT,
    Packet47Compilation,
    Packet47Preflight,
    build_packet47_candidate_state,
    zero_retry_packet47_application_selector,
)
from qc_clean.core.thematic_coverage import (
    ThematicCoverageResult,
    run_frozen_codebook_application_async,
)
from qc_clean.schemas.analysis_schemas import ThematicCoverageDecision
from qc_clean.schemas.domain import ProjectState


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
DEFAULT_OBSERVABILITY_DB = Path.home() / "projects" / "data" / "llm_observability.db"
PACKET47_RECOVERY_MANIFEST_SHA256 = (
    "67ab8e7212c42d12c041f1230020b1e4cdcad3d11d57947167a3816a64fcdf5b"
)
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"
OPENROUTER_CREDITS_URL = "https://openrouter.ai/api/v1/credits"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Packet47RouteReadiness(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    provider: Literal["openrouter"] = "openrouter"
    model_name: str
    credential_environment_valid: Literal[True] = True
    provider_key_read_succeeded: Literal[True] = True
    model_catalog_present: Literal[True] = True
    native_response_format_declared: Literal[True] = True
    max_completion_tokens_declared: Literal[True] = True
    context_length: int = Field(ge=1)
    available_credit_usd: float = Field(ge=0)
    packet_ceiling_usd: float = Field(gt=0)
    packet_ceiling_covered: Literal[True] = True


class Packet47CallReceipt(_StrictModel):
    row_id: int = Field(ge=1)
    timestamp: str = Field(min_length=1)
    model: str = Field(min_length=1)
    task: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float = Field(ge=0)
    latency_seconds: float = Field(ge=0)
    retry_count: Literal[0] = 0
    cache_hit: bool
    schema_hash: str = Field(min_length=1)
    response_format_type: str = Field(min_length=1)
    finish_reason: str | None
    call_fingerprint: str = Field(min_length=1)


class Packet47ExecutionLedger(_StrictModel):
    trace_id: str = Field(min_length=1)
    physical_attempt_count: int = Field(ge=0)
    successful_call_count: int = Field(ge=0)
    failed_attempt_count: int = Field(ge=0)
    retry_count: int = Field(ge=0)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)
    cost_usd: float = Field(ge=0)
    latency_seconds: float = Field(ge=0)
    calls: tuple[Packet47CallReceipt, ...]


class Packet47FrozenModelOutput(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    trace_id: str
    preflight_sha256: Sha256
    decisions: tuple[ThematicCoverageDecision, ...]
    run_report: dict[str, Any]


class Packet47ProbeRow(_StrictModel):
    human_application_id: str
    document_id: str
    human_code_name: str
    baseline_disposition: Literal["exact", "partial", "unmatched"]
    candidate_disposition: Literal["exact", "partial", "unmatched"]


class Packet47ThresholdReadout(_StrictModel):
    recall_at_least_0_92: bool
    precision_at_least_0_82: bool
    iou_at_least_0_80: bool
    system_only_chars_at_most_8000: bool

    @property
    def all_passed(self) -> bool:
        return all(self.model_dump().values())


class Packet47ExecutionResult(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    preflight: Packet47Preflight
    route_readiness: Packet47RouteReadiness
    frozen_model_output_sha256: Sha256
    candidate_state_sha256: Sha256
    candidate_application_count: int = Field(ge=0)
    coded_target_count: int = Field(ge=0)
    no_code_target_count: int = Field(ge=0)
    ledger: Packet47ExecutionLedger
    baseline: ExactRegionComparison
    candidate: ExactRegionComparison
    baseline_system_only_chars: int = Field(ge=0)
    candidate_system_only_chars: int = Field(ge=0)
    system_only_chars_delta: int
    threshold_readout: Packet47ThresholdReadout
    packet45_unmatched_probes: tuple[Packet47ProbeRow, ...]
    plan303_unmatched_probes: tuple[Packet47ProbeRow, ...]
    proposed_decision: Literal["nominate_integration", "stop_and_resume_packet5"]
    independent_signoff: Literal["required"] = "required"
    claim_boundary: Literal[
        "label-agnostic anchored-region integration diagnostic only"
    ] = "label-agnostic anchored-region integration diagnostic only"

    @model_validator(mode="after")
    def _decision_matches_thresholds(self) -> "Packet47ExecutionResult":
        expected = (
            "nominate_integration"
            if self.threshold_readout.all_passed
            else "stop_and_resume_packet5"
        )
        if self.proposed_decision != expected:
            raise ValueError("packet47_decision_threshold_mismatch")
        return self


class Packet47ExecutionArtifact(_StrictModel):
    filename: Literal[
        "route_readiness.json",
        "model_output.json",
        "candidate_state.json",
        "result.json",
    ]
    sha256: Sha256


class Packet47ExecutionManifest(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    artifacts: tuple[Packet47ExecutionArtifact, ...] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def _complete_artifact_set(self) -> "Packet47ExecutionManifest":
        names = tuple(item.filename for item in self.artifacts)
        expected = (
            "route_readiness.json",
            "model_output.json",
            "candidate_state.json",
            "result.json",
        )
        if names != expected:
            raise ValueError("packet47_execution_artifact_set_mismatch")
        return self


class Packet47SignoffReceipt(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    verdict: Literal["SIGNED-OFF"]
    reviewer_id: str = Field(min_length=1)
    review_date: date
    result_sha256: Sha256
    candidate_state_sha256: Sha256
    frozen_model_output_sha256: Sha256
    trace_id: str = Field(min_length=1)
    observability_row_ids: tuple[int, ...] = Field(min_length=1)
    verification: tuple[str, ...] = Field(min_length=1)
    claim_boundary: Literal[
        "label-agnostic anchored-region integration diagnostic only"
    ] = "label-agnostic anchored-region integration diagnostic only"

    @model_validator(mode="after")
    def _ordered_unique_rows(self) -> "Packet47SignoffReceipt":
        if tuple(sorted(set(self.observability_row_ids))) != self.observability_row_ids:
            raise ValueError("packet47_signoff_observability_rows_invalid")
        return self


class Packet47RecoveryFile(_StrictModel):
    filename: Literal["installed_state.json", "original_result.json", "signoff.json"]
    sha256: Sha256


class Packet47RecoveryTraceRow(_StrictModel):
    id: int = Field(ge=1)
    timestamp: str = Field(min_length=1)
    model: str = Field(min_length=1)
    task: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    reasoning_tokens: int | None = Field(default=None, ge=0)
    marginal_cost: float = Field(ge=0)
    latency_s: float = Field(ge=0)
    retry_count: Literal[0] = 0
    cache_hit: Literal[0] = 0
    error: None = None
    schema_hash: str = Field(min_length=1)
    response_format_type: str = Field(min_length=1)
    finish_reason: str | None
    messages_sha256: Sha256
    response_sha256: Sha256
    call_snapshot_sha256: Sha256


class Packet47RecoveryManifest(_StrictModel):
    schema_version: Literal[1] = 1
    packet: Literal["plan333-packet4.7b"] = "plan333-packet4.7b"
    recovery_kind: Literal["surviving_evidence_receipt"]
    files: tuple[Packet47RecoveryFile, ...] = Field(min_length=3, max_length=3)
    trace_rows: tuple[Packet47RecoveryTraceRow, ...] = Field(min_length=1)
    installed_application_count: int = Field(ge=0)
    analysis_condition: Literal["participant_focus_packet47"]
    reported_original_candidate_state_sha256: Sha256
    reported_original_model_output_sha256: Sha256
    irrecoverable_original_files: tuple[
        Literal[
            "execution_manifest.json",
            "candidate_state.json",
            "model_output.json",
            "route_readiness.json",
        ],
        ...,
    ]
    limitation: str = Field(min_length=1)
    claim_boundary: Literal[
        "label-agnostic anchored-region integration diagnostic only"
    ] = "label-agnostic anchored-region integration diagnostic only"

    @model_validator(mode="after")
    def _complete_recovery_file_set(self) -> "Packet47RecoveryManifest":
        expected = ("installed_state.json", "original_result.json", "signoff.json")
        if tuple(item.filename for item in self.files) != expected:
            raise ValueError("packet47_recovery_file_set_mismatch")
        expected_missing = (
            "execution_manifest.json",
            "candidate_state.json",
            "model_output.json",
            "route_readiness.json",
        )
        if self.irrecoverable_original_files != expected_missing:
            raise ValueError("packet47_recovery_missing_file_set_mismatch")
        return self


def certify_packet47_route_readiness(
    *,
    timeout_seconds: float = 20.0,
    transport: httpx.BaseTransport | None = None,
) -> Packet47RouteReadiness:
    """Perform secret-safe authenticated readiness reads without inference."""

    key = os.environ.get("OPENROUTER_API_KEY", "").strip()
    if not key:
        raise ValueError("packet47_openrouter_credential_missing")
    environment = inspect_openrouter_key_environment_v1()
    observe_openrouter_key_limit_v1(allow_provider_read=True)
    headers = {"Authorization": f"Bearer {key}", "Accept": "application/json"}
    with httpx.Client(
        timeout=timeout_seconds,
        follow_redirects=False,
        trust_env=False,
        transport=transport,
    ) as client:
        models_response = client.get(OPENROUTER_MODELS_URL, headers=headers)
        models_response.raise_for_status()
        credits_response = client.get(OPENROUTER_CREDITS_URL, headers=headers)
        credits_response.raise_for_status()
    model_rows = models_response.json().get("data", [])
    route_id = PACKET47_FROZEN_CONTRACT.model_name.removeprefix("openrouter/")
    model = next((item for item in model_rows if item.get("id") == route_id), None)
    if model is None:
        raise ValueError("packet47_route_missing_from_provider_catalog")
    parameters = set(model.get("supported_parameters") or ())
    if "response_format" not in parameters:
        raise ValueError("packet47_native_response_format_not_declared")
    if "max_tokens" not in parameters:
        raise ValueError("packet47_max_tokens_not_declared")
    context_length = model.get("context_length")
    if not isinstance(context_length, int) or context_length < 1:
        raise ValueError("packet47_context_length_invalid")
    credit_data = credits_response.json().get("data", {})
    try:
        available_credit = float(credit_data["total_credits"]) - float(
            credit_data["total_usage"]
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("packet47_credit_payload_invalid") from exc
    if available_credit < PACKET47_FROZEN_CONTRACT.max_budget_usd:
        raise ValueError("packet47_credit_ceiling_not_covered")
    return Packet47RouteReadiness(
        model_name=PACKET47_FROZEN_CONTRACT.model_name,
        credential_environment_valid=(
            environment.key_count == 1 and environment.rotation_sources_absent
        ),
        provider_key_read_succeeded=True,
        model_catalog_present=True,
        native_response_format_declared=True,
        max_completion_tokens_declared=True,
        context_length=context_length,
        available_credit_usd=available_credit,
        packet_ceiling_usd=PACKET47_FROZEN_CONTRACT.max_budget_usd,
        packet_ceiling_covered=True,
    )


async def execute_packet47_model_output(
    compilation: Packet47Compilation,
) -> ThematicCoverageResult:
    """Dispatch the exact frozen two-call application condition."""

    return await run_frozen_codebook_application_async(
        compilation.units,
        codebook=compilation.state.codebook,
        source_sha256=compilation.preflight.source_corpus_sha256,
        model_name=compilation.preflight.model_name,
        trace_id=compilation.preflight.trace_id,
        max_budget=compilation.preflight.max_budget_usd,
        reasoning_effort=compilation.preflight.reasoning_effort,
        budget_reservation=compilation.preflight.budget_reservation_usd,
        policy_sha256=compilation.preflight.prompt_set_sha256,
        batch_size=compilation.preflight.batch_size,
        application_selector=zero_retry_packet47_application_selector,
    )


def freeze_packet47_model_output(
    *,
    compilation: Packet47Compilation,
    run: ThematicCoverageResult,
    route_readiness: Packet47RouteReadiness,
    preflight_path: Path,
    output_dir: Path,
) -> tuple[Packet47FrozenModelOutput, ProjectState]:
    """Freeze decisions and candidate state before human-package parsing."""

    if len(run.decisions) != compilation.preflight.target_count:
        raise ValueError("packet47_execution_decision_count_mismatch")
    report = dict(run.run_report)
    if report.get("executed_batch_count") != compilation.preflight.expected_call_count:
        raise ValueError("packet47_execution_call_topology_mismatch")
    if report.get("resumed_decision_count") != 0:
        raise ValueError("packet47_execution_resume_not_allowed")
    expected_prompt_hashes = {
        item.batch_id: item.prompt_sha256
        for item in compilation.preflight.prompt_records
    }
    if report.get("batch_prompt_hashes") != expected_prompt_hashes:
        raise ValueError("packet47_execution_prompt_hash_mismatch")
    frozen = Packet47FrozenModelOutput(
        trace_id=compilation.preflight.trace_id,
        preflight_sha256=_sha256_file(preflight_path),
        decisions=tuple(run.decisions),
        run_report=report,
    )
    candidate = build_packet47_candidate_state(compilation, run.decisions)
    _write_new_json(output_dir / "route_readiness.json", route_readiness)
    _write_new_json(output_dir / "model_output.json", frozen)
    _write_new_json(output_dir / "candidate_state.json", candidate)
    return frozen, candidate


def read_packet47_execution_ledger(
    *,
    observability_db: Path = DEFAULT_OBSERVABILITY_DB,
    trace_id: str = PACKET47_FROZEN_CONTRACT.trace_id,
    expected_calls: int = PACKET47_FROZEN_CONTRACT.expected_call_count,
) -> Packet47ExecutionLedger:
    """Read and validate exact physical attempts for the frozen trace."""

    if not observability_db.is_file():
        raise ValueError("packet47_observability_database_missing")
    connection = sqlite3.connect(str(observability_db))
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            """
            SELECT id, timestamp, model, task, logical_call_id, prompt_tokens,
                   completion_tokens, total_tokens, reasoning_tokens, cost,
                   marginal_cost, latency_s, retry_count, cache_hit, error,
                   schema_hash, response_format_type, finish_reason,
                   call_fingerprint, validation_errors
            FROM llm_calls
            WHERE trace_id = ?
            ORDER BY id
            """,
            (trace_id,),
        ).fetchall()
    finally:
        connection.close()
    if len(rows) != expected_calls:
        raise ValueError(
            f"packet47_physical_attempt_count_mismatch:{len(rows)}:{expected_calls}"
        )
    if any(row["error"] or row["validation_errors"] for row in rows):
        raise ValueError("packet47_trace_contains_failed_attempt")
    logical_ids = [str(row["logical_call_id"] or "") for row in rows]
    if any(not value for value in logical_ids) or len(set(logical_ids)) != len(
        logical_ids
    ):
        raise ValueError("packet47_trace_logical_call_identity_invalid")
    if any(int(row["retry_count"] or 0) != 0 for row in rows):
        raise ValueError("packet47_trace_contains_retry")
    receipts = tuple(
        Packet47CallReceipt(
            row_id=int(row["id"]),
            timestamp=str(row["timestamp"]),
            model=str(row["model"]),
            task=str(row["task"]),
            logical_call_id=str(row["logical_call_id"]),
            prompt_tokens=int(row["prompt_tokens"] or 0),
            completion_tokens=int(row["completion_tokens"] or 0),
            total_tokens=int(row["total_tokens"] or 0),
            reasoning_tokens=(
                int(row["reasoning_tokens"])
                if row["reasoning_tokens"] is not None
                else None
            ),
            cost_usd=float(
                row["marginal_cost"]
                if row["marginal_cost"] is not None
                else row["cost"] or 0
            ),
            latency_seconds=float(row["latency_s"] or 0),
            retry_count=0,
            cache_hit=bool(row["cache_hit"]),
            schema_hash=str(row["schema_hash"] or ""),
            response_format_type=str(row["response_format_type"] or ""),
            finish_reason=(
                str(row["finish_reason"]) if row["finish_reason"] is not None else None
            ),
            call_fingerprint=str(row["call_fingerprint"] or ""),
        )
        for row in rows
    )
    if {item.model for item in receipts} != {PACKET47_FROZEN_CONTRACT.model_name}:
        raise ValueError("packet47_execution_route_mismatch")
    if {item.task for item in receipts} != {
        "qualitative_coding.thematic_coding.coverage_application"
    }:
        raise ValueError("packet47_execution_task_mismatch")
    ledger = Packet47ExecutionLedger(
        trace_id=trace_id,
        physical_attempt_count=len(rows),
        successful_call_count=len(rows),
        failed_attempt_count=0,
        retry_count=0,
        prompt_tokens=sum(item.prompt_tokens for item in receipts),
        completion_tokens=sum(item.completion_tokens for item in receipts),
        total_tokens=sum(item.total_tokens for item in receipts),
        reasoning_tokens=(
            sum(item.reasoning_tokens or 0 for item in receipts)
            if all(item.reasoning_tokens is not None for item in receipts)
            else None
        ),
        cost_usd=sum(item.cost_usd for item in receipts),
        latency_seconds=sum(item.latency_seconds for item in receipts),
        calls=receipts,
    )
    if ledger.cost_usd > PACKET47_FROZEN_CONTRACT.max_budget_usd:
        raise ValueError("packet47_execution_budget_breach")
    return ledger


def score_packet47_execution(
    *,
    compilation: Packet47Compilation,
    route_readiness: Packet47RouteReadiness,
    candidate_state: ProjectState,
    human_package_path: Path,
    ledger: Packet47ExecutionLedger,
    output_dir: Path,
) -> Packet47ExecutionResult:
    """Parse human data only after output freeze and apply the registered rule."""

    model_output_path = output_dir / "model_output.json"
    candidate_state_path = output_dir / "candidate_state.json"
    if not model_output_path.is_file() or not candidate_state_path.is_file():
        raise ValueError("packet47_model_output_not_frozen")
    if _sha256_file(human_package_path) != compilation.preflight.human_package_sha256:
        raise ValueError("packet47_human_package_sha256_mismatch_after_freeze")
    human = HumanAnalysisPackage.model_validate_json(human_package_path.read_bytes())
    baseline = ExactRegionComparison.model_validate(
        compare_exact_regions(compilation.state, human)
    )
    candidate = ExactRegionComparison.model_validate(
        compare_exact_regions(candidate_state, human)
    )
    _validate_frozen_baseline(baseline)
    if candidate.application_counts.human_total != 73:
        raise ValueError("packet47_human_denominator_mismatch")
    if candidate.application_counts.system_unanchored_or_invalid != 0:
        raise ValueError("packet47_candidate_contains_invalid_anchor")
    baseline_system_only = (
        baseline.character_union.system_chars
        - baseline.character_union.intersection_chars
    )
    candidate_system_only = (
        candidate.character_union.system_chars
        - candidate.character_union.intersection_chars
    )
    thresholds = evaluate_packet47_thresholds(
        candidate,
        system_only_chars=candidate_system_only,
    )
    packet45_ids = tuple(baseline.step_down.human_unmatched)
    if len(packet45_ids) != 3:
        raise ValueError("packet47_packet45_probe_count_mismatch")
    plan303_ids = _plan303_unmatched_ids(human)
    result = Packet47ExecutionResult(
        preflight=compilation.preflight,
        route_readiness=route_readiness,
        frozen_model_output_sha256=_sha256_file(model_output_path),
        candidate_state_sha256=_sha256_file(candidate_state_path),
        candidate_application_count=candidate.application_counts.system_total,
        coded_target_count=sum(
            bool(decision.code_ids)
            for decision in Packet47FrozenModelOutput.model_validate_json(
                model_output_path.read_bytes()
            ).decisions
        ),
        no_code_target_count=sum(
            not decision.code_ids
            for decision in Packet47FrozenModelOutput.model_validate_json(
                model_output_path.read_bytes()
            ).decisions
        ),
        ledger=ledger,
        baseline=baseline,
        candidate=candidate,
        baseline_system_only_chars=baseline_system_only,
        candidate_system_only_chars=candidate_system_only,
        system_only_chars_delta=candidate_system_only - baseline_system_only,
        threshold_readout=thresholds,
        packet45_unmatched_probes=_probe_rows(
            human, baseline, candidate, packet45_ids
        ),
        plan303_unmatched_probes=_probe_rows(
            human, baseline, candidate, plan303_ids
        ),
        proposed_decision=(
            "nominate_integration"
            if thresholds.all_passed
            else "stop_and_resume_packet5"
        ),
    )
    _write_new_json(output_dir / "result.json", result)
    manifest = Packet47ExecutionManifest(
        artifacts=tuple(
            Packet47ExecutionArtifact(filename=name, sha256=_sha256_file(output_dir / name))
            for name in (
                "route_readiness.json",
                "model_output.json",
                "candidate_state.json",
                "result.json",
            )
        )
    )
    _write_new_json(output_dir / "execution_manifest.json", manifest)
    return result


def verify_packet47_execution_artifacts(
    output_dir: Path,
) -> Packet47ExecutionResult:
    """Verify every execution artifact and return the typed result."""

    manifest = Packet47ExecutionManifest.model_validate_json(
        (output_dir / "execution_manifest.json").read_bytes()
    )
    expected = {"execution_manifest.json", *(item.filename for item in manifest.artifacts)}
    actual = {
        path.relative_to(output_dir).as_posix()
        for path in output_dir.rglob("*")
        if path.is_file()
    }
    if actual != expected:
        raise ValueError("packet47_execution_file_set_mismatch")
    for artifact in manifest.artifacts:
        if _sha256_file(output_dir / artifact.filename) != artifact.sha256:
            raise ValueError(f"packet47_execution_artifact_digest_mismatch:{artifact.filename}")
    result = Packet47ExecutionResult.model_validate_json(
        (output_dir / "result.json").read_bytes()
    )
    route_readiness = Packet47RouteReadiness.model_validate_json(
        (output_dir / "route_readiness.json").read_bytes()
    )
    model_output = Packet47FrozenModelOutput.model_validate_json(
        (output_dir / "model_output.json").read_bytes()
    )
    candidate = ProjectState.model_validate_json(
        (output_dir / "candidate_state.json").read_bytes()
    )
    if route_readiness != result.route_readiness:
        raise ValueError("packet47_result_route_readiness_mismatch")
    if result.frozen_model_output_sha256 != _sha256_file(
        output_dir / "model_output.json"
    ):
        raise ValueError("packet47_result_model_output_digest_mismatch")
    if result.candidate_state_sha256 != _sha256_file(
        output_dir / "candidate_state.json"
    ):
        raise ValueError("packet47_result_candidate_state_digest_mismatch")
    if model_output.trace_id != result.preflight.trace_id:
        raise ValueError("packet47_model_output_trace_mismatch")
    if model_output.preflight_sha256 != _sha256_model(result.preflight):
        raise ValueError("packet47_model_output_preflight_mismatch")
    coded_count = sum(bool(item.code_ids) for item in model_output.decisions)
    if (
        len(model_output.decisions) != result.preflight.target_count
        or coded_count != result.coded_target_count
        or len(model_output.decisions) - coded_count != result.no_code_target_count
    ):
        raise ValueError("packet47_model_output_decision_accounting_mismatch")
    if (
        len(candidate.code_applications) != result.candidate_application_count
        or result.candidate.application_counts.system_total
        != result.candidate_application_count
    ):
        raise ValueError("packet47_candidate_application_accounting_mismatch")
    if result.ledger.trace_id != result.preflight.trace_id:
        raise ValueError("packet47_result_ledger_trace_mismatch")
    return result


def verify_packet47_signoff_receipt(
    execution_dir: Path,
    receipt_path: Path,
    *,
    verified_result: Packet47ExecutionResult | None = None,
) -> Packet47SignoffReceipt:
    """Bind an independent sign-off receipt to the verified execution bytes."""

    result = verified_result or verify_packet47_execution_artifacts(execution_dir)
    receipt = Packet47SignoffReceipt.model_validate_json(receipt_path.read_bytes())
    expected_rows = tuple(item.row_id for item in result.ledger.calls)
    if receipt.result_sha256 != _sha256_file(execution_dir / "result.json"):
        raise ValueError("packet47_signoff_result_digest_mismatch")
    if receipt.candidate_state_sha256 != result.candidate_state_sha256:
        raise ValueError("packet47_signoff_candidate_digest_mismatch")
    if receipt.frozen_model_output_sha256 != result.frozen_model_output_sha256:
        raise ValueError("packet47_signoff_model_output_digest_mismatch")
    if receipt.trace_id != result.preflight.trace_id:
        raise ValueError("packet47_signoff_trace_mismatch")
    if receipt.observability_row_ids != expected_rows:
        raise ValueError("packet47_signoff_observability_rows_mismatch")
    return receipt


def evaluate_packet47_thresholds(
    comparison: ExactRegionComparison,
    *,
    system_only_chars: int,
) -> Packet47ThresholdReadout:
    """Apply the frozen Packet 4.7 decision thresholds to one comparison."""

    metrics = comparison.character_union
    return Packet47ThresholdReadout(
        recall_at_least_0_92=metrics.recall is not None and metrics.recall >= 0.92,
        precision_at_least_0_82=(
            metrics.precision is not None and metrics.precision >= 0.82
        ),
        iou_at_least_0_80=metrics.iou is not None and metrics.iou >= 0.80,
        system_only_chars_at_most_8000=system_only_chars <= 8000,
    )


def verify_packet47_recovery_evidence(
    recovery_dir: Path,
    *,
    observability_db: Path = DEFAULT_OBSERVABILITY_DB,
    expected_manifest_sha256: str = PACKET47_RECOVERY_MANIFEST_SHA256,
) -> Packet47RecoveryManifest:
    """Verify the surviving Packet 4.7 evidence without claiming byte recovery."""

    if _sha256_file(recovery_dir / "recovery_manifest.json") != (
        expected_manifest_sha256
    ):
        raise ValueError("packet47_recovery_manifest_digest_mismatch")
    manifest = Packet47RecoveryManifest.model_validate_json(
        (recovery_dir / "recovery_manifest.json").read_bytes()
    )
    expected_files = {
        "recovery_manifest.json",
        *(item.filename for item in manifest.files),
    }
    actual_files = {
        path.relative_to(recovery_dir).as_posix()
        for path in recovery_dir.rglob("*")
        if path.is_file()
    }
    if actual_files != expected_files:
        raise ValueError("packet47_recovery_actual_file_set_mismatch")
    for item in manifest.files:
        if _sha256_file(recovery_dir / item.filename) != item.sha256:
            raise ValueError(f"packet47_recovery_digest_mismatch:{item.filename}")

    result = Packet47ExecutionResult.model_validate_json(
        (recovery_dir / "original_result.json").read_bytes()
    )
    receipt = Packet47SignoffReceipt.model_validate_json(
        (recovery_dir / "signoff.json").read_bytes()
    )
    installed = ProjectState.model_validate_json(
        (recovery_dir / "installed_state.json").read_bytes()
    )
    if receipt.result_sha256 != _sha256_file(recovery_dir / "original_result.json"):
        raise ValueError("packet47_recovery_receipt_result_mismatch")
    if (
        receipt.candidate_state_sha256
        != manifest.reported_original_candidate_state_sha256
        or receipt.candidate_state_sha256 != result.candidate_state_sha256
    ):
        raise ValueError("packet47_recovery_candidate_digest_mismatch")
    if (
        receipt.frozen_model_output_sha256
        != manifest.reported_original_model_output_sha256
        or receipt.frozen_model_output_sha256 != result.frozen_model_output_sha256
    ):
        raise ValueError("packet47_recovery_model_output_digest_mismatch")
    if receipt.trace_id != result.preflight.trace_id:
        raise ValueError("packet47_recovery_trace_mismatch")
    if receipt.observability_row_ids != tuple(item.id for item in manifest.trace_rows):
        raise ValueError("packet47_recovery_observability_rows_mismatch")
    if len(installed.code_applications) != manifest.installed_application_count:
        raise ValueError("packet47_recovery_installed_application_count_mismatch")
    if (
        installed.config.extra.get("open_science_analysis_condition")
        != manifest.analysis_condition
    ):
        raise ValueError("packet47_recovery_analysis_condition_mismatch")
    if installed.config.extra.get("open_science_packet47_result_sha256") != (
        receipt.result_sha256
    ):
        raise ValueError("packet47_recovery_installed_result_digest_mismatch")
    ledger_rows = tuple(item.row_id for item in result.ledger.calls)
    if ledger_rows != tuple(item.id for item in manifest.trace_rows):
        raise ValueError("packet47_recovery_result_ledger_rows_mismatch")
    for ledger, recovered in zip(
        result.ledger.calls,
        manifest.trace_rows,
        strict=True,
    ):
        if (
            ledger.timestamp != recovered.timestamp
            or ledger.model != recovered.model
            or ledger.task != recovered.task
            or ledger.logical_call_id != recovered.logical_call_id
            or ledger.prompt_tokens != recovered.prompt_tokens
            or ledger.completion_tokens != recovered.completion_tokens
            or ledger.total_tokens != recovered.total_tokens
            or ledger.reasoning_tokens != recovered.reasoning_tokens
            or ledger.cost_usd != recovered.marginal_cost
            or ledger.latency_seconds != recovered.latency_s
            or ledger.retry_count != recovered.retry_count
            or int(ledger.cache_hit) != recovered.cache_hit
            or ledger.schema_hash != recovered.schema_hash
            or ledger.response_format_type != recovered.response_format_type
            or ledger.finish_reason != recovered.finish_reason
        ):
            raise ValueError(
                f"packet47_recovery_result_ledger_mismatch:{recovered.id}"
            )
    _verify_packet47_recovery_trace_rows(manifest, observability_db)
    return manifest


def _verify_packet47_recovery_trace_rows(
    manifest: Packet47RecoveryManifest,
    observability_db: Path,
) -> None:
    if not observability_db.is_file():
        raise ValueError("packet47_recovery_observability_database_missing")
    row_ids = tuple(item.id for item in manifest.trace_rows)
    placeholders = ",".join("?" for _ in row_ids)
    connection = sqlite3.connect(str(observability_db))
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            f"""
            SELECT id, timestamp, model, task, trace_id, logical_call_id,
                   prompt_tokens, completion_tokens, total_tokens,
                   reasoning_tokens, marginal_cost, latency_s, retry_count,
                   cache_hit, error, schema_hash, response_format_type,
                   finish_reason, messages, response, call_snapshot
            FROM llm_calls
            WHERE id IN ({placeholders})
            ORDER BY id
            """,
            row_ids,
        ).fetchall()
    finally:
        connection.close()
    if tuple(int(row["id"]) for row in rows) != row_ids:
        raise ValueError("packet47_recovery_trace_rows_missing")
    for expected, actual in zip(manifest.trace_rows, rows, strict=True):
        observed = {
            key: actual[key]
            for key in (
                "id",
                "timestamp",
                "model",
                "task",
                "trace_id",
                "logical_call_id",
                "prompt_tokens",
                "completion_tokens",
                "total_tokens",
                "reasoning_tokens",
                "marginal_cost",
                "latency_s",
                "retry_count",
                "cache_hit",
                "error",
                "schema_hash",
                "response_format_type",
                "finish_reason",
            )
        }
        expected_metadata = expected.model_dump(
            exclude={
                "messages_sha256",
                "response_sha256",
                "call_snapshot_sha256",
            }
        )
        if observed != expected_metadata:
            raise ValueError(f"packet47_recovery_trace_metadata_mismatch:{expected.id}")
        for column in ("messages", "response", "call_snapshot"):
            value = actual[column]
            digest = hashlib.sha256(
                (value if isinstance(value, bytes) else str(value).encode("utf-8"))
            ).hexdigest()
            if digest != getattr(expected, f"{column}_sha256"):
                raise ValueError(
                    f"packet47_recovery_trace_payload_mismatch:{expected.id}:{column}"
                )


def _probe_rows(
    human: HumanAnalysisPackage,
    baseline: ExactRegionComparison,
    candidate: ExactRegionComparison,
    application_ids: Sequence[str],
) -> tuple[Packet47ProbeRow, ...]:
    applications = {item.id: item for item in human.applications}
    names = {item.id: item.name for item in human.human_codes}
    return tuple(
        Packet47ProbeRow(
            human_application_id=application_id,
            document_id=applications[application_id].doc_id,
            human_code_name=names[applications[application_id].code_id],
            baseline_disposition=_human_disposition(baseline, application_id),
            candidate_disposition=_human_disposition(candidate, application_id),
        )
        for application_id in application_ids
    )


def _plan303_unmatched_ids(human: HumanAnalysisPackage) -> tuple[str, ...]:
    names = {item.id: item.name for item in human.human_codes}
    ids = tuple(
        item.id
        for item in human.applications
        if item.doc_id == "open-science-interview-a14"
        and names[item.code_id] in {"1. subdisciplines", "3. terminology"}
    )
    if len(ids) != 2:
        raise ValueError("packet47_plan303_probe_count_mismatch")
    return ids


def _human_disposition(
    comparison: ExactRegionComparison,
    application_id: str,
) -> Literal["exact", "partial", "unmatched"]:
    if application_id in comparison.step_down.human_exact:
        return "exact"
    if application_id in comparison.step_down.human_partial:
        return "partial"
    if application_id in comparison.step_down.human_unmatched:
        return "unmatched"
    raise ValueError(f"packet47_human_probe_missing:{application_id}")


def _validate_frozen_baseline(baseline: ExactRegionComparison) -> None:
    expected = {
        "human_total": 73,
        "system_total": 47,
        "human_chars": 26135,
        "system_chars": 35487,
        "intersection_chars": 25472,
        "union_chars": 36150,
    }
    actual = {
        "human_total": baseline.application_counts.human_total,
        "system_total": baseline.application_counts.system_total,
        "human_chars": baseline.character_union.human_chars,
        "system_chars": baseline.character_union.system_chars,
        "intersection_chars": baseline.character_union.intersection_chars,
        "union_chars": baseline.character_union.union_chars,
    }
    if actual != expected:
        raise ValueError(f"packet47_baseline_mismatch:{actual!r}")


def _write_new_json(path: Path, value: BaseModel) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = value.model_dump(mode="json")
    serialized = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    try:
        with path.open("x", encoding="utf-8") as handle:
            handle.write(serialized)
    except FileExistsError as exc:
        raise ValueError(f"packet47_execution_artifact_exists:{path.name}") from exc


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ValueError(f"packet47_artifact_unavailable:{path}") from exc


def _sha256_model(value: BaseModel) -> str:
    serialized = (
        json.dumps(
            value.model_dump(mode="json"),
            ensure_ascii=False,
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()
