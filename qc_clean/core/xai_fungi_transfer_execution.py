"""Checkpointed source-only XAI-FUNGI thematic transfer execution."""

from __future__ import annotations

import hashlib
import json
import math
import os
import shutil
import sqlite3
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal

from llm_client import acall_llm_structured
from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.thematic_coverage import (
    PrimaryCodingUnit,
    run_thematic_coverage_async,
    source_corpus_sha256,
)
from qc_clean.core.transfer_unit_projection import (
    ProjectionConfig,
    ProjectionPackage,
    build_xai_fungi_transfer_preflight,
    project_participant_turn_units,
    verify_xai_fungi_transfer_preflight,
)
from qc_clean.core.xai_fungi_transfer_adapter import (
    AtomicSourceMap,
    BundleManifest as SourceBundleManifest,
)
from qc_clean.schemas.analysis_schemas import (
    CodeHierarchy,
    ThematicCoverageBatchResponse,
)
from qc_clean.schemas.domain import Codebook, ProjectState


MODEL_REQUEST = "gpt-5.6-luna"
EXPECTED_EXECUTION_MODEL = "openrouter/openai/gpt-5.6-luna"
TRACE_ID = "qualitative_coding/xai-fungi-transfer-plan289-v2"
MAX_BUDGET_USD = 10.0
MAX_RETRIES = 2
DISCOVERY_MAX_TOKENS = 10_000
APPLICATION_MAX_TOKENS = 6_000
EXPECTED_DISCOVERY_PROMPT_SHA256 = (
    "ae6d0481acbb6593e2ef8a390f2c1b87360568f3d0a953fd80f20c533a1bc2e5"
)
EXPECTED_UNIT_COUNT = 2273
EXPECTED_APPLICATION_BATCH_COUNT = 95
EXPECTED_INFERENCE_LOGICAL_CALLS = 96
DEFAULT_OBSERVABILITY_DB = Path.home() / "projects" / "data" / "llm_observability.db"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class FrozenSource(_StrictModel):
    source_bundle_manifest_sha256: Sha256
    preflight_bundle_manifest_sha256: Sha256
    source_project_state_sha256: Sha256
    source_atomic_map_sha256: Sha256
    projection_sha256: Sha256
    discovery_prompt_sha256: Sha256
    corpus_sha256: Sha256
    checkpoint_sha256: Sha256


class InferenceContract(_StrictModel):
    requested_model: Literal["gpt-5.6-luna"]
    expected_execution_model: Literal["openrouter/openai/gpt-5.6-luna"]
    trace_id: Literal["qualitative_coding/xai-fungi-transfer-plan289-v2"]
    max_budget_usd: Literal[10.0]
    max_retries: Literal[2]
    discovery_max_tokens: Literal[10000]
    application_max_tokens: Literal[6000]
    application_batch_size: Literal[24]
    expected_application_batch_count: Literal[95]


class FrozenDecision(_StrictModel):
    unit_id: str
    code_ids: list[str]


class FrozenApplication(_StrictModel):
    id: str
    unit_id: str
    code_id: str
    doc_id: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    quote_sha256: Sha256
    speaker: str


class ExecutionLedger(_StrictModel):
    observability_db_sha256: Sha256
    physical_attempt_count: int = Field(ge=1)
    successful_attempt_count: int = Field(ge=1)
    failed_attempt_count: int = Field(ge=0)
    successful_logical_call_count: int = Field(ge=1)
    requested_tasks: list[str]
    execution_models: list[str]
    prompt_tokens: int = Field(ge=0)
    completion_tokens: int = Field(ge=0)
    total_tokens: int = Field(ge=0)
    cost_usd: float = Field(ge=0)
    latency_seconds: float = Field(ge=0)
    retry_count: int = Field(ge=0)
    cache_hit_count: int = Field(ge=0)


class SystemCounts(_StrictModel):
    primary_unit_count: Literal[2273]
    decision_count: Literal[2273]
    coded_unit_count: int = Field(ge=0)
    no_code_unit_count: int = Field(ge=0)
    code_count: int = Field(ge=1)
    application_count: int = Field(ge=0)
    successful_inference_logical_call_count: Literal[96]


class SystemAnalysisPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_system_analysis"]
    package_status: Literal["complete"]
    source: FrozenSource
    contract: InferenceContract
    hierarchy: CodeHierarchy
    codebook: Codebook
    decisions: list[FrozenDecision]
    applications: list[FrozenApplication]
    runner_report: dict[str, Any]
    ledger: ExecutionLedger
    counts: SystemCounts
    human_analysis_opened: Literal[False]
    caveats: list[str]


class SystemBundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_system_analysis_bundle"]
    trace_id: str
    files: dict[str, Sha256]


@dataclass(frozen=True)
class ExecutionInputs:
    state: ProjectState
    atomic: AtomicSourceMap
    units: tuple[PrimaryCodingUnit, ...]
    projection: dict[str, Any]
    discovery_prompt: str
    source_bundle_manifest_sha256: str
    preflight_bundle_manifest_sha256: str
    source_project_state_sha256: str
    source_atomic_map_sha256: str
    projection_sha256: str
    corpus_sha256: str


def load_xai_fungi_execution_inputs(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
) -> ExecutionInputs:
    """Reproduce exact source-only inference inputs without human analysis."""
    source_root = Path(source_bundle_dir)
    preflight_root = Path(preflight_dir)
    verify_xai_fungi_transfer_preflight(preflight_root, source_root)
    preflight = build_xai_fungi_transfer_preflight(source_root)
    if _sha256_text(preflight.discovery_prompt) != EXPECTED_DISCOVERY_PROMPT_SHA256:
        raise ValueError("XAI-FUNGI discovery prompt hash drift")
    projection = ProjectionPackage.model_validate(preflight.projection)
    config = ProjectionConfig.model_validate(projection.config)
    if (
        config.application_batch_size != 24
        or projection.counts.primary_unit_count != EXPECTED_UNIT_COUNT
    ):
        raise ValueError("XAI-FUNGI frozen projection topology drift")

    source_manifest = SourceBundleManifest.model_validate(
        _read_json_object(source_root / "bundle_manifest.json")
    )
    state_relative = f"projects/{source_manifest.project_id}.json"
    state_payload = _read_json_object(source_root / state_relative)
    state = ProjectState.model_validate(state_payload)
    atomic = AtomicSourceMap.model_validate(
        _read_json_object(source_root / "atomic_source_map.json")
    )
    participants = sorted(
        {
            participant
            for document in state.corpus.documents
            for participant in document.metadata["source_participant_ids"]
        }
    )
    projected = project_participant_turn_units(
        state,
        atomic,
        participant_ids=participants,
        max_primary_chars=config.max_primary_chars,
        max_preceding_context_chars=config.max_preceding_context_chars,
        max_continuation_context_chars=config.max_continuation_context_chars,
    )
    if [record.model_dump(mode="json") for record in projected.records] != [
        record.model_dump(mode="json") for record in projection.units
    ]:
        raise ValueError("XAI-FUNGI projected unit records do not reproduce")
    if math.ceil(len(projected.units) / config.application_batch_size) != 95:
        raise ValueError("XAI-FUNGI application batch topology drift")
    return ExecutionInputs(
        state=state,
        atomic=atomic,
        units=projected.units,
        projection=preflight.projection,
        discovery_prompt=preflight.discovery_prompt,
        source_bundle_manifest_sha256=_sha256_file(
            source_root / "bundle_manifest.json"
        ),
        preflight_bundle_manifest_sha256=_sha256_file(
            preflight_root / "bundle_manifest.json"
        ),
        source_project_state_sha256=_sha256_jsonable(state_payload),
        source_atomic_map_sha256=_sha256_jsonable(atomic.model_dump(mode="json")),
        projection_sha256=_sha256_jsonable(preflight.projection),
        corpus_sha256=source_corpus_sha256(state.corpus.documents),
    )


