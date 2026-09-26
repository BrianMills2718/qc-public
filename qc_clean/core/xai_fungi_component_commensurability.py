"""Zero-call component-level diagnostic for frozen XAI-FUNGI alignments."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
from collections import Counter
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.xai_fungi_failure_localization import (
    AlignmentComponent,
    FailureLocalizationPackage,
    PairLocalization,
    Topology,
    verify_xai_fungi_failure_localization_bundle,
)


EXPECTED_TRACE_ID = "qualitative_coding/xai-fungi-transfer-plan289-v2"
EXPECTED_MODEL = "openrouter/openai/gpt-5.6-luna"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
HumanState = Literal["positive", "negative", "missing"]
Classification = Literal[
    "true_positive", "false_positive", "false_negative", "true_negative"
]
TransitionState = Literal[
    "true_positive",
    "false_positive",
    "false_negative",
    "true_negative",
    "missing",
]


class ComponentParticipant(_StrictModel):
    participant_id: str
    system_positive: bool | None
    human_states: dict[str, HumanState]
    human_component_state: HumanState
    classification: Classification | None


class ClassificationTransition(_StrictModel):
    pairwise_classification: TransitionState
    component_classification: TransitionState
    count: int = Field(ge=1)


class ComponentEvaluation(_StrictModel):
    component_id: str
    topology: Topology
    system_code_ids: list[str]
    human_code_ids: list[str]
    participants: list[ComponentParticipant]
    true_positive: int = Field(ge=0)
    false_positive: int = Field(ge=0)
    false_negative: int = Field(ge=0)
    true_negative: int = Field(ge=0)
    missing: int = Field(ge=0)
    precision: float | None
    recall: float | None
    f1: float | None
    specificity: float | None
    transitions: list[ClassificationTransition]


class DiagnosticCounts(_StrictModel):
    component_count: int = Field(ge=1)
    participant_count: int = Field(ge=1)
    component_participant_opportunity_count: int = Field(ge=1)
    evaluated_component_participant_count: int = Field(ge=1)
    excluded_missing_component_count: int = Field(ge=0)
    pairwise_opportunity_count: int = Field(ge=1)
    pairwise_false_positive_count: int = Field(ge=0)
    granularity_recovered_false_positive_count: int = Field(ge=0)
    residual_pairwise_false_positive_transition_count: int = Field(ge=0)
    residual_component_false_positive_count: int = Field(ge=0)
    successful_trace_call_count: Literal[98]


class ComponentCommensurabilityPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal[
        "qualitative_coding.xai_fungi_component_commensurability"
    ]
    trace_id: Literal["qualitative_coding/xai-fungi-transfer-plan289-v2"]
    execution_model: Literal["openrouter/openai/gpt-5.6-luna"]
    model_calls_made: Literal[0]
    input_failure_localization_manifest_sha256: Sha256
    components: list[ComponentEvaluation]
    counts: DiagnosticCounts
    caveats: list[str]


class ComponentBundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal[
        "qualitative_coding.xai_fungi_component_commensurability_bundle"
    ]
    files: dict[str, Sha256]


def build_xai_fungi_component_commensurability(
    failure_localization_bundle: Path | str,
) -> dict[str, Any]:
    """Build the secondary component comparison from verified Plan #290 data."""
    root = Path(failure_localization_bundle)
    verification = verify_xai_fungi_failure_localization_bundle(root)
    source = FailureLocalizationPackage.model_validate(
        _read_json_object(root / "failure_localization.json")
    )
    participants = sorted(
        {
            value.participant_id
            for row in source.pair_localizations
            for value in row.evaluated_participants
        }
        | {
            participant
            for row in source.pair_localizations
            for participant in row.missing_human_participant_ids
        }
    )
    pairs_by_component: dict[str, list[PairLocalization]] = {}
    for row in source.pair_localizations:
        pairs_by_component.setdefault(row.component_id, []).append(row)
    components = [
        _component_evaluation(
            component,
            pairs_by_component.get(component.id, []),
            participants,
        )
        for component in source.reciprocal_strong_components
    ]
    pairwise_fp = sum(
        row.prevalence.false_positive for row in source.pair_localizations
    )
    recovered = sum(
        transition.count
        for component in components
        for transition in component.transitions
        if transition.pairwise_classification == "false_positive"
        and transition.component_classification == "true_positive"
    )
    package = ComponentCommensurabilityPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_component_commensurability",
        trace_id=EXPECTED_TRACE_ID,
        execution_model=EXPECTED_MODEL,
        model_calls_made=0,
        input_failure_localization_manifest_sha256=_sha256_file(
            root / "bundle_manifest.json"
        ),
        components=components,
        counts={
            "component_count": len(components),
            "participant_count": len(participants),
            "component_participant_opportunity_count": len(components)
            * len(participants),
            "evaluated_component_participant_count": sum(
                len(row.participants) - row.missing for row in components
            ),
            "excluded_missing_component_count": sum(
                row.missing for row in components
            ),
            "pairwise_opportunity_count": sum(
                row.prevalence.evaluated_participant_count
                + row.prevalence.excluded_missing_human_row_count
                for row in source.pair_localizations
            ),
            "pairwise_false_positive_count": pairwise_fp,
            "granularity_recovered_false_positive_count": recovered,
            "residual_pairwise_false_positive_transition_count": pairwise_fp
            - recovered,
            "residual_component_false_positive_count": sum(
                row.false_positive for row in components
            ),
            "successful_trace_call_count": verification[
                "successful_trace_call_count"
            ],
        },
        caveats=[
            "Plan #289 pairwise metrics remain the primary comparison.",
            "The component result is secondary and changes the evaluation opportunity count.",
            "Human component negatives require every constituent row to be present and zero.",
            "Residual disagreements do not identify coding error, taxonomy quality, translation, or preprocessing cause.",
            "No model, prompt, codebook, semantic edge, source unit, or default changed.",
        ],
    )
    payload = package.model_dump(mode="json")
    _validate_package(payload)
    return payload


