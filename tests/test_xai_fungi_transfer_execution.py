from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

import qc_cli
import qc_clean.core.xai_fungi_transfer_execution as execution
from qc_clean.core.open_science_end_to_end_comparison import (
    SemanticItem,
    SemanticJudgeResponse,
    build_dual_orientation_prompts,
)
from qc_clean.core.thematic_coverage import (
    PrimaryCodingUnit,
    ThematicCoverageResult,
)
from qc_clean.core.xai_fungi_transfer_comparison import (
    ReciprocalAlignment,
    SemanticResponseRecord,
    _load_semantic_checkpoint,
    _macro_metrics,
    _micro_metrics,
    _participant_prevalence,
    _reciprocal_alignments,
    _write_semantic_checkpoint,
)
from qc_clean.core.xai_fungi_transfer_execution import (
    EXPECTED_EXECUTION_MODEL,
    TRACE_ID,
    ExecutionInputs,
    ExecutionLedger,
    _normalize_discovery_hierarchy,
    read_execution_ledger,
    run_xai_fungi_transfer_inference,
    verify_xai_fungi_system_bundle,
    write_xai_fungi_system_bundle,
)
from qc_clean.schemas.adapters import code_hierarchy_to_codebook
from qc_clean.schemas.analysis_schemas import (
    CodeHierarchy,
    ThematicCode,
    ThematicCoverageDecision,
)
from qc_clean.schemas.domain import Corpus, ProjectState
from scripts import (
    compare_xai_fungi_transfer as compare_script,
    run_xai_fungi_transfer as run_script,
    verify_xai_fungi_transfer as verify_script,
    verify_xai_fungi_transfer_comparison as verify_comparison_script,
)


def _hierarchy() -> CodeHierarchy:
    return CodeHierarchy(
        codes=[
            ThematicCode(
                id="TRUST",
                name="Trust",
                description="Trust in explanations",
                semantic_definition="Expressions of trust",
                level=0,
                mention_count=10,
                discovery_confidence=0.8,
            )
        ],
        total_codes=1,
        analysis_confidence=0.8,
        analytical_memo="fixture",
    )


def _ledger(logical_calls: int = 96) -> ExecutionLedger:
    tasks = [
        "qualitative_coding.xai_fungi.coverage_application",
        "qualitative_coding.xai_fungi.discovery",
    ]
    if logical_calls == 98:
        tasks.append("qualitative_coding.xai_fungi.semantic_alignment")
    return ExecutionLedger(
        observability_db_sha256="0" * 64,
        physical_attempt_count=logical_calls,
        successful_attempt_count=logical_calls,
        failed_attempt_count=0,
        successful_logical_call_count=logical_calls,
        requested_tasks=tasks,
        execution_models=[EXPECTED_EXECUTION_MODEL],
        prompt_tokens=1000,
        completion_tokens=500,
        total_tokens=1500,
        cost_usd=1.0,
        latency_seconds=10.0,
        retry_count=0,
        cache_hit_count=0,
    )


def _execution_inputs() -> ExecutionInputs:
    units = tuple(
        PrimaryCodingUnit(
            unit_id=f"unit-{index:04d}",
            doc_id="doc",
            primary_text=f"text {index}",
            start_char=index * 20,
            end_char=index * 20 + len(f"text {index}"),
            speaker=f"P{index % 39:02d}",
        )
        for index in range(2273)
    )
    return ExecutionInputs(
        state=ProjectState(id="fixture", corpus=Corpus()),
        atomic=SimpleNamespace(),
        units=units,
        projection={"fixture": True},
        discovery_prompt="fixture discovery",
        source_bundle_manifest_sha256="1" * 64,
        preflight_bundle_manifest_sha256="2" * 64,
        source_project_state_sha256="3" * 64,
        source_atomic_map_sha256="4" * 64,
        projection_sha256="5" * 64,
        corpus_sha256="6" * 64,
    )


def test_discovery_normalization_repairs_only_redundant_total() -> None:
    hierarchy = _hierarchy().model_copy(update={"total_codes": 99})
    normalized, record = _normalize_discovery_hierarchy(hierarchy)
    assert normalized.codes == hierarchy.codes
    assert normalized.analysis_confidence == hierarchy.analysis_confidence
    assert normalized.analytical_memo == hierarchy.analytical_memo
    assert normalized.total_codes == len(hierarchy.codes)
    assert record == {
        "field": "total_codes",
        "reported_value": 99,
        "normalized_value": 1,
        "rule": "set_redundant_total_to_exact_code_list_length",
    }
    unchanged, no_record = _normalize_discovery_hierarchy(normalized)
    assert unchanged == normalized
    assert no_record is None