async def run_xai_fungi_transfer_inference(
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    checkpoint_file: Path | str,
    *,
    observability_db: Path | str = DEFAULT_OBSERVABILITY_DB,
) -> dict[str, Any]:
    """Run/resume frozen inference and return a complete verified package."""
    inputs = load_xai_fungi_execution_inputs(source_bundle_dir, preflight_dir)
    discovery_normalizations: list[dict[str, int | str]] = []

    async def discovery_selector(**kwargs: Any) -> CodeHierarchy:
        _require_selector_contract(kwargs)
        parsed, _meta = await _structured_call(
            prompt=kwargs["prompt"],
            schema=CodeHierarchy,
            task="qualitative_coding.xai_fungi.discovery",
            temperature=1.0,
            max_tokens=DISCOVERY_MAX_TOKENS,
        )
        hierarchy, normalization = _normalize_discovery_hierarchy(parsed)
        if normalization is not None:
            discovery_normalizations.append(normalization)
        return hierarchy

    async def application_selector(**kwargs: Any) -> ThematicCoverageBatchResponse:
        _require_selector_contract(kwargs)
        parsed, _meta = await _structured_call(
            prompt=kwargs["prompt"],
            schema=ThematicCoverageBatchResponse,
            task="qualitative_coding.xai_fungi.coverage_application",
            temperature=0.0,
            max_tokens=APPLICATION_MAX_TOKENS,
        )
        return ThematicCoverageBatchResponse.model_validate(parsed)

    result = await run_thematic_coverage_async(
        inputs.units,
        discovery_prompt=inputs.discovery_prompt,
        source_sha256=inputs.corpus_sha256,
        model_name=MODEL_REQUEST,
        trace_id=TRACE_ID,
        max_budget=MAX_BUDGET_USD,
        checkpoint_file=checkpoint_file,
        batch_size=24,
        discovery_selector=discovery_selector,
        application_selector=application_selector,
    )
    checkpoint_path = Path(checkpoint_file)
    if not checkpoint_path.is_file():
        raise ValueError("Complete inference did not produce a checkpoint")
    ledger = read_execution_ledger(observability_db, trace_id=TRACE_ID)
    _validate_inference_ledger(ledger)
    unit_by_id = {unit.unit_id: unit for unit in inputs.units}
    decisions = [
        FrozenDecision(unit_id=row.unit_id, code_ids=list(row.code_ids))
        for row in result.decisions
    ]
    applications: list[FrozenApplication] = []
    for decision in decisions:
        unit = unit_by_id[decision.unit_id]
        for code_id in decision.code_ids:
            applications.append(
                FrozenApplication(
                    id=_stable_id("application", decision.unit_id, code_id),
                    unit_id=decision.unit_id,
                    code_id=code_id,
                    doc_id=unit.doc_id,
                    start_char=unit.start_char,
                    end_char=unit.end_char,
                    quote_sha256=_sha256_text(unit.primary_text),
                    speaker=unit.speaker,
                )
            )
    coded = sum(bool(row.code_ids) for row in decisions)
    package = SystemAnalysisPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_system_analysis",
        package_status="complete",
        source={
            "source_bundle_manifest_sha256": inputs.source_bundle_manifest_sha256,
            "preflight_bundle_manifest_sha256": inputs.preflight_bundle_manifest_sha256,
            "source_project_state_sha256": inputs.source_project_state_sha256,
            "source_atomic_map_sha256": inputs.source_atomic_map_sha256,
            "projection_sha256": inputs.projection_sha256,
            "discovery_prompt_sha256": _sha256_text(inputs.discovery_prompt),
            "corpus_sha256": inputs.corpus_sha256,
            "checkpoint_sha256": _sha256_file(checkpoint_path),
        },
        contract=_inference_contract(),
        hierarchy=result.hierarchy,
        codebook=result.codebook,
        decisions=decisions,
        applications=applications,
        runner_report={
            **result.run_report,
            "selector_normalizations": discovery_normalizations,
        },
        ledger=ledger,
        counts={
            "primary_unit_count": len(inputs.units),
            "decision_count": len(decisions),
            "coded_unit_count": coded,
            "no_code_unit_count": len(decisions) - coded,
            "code_count": len(result.codebook.codes),
            "application_count": len(applications),
            "successful_inference_logical_call_count": ledger.successful_logical_call_count,
        },
        human_analysis_opened=False,
        caveats=[
            "Source-only thematic component inference; human analysis was not opened.",
            "Whole primary turns are exact anchors but not narrow evidence cores.",
            "Public Polish corpus; contamination and translation-quality limits remain.",
            "Complete execution is not application validity, expert parity, or methodological validity.",
        ],
    ).model_dump(mode="json")
    _validate_system_package(package, inputs=inputs)
    return package


