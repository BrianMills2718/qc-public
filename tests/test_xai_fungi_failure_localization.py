from __future__ import annotations

import sys
from pathlib import Path

import pytest

import qc_cli
from qc_clean.core.xai_fungi_failure_localization import (
    AlignmentComponent,
    FailureLocalizationPackage,
    PairLocalization,
    ParticipantClassification,
    _classification_counts,
    _code_dispositions,
    _prevalence_gap_stratum,
    _stratum_summaries,
    _strong_components,
    _validate_package,
    verify_xai_fungi_failure_localization_bundle,
    write_xai_fungi_failure_localization_bundle,
)
from qc_clean.core.xai_fungi_transfer_comparison import (
    PrevalenceRow,
    ReciprocalAlignment,
)
from scripts import (
    build_xai_fungi_failure_localization as build_script,
    verify_xai_fungi_failure_localization as verify_script,
)


def _edge(
    system: str,
    human: str,
    alignment_class: str,
) -> ReciprocalAlignment:
    forward = (
        "strong"
        if alignment_class == "reciprocal_strong"
        else "partial"
        if alignment_class in {"reciprocal_partial", "system_to_human_only"}
        else None
    )
    reverse = (
        "strong"
        if alignment_class == "reciprocal_strong"
        else "partial"
        if alignment_class in {"reciprocal_partial", "human_to_system_only"}
        else None
    )
    return ReciprocalAlignment(
        system_code_id=system,
        human_code_id=human,
        system_to_human_relation=forward,
        human_to_system_relation=reverse,
        alignment_class=alignment_class,
    )


def test_dispositions_use_strongest_frozen_relation() -> None:
    edges = [
        _edge("S1", "H1", "reciprocal_strong"),
        _edge("S1", "H2", "reciprocal_strong"),
        _edge("S2", "H2", "reciprocal_partial"),
        _edge("S3", "H3", "system_to_human_only"),
    ]
    rows = _code_dispositions(
        ["S1", "S2", "S3", "S4"],
        ["H1", "H2", "H3", "H4"],
        edges,
    )
    assert {(row.side, row.code_id): row.disposition for row in rows} == {
        ("system", "S1"): "reciprocal_strong",
        ("system", "S2"): "reciprocal_partial",
        ("system", "S3"): "directional_only",
        ("system", "S4"): "no_alignment",
        ("human", "H1"): "reciprocal_strong",
        ("human", "H2"): "reciprocal_strong",
        ("human", "H3"): "directional_only",
        ("human", "H4"): "no_alignment",
    }


def test_strong_components_classify_bipartite_topology() -> None:
    components = _strong_components(
        [
            _edge("S1", "H1", "reciprocal_strong"),
            _edge("S1", "H2", "reciprocal_strong"),
            _edge("S2", "H3", "reciprocal_strong"),
            _edge("S2", "H4", "reciprocal_partial"),
        ]
    )
    observed = sorted(
        (
            tuple(row.system_code_ids),
            tuple(row.human_code_ids),
            row.edge_count,
            row.topology,
        )
        for row in components
    )
    assert observed == [
        (("S1",), ("H1", "H2"), 2, "system_one_to_many"),
        (("S2",), ("H3",), 1, "one_to_one"),
    ]


@pytest.mark.parametrize(
    ("gap", "expected"),
    [
        (0.05, "near_equal_abs_le_0_05"),
        (-0.05, "near_equal_abs_le_0_05"),
        (0.051, "system_higher_0_05_to_0_25"),
        (0.25, "system_higher_0_05_to_0_25"),
        (0.251, "system_higher_gt_0_25"),
        (-0.051, "human_higher_0_05_to_0_25"),
        (-0.25, "human_higher_0_05_to_0_25"),
        (-0.251, "human_higher_gt_0_25"),
    ],
)
def test_prevalence_gap_strata_have_fixed_boundaries(gap: float, expected: str) -> None:
    assert _prevalence_gap_stratum(gap) == expected


def test_participant_classification_counts_are_exact() -> None:
    rows = [
        ParticipantClassification(participant_id="P1", classification="true_positive"),
        ParticipantClassification(participant_id="P2", classification="false_positive"),
        ParticipantClassification(participant_id="P3", classification="false_negative"),
        ParticipantClassification(participant_id="P4", classification="true_negative"),
        ParticipantClassification(participant_id="P5", classification="false_positive"),
    ]
    assert _classification_counts(rows) == {
        "true_positive": 1,
        "false_positive": 2,
        "false_negative": 1,
        "true_negative": 1,
    }


