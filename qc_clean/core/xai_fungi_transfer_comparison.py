"""Aggregate-only XAI-FUNGI thematic transfer comparison."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.open_science_end_to_end_comparison import (
    SemanticItem,
    SemanticJudgeResponse,
    build_dual_orientation_prompts,
    lexical_baseline,
    validate_semantic_judge_response,
)
from qc_clean.core.xai_fungi_transfer_adapter import (
    BundleManifest as SourceBundleManifest,
    HumanAnalysisPackage,
)
from qc_clean.core.xai_fungi_transfer_execution import (
    EXPECTED_EXECUTION_MODEL,
    MAX_BUDGET_USD,
    MODEL_REQUEST,
    TRACE_ID,
    ExecutionLedger,
    SystemAnalysisPackage,
    _structured_call,
    load_xai_fungi_execution_inputs,
    read_execution_ledger,
    verify_xai_fungi_system_bundle,
)


PROTOCOL_SEED = "plan289-xai-fungi-code-alignment-v1"
EXPECTED_TOTAL_LOGICAL_CALLS = 98
SEMANTIC_MAX_TOKENS = 10_000


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class SemanticResponseRecord(_StrictModel):
    orientation: Literal["left_as_a", "right_as_a"]
    prompt_sha256: Sha256
    response: SemanticJudgeResponse


class ReciprocalAlignment(_StrictModel):
    system_code_id: str
    human_code_id: str
    system_to_human_relation: Literal["strong", "partial"] | None
    human_to_system_relation: Literal["strong", "partial"] | None
    alignment_class: Literal[
        "reciprocal_strong",
        "reciprocal_partial",
        "system_to_human_only",
        "human_to_system_only",
    ]


class PrevalenceRow(_StrictModel):
    system_code_id: str
    human_code_id: str
    evaluated_participant_count: int = Field(ge=1)
    excluded_missing_human_row_count: int = Field(ge=0)
    true_positive: int = Field(ge=0)
    false_positive: int = Field(ge=0)
    false_negative: int = Field(ge=0)
    true_negative: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None
    system_prevalence: float
    human_prevalence: float


class MacroMetrics(_StrictModel):
    pair_count: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None


class MicroMetrics(_StrictModel):
    pair_count: int = Field(ge=0)
    evaluated_pair_participant_count: int = Field(ge=0)
    true_positive: int = Field(ge=0)
    false_positive: int = Field(ge=0)
    false_negative: int = Field(ge=0)
    true_negative: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None


class SemanticCoverage(_StrictModel):
    system_code_count: int = Field(ge=1)
    human_code_count: int = Field(ge=1)
    reciprocal_strong_pair_count: int = Field(ge=0)
    aligned_system_code_count: int = Field(ge=0)
    aligned_human_code_count: int = Field(ge=0)
    system_code_coverage: float
    human_code_coverage: float


class ComparisonCounts(_StrictModel):
    semantic_orientation_count: Literal[2]
    alignment_pair_count: int = Field(ge=0)
    reciprocal_strong_pair_count: int = Field(ge=0)
    prevalence_pair_count: int = Field(ge=0)
    successful_total_logical_call_count: Literal[98]


class TransferComparisonPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_transfer_comparison"]
    system_bundle_manifest_sha256: Sha256
    human_analysis_sha256: Sha256
    protocol_seed: Literal["plan289-xai-fungi-code-alignment-v1"]
    model_request: Literal["gpt-5.6-luna"]
    execution_model: Literal["openrouter/openai/gpt-5.6-luna"]
    trace_id: Literal["qualitative_coding/xai-fungi-transfer-plan289-v2"]
    max_budget_usd: Literal[10.0]
    semantic_checkpoint_sha256: Sha256
    semantic_inputs_sha256: Sha256
    semantic_prompts: dict[str, Any]
    lexical_baseline: list[dict[str, Any]]
    semantic_responses: list[SemanticResponseRecord]
    alignments: list[ReciprocalAlignment]
    prevalence_rows: list[PrevalenceRow]
    macro_metrics: MacroMetrics
    micro_metrics: MicroMetrics
    semantic_coverage: SemanticCoverage
    ledger: ExecutionLedger
    counts: ComparisonCounts
    occurrence_counts_used_in_scoring: Literal[False]
    context_counts_used_in_scoring: Literal[False]
    caveats: list[str]


class ComparisonBundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_transfer_comparison_bundle"]
    trace_id: str
    files: dict[str, Sha256]


async def run_xai_fungi_transfer_comparison(
    system_bundle_dir: Path | str,
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
    semantic_checkpoint_file: Path | str,
    *,
    observability_db: Path | str,
) -> dict[str, Any]:
    """Open human outcomes only after verifying the complete system package."""
    verify_xai_fungi_system_bundle(
        system_bundle_dir,
        source_bundle_dir,
        preflight_dir,
    )
    system_root = Path(system_bundle_dir)
    source_root = Path(source_bundle_dir)
    system = SystemAnalysisPackage.model_validate(
        _read_json_object(system_root / "system_analysis.json")
    )
    source_manifest = SourceBundleManifest.model_validate(
        _read_json_object(source_root / "bundle_manifest.json")
    )
    human_expected_hash = source_manifest.files.get("human_analysis.json")
    if human_expected_hash is None:
        raise ValueError("Source bundle does not bind human_analysis.json")
    human_path = source_root / "human_analysis.json"
    if _sha256_file(human_path) != human_expected_hash:
        raise ValueError("Human-analysis file hash mismatch")
    human = HumanAnalysisPackage.model_validate(_read_json_object(human_path))
    if human.project_state_sha256 != system.source.source_project_state_sha256:
        raise ValueError("Human and system source ProjectState hashes differ")

    system_items = sorted(
        [
            SemanticItem(
                id=code.id,
                title=code.name,
                description=" ".join(
                    value for value in (code.description, code.definition) if value
                )
                or code.name,
            )
            for code in system.codebook.codes
        ],
        key=lambda item: item.id,
    )
    human_items = sorted(
        [
            SemanticItem(
                id=code.id, title=code.path, description=code.memo or code.path
            )
            for code in human.human_codes
        ],
        key=lambda item: item.id,
    )
    semantic_inputs = {
        "system_codes": [item.model_dump(mode="json") for item in system_items],
        "human_codes": [item.model_dump(mode="json") for item in human_items],
    }
    prompts = build_dual_orientation_prompts(
        system_items,
        human_items,
        comparison_kind="code_category",
        protocol_seed=PROTOCOL_SEED,
    )
    semantic_inputs_sha256 = _sha256_jsonable(semantic_inputs)
    checkpoint_path = Path(semantic_checkpoint_file)
    responses = _load_semantic_checkpoint(
        checkpoint_path,
        system_bundle_manifest_sha256=_sha256_file(
            system_root / "bundle_manifest.json"
        ),
        human_analysis_sha256=_sha256_file(human_path),
        semantic_inputs_sha256=semantic_inputs_sha256,
        prompts=prompts,
    )
    completed_orientations = {row.orientation for row in responses}
    for record in prompts["records"]:
        if record["orientation"] in completed_orientations:
            continue
        left_as_a = record["orientation"] == "left_as_a"
        a = system_items if left_as_a else human_items
        b = human_items if left_as_a else system_items
        parsed, _meta = await _structured_call(
            prompt=record["prompt"],
            schema=SemanticJudgeResponse,
            task="qualitative_coding.xai_fungi.semantic_alignment",
            temperature=0.0,
            max_tokens=SEMANTIC_MAX_TOKENS,
        )
        validated = validate_semantic_judge_response(
            parsed,
            item_a_ids=[item.id for item in a],
            item_b_ids=[item.id for item in b],
        )
        responses.append(
            SemanticResponseRecord(
                orientation=record["orientation"],
                prompt_sha256=record["prompt_sha256"],
                response=validated,
            )
        )
        _write_semantic_checkpoint(
            checkpoint_path,
            system_bundle_manifest_sha256=_sha256_file(
                system_root / "bundle_manifest.json"
            ),
            human_analysis_sha256=_sha256_file(human_path),
            semantic_inputs_sha256=semantic_inputs_sha256,
            prompts=prompts,
            responses=responses,
        )
        completed_orientations.add(record["orientation"])
    if not checkpoint_path.is_file():
        raise ValueError("Semantic comparison did not produce a checkpoint")
    alignments = _reciprocal_alignments(responses)
    inputs = load_xai_fungi_execution_inputs(source_root, preflight_dir)
    prevalence_rows = _participant_prevalence(
        system,
        human,
        alignments,
        unit_speakers={unit.unit_id: unit.speaker for unit in inputs.units},
    )
    ledger = read_execution_ledger(observability_db, trace_id=TRACE_ID)
    _validate_comparison_ledger(ledger)
    strong = [row for row in alignments if row.alignment_class == "reciprocal_strong"]
    system_aligned = {row.system_code_id for row in strong}
    human_aligned = {row.human_code_id for row in strong}
    package = TransferComparisonPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_comparison",
        system_bundle_manifest_sha256=_sha256_file(
            system_root / "bundle_manifest.json"
        ),
        human_analysis_sha256=_sha256_file(human_path),
        protocol_seed=PROTOCOL_SEED,
        model_request=MODEL_REQUEST,
        execution_model=EXPECTED_EXECUTION_MODEL,
        trace_id=TRACE_ID,
        max_budget_usd=MAX_BUDGET_USD,
        semantic_checkpoint_sha256=_sha256_file(checkpoint_path),
        semantic_inputs_sha256=semantic_inputs_sha256,
        semantic_prompts=prompts,
        lexical_baseline=lexical_baseline(system_items, human_items),
        semantic_responses=responses,
        alignments=alignments,
        prevalence_rows=prevalence_rows,
        macro_metrics=_macro_metrics(prevalence_rows),
        micro_metrics=_micro_metrics(prevalence_rows),
        semantic_coverage={
            "system_code_count": len(system_items),
            "human_code_count": len(human_items),
            "reciprocal_strong_pair_count": len(strong),
            "aligned_system_code_count": len(system_aligned),
            "aligned_human_code_count": len(human_aligned),
            "system_code_coverage": len(system_aligned) / len(system_items),
            "human_code_coverage": len(human_aligned) / len(human_items),
        },
        ledger=ledger,
        counts={
            "semantic_orientation_count": 2,
            "alignment_pair_count": len(alignments),
            "reciprocal_strong_pair_count": len(strong),
            "prevalence_pair_count": len(prevalence_rows),
            "successful_total_logical_call_count": ledger.successful_logical_call_count,
        },
        occurrence_counts_used_in_scoring=False,
        context_counts_used_in_scoring=False,
        caveats=[
            "Only reciprocal-strong semantic pairs enter prevalence diagnostics.",
            "Missing human participant/code rows are unknown and excluded, never zero.",
            "Released occurrence/context counts are not commensurate with system turn counts.",
            "Public aggregate comparison is not D3, agreement, validity, parity, or superiority evidence.",
        ],
    ).model_dump(mode="json")
    _validate_comparison_package(
        package,
        system=system,
        human=human,
        unit_speakers={unit.unit_id: unit.speaker for unit in inputs.units},
    )
    return package


def write_xai_fungi_comparison_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write a complete comparison bundle."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"XAI-FUNGI comparison output already exists: {root}")
    parsed = TransferComparisonPackage.model_validate(package)
    _validate_comparison_package(parsed.model_dump(mode="json"))
    payload = _json_bytes(parsed.model_dump(mode="json"))
    manifest = ComparisonBundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_comparison_bundle",
        trace_id=parsed.trace_id,
        files={"comparison.json": _sha256_bytes(payload)},
    )
    files = {
        "comparison.json": payload,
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
        **verify_xai_fungi_comparison_bundle(root),
    }


def verify_xai_fungi_comparison_bundle(
    comparison_dir: Path | str,
    semantic_checkpoint_file: Path | str | None = None,
) -> dict[str, Any]:
    """Verify comparison file hashes and internal deterministic relations."""
    root = Path(comparison_dir)
    manifest = ComparisonBundleManifest.model_validate(
        _read_json_object(root / "bundle_manifest.json")
    )
    if {path.name for path in root.iterdir() if path.is_file()} != {
        *manifest.files,
        "bundle_manifest.json",
    }:
        raise ValueError("XAI-FUNGI comparison bundle file set mismatch")
    for name, expected_hash in manifest.files.items():
        if _sha256_file(root / name) != expected_hash:
            raise ValueError(f"XAI-FUNGI comparison hash mismatch for {name}")
    package = TransferComparisonPackage.model_validate(
        _read_json_object(root / "comparison.json")
    )
    if package.trace_id != manifest.trace_id:
        raise ValueError("XAI-FUNGI comparison trace mismatch")
    _validate_comparison_package(package.model_dump(mode="json"))
    if semantic_checkpoint_file is not None:
        if (
            _sha256_file(Path(semantic_checkpoint_file))
            != package.semantic_checkpoint_sha256
        ):
            raise ValueError("XAI-FUNGI semantic checkpoint hash mismatch")
    return {
        "status": "ok",
        "trace_id": package.trace_id,
        "files": dict(sorted(manifest.files.items())),
        **package.counts.model_dump(mode="json"),
        **package.semantic_coverage.model_dump(mode="json"),
        "macro_metrics": package.macro_metrics.model_dump(mode="json"),
        "micro_metrics": package.micro_metrics.model_dump(mode="json"),
        "cost_usd": package.ledger.cost_usd,
        "total_tokens": package.ledger.total_tokens,
    }


def _reciprocal_alignments(
    responses: list[SemanticResponseRecord],
) -> list[ReciprocalAlignment]:
    if {row.orientation for row in responses} != {"left_as_a", "right_as_a"}:
        raise ValueError("Both semantic orientations are required")
    left = next(row for row in responses if row.orientation == "left_as_a")
    right = next(row for row in responses if row.orientation == "right_as_a")
    forward = {
        (row.item_a_id, match.item_b_id): match.relation
        for row in left.response.rows
        for match in row.matches
    }
    reverse = {
        (match.item_b_id, row.item_a_id): match.relation
        for row in right.response.rows
        for match in row.matches
    }
    pairs = sorted(set(forward) | set(reverse))
    result: list[ReciprocalAlignment] = []
    for system_id, human_id in pairs:
        forward_relation = forward.get((system_id, human_id))
        reverse_relation = reverse.get((system_id, human_id))
        if forward_relation == reverse_relation == "strong":
            alignment_class = "reciprocal_strong"
        elif forward_relation is not None and reverse_relation is not None:
            alignment_class = "reciprocal_partial"
        elif forward_relation is not None:
            alignment_class = "system_to_human_only"
        else:
            alignment_class = "human_to_system_only"
        result.append(
            ReciprocalAlignment(
                system_code_id=system_id,
                human_code_id=human_id,
                system_to_human_relation=forward_relation,
                human_to_system_relation=reverse_relation,
                alignment_class=alignment_class,
            )
        )
    return result


def _participant_prevalence(
    system: SystemAnalysisPackage,
    human: HumanAnalysisPackage,
    alignments: list[ReciprocalAlignment],
    *,
    unit_speakers: dict[str, str],
) -> list[PrevalenceRow]:
    system_positive: dict[str, set[str]] = {}
    for decision in system.decisions:
        participant = unit_speakers.get(decision.unit_id)
        if participant is None:
            raise ValueError(f"Unknown system decision unit: {decision.unit_id}")
        for code_id in decision.code_ids:
            system_positive.setdefault(code_id, set()).add(participant)
    all_participants = {row.participant_id for row in human.aggregate_rows}
    human_by_code: dict[str, dict[str, bool]] = {}
    for row in human.aggregate_rows:
        human_by_code.setdefault(row.code_id, {})[row.participant_id] = (
            row.total_occurrences > 0
        )
    result: list[PrevalenceRow] = []
    for alignment in alignments:
        if alignment.alignment_class != "reciprocal_strong":
            continue
        observed = human_by_code.get(alignment.human_code_id)
        if not observed:
            raise ValueError(
                f"Aligned human code has no released rows: {alignment.human_code_id}"
            )
        system_participants = system_positive.get(alignment.system_code_id, set())
        tp = fp = fn = tn = 0
        for participant, human_positive in observed.items():
            predicted = participant in system_participants
            if predicted and human_positive:
                tp += 1
            elif predicted:
                fp += 1
            elif human_positive:
                fn += 1
            else:
                tn += 1
        evaluated = len(observed)
        precision = _ratio(tp, tp + fp)
        recall = _ratio(tp, tp + fn)
        result.append(
            PrevalenceRow(
                system_code_id=alignment.system_code_id,
                human_code_id=alignment.human_code_id,
                evaluated_participant_count=evaluated,
                excluded_missing_human_row_count=len(all_participants) - evaluated,
                true_positive=tp,
                false_positive=fp,
                false_negative=fn,
                true_negative=tn,
                precision=precision,
                recall=recall,
                f1=(
                    None
                    if precision is None or recall is None or precision + recall == 0
                    else 2 * precision * recall / (precision + recall)
                ),
                specificity=_ratio(tn, tn + fp),
                system_prevalence=(tp + fp) / evaluated,
                human_prevalence=(tp + fn) / evaluated,
            )
        )
    return result


def _macro_metrics(rows: list[PrevalenceRow]) -> MacroMetrics:
    return MacroMetrics(
        pair_count=len(rows),
        precision=_mean_defined([row.precision for row in rows]),
        recall=_mean_defined([row.recall for row in rows]),
        f1=_mean_defined([row.f1 for row in rows]),
        specificity=_mean_defined([row.specificity for row in rows]),
    )


def _micro_metrics(rows: list[PrevalenceRow]) -> MicroMetrics:
    tp = sum(row.true_positive for row in rows)
    fp = sum(row.false_positive for row in rows)
    fn = sum(row.false_negative for row in rows)
    tn = sum(row.true_negative for row in rows)
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    return MicroMetrics(
        pair_count=len(rows),
        evaluated_pair_participant_count=tp + fp + fn + tn,
        true_positive=tp,
        false_positive=fp,
        false_negative=fn,
        true_negative=tn,
        precision=precision,
        recall=recall,
        f1=(
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        ),
        specificity=_ratio(tn, tn + fp),
    )


def _validate_comparison_package(
    package: dict[str, Any],
    *,
    system: SystemAnalysisPackage | None = None,
    human: HumanAnalysisPackage | None = None,
    unit_speakers: dict[str, str] | None = None,
) -> None:
    parsed = TransferComparisonPackage.model_validate(package)
    if (
        parsed.model_request != MODEL_REQUEST
        or parsed.execution_model != EXPECTED_EXECUTION_MODEL
    ):
        raise ValueError("XAI-FUNGI comparison model drift")
    _validate_comparison_ledger(parsed.ledger)
    system_items, human_items = _validate_semantic_contract(parsed)
    expected_inputs = {
        "system_codes": [item.model_dump(mode="json") for item in system_items],
        "human_codes": [item.model_dump(mode="json") for item in human_items],
    }
    if _sha256_jsonable(expected_inputs) != parsed.semantic_inputs_sha256:
        raise ValueError("XAI-FUNGI semantic input hash drift")
    if lexical_baseline(system_items, human_items) != parsed.lexical_baseline:
        raise ValueError("XAI-FUNGI lexical baseline drift")
    alignments = _reciprocal_alignments(parsed.semantic_responses)
    if [row.model_dump(mode="json") for row in alignments] != [
        row.model_dump(mode="json") for row in parsed.alignments
    ]:
        raise ValueError("XAI-FUNGI reciprocal alignment drift")
    strong_count = sum(
        row.alignment_class == "reciprocal_strong" for row in parsed.alignments
    )
    actual_counts = {
        "semantic_orientation_count": len(parsed.semantic_responses),
        "alignment_pair_count": len(parsed.alignments),
        "reciprocal_strong_pair_count": strong_count,
        "prevalence_pair_count": len(parsed.prevalence_rows),
        "successful_total_logical_call_count": parsed.ledger.successful_logical_call_count,
    }
    if actual_counts != parsed.counts.model_dump(mode="json"):
        raise ValueError("XAI-FUNGI comparison count drift")
    if parsed.macro_metrics != _macro_metrics(parsed.prevalence_rows):
        raise ValueError("XAI-FUNGI macro prevalence metric drift")
    if parsed.micro_metrics != _micro_metrics(parsed.prevalence_rows):
        raise ValueError("XAI-FUNGI micro prevalence metric drift")
    strong = [
        row for row in parsed.alignments if row.alignment_class == "reciprocal_strong"
    ]
    aligned_system = {row.system_code_id for row in strong}
    aligned_human = {row.human_code_id for row in strong}
    expected_coverage = SemanticCoverage(
        system_code_count=len(system_items),
        human_code_count=len(human_items),
        reciprocal_strong_pair_count=len(strong),
        aligned_system_code_count=len(aligned_system),
        aligned_human_code_count=len(aligned_human),
        system_code_coverage=len(aligned_system) / len(system_items),
        human_code_coverage=len(aligned_human) / len(human_items),
    )
    if parsed.semantic_coverage != expected_coverage:
        raise ValueError("XAI-FUNGI semantic coverage drift")
    if system is not None and human is not None and unit_speakers is not None:
        expected_system_items = sorted(
            [
                SemanticItem(
                    id=code.id,
                    title=code.name,
                    description=" ".join(
                        value for value in (code.description, code.definition) if value
                    )
                    or code.name,
                )
                for code in system.codebook.codes
            ],
            key=lambda item: item.id,
        )
        expected_human_items = sorted(
            [
                SemanticItem(
                    id=code.id,
                    title=code.path,
                    description=code.memo or code.path,
                )
                for code in human.human_codes
            ],
            key=lambda item: item.id,
        )
        if system_items != expected_system_items or human_items != expected_human_items:
            raise ValueError("XAI-FUNGI semantic source item drift")
        expected = _participant_prevalence(
            system, human, parsed.alignments, unit_speakers=unit_speakers
        )
        if [row.model_dump(mode="json") for row in expected] != [
            row.model_dump(mode="json") for row in parsed.prevalence_rows
        ]:
            raise ValueError("XAI-FUNGI participant prevalence drift")


def _validate_semantic_contract(
    package: TransferComparisonPackage,
) -> tuple[list[SemanticItem], list[SemanticItem]]:
    prompts = package.semantic_prompts
    if prompts.get("comparison_kind") != "code_category":
        raise ValueError("XAI-FUNGI semantic comparison-kind drift")
    records = prompts.get("records")
    order = prompts.get("execution_order")
    if not isinstance(records, list) or len(records) != 2:
        raise ValueError("XAI-FUNGI semantic prompt count drift")
    if (
        not isinstance(order, list)
        or order != [record.get("orientation") for record in records]
        or set(order) != {"left_as_a", "right_as_a"}
    ):
        raise ValueError("XAI-FUNGI semantic prompt order drift")
    by_orientation: dict[str, tuple[list[SemanticItem], list[SemanticItem]]] = {}
    prompt_hashes: dict[str, str] = {}
    for record in records:
        orientation = record.get("orientation")
        prompt = record.get("prompt")
        prompt_hash = record.get("prompt_sha256")
        if (
            not isinstance(prompt, str)
            or _sha256_bytes(prompt.encode("utf-8")) != prompt_hash
        ):
            raise ValueError("XAI-FUNGI semantic prompt hash drift")
        payload = _semantic_prompt_payload(prompt)
        if payload.get("comparison_kind") != "code_category":
            raise ValueError("XAI-FUNGI semantic prompt payload drift")
        set_a = [SemanticItem.model_validate(item) for item in payload.get("set_a", [])]
        set_b = [SemanticItem.model_validate(item) for item in payload.get("set_b", [])]
        if not set_a or not set_b:
            raise ValueError("XAI-FUNGI semantic prompt has an empty item set")
        if len({item.id for item in set_a}) != len(set_a) or len(
            {item.id for item in set_b}
        ) != len(set_b):
            raise ValueError("XAI-FUNGI semantic prompt has duplicate item IDs")
        by_orientation[str(orientation)] = (set_a, set_b)
        prompt_hashes[str(orientation)] = str(prompt_hash)
    left_system, left_human = by_orientation["left_as_a"]
    right_human, right_system = by_orientation["right_as_a"]
    if left_system != right_system or left_human != right_human:
        raise ValueError("XAI-FUNGI semantic orientation input drift")
    if len(package.semantic_responses) != 2:
        raise ValueError("XAI-FUNGI semantic response count drift")
    for response in package.semantic_responses:
        if response.prompt_sha256 != prompt_hashes[response.orientation]:
            raise ValueError("XAI-FUNGI semantic response prompt drift")
        set_a, set_b = by_orientation[response.orientation]
        validate_semantic_judge_response(
            response.response,
            item_a_ids=[item.id for item in set_a],
            item_b_ids=[item.id for item in set_b],
        )
    return left_system, left_human


def _semantic_prompt_payload(prompt: str) -> dict[str, Any]:
    marker = "DATA_BEGIN\n"
    end_marker = "\nDATA_END"
    if marker not in prompt or end_marker not in prompt:
        raise ValueError("XAI-FUNGI semantic prompt framing drift")
    encoded = prompt.split(marker, 1)[1].rsplit(end_marker, 1)[0]
    try:
        payload = json.loads(encoded)
    except json.JSONDecodeError as exc:
        raise ValueError("XAI-FUNGI semantic prompt payload is invalid") from exc
    if not isinstance(payload, dict):
        raise ValueError("XAI-FUNGI semantic prompt payload must be an object")
    return payload


def _validate_comparison_ledger(ledger: ExecutionLedger) -> None:
    if ledger.successful_logical_call_count != EXPECTED_TOTAL_LOGICAL_CALLS:
        raise ValueError("XAI-FUNGI comparison trace is incomplete")
    if ledger.execution_models != [EXPECTED_EXECUTION_MODEL]:
        raise ValueError("XAI-FUNGI comparison execution model drift")
    expected_tasks = [
        "qualitative_coding.xai_fungi.coverage_application",
        "qualitative_coding.xai_fungi.discovery",
        "qualitative_coding.xai_fungi.semantic_alignment",
    ]
    if ledger.requested_tasks != expected_tasks:
        raise ValueError("XAI-FUNGI comparison trace task drift")
    if ledger.cost_usd > MAX_BUDGET_USD:
        raise ValueError("XAI-FUNGI comparison exceeded the frozen trace budget")


def _load_semantic_checkpoint(
    path: Path,
    *,
    system_bundle_manifest_sha256: str,
    human_analysis_sha256: str,
    semantic_inputs_sha256: str,
    prompts: dict[str, Any],
) -> list[SemanticResponseRecord]:
    if not path.exists():
        return []
    payload = _read_json_object(path)
    expected = {
        "schema_version": 1,
        "system_bundle_manifest_sha256": system_bundle_manifest_sha256,
        "human_analysis_sha256": human_analysis_sha256,
        "semantic_inputs_sha256": semantic_inputs_sha256,
        "prompt_hashes": [record["prompt_sha256"] for record in prompts["records"]],
        "model_request": MODEL_REQUEST,
        "trace_id": TRACE_ID,
        "max_budget_usd": MAX_BUDGET_USD,
    }
    for key, value in expected.items():
        if payload.get(key) != value:
            raise ValueError(f"Semantic checkpoint contract drift: {key}")
    raw_responses = payload.get("responses")
    if not isinstance(raw_responses, list):
        raise ValueError("Semantic checkpoint responses must be a list")
    responses = [SemanticResponseRecord.model_validate(row) for row in raw_responses]
    if len({row.orientation for row in responses}) != len(responses):
        raise ValueError("Semantic checkpoint has duplicate orientations")
    allowed = {
        (record["orientation"], record["prompt_sha256"])
        for record in prompts["records"]
    }
    if any((row.orientation, row.prompt_sha256) not in allowed for row in responses):
        raise ValueError("Semantic checkpoint response prompt drift")
    return responses


def _write_semantic_checkpoint(
    path: Path,
    *,
    system_bundle_manifest_sha256: str,
    human_analysis_sha256: str,
    semantic_inputs_sha256: str,
    prompts: dict[str, Any],
    responses: list[SemanticResponseRecord],
) -> None:
    payload = {
        "schema_version": 1,
        "system_bundle_manifest_sha256": system_bundle_manifest_sha256,
        "human_analysis_sha256": human_analysis_sha256,
        "semantic_inputs_sha256": semantic_inputs_sha256,
        "prompt_hashes": [record["prompt_sha256"] for record in prompts["records"]],
        "model_request": MODEL_REQUEST,
        "trace_id": TRACE_ID,
        "max_budget_usd": MAX_BUDGET_USD,
        "responses": [row.model_dump(mode="json") for row in responses],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    try:
        temporary.write_bytes(_json_bytes(payload))
        os.replace(temporary, path)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def _ratio(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else numerator / denominator


def _mean_defined(values: list[float | None]) -> float | None:
    defined = [value for value in values if value is not None]
    return None if not defined else sum(defined) / len(defined)


def _sha256_jsonable(value: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    )


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_file(path: Path) -> str:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"Could not hash {path}: {exc}") from exc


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