@pytest.mark.asyncio
async def test_source_only_runner_promotes_exact_complete_package(
    tmp_path: Path, monkeypatch
) -> None:
    inputs = _execution_inputs()
    hierarchy = _hierarchy()
    codebook = code_hierarchy_to_codebook(hierarchy)

    async def fake_runner(*args, **kwargs):
        Path(kwargs["checkpoint_file"]).write_text("checkpoint", encoding="utf-8")
        return ThematicCoverageResult(
            hierarchy=hierarchy,
            codebook=codebook,
            decisions=tuple(
                ThematicCoverageDecision(
                    unit_id=unit.unit_id,
                    code_ids=["TRUST"] if index % 2 else [],
                )
                for index, unit in enumerate(inputs.units)
            ),
            run_report={"complete": True},
        )

    monkeypatch.setattr(
        execution, "load_xai_fungi_execution_inputs", lambda *args: inputs
    )
    monkeypatch.setattr(execution, "run_thematic_coverage_async", fake_runner)
    monkeypatch.setattr(
        execution, "read_execution_ledger", lambda *args, **kwargs: _ledger()
    )
    checkpoint = tmp_path / "checkpoint.json"
    package = await run_xai_fungi_transfer_inference(
        "source",
        "preflight",
        checkpoint,
        observability_db="ledger",
    )
    assert package["human_analysis_opened"] is False
    assert package["counts"] == {
        "primary_unit_count": 2273,
        "decision_count": 2273,
        "coded_unit_count": 1136,
        "no_code_unit_count": 1137,
        "code_count": 1,
        "application_count": 1136,
        "successful_inference_logical_call_count": 96,
    }
    assert len(package["decisions"]) == 2273
    assert len(package["applications"]) == 1136
    output = tmp_path / "system"
    assert write_xai_fungi_system_bundle(package, output)["status"] == "ok"
    assert verify_xai_fungi_system_bundle(output)["decision_count"] == 2273
    with pytest.raises(ValueError, match="already exists"):
        write_xai_fungi_system_bundle(package, output)


def test_observability_ledger_is_trace_exact_and_aggregate_only(tmp_path: Path) -> None:
    database = tmp_path / "ledger.sqlite"
    connection = sqlite3.connect(database)
    connection.execute(
        """
        CREATE TABLE llm_calls (
            id INTEGER PRIMARY KEY, model TEXT, prompt_tokens INTEGER,
            completion_tokens INTEGER, total_tokens INTEGER, cost REAL,
            marginal_cost REAL, cache_hit INTEGER, latency_s REAL, error TEXT,
            task TEXT, retry_count INTEGER, logical_call_id TEXT, trace_id TEXT
        )
        """
    )
    for index in range(96):
        connection.execute(
            """
            INSERT INTO llm_calls VALUES (?, ?, 10, 5, 15, 0.01, 0.01, 0, 0.5,
                NULL, ?, 0, ?, ?)
            """,
            (
                index + 1,
                EXPECTED_EXECUTION_MODEL,
                (
                    "qualitative_coding.xai_fungi.discovery"
                    if index == 0
                    else "qualitative_coding.xai_fungi.coverage_application"
                ),
                f"logical-{index}",
                TRACE_ID,
            ),
        )
    connection.execute(
        """
        INSERT INTO llm_calls VALUES (1000, 'other', 1, 1, 2, 9, 9, 0, 1,
            NULL, 'other', 0, 'other', 'other-trace')
        """
    )
    connection.execute(
        "UPDATE llm_calls SET cost = 0.50, marginal_cost = 0 WHERE id = 1"
    )
    connection.commit()
    connection.close()
    ledger = read_execution_ledger(database, trace_id=TRACE_ID)
    assert ledger.successful_logical_call_count == 96
    assert ledger.total_tokens == 1440
    assert ledger.cost_usd == pytest.approx(0.95)
    assert ledger.execution_models == [EXPECTED_EXECUTION_MODEL]


def _semantic_responses() -> list[SemanticResponseRecord]:
    return [
        SemanticResponseRecord(
            orientation="left_as_a",
            prompt_sha256="1" * 64,
            response=SemanticJudgeResponse(
                rows=[
                    {
                        "item_a_id": "S1",
                        "matches": [
                            {
                                "item_b_id": "H1",
                                "relation": "strong",
                                "rationale": "same",
                            },
                            {
                                "item_b_id": "H2",
                                "relation": "partial",
                                "rationale": "some",
                            },
                        ],
                    },
                    {
                        "item_a_id": "S2",
                        "matches": [
                            {
                                "item_b_id": "H2",
                                "relation": "partial",
                                "rationale": "one way",
                            }
                        ],
                    },
                ]
            ),
        ),
        SemanticResponseRecord(
            orientation="right_as_a",
            prompt_sha256="2" * 64,
            response=SemanticJudgeResponse(
                rows=[
                    {
                        "item_a_id": "H1",
                        "matches": [
                            {
                                "item_b_id": "S1",
                                "relation": "strong",
                                "rationale": "same",
                            }
                        ],
                    },
                    {
                        "item_a_id": "H2",
                        "matches": [
                            {
                                "item_b_id": "S1",
                                "relation": "partial",
                                "rationale": "some",
                            }
                        ],
                    },
                ]
            ),
        ),
    ]


