from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest

import qc_cli
from qc_clean.core.xai_fungi_component_commensurability import (
    ComponentParticipant,
    _aggregate_human_state,
    _classify,
    _component_evaluation,
    _validate_package,
    verify_xai_fungi_component_commensurability_bundle,
    write_xai_fungi_component_commensurability_bundle,
)
from qc_clean.core.xai_fungi_failure_localization import (
    AlignmentComponent,
    PairLocalization,
    ParticipantClassification,
)
from qc_clean.core.xai_fungi_transfer_comparison import PrevalenceRow
from scripts import (
    build_xai_fungi_component_commensurability as build_script,
    verify_xai_fungi_component_commensurability as verify_script,
)


def _prevalence(
    system_id: str,
    human_id: str,
    classifications: list[str],
    missing: int = 0,
) -> PrevalenceRow:
    counts = {
        name: classifications.count(name)
        for name in (
            "true_positive",
            "false_positive",
            "false_negative",
            "true_negative",
        )
    }
    evaluated = len(classifications)
    precision = (
        counts["true_positive"]
        / (counts["true_positive"] + counts["false_positive"])
        if counts["true_positive"] + counts["false_positive"]
        else None
    )
    recall = (
        counts["true_positive"]
        / (counts["true_positive"] + counts["false_negative"])
        if counts["true_positive"] + counts["false_negative"]
        else None
    )
    return PrevalenceRow(
        system_code_id=system_id,
        human_code_id=human_id,
        evaluated_participant_count=evaluated,
        excluded_missing_human_row_count=missing,
        **counts,
        precision=precision,
        recall=recall,
        f1=(
            None
            if precision is None or recall is None or precision + recall == 0
            else 2 * precision * recall / (precision + recall)
        ),
        specificity=(
            counts["true_negative"]
            / (counts["true_negative"] + counts["false_positive"])
            if counts["true_negative"] + counts["false_positive"]
            else None
        ),
        system_prevalence=(
            counts["true_positive"] + counts["false_positive"]
        )
        / evaluated,
        human_prevalence=(
            counts["true_positive"] + counts["false_negative"]
        )
        / evaluated,
    )


def _pair(
    system_id: str,
    human_id: str,
    values: dict[str, str],
    missing: list[str] | None = None,
) -> PairLocalization:
    missing = missing or []
    component = AlignmentComponent(
        id="component",
        system_code_ids=[system_id],
        human_code_ids=["H1", "H2"],
        edge_count=2,
        topology="system_one_to_many",
    )
    classes = list(values.values())
    return PairLocalization(
        system_code_id=system_id,
        human_code_id=human_id,
        component_id=component.id,
        topology=component.topology,
        system_strong_degree=2,
        human_strong_degree=1,
        denominator_stratum="incomplete" if missing else "complete_39",
        prevalence_gap_stratum="near_equal_abs_le_0_05",
        prevalence=_prevalence(system_id, human_id, classes, len(missing)),
        evaluated_participants=[
            ParticipantClassification(participant_id=key, classification=value)
            for key, value in sorted(values.items())
        ],
        missing_human_participant_ids=sorted(missing),
    )


def test_human_component_state_is_three_valued() -> None:
    assert _aggregate_human_state(["negative", "positive"]) == "positive"
    assert _aggregate_human_state(["negative", "negative"]) == "negative"
    assert _aggregate_human_state(["negative", "missing"]) == "missing"
    assert _aggregate_human_state(["positive", "missing"]) == "positive"


def test_component_recovers_narrow_subtype_false_positive() -> None:
    component = AlignmentComponent(
        id="component",
        system_code_ids=["S1"],
        human_code_ids=["H1", "H2"],
        edge_count=2,
        topology="system_one_to_many",
    )
    rows = [
        _pair("S1", "H1", {"P1": "true_positive", "P2": "false_positive"}),
        _pair("S1", "H2", {"P1": "false_positive", "P2": "false_positive"}),
    ]
    result = _component_evaluation(component, rows, ["P1", "P2"])
    assert result.true_positive == 1
    assert result.false_positive == 1
    assert result.false_negative == 0
    assert result.true_negative == 0
    assert result.missing == 0
    assert [row.model_dump(mode="json") for row in result.transitions] == [
        {
            "pairwise_classification": "false_positive",
            "component_classification": "false_positive",
            "count": 2,
        },
        {
            "pairwise_classification": "false_positive",
            "component_classification": "true_positive",
            "count": 1,
        },
        {
            "pairwise_classification": "true_positive",
            "component_classification": "true_positive",
            "count": 1,
        },
    ]