def write_xai_fungi_system_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write a complete system-analysis bundle."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"XAI-FUNGI system output already exists: {root}")
    parsed = SystemAnalysisPackage.model_validate(package)
    payload = _json_bytes(parsed.model_dump(mode="json"))
    manifest = SystemBundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_system_analysis_bundle",
        trace_id=parsed.contract.trace_id,
        files={"system_analysis.json": _sha256_bytes(payload)},
    )
    files = {
        "system_analysis.json": payload,
        "bundle_manifest.json": _json_bytes(manifest.model_dump(mode="json")),
    }
    root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{root.name}.", dir=root.parent))
    try:
        for name, value in files.items():
            (temporary / name).write_bytes(value)
        os.replace(temporary, root)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {
        "output_dir": str(root),
        **verify_xai_fungi_system_bundle(root),
    }


def verify_xai_fungi_system_bundle(
    system_bundle_dir: Path | str,
    source_bundle_dir: Path | str | None = None,
    preflight_dir: Path | str | None = None,
    checkpoint_file: Path | str | None = None,
) -> dict[str, Any]:
    """Verify hashes and optionally reproduce all source anchors."""
    root = Path(system_bundle_dir)
    manifest = SystemBundleManifest.model_validate(
        _read_json_object(root / "bundle_manifest.json")
    )
    expected_files = set(manifest.files) | {"bundle_manifest.json"}
    actual_files = {path.name for path in root.iterdir() if path.is_file()}
    if actual_files != expected_files:
        raise ValueError("XAI-FUNGI system bundle file set mismatch")
    for name, expected_hash in manifest.files.items():
        if _sha256_file(root / name) != expected_hash:
            raise ValueError(f"XAI-FUNGI system bundle hash mismatch for {name}")
    package = SystemAnalysisPackage.model_validate(
        _read_json_object(root / "system_analysis.json")
    )
    if package.contract.trace_id != manifest.trace_id:
        raise ValueError("XAI-FUNGI system bundle trace mismatch")
    inputs = None
    if (source_bundle_dir is None) != (preflight_dir is None):
        raise ValueError("Source bundle and preflight must be supplied together")
    if source_bundle_dir is not None and preflight_dir is not None:
        inputs = load_xai_fungi_execution_inputs(source_bundle_dir, preflight_dir)
    _validate_system_package(package.model_dump(mode="json"), inputs=inputs)
    if checkpoint_file is not None:
        if _sha256_file(Path(checkpoint_file)) != package.source.checkpoint_sha256:
            raise ValueError("XAI-FUNGI system checkpoint hash mismatch")
    return {
        "status": "ok",
        "trace_id": package.contract.trace_id,
        "files": dict(sorted(manifest.files.items())),
        **package.counts.model_dump(mode="json"),
        "cost_usd": package.ledger.cost_usd,
        "total_tokens": package.ledger.total_tokens,
        "latency_seconds": package.ledger.latency_seconds,
    }