def _synthetic_package() -> dict:
    system_ids = [f"S{index:02d}" for index in range(16)]
    human_ids = [f"H{index:02d}" for index in range(82)]
    strong_pairs = [
        *(("S00", f"H{index:02d}") for index in range(5)),
        *((f"S{index:02d}", f"H{index + 4:02d}") for index in range(1, 9)),
    ]
    edges = [
        _edge(system, human, "reciprocal_strong") for system, human in strong_pairs
    ]
    candidates = [
        (system, human)
        for system in system_ids
        for human in human_ids
        if (system, human) not in strong_pairs
    ]
    classes = [
        "reciprocal_partial",
        "system_to_human_only",
        "human_to_system_only",
    ]
    edges.extend(
        _edge(system, human, classes[index % len(classes)])
        for index, (system, human) in enumerate(candidates[:94])
    )
    edges.sort(key=lambda row: (row.system_code_id, row.human_code_id))
    components = _strong_components(edges)
    component_by_pair: dict[tuple[str, str], AlignmentComponent] = {}
    for component in components:
        for system in component.system_code_ids:
            for human in component.human_code_ids:
                if (system, human) in strong_pairs:
                    component_by_pair[(system, human)] = component
    participants = [f"P{index:02d}" for index in range(39)]
    classifications = [
        *("true_positive" for _ in range(10)),
        *("false_positive" for _ in range(10)),
        *("false_negative" for _ in range(5)),
        *("true_negative" for _ in range(10)),
    ]
    precision = 10 / 20
    recall = 10 / 15
    f1 = 2 * precision * recall / (precision + recall)
    pair_rows = []
    for system, human in sorted(strong_pairs):
        component = component_by_pair[(system, human)]
        pair_rows.append(
            PairLocalization(
                system_code_id=system,
                human_code_id=human,
                component_id=component.id,
                topology=component.topology,
                system_strong_degree=sum(pair[0] == system for pair in strong_pairs),
                human_strong_degree=sum(pair[1] == human for pair in strong_pairs),
                denominator_stratum="incomplete",
                prevalence_gap_stratum="system_higher_0_05_to_0_25",
                prevalence=PrevalenceRow(
                    system_code_id=system,
                    human_code_id=human,
                    evaluated_participant_count=35,
                    excluded_missing_human_row_count=4,
                    true_positive=10,
                    false_positive=10,
                    false_negative=5,
                    true_negative=10,
                    precision=precision,
                    recall=recall,
                    f1=f1,
                    specificity=0.5,
                    system_prevalence=20 / 35,
                    human_prevalence=15 / 35,
                ),
                evaluated_participants=[
                    ParticipantClassification(
                        participant_id=participant,
                        classification=classification,
                    )
                    for participant, classification in zip(
                        participants[:35], classifications, strict=True
                    )
                ],
                missing_human_participant_ids=participants[35:],
            )
        )
    package = FailureLocalizationPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_failure_localization",
        trace_id="qualitative_coding/xai-fungi-transfer-plan289-v2",
        execution_model="openrouter/openai/gpt-5.6-luna",
        model_calls_made=0,
        inputs={
            "system_bundle_manifest_sha256": "1" * 64,
            "comparison_bundle_manifest_sha256": "2" * 64,
            "semantic_checkpoint_sha256": "3" * 64,
            "source_bundle_manifest_sha256": "4" * 64,
            "preflight_bundle_manifest_sha256": "5" * 64,
        },
        alignment_edges=edges,
        code_dispositions=_code_dispositions(system_ids, human_ids, edges),
        reciprocal_strong_components=components,
        pair_localizations=pair_rows,
        stratum_summaries=_stratum_summaries(pair_rows),
        counts={
            "system_code_count": 16,
            "human_code_count": 82,
            "alignment_edge_count": 107,
            "reciprocal_strong_pair_count": 13,
            "component_count": len(components),
            "pair_localization_count": 13,
            "participant_count": 39,
            "evaluated_pair_participant_count": 455,
            "excluded_missing_row_count": 52,
            "successful_trace_call_count": 98,
        },
        caveats=["synthetic"],
    )
    return package.model_dump(mode="json")


def test_synthetic_package_round_trips_and_refuses_overwrite(tmp_path: Path) -> None:
    package = _synthetic_package()
    _validate_package(package)
    output = tmp_path / "bundle"
    assert (
        write_xai_fungi_failure_localization_bundle(package, output)["status"] == "ok"
    )
    assert verify_xai_fungi_failure_localization_bundle(output)["status"] == "ok"
    with pytest.raises(ValueError, match="already exists"):
        write_xai_fungi_failure_localization_bundle(package, output)
    (output / "failure_localization.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_xai_fungi_failure_localization_bundle(output)


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (
            lambda package: package["pair_localizations"][0].__setitem__(
                "system_strong_degree", 99
            ),
            "topology drift",
        ),
        (
            lambda package: package["pair_localizations"][0][
                "missing_human_participant_ids"
            ].append("P00"),
            "overlap",
        ),
        (
            lambda package: package["pair_localizations"][0]["prevalence"].__setitem__(
                "specificity", 0.99
            ),
            "metric drift",
        ),
        (
            lambda package: package["stratum_summaries"][0].__setitem__(
                "false_positive", 999
            ),
            "summary drift",
        ),
    ],
)
def test_package_corruption_fails_closed(mutation, message) -> None:
    package = _synthetic_package()
    mutation(package)
    with pytest.raises(ValueError, match=message):
        _validate_package(package)


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            build_script,
            [
                "build-xai-fungi-failure-localization",
                "system",
                "comparison",
                "semantic",
                "source",
                "preflight",
                "output",
            ],
            ["system", "comparison", "semantic", "source", "preflight", "output"],
        ),
        (
            verify_script,
            [
                "verify-xai-fungi-failure-localization",
                "bundle",
                "system",
                "comparison",
                "semantic",
                "source",
                "preflight",
            ],
            ["bundle", "system", "comparison", "semantic", "source", "preflight"],
        ),
    ],
)
def test_qc_cli_forwards_plan290_arguments(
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