def test_missing_subtype_is_not_imputed_negative() -> None:
    component = AlignmentComponent(
        id="component",
        system_code_ids=["S1"],
        human_code_ids=["H1", "H2"],
        edge_count=2,
        topology="system_one_to_many",
    )
    rows = [
        _pair("S1", "H1", {"P1": "false_positive", "P2": "true_positive"}),
        _pair(
            "S1",
            "H2",
            {"P2": "false_positive"},
            missing=["P1"],
        ),
    ]
    result = _component_evaluation(component, rows, ["P1", "P2"])
    by_participant = {row.participant_id: row for row in result.participants}
    assert by_participant["P1"].human_component_state == "missing"
    assert by_participant["P1"].classification is None
    assert by_participant["P2"].human_component_state == "positive"
    assert by_participant["P2"].classification == "true_positive"
    assert result.missing == 1


def test_classification_contract() -> None:
    assert _classify(True, "positive") == "true_positive"
    assert _classify(True, "negative") == "false_positive"
    assert _classify(False, "positive") == "false_negative"
    assert _classify(False, "negative") == "true_negative"
    assert _classify(True, "missing") is None


def _synthetic_package() -> dict:
    participants = [
        ComponentParticipant(
            participant_id="P1",
            system_positive=True,
            human_states={"H1": "positive"},
            human_component_state="positive",
            classification="true_positive",
        ),
        ComponentParticipant(
            participant_id="P2",
            system_positive=True,
            human_states={"H1": "negative"},
            human_component_state="negative",
            classification="false_positive",
        ),
    ]
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.xai_fungi_component_commensurability",
        "trace_id": "qualitative_coding/xai-fungi-transfer-plan289-v2",
        "execution_model": "openrouter/openai/gpt-5.6-luna",
        "model_calls_made": 0,
        "input_failure_localization_manifest_sha256": "a" * 64,
        "components": [
            {
                "component_id": "C1",
                "topology": "one_to_one",
                "system_code_ids": ["S1"],
                "human_code_ids": ["H1"],
                "participants": [
                    row.model_dump(mode="json") for row in participants
                ],
                "true_positive": 1,
                "false_positive": 1,
                "false_negative": 0,
                "true_negative": 0,
                "missing": 0,
                "precision": 0.5,
                "recall": 1.0,
                "f1": 2 / 3,
                "specificity": 0.0,
                "transitions": [
                    {
                        "pairwise_classification": "false_positive",
                        "component_classification": "false_positive",
                        "count": 1,
                    },
                    {
                        "pairwise_classification": "true_positive",
                        "component_classification": "true_positive",
                        "count": 1,
                    },
                ],
            }
        ],
        "counts": {
            "component_count": 1,
            "participant_count": 2,
            "component_participant_opportunity_count": 2,
            "evaluated_component_participant_count": 2,
            "excluded_missing_component_count": 0,
            "pairwise_opportunity_count": 2,
            "pairwise_false_positive_count": 1,
            "granularity_recovered_false_positive_count": 0,
            "residual_pairwise_false_positive_transition_count": 1,
            "residual_component_false_positive_count": 1,
            "successful_trace_call_count": 98,
        },
        "caveats": ["synthetic"],
    }


def test_package_round_trip_and_corruption(tmp_path: Path) -> None:
    package = _synthetic_package()
    _validate_package(package)
    output = tmp_path / "bundle"
    assert (
        write_xai_fungi_component_commensurability_bundle(package, output)["status"]
        == "ok"
    )
    assert (
        verify_xai_fungi_component_commensurability_bundle(output)["status"] == "ok"
    )
    with pytest.raises(ValueError, match="already exists"):
        write_xai_fungi_component_commensurability_bundle(package, output)
    corrupted = copy.deepcopy(package)
    corrupted["components"][0]["true_positive"] = 0
    with pytest.raises(ValueError, match="confusion drift"):
        _validate_package(corrupted)
    missing_system = copy.deepcopy(package)
    missing_system["components"][0]["participants"][0]["system_positive"] = None
    missing_system["components"][0]["participants"][0]["classification"] = None
    with pytest.raises(ValueError, match="System decision missing"):
        _validate_package(missing_system)
    (output / "component_commensurability.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_xai_fungi_component_commensurability_bundle(output)


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            build_script,
            [
                "build-xai-fungi-component-commensurability",
                "localization",
                "output",
            ],
            ["localization", "output"],
        ),
        (
            verify_script,
            [
                "verify-xai-fungi-component-commensurability",
                "bundle",
                "localization",
            ],
            ["bundle", "localization"],
        ),
    ],
)
def test_qc_cli_forwards_plan291_arguments(
    monkeypatch, script_module, command, expected
) -> None:
    captured = {}

    def fake_main(argv):
        captured["argv"] = argv
        return 0

    monkeypatch.setattr(script_module, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["qc_cli.py", *command])
    assert qc_cli.main() == 0
    assert captured["argv"] == expected