def read_execution_ledger(
    observability_db: Path | str,
    *,
    trace_id: str,
) -> ExecutionLedger:
    """Read aggregate-only observability for one exact trace."""
    path = Path(observability_db)
    if not path.is_file():
        raise ValueError(f"Observability database is missing: {path}")
    try:
        connection = sqlite3.connect(str(path))
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT model, prompt_tokens, completion_tokens, total_tokens, cost,
                   marginal_cost, cache_hit, latency_s, error, task,
                   retry_count, logical_call_id
            FROM llm_calls
            WHERE trace_id = ?
            ORDER BY id
            """,
            (trace_id,),
        ).fetchall()
    except sqlite3.Error as exc:
        raise ValueError(f"Could not read observability ledger: {exc}") from exc
    finally:
        if "connection" in locals():
            connection.close()
    if not rows:
        raise ValueError(f"Observability ledger has no rows for trace {trace_id!r}")
    successful = [row for row in rows if not row["error"]]
    logical_ids = {
        str(row["logical_call_id"]) for row in successful if row["logical_call_id"]
    }
    if len(logical_ids) != len(successful):
        raise ValueError("Successful observability rows lack unique logical call IDs")
    return ExecutionLedger(
        observability_db_sha256=_sha256_file(path),
        physical_attempt_count=len(rows),
        successful_attempt_count=len(successful),
        failed_attempt_count=len(rows) - len(successful),
        successful_logical_call_count=len(logical_ids),
        requested_tasks=sorted({str(row["task"]) for row in successful}),
        execution_models=sorted({str(row["model"]) for row in successful}),
        prompt_tokens=sum(int(row["prompt_tokens"] or 0) for row in rows),
        completion_tokens=sum(int(row["completion_tokens"] or 0) for row in rows),
        total_tokens=sum(int(row["total_tokens"] or 0) for row in rows),
        cost_usd=sum(
            float(
                row["marginal_cost"]
                if row["marginal_cost"] is not None
                else row["cost"] or 0
            )
            for row in rows
        ),
        latency_seconds=sum(float(row["latency_s"] or 0) for row in rows),
        retry_count=sum(int(row["retry_count"] or 0) for row in rows),
        cache_hit_count=sum(bool(row["cache_hit"]) for row in rows),
    )


async def _structured_call(
    *,
    prompt: str,
    schema: type[BaseModel],
    task: str,
    temperature: float,
    max_tokens: int,
) -> tuple[BaseModel, Any]:
    messages = [
        {
            "role": "system",
            "content": (
                "You are an expert at extracting structured information from text. "
                "Return your response as valid JSON that matches the provided schema."
            ),
        },
        {"role": "user", "content": prompt},
    ]
    parsed, meta = await acall_llm_structured(
        MODEL_REQUEST,
        messages,
        model_justification=(
            "GPT-5.6 Luna is the preregistered subject route for the XAI-fungi "
            "transfer execution."
        ),
        response_model=schema,
        num_retries=MAX_RETRIES,
        task=task,
        trace_id=TRACE_ID,
        max_budget=MAX_BUDGET_USD,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    execution_model = meta.execution_model or meta.resolved_model or meta.model
    if execution_model != EXPECTED_EXECUTION_MODEL:
        raise ValueError(f"Unexpected XAI-FUNGI execution route: {execution_model!r}")
    return parsed, meta


def _validate_system_package(
    package: dict[str, Any],
    *,
    inputs: ExecutionInputs | None,
) -> None:
    parsed = SystemAnalysisPackage.model_validate(package)
    if parsed.contract != InferenceContract(**_inference_contract()):
        raise ValueError("XAI-FUNGI inference contract drift")
    _validate_inference_ledger(parsed.ledger)
    code_ids = {code.id for code in parsed.codebook.codes}
    if not code_ids or len(code_ids) != len(parsed.codebook.codes):
        raise ValueError("XAI-FUNGI system code IDs are empty or duplicated")
    decisions = {row.unit_id: row for row in parsed.decisions}
    if len(decisions) != EXPECTED_UNIT_COUNT:
        raise ValueError("XAI-FUNGI system decision cardinality mismatch")
    for decision in decisions.values():
        if len(decision.code_ids) != len(set(decision.code_ids)):
            raise ValueError(f"Duplicate code decision: {decision.unit_id}")
        if not set(decision.code_ids) <= code_ids:
            raise ValueError(f"Unknown code decision: {decision.unit_id}")
    applications_by_pair: dict[tuple[str, str], FrozenApplication] = {}
    for application in parsed.applications:
        key = (application.unit_id, application.code_id)
        if key in applications_by_pair:
            raise ValueError("Duplicate XAI-FUNGI system application")
        applications_by_pair[key] = application
    expected_pairs = {
        (decision.unit_id, code_id)
        for decision in parsed.decisions
        for code_id in decision.code_ids
    }
    if set(applications_by_pair) != expected_pairs:
        raise ValueError("XAI-FUNGI application set differs from decisions")
    actual_counts = {
        "primary_unit_count": EXPECTED_UNIT_COUNT,
        "decision_count": len(parsed.decisions),
        "coded_unit_count": sum(bool(row.code_ids) for row in parsed.decisions),
        "no_code_unit_count": sum(not row.code_ids for row in parsed.decisions),
        "code_count": len(parsed.codebook.codes),
        "application_count": len(parsed.applications),
        "successful_inference_logical_call_count": parsed.ledger.successful_logical_call_count,
    }
    if actual_counts != parsed.counts.model_dump(mode="json"):
        raise ValueError("XAI-FUNGI system count drift")
    if inputs is not None:
        expected_sources = {
            "source_bundle_manifest_sha256": inputs.source_bundle_manifest_sha256,
            "preflight_bundle_manifest_sha256": inputs.preflight_bundle_manifest_sha256,
            "source_project_state_sha256": inputs.source_project_state_sha256,
            "source_atomic_map_sha256": inputs.source_atomic_map_sha256,
            "projection_sha256": inputs.projection_sha256,
            "discovery_prompt_sha256": _sha256_text(inputs.discovery_prompt),
            "corpus_sha256": inputs.corpus_sha256,
        }
        for key, value in expected_sources.items():
            if getattr(parsed.source, key) != value:
                raise ValueError(f"XAI-FUNGI frozen source drift: {key}")
        units = {unit.unit_id: unit for unit in inputs.units}
        if set(decisions) != set(units):
            raise ValueError("XAI-FUNGI decisions do not cover exact projected units")
        for key, application in applications_by_pair.items():
            unit = units[application.unit_id]
            if (
                application.doc_id != unit.doc_id
                or application.start_char != unit.start_char
                or application.end_char != unit.end_char
                or application.speaker != unit.speaker
                or application.quote_sha256 != _sha256_text(unit.primary_text)
                or application.id
                != _stable_id("application", application.unit_id, application.code_id)
            ):
                raise ValueError(f"XAI-FUNGI application anchor drift: {key}")


def _validate_inference_ledger(ledger: ExecutionLedger) -> None:
    if ledger.successful_logical_call_count != EXPECTED_INFERENCE_LOGICAL_CALLS:
        raise ValueError(
            "XAI-FUNGI inference logical call count is incomplete: "
            f"{ledger.successful_logical_call_count}"
        )
    if ledger.execution_models != [EXPECTED_EXECUTION_MODEL]:
        raise ValueError(f"XAI-FUNGI execution model drift: {ledger.execution_models}")
    expected_tasks = [
        "qualitative_coding.xai_fungi.coverage_application",
        "qualitative_coding.xai_fungi.discovery",
    ]
    if ledger.requested_tasks != expected_tasks:
        raise ValueError(f"XAI-FUNGI inference task drift: {ledger.requested_tasks}")
    if ledger.cost_usd > MAX_BUDGET_USD:
        raise ValueError("XAI-FUNGI inference exceeded the frozen trace budget")


def _require_selector_contract(kwargs: dict[str, Any]) -> None:
    if (
        kwargs.get("model_name") != MODEL_REQUEST
        or kwargs.get("trace_id") != TRACE_ID
        or kwargs.get("max_budget") != MAX_BUDGET_USD
    ):
        raise ValueError("XAI-FUNGI selector contract drift")


def _normalize_discovery_hierarchy(
    response: CodeHierarchy | dict[str, Any],
) -> tuple[CodeHierarchy, dict[str, int | str] | None]:
    """Repair only the redundant hierarchy count, retaining all semantic fields."""
    hierarchy = CodeHierarchy.model_validate(response)
    actual_count = len(hierarchy.codes)
    if hierarchy.total_codes == actual_count:
        return hierarchy, None
    normalization: dict[str, int | str] = {
        "field": "total_codes",
        "reported_value": hierarchy.total_codes,
        "normalized_value": actual_count,
        "rule": "set_redundant_total_to_exact_code_list_length",
    }
    return hierarchy.model_copy(update={"total_codes": actual_count}), normalization


def _inference_contract() -> dict[str, Any]:
    return {
        "requested_model": MODEL_REQUEST,
        "expected_execution_model": EXPECTED_EXECUTION_MODEL,
        "trace_id": TRACE_ID,
        "max_budget_usd": MAX_BUDGET_USD,
        "max_retries": MAX_RETRIES,
        "discovery_max_tokens": DISCOVERY_MAX_TOKENS,
        "application_max_tokens": APPLICATION_MAX_TOKENS,
        "application_batch_size": 24,
        "expected_application_batch_count": EXPECTED_APPLICATION_BATCH_COUNT,
    }


def _stable_id(kind: str, *values: str) -> str:
    return f"xai-fungi-{kind}-{hashlib.sha256(chr(0).join(values).encode()).hexdigest()[:24]}"


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"Could not hash {path}: {exc}") from exc


def _sha256_jsonable(value: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    )


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read strict JSON object {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result