def test_reciprocal_alignment_classes_are_orientation_explicit() -> None:
    rows = _reciprocal_alignments(_semantic_responses())
    assert [
        (row.system_code_id, row.human_code_id, row.alignment_class) for row in rows
    ] == [
        ("S1", "H1", "reciprocal_strong"),
        ("S1", "H2", "reciprocal_partial"),
        ("S2", "H2", "system_to_human_only"),
    ]


def test_semantic_checkpoint_is_resumable_and_contract_bound(tmp_path: Path) -> None:
    prompts = build_dual_orientation_prompts(
        [SemanticItem(id="S1", title="Trust", description="System trust")],
        [SemanticItem(id="H1", title="Trust", description="Human trust")],
        comparison_kind="code_category",
        protocol_seed="plan289-xai-fungi-code-alignment-v1",
    )
    response = _semantic_responses()[0]
    response = response.model_copy(
        update={
            "prompt_sha256": next(
                record["prompt_sha256"]
                for record in prompts["records"]
                if record["orientation"] == response.orientation
            ),
            "response": SemanticJudgeResponse(
                rows=[
                    {
                        "item_a_id": "S1",
                        "matches": [
                            {
                                "item_b_id": "H1",
                                "relation": "strong",
                                "rationale": "same",
                            }
                        ],
                    }
                ]
            ),
        }
    )
    checkpoint = tmp_path / "semantic.json"
    kwargs = {
        "system_bundle_manifest_sha256": "1" * 64,
        "human_analysis_sha256": "2" * 64,
        "semantic_inputs_sha256": "3" * 64,
        "prompts": prompts,
    }
    _write_semantic_checkpoint(checkpoint, responses=[response], **kwargs)
    assert _load_semantic_checkpoint(checkpoint, **kwargs) == [response]
    with pytest.raises(ValueError, match="contract drift"):
        _load_semantic_checkpoint(
            checkpoint,
            **{**kwargs, "human_analysis_sha256": "4" * 64},
        )


def test_prevalence_excludes_missing_rows_and_preserves_explicit_zero() -> None:
    system = SimpleNamespace(
        decisions=[
            SimpleNamespace(unit_id="u1", code_ids=["S1"]),
            SimpleNamespace(unit_id="u2", code_ids=["S1"]),
            SimpleNamespace(unit_id="u3", code_ids=[]),
        ]
    )
    human = SimpleNamespace(
        aggregate_rows=[
            SimpleNamespace(participant_id="P1", code_id="H1", total_occurrences=2),
            SimpleNamespace(participant_id="P2", code_id="H1", total_occurrences=0),
            # P3/H1 is missing and must not become a negative.
            SimpleNamespace(participant_id="P3", code_id="OTHER", total_occurrences=1),
        ]
    )
    alignments = [
        ReciprocalAlignment(
            system_code_id="S1",
            human_code_id="H1",
            system_to_human_relation="strong",
            human_to_system_relation="strong",
            alignment_class="reciprocal_strong",
        )
    ]
    rows = _participant_prevalence(
        system,
        human,
        alignments,
        unit_speakers={"u1": "P1", "u2": "P3", "u3": "P2"},
    )
    assert len(rows) == 1
    row = rows[0]
    assert row.evaluated_participant_count == 2
    assert row.excluded_missing_human_row_count == 1
    assert (
        row.true_positive,
        row.false_positive,
        row.false_negative,
        row.true_negative,
    ) == (
        1,
        0,
        0,
        1,
    )
    assert row.precision == row.recall == row.f1 == row.specificity == 1.0
    assert _macro_metrics(rows).f1 == 1.0
    assert _micro_metrics(rows).model_dump(mode="json") == {
        "pair_count": 1,
        "evaluated_pair_participant_count": 2,
        "true_positive": 1,
        "false_positive": 0,
        "false_negative": 0,
        "true_negative": 1,
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
        "specificity": 1.0,
    }


def test_incomplete_or_mixed_ledger_fails_package_promotion(
    tmp_path: Path, monkeypatch
) -> None:
    ledger = _ledger(95)
    with pytest.raises(ValueError, match="incomplete"):
        execution._validate_inference_ledger(ledger)
    mixed = _ledger()
    mixed.execution_models.append("openrouter/openai/gpt-5.6-terra")
    with pytest.raises(ValueError, match="model drift"):
        execution._validate_inference_ledger(mixed)


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            run_script,
            ["run-xai-fungi-transfer", "source", "preflight", "checkpoint", "output"],
            ["source", "preflight", "checkpoint", "output"],
        ),
        (
            verify_script,
            ["verify-xai-fungi-transfer", "system", "source", "preflight"],
            ["system", "source", "preflight"],
        ),
        (
            compare_script,
            [
                "compare-xai-fungi-transfer",
                "system",
                "source",
                "preflight",
                "semantic-checkpoint",
                "output",
            ],
            ["system", "source", "preflight", "semantic-checkpoint", "output"],
        ),
        (
            verify_comparison_script,
            ["verify-xai-fungi-transfer-comparison", "comparison"],
            ["comparison"],
        ),
    ],
)
def test_qc_cli_surfaces_forward_exact_arguments(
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