def _component_evaluation(
    component: AlignmentComponent,
    pairs: list[PairLocalization],
    participants: list[str],
) -> ComponentEvaluation:
    if len(component.system_code_ids) != 1:
        raise ValueError("Frozen component diagnostic requires one system code")
    expected_pairs = {
        (system_id, human_id)
        for system_id in component.system_code_ids
        for human_id in component.human_code_ids
    }
    observed_pairs = {(row.system_code_id, row.human_code_id) for row in pairs}
    if observed_pairs != expected_pairs:
        raise ValueError("Component pair membership drift")
    by_human = {row.human_code_id: row for row in pairs}
    participant_rows: list[ComponentParticipant] = []
    transitions: Counter[tuple[str, str]] = Counter()
    for participant in sorted(participants):
        human_states: dict[str, HumanState] = {}
        system_values: list[bool] = []
        pair_states: list[TransitionState] = []
        for human_id in component.human_code_ids:
            pair = by_human[human_id]
            lookup = {
                row.participant_id: row.classification
                for row in pair.evaluated_participants
            }
            pair_classification = lookup.get(participant)
            if pair_classification is None:
                if participant not in pair.missing_human_participant_ids:
                    raise ValueError("Participant missing from pair denominator")
                human_states[human_id] = "missing"
                pair_states.append("missing")
                continue
            pair_states.append(pair_classification)
            system_values.append(
                pair_classification in {"true_positive", "false_positive"}
            )
            human_states[human_id] = (
                "positive"
                if pair_classification in {"true_positive", "false_negative"}
                else "negative"
            )
        if system_values and len(set(system_values)) != 1:
            raise ValueError("System decision disagrees across component pairs")
        human_component_state = _aggregate_human_state(list(human_states.values()))
        system_positive = system_values[0] if system_values else None
        classification = (
            None
            if system_positive is None
            else _classify(system_positive, human_component_state)
        )
        component_state: TransitionState = classification or "missing"
        for pair_state in pair_states:
            transitions[(pair_state, component_state)] += 1
        participant_rows.append(
            ComponentParticipant(
                participant_id=participant,
                system_positive=system_positive,
                human_states=human_states,
                human_component_state=human_component_state,
                classification=classification,
            )
        )
    counts = Counter(
        row.classification for row in participant_rows if row.classification is not None
    )
    missing = sum(row.classification is None for row in participant_rows)
    precision = _ratio(
        counts["true_positive"],
        counts["true_positive"] + counts["false_positive"],
    )
    recall = _ratio(
        counts["true_positive"],
        counts["true_positive"] + counts["false_negative"],
    )
    return ComponentEvaluation(
        component_id=component.id,
        topology=component.topology,
        system_code_ids=component.system_code_ids,
        human_code_ids=component.human_code_ids,
        participants=participant_rows,
        true_positive=counts["true_positive"],
        false_positive=counts["false_positive"],
        false_negative=counts["false_negative"],
        true_negative=counts["true_negative"],
        missing=missing,
        precision=precision,
        recall=recall,
        f1=(
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        ),
        specificity=_ratio(
            counts["true_negative"],
            counts["true_negative"] + counts["false_positive"],
        ),
        transitions=[
            ClassificationTransition(
                pairwise_classification=pairwise,
                component_classification=component_state,
                count=count,
            )
            for (pairwise, component_state), count in sorted(transitions.items())
        ],
    )


