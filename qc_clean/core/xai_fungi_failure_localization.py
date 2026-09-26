"""Deterministic, zero-call localization of Plan #289 transfer failures."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections import defaultdict, deque
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.xai_fungi_transfer_adapter import (
    BundleManifest as SourceBundleManifest,
    HumanAnalysisPackage,
)
from qc_clean.core.xai_fungi_transfer_comparison import (
    PrevalenceRow,
    ReciprocalAlignment,
    TransferComparisonPackage,
    verify_xai_fungi_comparison_bundle,
)
from qc_clean.core.xai_fungi_transfer_execution import (
    SystemAnalysisPackage,
    load_xai_fungi_execution_inputs,
    verify_xai_fungi_system_bundle,
)


EXPECTED_TRACE_ID = "qualitative_coding/xai-fungi-transfer-plan289-v2"
EXPECTED_MODEL = "openrouter/openai/gpt-5.6-luna"
EXPECTED_SYSTEM_CODE_COUNT = 16
EXPECTED_HUMAN_CODE_COUNT = 82
EXPECTED_ALIGNMENT_COUNT = 107
EXPECTED_STRONG_PAIR_COUNT = 13
EXPECTED_PARTICIPANT_COUNT = 39


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Side = Literal["system", "human"]
Disposition = Literal[
    "reciprocal_strong",
    "reciprocal_partial",
    "directional_only",
    "no_alignment",
]
Topology = Literal[
    "one_to_one",
    "system_one_to_many",
    "many_system_to_one_human",
    "many_to_many",
]
ConfusionClass = Literal[
    "true_positive", "false_positive", "false_negative", "true_negative"
]


class FrozenInputs(_StrictModel):
    system_bundle_manifest_sha256: Sha256
    comparison_bundle_manifest_sha256: Sha256
    semantic_checkpoint_sha256: Sha256
    source_bundle_manifest_sha256: Sha256
    preflight_bundle_manifest_sha256: Sha256


class CodeDisposition(_StrictModel):
    side: Side
    code_id: str
    disposition: Disposition


class AlignmentComponent(_StrictModel):
    id: str
    system_code_ids: list[str]
    human_code_ids: list[str]
    edge_count: int = Field(ge=1)
    topology: Topology


class ParticipantClassification(_StrictModel):
    participant_id: str
    classification: ConfusionClass


class PairLocalization(_StrictModel):
    system_code_id: str
    human_code_id: str
    component_id: str
    topology: Topology
    system_strong_degree: int = Field(ge=1)
    human_strong_degree: int = Field(ge=1)
    denominator_stratum: Literal["complete_39", "incomplete"]
    prevalence_gap_stratum: Literal[
        "near_equal_abs_le_0_05",
        "system_higher_0_05_to_0_25",
        "system_higher_gt_0_25",
        "human_higher_0_05_to_0_25",
        "human_higher_gt_0_25",
    ]
    prevalence: PrevalenceRow
    evaluated_participants: list[ParticipantClassification]
    missing_human_participant_ids: list[str]


class StratumSummary(_StrictModel):
    dimension: Literal["topology", "denominator", "prevalence_gap"]
    stratum: str
    pair_count: int = Field(ge=1)
    evaluated_pair_participant_count: int = Field(ge=1)
    true_positive: int = Field(ge=0)
    false_positive: int = Field(ge=0)
    false_negative: int = Field(ge=0)
    true_negative: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None


class LocalizationCounts(_StrictModel):
    system_code_count: Literal[16]
    human_code_count: Literal[82]
    alignment_edge_count: Literal[107]
    reciprocal_strong_pair_count: Literal[13]
    component_count: int = Field(ge=1)
    pair_localization_count: Literal[13]
    participant_count: Literal[39]
    evaluated_pair_participant_count: Literal[455]
    excluded_missing_row_count: Literal[52]
    successful_trace_call_count: Literal[98]


class FailureLocalizationPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_failure_localization"]
    trace_id: Literal["qualitative_coding/xai-fungi-transfer-plan289-v2"]
    execution_model: Literal["openrouter/openai/gpt-5.6-luna"]
    model_calls_made: Literal[0]
    inputs: FrozenInputs
    alignment_edges: list[ReciprocalAlignment]
    code_dispositions: list[CodeDisposition]
    reciprocal_strong_components: list[AlignmentComponent]
    pair_localizations: list[PairLocalization]
    stratum_summaries: list[StratumSummary]
    counts: LocalizationCounts
    caveats: list[str]


class LocalizationBundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_failure_localization_bundle"]
    files: dict[str, Sha256]


def build_xai_fungi_failure_localization(
    system_bundle_dir: Path | str,
    comparison_bundle_dir: Path | str,
    semantic_checkpoint_file: Path | str,
    source_bundle_dir: Path | str,
    preflight_dir: Path | str,
) -> dict[str, Any]:
    """Build the complete zero-call local step-down package."""
    verify_xai_fungi_system_bundle(
        system_bundle_dir,
        source_bundle_dir,
        preflight_dir,
    )
    verify_xai_fungi_comparison_bundle(
        comparison_bundle_dir,
        semantic_checkpoint_file=semantic_checkpoint_file,
    )
    system_root = Path(system_bundle_dir)
    comparison_root = Path(comparison_bundle_dir)
    source_root = Path(source_bundle_dir)
    preflight_root = Path(preflight_dir)
    system = SystemAnalysisPackage.model_validate(
        _read_json_object(system_root / "system_analysis.json")
    )
    comparison = TransferComparisonPackage.model_validate(
        _read_json_object(comparison_root / "comparison.json")
    )
    source_manifest = SourceBundleManifest.model_validate(
        _read_json_object(source_root / "bundle_manifest.json")
    )
    human = HumanAnalysisPackage.model_validate(
        _read_json_object(source_root / "human_analysis.json")
    )
    inputs = load_xai_fungi_execution_inputs(source_root, preflight_root)
    unit_speakers = {unit.unit_id: unit.speaker for unit in inputs.units}

    edges = sorted(
        comparison.alignments,
        key=lambda row: (row.system_code_id, row.human_code_id),
    )
    system_ids = sorted(code.id for code in system.codebook.codes)
    human_ids = sorted(code.id for code in human.human_codes)
    dispositions = _code_dispositions(system_ids, human_ids, edges)
    components = _strong_components(edges)
    pair_localizations = _pair_localizations(
        system,
        human,
        comparison.prevalence_rows,
        edges,
        components,
        unit_speakers=unit_speakers,
    )
    summaries = _stratum_summaries(pair_localizations)
    package = FailureLocalizationPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_failure_localization",
        trace_id=EXPECTED_TRACE_ID,
        execution_model=EXPECTED_MODEL,
        model_calls_made=0,
        inputs={
            "system_bundle_manifest_sha256": _sha256_file(
                system_root / "bundle_manifest.json"
            ),
            "comparison_bundle_manifest_sha256": _sha256_file(
                comparison_root / "bundle_manifest.json"
            ),
            "semantic_checkpoint_sha256": _sha256_file(Path(semantic_checkpoint_file)),
            "source_bundle_manifest_sha256": _sha256_file(
                source_root / "bundle_manifest.json"
            ),
            "preflight_bundle_manifest_sha256": _sha256_file(
                preflight_root / "bundle_manifest.json"
            ),
        },
        alignment_edges=edges,
        code_dispositions=dispositions,
        reciprocal_strong_components=components,
        pair_localizations=pair_localizations,
        stratum_summaries=summaries,
        counts={
            "system_code_count": len(system_ids),
            "human_code_count": len(human_ids),
            "alignment_edge_count": len(edges),
            "reciprocal_strong_pair_count": sum(
                row.alignment_class == "reciprocal_strong" for row in edges
            ),
            "component_count": len(components),
            "pair_localization_count": len(pair_localizations),
            "participant_count": len(
                {row.participant_id for row in human.aggregate_rows}
            ),
            "evaluated_pair_participant_count": sum(
                row.prevalence.evaluated_participant_count for row in pair_localizations
            ),
            "excluded_missing_row_count": sum(
                row.prevalence.excluded_missing_human_row_count
                for row in pair_localizations
            ),
            "successful_trace_call_count": comparison.ledger.successful_logical_call_count,
        },
        caveats=[
            "This package localizes concentration and does not identify a causal mechanism.",
            "Semantic relations are frozen Plan #289 automated-judge outputs.",
            "Missing human rows remain unknown and excluded; explicit zeros remain negatives.",
            "Code IDs and participant-level step-down records remain local-only.",
            "No model, threshold, codebook, unit, denominator, or default changed.",
        ],
    )
    payload = package.model_dump(mode="json")
    _validate_package(payload)
    return payload


def write_xai_fungi_failure_localization_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write a local diagnostic bundle without overwrite."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"XAI-FUNGI localization output already exists: {root}")
    parsed = FailureLocalizationPackage.model_validate(package)
    _validate_package(parsed.model_dump(mode="json"))
    payload = _json_bytes(parsed.model_dump(mode="json"))
    manifest = LocalizationBundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_failure_localization_bundle",
        files={"failure_localization.json": _sha256_bytes(payload)},
    )
    files = {
        "failure_localization.json": payload,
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
        **verify_xai_fungi_failure_localization_bundle(root),
    }


def verify_xai_fungi_failure_localization_bundle(
    bundle_dir: Path | str,
    *,
    system_bundle_dir: Path | str | None = None,
    comparison_bundle_dir: Path | str | None = None,
    semantic_checkpoint_file: Path | str | None = None,
    source_bundle_dir: Path | str | None = None,
    preflight_dir: Path | str | None = None,
) -> dict[str, Any]:
    """Verify bundle hashes, internals, and optionally exact upstream reproduction."""
    root = Path(bundle_dir)
    manifest = LocalizationBundleManifest.model_validate(
        _read_json_object(root / "bundle_manifest.json")
    )
    expected_files = set(manifest.files) | {"bundle_manifest.json"}
    if {path.name for path in root.iterdir() if path.is_file()} != expected_files:
        raise ValueError("XAI-FUNGI localization bundle file set mismatch")
    for name, expected in manifest.files.items():
        if _sha256_file(root / name) != expected:
            raise ValueError(f"XAI-FUNGI localization hash mismatch for {name}")
    package = FailureLocalizationPackage.model_validate(
        _read_json_object(root / "failure_localization.json")
    )
    _validate_package(package.model_dump(mode="json"))
    upstream = (
        system_bundle_dir,
        comparison_bundle_dir,
        semantic_checkpoint_file,
        source_bundle_dir,
        preflight_dir,
    )
    if any(value is not None for value in upstream):
        if not all(value is not None for value in upstream):
            raise ValueError(
                "All upstream localization inputs must be supplied together"
            )
        rebuilt = build_xai_fungi_failure_localization(
            system_bundle_dir,
            comparison_bundle_dir,
            semantic_checkpoint_file,
            source_bundle_dir,
            preflight_dir,
        )
        if rebuilt != package.model_dump(mode="json"):
            raise ValueError(
                "XAI-FUNGI localization does not reproduce upstream packages"
            )
    return {
        "status": "ok",
        "files": dict(sorted(manifest.files.items())),
        **package.counts.model_dump(mode="json"),
        "coverage_dispositions": _disposition_counts(package.code_dispositions),
        "topology_strata": _summary_projection(package.stratum_summaries, "topology"),
        "denominator_strata": _summary_projection(
            package.stratum_summaries, "denominator"
        ),
        "prevalence_gap_strata": _summary_projection(
            package.stratum_summaries, "prevalence_gap"
        ),
    }


def _code_dispositions(
    system_ids: list[str],
    human_ids: list[str],
    edges: list[ReciprocalAlignment],
) -> list[CodeDisposition]:
    rank = {
        "no_alignment": 0,
        "directional_only": 1,
        "reciprocal_partial": 2,
        "reciprocal_strong": 3,
    }
    by_node: dict[tuple[Side, str], Disposition] = {
        **{("system", code_id): "no_alignment" for code_id in system_ids},
        **{("human", code_id): "no_alignment" for code_id in human_ids},
    }
    for edge in edges:
        disposition: Disposition = (
            edge.alignment_class
            if edge.alignment_class in {"reciprocal_strong", "reciprocal_partial"}
            else "directional_only"
        )
        for key in (
            ("system", edge.system_code_id),
            ("human", edge.human_code_id),
        ):
            if key not in by_node:
                raise ValueError(f"Alignment references unknown code node: {key}")
            if rank[disposition] > rank[by_node[key]]:
                by_node[key] = disposition
    return [
        CodeDisposition(side=side, code_id=code_id, disposition=disposition)
        for (side, code_id), disposition in sorted(by_node.items())
    ]


def _strong_components(
    edges: list[ReciprocalAlignment],
) -> list[AlignmentComponent]:
    strong = [row for row in edges if row.alignment_class == "reciprocal_strong"]
    adjacency: dict[tuple[Side, str], set[tuple[Side, str]]] = defaultdict(set)
    for edge in strong:
        system = ("system", edge.system_code_id)
        human = ("human", edge.human_code_id)
        adjacency[system].add(human)
        adjacency[human].add(system)
    remaining = set(adjacency)
    raw_components: list[tuple[list[str], list[str]]] = []
    while remaining:
        start = min(remaining)
        queue = deque([start])
        visited: set[tuple[Side, str]] = set()
        while queue:
            node = queue.popleft()
            if node in visited:
                continue
            visited.add(node)
            queue.extend(sorted(adjacency[node] - visited))
        remaining -= visited
        systems = sorted(code_id for side, code_id in visited if side == "system")
        humans = sorted(code_id for side, code_id in visited if side == "human")
        raw_components.append((systems, humans))
    result: list[AlignmentComponent] = []
    for systems, humans in sorted(raw_components):
        edge_count = sum(
            edge.system_code_id in systems and edge.human_code_id in humans
            for edge in strong
        )
        topology = _component_topology(len(systems), len(humans))
        digest = hashlib.sha256(
            json.dumps(
                {"system": systems, "human": humans},
                sort_keys=True,
                separators=(",", ":"),
            ).encode()
        ).hexdigest()[:20]
        result.append(
            AlignmentComponent(
                id=f"xai-fungi-strong-component-{digest}",
                system_code_ids=systems,
                human_code_ids=humans,
                edge_count=edge_count,
                topology=topology,
            )
        )
    return sorted(result, key=lambda row: row.id)


def _component_topology(system_count: int, human_count: int) -> Topology:
    if system_count == human_count == 1:
        return "one_to_one"
    if system_count == 1:
        return "system_one_to_many"
    if human_count == 1:
        return "many_system_to_one_human"
    return "many_to_many"


def _pair_localizations(
    system: SystemAnalysisPackage,
    human: HumanAnalysisPackage,
    prevalence_rows: list[PrevalenceRow],
    edges: list[ReciprocalAlignment],
    components: list[AlignmentComponent],
    *,
    unit_speakers: dict[str, str],
) -> list[PairLocalization]:
    strong = {
        (row.system_code_id, row.human_code_id)
        for row in edges
        if row.alignment_class == "reciprocal_strong"
    }
    prevalence = {
        (row.system_code_id, row.human_code_id): row for row in prevalence_rows
    }
    if set(prevalence) != strong:
        raise ValueError("Prevalence pairs do not equal reciprocal-strong pairs")
    system_degree: dict[str, int] = defaultdict(int)
    human_degree: dict[str, int] = defaultdict(int)
    component_by_pair: dict[tuple[str, str], AlignmentComponent] = {}
    for system_id, human_id in strong:
        system_degree[system_id] += 1
        human_degree[human_id] += 1
    for component in components:
        for system_id in component.system_code_ids:
            for human_id in component.human_code_ids:
                if (system_id, human_id) in strong:
                    component_by_pair[(system_id, human_id)] = component

    system_positive: dict[str, set[str]] = defaultdict(set)
    for decision in system.decisions:
        participant = unit_speakers.get(decision.unit_id)
        if participant is None:
            raise ValueError(f"Unknown decision unit: {decision.unit_id}")
        for code_id in decision.code_ids:
            system_positive[code_id].add(participant)
    all_participants = sorted({row.participant_id for row in human.aggregate_rows})
    human_rows: dict[str, dict[str, bool]] = defaultdict(dict)
    for row in human.aggregate_rows:
        human_rows[row.code_id][row.participant_id] = row.total_occurrences > 0

    result: list[PairLocalization] = []
    for key in sorted(strong):
        system_id, human_id = key
        observed = human_rows[human_id]
        classifications: list[ParticipantClassification] = []
        for participant in sorted(observed):
            predicted = participant in system_positive[system_id]
            actual = observed[participant]
            if predicted and actual:
                classification = "true_positive"
            elif predicted:
                classification = "false_positive"
            elif actual:
                classification = "false_negative"
            else:
                classification = "true_negative"
            classifications.append(
                ParticipantClassification(
                    participant_id=participant,
                    classification=classification,
                )
            )
        row = prevalence[key]
        counts = _classification_counts(classifications)
        if counts != {
            "true_positive": row.true_positive,
            "false_positive": row.false_positive,
            "false_negative": row.false_negative,
            "true_negative": row.true_negative,
        }:
            raise ValueError(f"Participant confusion drift for pair {key}")
        component = component_by_pair[key]
        result.append(
            PairLocalization(
                system_code_id=system_id,
                human_code_id=human_id,
                component_id=component.id,
                topology=component.topology,
                system_strong_degree=system_degree[system_id],
                human_strong_degree=human_degree[human_id],
                denominator_stratum=(
                    "complete_39"
                    if row.evaluated_participant_count == EXPECTED_PARTICIPANT_COUNT
                    else "incomplete"
                ),
                prevalence_gap_stratum=_prevalence_gap_stratum(
                    row.system_prevalence - row.human_prevalence
                ),
                prevalence=row,
                evaluated_participants=classifications,
                missing_human_participant_ids=sorted(
                    set(all_participants) - set(observed)
                ),
            )
        )
    return result


def _prevalence_gap_stratum(gap: float) -> str:
    if abs(gap) <= 0.05:
        return "near_equal_abs_le_0_05"
    if gap > 0.25:
        return "system_higher_gt_0_25"
    if gap > 0:
        return "system_higher_0_05_to_0_25"
    if gap < -0.25:
        return "human_higher_gt_0_25"
    return "human_higher_0_05_to_0_25"


def _stratum_summaries(
    rows: list[PairLocalization],
) -> list[StratumSummary]:
    dimensions = {
        "topology": lambda row: row.topology,
        "denominator": lambda row: row.denominator_stratum,
        "prevalence_gap": lambda row: row.prevalence_gap_stratum,
    }
    result: list[StratumSummary] = []
    for dimension, selector in dimensions.items():
        grouped: dict[str, list[PairLocalization]] = defaultdict(list)
        for row in rows:
            grouped[str(selector(row))].append(row)
        for stratum, members in sorted(grouped.items()):
            tp = sum(row.prevalence.true_positive for row in members)
            fp = sum(row.prevalence.false_positive for row in members)
            fn = sum(row.prevalence.false_negative for row in members)
            tn = sum(row.prevalence.true_negative for row in members)
            precision = _ratio(tp, tp + fp)
            recall = _ratio(tp, tp + fn)
            result.append(
                StratumSummary(
                    dimension=dimension,
                    stratum=stratum,
                    pair_count=len(members),
                    evaluated_pair_participant_count=tp + fp + fn + tn,
                    true_positive=tp,
                    false_positive=fp,
                    false_negative=fn,
                    true_negative=tn,
                    precision=precision,
                    recall=recall,
                    f1=(
                        None
                        if precision is None
                        or recall is None
                        or precision + recall == 0
                        else 2 * precision * recall / (precision + recall)
                    ),
                    specificity=_ratio(tn, tn + fp),
                )
            )
    return result


def _validate_package(package: dict[str, Any]) -> None:
    parsed = FailureLocalizationPackage.model_validate(package)
    if parsed.trace_id != EXPECTED_TRACE_ID or parsed.execution_model != EXPECTED_MODEL:
        raise ValueError("XAI-FUNGI localization trace/model drift")
    edge_keys = [
        (row.system_code_id, row.human_code_id) for row in parsed.alignment_edges
    ]
    if edge_keys != sorted(edge_keys) or len(edge_keys) != len(set(edge_keys)):
        raise ValueError("XAI-FUNGI localization edge identity/order drift")
    system_ids = sorted(
        row.code_id for row in parsed.code_dispositions if row.side == "system"
    )
    human_ids = sorted(
        row.code_id for row in parsed.code_dispositions if row.side == "human"
    )
    expected_dispositions = _code_dispositions(
        system_ids, human_ids, parsed.alignment_edges
    )
    if parsed.code_dispositions != expected_dispositions:
        raise ValueError("XAI-FUNGI localization disposition drift")
    expected_components = _strong_components(parsed.alignment_edges)
    if parsed.reciprocal_strong_components != expected_components:
        raise ValueError("XAI-FUNGI localization component drift")
    pair_keys = {
        (row.system_code_id, row.human_code_id) for row in parsed.pair_localizations
    }
    strong_keys = {
        (row.system_code_id, row.human_code_id)
        for row in parsed.alignment_edges
        if row.alignment_class == "reciprocal_strong"
    }
    if pair_keys != strong_keys or len(pair_keys) != len(parsed.pair_localizations):
        raise ValueError("XAI-FUNGI localization strong-pair drift")
    system_degree: dict[str, int] = defaultdict(int)
    human_degree: dict[str, int] = defaultdict(int)
    component_by_pair: dict[tuple[str, str], AlignmentComponent] = {}
    for system_id, human_id in strong_keys:
        system_degree[system_id] += 1
        human_degree[human_id] += 1
    for component in expected_components:
        for system_id in component.system_code_ids:
            for human_id in component.human_code_ids:
                if (system_id, human_id) in strong_keys:
                    component_by_pair[(system_id, human_id)] = component
    for row in parsed.pair_localizations:
        pair = (row.system_code_id, row.human_code_id)
        component = component_by_pair[pair]
        if (
            row.component_id != component.id
            or row.topology != component.topology
            or row.system_strong_degree != system_degree[row.system_code_id]
            or row.human_strong_degree != human_degree[row.human_code_id]
        ):
            raise ValueError("XAI-FUNGI localization pair topology drift")
        participant_ids = [value.participant_id for value in row.evaluated_participants]
        if participant_ids != sorted(participant_ids) or len(participant_ids) != len(
            set(participant_ids)
        ):
            raise ValueError("XAI-FUNGI localization participant identity drift")
        if set(participant_ids) & set(row.missing_human_participant_ids):
            raise ValueError("Evaluated and missing participant sets overlap")
        if row.missing_human_participant_ids != sorted(
            set(row.missing_human_participant_ids)
        ):
            raise ValueError("Missing participant identity/order drift")
        if (
            len(participant_ids) != row.prevalence.evaluated_participant_count
            or len(row.missing_human_participant_ids)
            != row.prevalence.excluded_missing_human_row_count
            or len(participant_ids) + len(row.missing_human_participant_ids)
            != EXPECTED_PARTICIPANT_COUNT
        ):
            raise ValueError("XAI-FUNGI localization participant denominator drift")
        expected_denominator = (
            "complete_39"
            if len(participant_ids) == EXPECTED_PARTICIPANT_COUNT
            else "incomplete"
        )
        if row.denominator_stratum != expected_denominator:
            raise ValueError("XAI-FUNGI localization denominator stratum drift")
        counts = _classification_counts(row.evaluated_participants)
        for key, value in counts.items():
            if value != getattr(row.prevalence, key):
                raise ValueError("XAI-FUNGI localization confusion drift")
        evaluated = len(participant_ids)
        precision = _ratio(
            row.prevalence.true_positive,
            row.prevalence.true_positive + row.prevalence.false_positive,
        )
        recall = _ratio(
            row.prevalence.true_positive,
            row.prevalence.true_positive + row.prevalence.false_negative,
        )
        expected_f1 = (
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        )
        if (
            row.prevalence.precision != precision
            or row.prevalence.recall != recall
            or row.prevalence.f1 != expected_f1
            or row.prevalence.specificity
            != _ratio(
                row.prevalence.true_negative,
                row.prevalence.true_negative + row.prevalence.false_positive,
            )
            or row.prevalence.system_prevalence
            != (row.prevalence.true_positive + row.prevalence.false_positive)
            / evaluated
            or row.prevalence.human_prevalence
            != (row.prevalence.true_positive + row.prevalence.false_negative)
            / evaluated
        ):
            raise ValueError("XAI-FUNGI localization prevalence metric drift")
        if row.prevalence_gap_stratum != _prevalence_gap_stratum(
            row.prevalence.system_prevalence - row.prevalence.human_prevalence
        ):
            raise ValueError("XAI-FUNGI localization prevalence stratum drift")
    if parsed.stratum_summaries != _stratum_summaries(parsed.pair_localizations):
        raise ValueError("XAI-FUNGI localization stratum summary drift")
    actual_counts = {
        "system_code_count": len(system_ids),
        "human_code_count": len(human_ids),
        "alignment_edge_count": len(parsed.alignment_edges),
        "reciprocal_strong_pair_count": len(strong_keys),
        "component_count": len(parsed.reciprocal_strong_components),
        "pair_localization_count": len(parsed.pair_localizations),
        "participant_count": len(
            {
                value.participant_id
                for row in parsed.pair_localizations
                for value in row.evaluated_participants
            }
            | {
                participant
                for row in parsed.pair_localizations
                for participant in row.missing_human_participant_ids
            }
        ),
        "evaluated_pair_participant_count": sum(
            row.prevalence.evaluated_participant_count
            for row in parsed.pair_localizations
        ),
        "excluded_missing_row_count": sum(
            row.prevalence.excluded_missing_human_row_count
            for row in parsed.pair_localizations
        ),
        "successful_trace_call_count": 98,
    }
    if actual_counts != parsed.counts.model_dump(mode="json"):
        raise ValueError("XAI-FUNGI localization count drift")


def _classification_counts(
    rows: list[ParticipantClassification],
) -> dict[str, int]:
    return {
        name: sum(row.classification == name for row in rows)
        for name in (
            "true_positive",
            "false_positive",
            "false_negative",
            "true_negative",
        )
    }


def _disposition_counts(rows: list[CodeDisposition]) -> dict[str, dict[str, int]]:
    result: dict[str, dict[str, int]] = {}
    for side in ("system", "human"):
        result[side] = {
            disposition: sum(
                row.side == side and row.disposition == disposition for row in rows
            )
            for disposition in (
                "reciprocal_strong",
                "reciprocal_partial",
                "directional_only",
                "no_alignment",
            )
        }
    return result


def _summary_projection(
    rows: list[StratumSummary],
    dimension: str,
) -> list[dict[str, Any]]:
    return [
        row.model_dump(mode="json") | {"dimension": row.dimension}
        for row in rows
        if row.dimension == dimension
    ]


def _ratio(numerator: int, denominator: int) -> float | None:
    return None if denominator == 0 else numerator / denominator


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