def _aggregate_human_state(states: list[HumanState]) -> HumanState:
    if not states:
        raise ValueError("Human component has no constituent states")
    if "positive" in states:
        return "positive"
    if all(state == "negative" for state in states):
        return "negative"
    return "missing"


def _classify(
    system_positive: bool,
    human_state: HumanState,
) -> Classification | None:
    if human_state == "missing":
        return None
    if system_positive and human_state == "positive":
        return "true_positive"
    if system_positive:
        return "false_positive"
    if human_state == "positive":
        return "false_negative"
    return "true_negative"


def write_xai_fungi_component_commensurability_bundle(
    package: dict[str, Any],
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write the local diagnostic without overwrite."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"XAI-FUNGI component output already exists: {root}")
    parsed = ComponentCommensurabilityPackage.model_validate(package)
    _validate_package(parsed.model_dump(mode="json"))
    payload = _json_bytes(parsed.model_dump(mode="json"))
    manifest = ComponentBundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_component_commensurability_bundle",
        files={"component_commensurability.json": _sha256_bytes(payload)},
    )
    files = {
        "component_commensurability.json": payload,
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
        **verify_xai_fungi_component_commensurability_bundle(root),
    }


def verify_xai_fungi_component_commensurability_bundle(
    bundle_dir: Path | str,
    *,
    failure_localization_bundle: Path | str | None = None,
) -> dict[str, Any]:
    """Verify hashes, internals, and optional exact Plan #290 reproduction."""
    root = Path(bundle_dir)
    manifest = ComponentBundleManifest.model_validate(
        _read_json_object(root / "bundle_manifest.json")
    )
    expected = set(manifest.files) | {"bundle_manifest.json"}
    if {path.name for path in root.iterdir() if path.is_file()} != expected:
        raise ValueError("XAI-FUNGI component bundle file set mismatch")
    for name, digest in manifest.files.items():
        if _sha256_file(root / name) != digest:
            raise ValueError(f"XAI-FUNGI component hash mismatch for {name}")
    package = ComponentCommensurabilityPackage.model_validate(
        _read_json_object(root / "component_commensurability.json")
    )
    payload = package.model_dump(mode="json")
    _validate_package(payload)
    if failure_localization_bundle is not None:
        source_root = Path(failure_localization_bundle)
        if package.input_failure_localization_manifest_sha256 != _sha256_file(
            source_root / "bundle_manifest.json"
        ):
            raise ValueError("Plan #290 manifest hash drift")
        if build_xai_fungi_component_commensurability(source_root) != payload:
            raise ValueError("Component diagnostic does not reproduce Plan #290")
    return {"status": "ok", **_aggregate_report(package)}


def _validate_package(package: dict[str, Any]) -> None:
    parsed = ComponentCommensurabilityPackage.model_validate(package)
    if parsed.trace_id != EXPECTED_TRACE_ID or parsed.execution_model != EXPECTED_MODEL:
        raise ValueError("Component trace/model drift")
    component_ids = [row.component_id for row in parsed.components]
    if component_ids != sorted(component_ids) or len(component_ids) != len(
        set(component_ids)
    ):
        raise ValueError("Component identity/order drift")
    all_participants: set[str] = set()
    participant_sets: list[set[str]] = []
    for component in parsed.components:
        if (
            component.system_code_ids != sorted(set(component.system_code_ids))
            or component.human_code_ids != sorted(set(component.human_code_ids))
            or len(component.system_code_ids) != 1
            or len(component.human_code_ids) not in {1, 2}
            or component.topology
            != (
                "one_to_one"
                if len(component.human_code_ids) == 1
                else "system_one_to_many"
            )
        ):
            raise ValueError("Frozen component topology/membership drift")
        participant_ids = [row.participant_id for row in component.participants]
        if participant_ids != sorted(participant_ids) or len(participant_ids) != len(
            set(participant_ids)
        ):
            raise ValueError("Component participant identity/order drift")
        all_participants.update(participant_ids)
        participant_sets.append(set(participant_ids))
        for row in component.participants:
            if sorted(row.human_states) != sorted(component.human_code_ids):
                raise ValueError("Component human membership drift")
            expected_human = _aggregate_human_state(list(row.human_states.values()))
            if row.human_component_state != expected_human:
                raise ValueError("Human aggregation drift")
            if row.system_positive is None and any(
                state != "missing" for state in row.human_states.values()
            ):
                raise ValueError("System decision missing despite observed human row")
            expected_classification = (
                None
                if row.system_positive is None
                else _classify(row.system_positive, expected_human)
            )
            if row.classification != expected_classification:
                raise ValueError("Component classification drift")
        counts = Counter(
            row.classification
            for row in component.participants
            if row.classification is not None
        )
        missing = sum(row.classification is None for row in component.participants)
        observed = {
            "true_positive": component.true_positive,
            "false_positive": component.false_positive,
            "false_negative": component.false_negative,
            "true_negative": component.true_negative,
        }
        if observed != {key: counts[key] for key in observed}:
            raise ValueError("Component confusion drift")
        if component.missing != missing:
            raise ValueError("Component missingness drift")
        precision = _ratio(
            component.true_positive,
            component.true_positive + component.false_positive,
        )
        recall = _ratio(
            component.true_positive,
            component.true_positive + component.false_negative,
        )
        expected_f1 = (
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        )
        if (
            component.precision != precision
            or component.recall != recall
            or component.f1 != expected_f1
            or component.specificity
            != _ratio(
                component.true_negative,
                component.true_negative + component.false_positive,
            )
        ):
            raise ValueError("Component metric drift")
        expected_transitions: Counter[tuple[str, str]] = Counter()
        for row in component.participants:
            component_state = row.classification or "missing"
            for human_state in row.human_states.values():
                pair_state = (
                    "missing"
                    if human_state == "missing"
                    else _classify(bool(row.system_positive), human_state)
                )
                expected_transitions[(str(pair_state), component_state)] += 1
        expected_transition_rows = [
            ClassificationTransition(
                pairwise_classification=pairwise,
                component_classification=component_state,
                count=count,
            )
            for (pairwise, component_state), count in sorted(
                expected_transitions.items()
            )
        ]
        if component.transitions != expected_transition_rows:
            raise ValueError("Component transition drift")
    if any(values != all_participants for values in participant_sets):
        raise ValueError("Component participant universe drift")
    expected_counts = _counts_from_components(parsed.components, all_participants)
    if parsed.counts.model_dump(mode="json") != expected_counts:
        raise ValueError("Component package count drift")


def _counts_from_components(
    components: list[ComponentEvaluation],
    participants: set[str],
) -> dict[str, int]:
    transitions = [
        transition
        for component in components
        for transition in component.transitions
    ]
    return {
        "component_count": len(components),
        "participant_count": len(participants),
        "component_participant_opportunity_count": sum(
            len(row.participants) for row in components
        ),
        "evaluated_component_participant_count": sum(
            len(row.participants) - row.missing for row in components
        ),
        "excluded_missing_component_count": sum(row.missing for row in components),
        "pairwise_opportunity_count": sum(row.count for row in transitions),
        "pairwise_false_positive_count": sum(
            row.count
            for row in transitions
            if row.pairwise_classification == "false_positive"
        ),
        "granularity_recovered_false_positive_count": sum(
            row.count
            for row in transitions
            if row.pairwise_classification == "false_positive"
            and row.component_classification == "true_positive"
        ),
        "residual_pairwise_false_positive_transition_count": sum(
            row.count
            for row in transitions
            if row.pairwise_classification == "false_positive"
            and row.component_classification != "true_positive"
        ),
        "residual_component_false_positive_count": sum(
            row.false_positive for row in components
        ),
        "successful_trace_call_count": 98,
    }


def _aggregate_report(
    package: ComponentCommensurabilityPackage,
) -> dict[str, Any]:
    tp = sum(row.true_positive for row in package.components)
    fp = sum(row.false_positive for row in package.components)
    fn = sum(row.false_negative for row in package.components)
    tn = sum(row.true_negative for row in package.components)
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    transition_counts: Counter[tuple[str, str]] = Counter()
    shapes: Counter[tuple[str, int, int]] = Counter()
    topology_rows: dict[str, list[ComponentEvaluation]] = {}
    for component in package.components:
        topology_rows.setdefault(component.topology, []).append(component)
        shapes[
            (
                component.topology,
                len(component.system_code_ids),
                len(component.human_code_ids),
            )
        ] += 1
        for row in component.transitions:
            transition_counts[
                (row.pairwise_classification, row.component_classification)
            ] += row.count
    return {
        **package.counts.model_dump(mode="json"),
        "pooled_component_metrics": {
            "true_positive": tp,
            "false_positive": fp,
            "false_negative": fn,
            "true_negative": tn,
            "precision": precision,
            "recall": recall,
            "f1": (
                None
                if precision is None
                or recall is None
                or precision + recall == 0
                else 2 * precision * recall / (precision + recall)
            ),
            "specificity": _ratio(tn, tn + fp),
        },
        "component_shapes": [
            {
                "topology": topology,
                "system_code_count": system_count,
                "human_code_count": human_count,
                "component_count": count,
            }
            for (topology, system_count, human_count), count in sorted(shapes.items())
        ],
        "topology_metrics": [
            {
                "topology": topology,
                "component_count": len(rows),
                **_pooled_metrics(rows),
            }
            for topology, rows in sorted(topology_rows.items())
        ],
        "pairwise_to_component_transitions": [
            {
                "pairwise_classification": pairwise,
                "component_classification": component,
                "count": count,
            }
            for (pairwise, component), count in sorted(transition_counts.items())
        ],
        "model_calls_made": package.model_calls_made,
    }


def _pooled_metrics(rows: list[ComponentEvaluation]) -> dict[str, Any]:
    tp = sum(row.true_positive for row in rows)
    fp = sum(row.false_positive for row in rows)
    fn = sum(row.false_negative for row in rows)
    tn = sum(row.true_negative for row in rows)
    precision = _ratio(tp, tp + fp)
    recall = _ratio(tp, tp + fn)
    return {
        "true_positive": tp,
        "false_positive": fp,
        "false_negative": fn,
        "true_negative": tn,
        "missing": sum(row.missing for row in rows),
        "precision": precision,
        "recall": recall,
        "f1": (
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        ),
        "specificity": _ratio(tn, tn + fp),
    }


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
    ).encode()


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON object {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object at {path}")
    return value
