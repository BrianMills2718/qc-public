from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

from scripts.run_theory_roundtrip_evaluation import (
    IndependentEncodingBatch,
    ReconstructionAnswer,
    ReconstructionBatch,
    _encoder_failures,
    _encoder_gate_result,
    _expected_reconstruction,
    _review_failures,
    _receipt_payload,
    build_review_packets,
    verify_result,
)


def _role(role: str, ref_kind: str, label: str) -> dict[str, str]:
    return {"role": role, "ref_kind": ref_kind, "label": label}


def _valid_batch() -> IndependentEncodingBatch:
    return IndependentEncodingBatch.model_validate(
        {
            "encodings": [
                {
                    "proposition_id": "P1",
                    "relation_type": "constitutive",
                    "temporal_form": "atemporal",
                    "configurational_form": "none",
                    "modality": "unspecified",
                    "root_predicate": "constitutes",
                    "causal_projection_allowed": False,
                    "roles": [
                        _role("constituting_arrangement", "configuration", "linked record"),
                        _role("constituted_phenomenon", "state", "reviewable openness"),
                        _role("evaluative_function", "process", "find and assess work"),
                    ],
                    "groups": [],
                    "nested_relations": [],
                    "qualifiers": [],
                    "prose_only_material_meaning": [],
                },
                {
                    "proposition_id": "P3",
                    "relation_type": "processual",
                    "temporal_form": "ordered_sequence",
                    "configurational_form": "none",
                    "modality": "possible",
                    "root_predicate": "supports_movement",
                    "causal_projection_allowed": False,
                    "roles": [
                        _role("enabling_context", "configuration", "practical exposure")
                    ],
                    "groups": [
                        {
                            "role": "pathway",
                            "operator": "sequence",
                            "group_force": "possible_sequence",
                            "minimum_satisfied": 2,
                            "ordered": True,
                            "inference_policy": "ordered_transition_only",
                            "members": ["awareness", "trying", "contribution"],
                            "transition_origin": "awareness",
                            "permitted_destinations": ["trying", "contribution"],
                        }
                    ],
                    "nested_relations": [],
                    "qualifiers": [
                        {
                            "kind": "boundary",
                            "effect": "blocks_inevitable_progression",
                            "target": "pathway",
                            "label": "attendance alone is insufficient",
                        }
                    ],
                    "prose_only_material_meaning": [],
                },
                {
                    "proposition_id": "P5",
                    "relation_type": "processual",
                    "temporal_form": "transition",
                    "configurational_form": "alternative",
                    "modality": "possible",
                    "root_predicate": "shapes_deliberation_toward",
                    "causal_projection_allowed": False,
                    "roles": [_role("condition", "configuration", "individual burdens")],
                    "groups": [
                        {
                            "role": "strategy",
                            "operator": "any_of",
                            "group_force": "inclusive_alternative",
                            "minimum_satisfied": 1,
                            "ordered": False,
                            "inference_policy": "set_level_only",
                            "members": ["delay", "restriction", "minimum compliance"],
                            "transition_origin": None,
                            "permitted_destinations": [],
                        }
                    ],
                    "nested_relations": [
                        {
                            "role": "mechanism",
                            "predicate": "weighs_in_disclosure_decision",
                            "relation_type": "processual",
                            "temporal_form": "transition",
                            "roles": [
                                _role("actor", "entity", "researcher"),
                                _role("considerations", "configuration", "labour and risk"),
                            ],
                        }
                    ],
                    "qualifiers": [],
                    "prose_only_material_meaning": [],
                },
                {
                    "proposition_id": "P6",
                    "relation_type": "functional_enablement",
                    "temporal_form": "atemporal",
                    "configurational_form": "descriptive_bundle",
                    "modality": "possible",
                    "root_predicate": "may_enable",
                    "causal_projection_allowed": False,
                    "roles": [
                        _role("process", "process", "circulation"),
                        _role("outcome", "state", "reuse and learning"),
                    ],
                    "groups": [
                        {
                            "role": "condition",
                            "operator": "descriptive_bundle",
                            "group_force": "scope_bundle",
                            "minimum_satisfied": None,
                            "ordered": False,
                            "inference_policy": "descriptive_only",
                            "members": [
                                "attributable",
                                "findable",
                                "intelligible",
                                "audience usable",
                            ],
                            "transition_origin": None,
                            "permitted_destinations": [],
                        }
                    ],
                    "nested_relations": [],
                    "qualifiers": [
                        {
                            "kind": "boundary",
                            "effect": "blocks_sufficiency_reading",
                            "target": "condition_bundle",
                            "label": "access alone is insufficient",
                        }
                    ],
                    "prose_only_material_meaning": [],
                },
            ]
        }
    )


def _perfect_review(packets) -> ReconstructionBatch:
    answers = []
    for packet in packets:
        answers.append(
            ReconstructionAnswer(
                packet_id=packet.packet_id,
                concise_reconstruction="Exact controlled-field reconstruction.",
                **_expected_reconstruction(packet),
            )
        )
    return ReconstructionBatch(answers=answers)


def test_valid_encoder_batch_and_material_failures() -> None:
    valid = _valid_batch()
    assert _encoder_failures(valid) == []

    prose_escape = valid.model_dump()
    prose_escape["encodings"][2]["prose_only_material_meaning"] = [
        "The mechanism is only in prose."
    ]
    failures = _encoder_failures(IndependentEncodingBatch.model_validate(prose_escape))
    assert "P5:material meaning left prose-only" in failures

    flattened = valid.model_dump()
    flattened["encodings"][2]["nested_relations"] = []
    failures = _encoder_failures(IndependentEncodingBatch.model_validate(flattened))
    assert "P5:nested deliberative mechanism changed" in failures


def test_corruption_packets_change_each_critical_reading() -> None:
    packets, key = build_review_packets(_valid_batch(), reviewer_label="a")
    by_pair = {}
    for packet in packets:
        identity = key[packet.packet_id]
        by_pair[(identity["proposition_id"], identity["condition"])] = (
            _expected_reconstruction(packet)
        )

    assert by_pair[("P1", "intact")]["causal_claim"] is False
    assert by_pair[("P1", "corrupted")]["causal_claim"] is True
    assert by_pair[("P3", "intact")]["movement_reading"] == (
        "ordered_movement_requires_two_or_more_states"
    )
    assert by_pair[("P3", "corrupted")]["movement_reading"] == (
        "one_state_can_satisfy_movement"
    )
    assert by_pair[("P5", "intact")]["mechanism_reading"] == (
        "nested_deliberative_mechanism"
    )
    assert by_pair[("P5", "corrupted")]["mechanism_reading"] == (
        "direct_condition_to_strategy"
    )
    assert by_pair[("P6", "intact")]["group_reading"] == "descriptive_bundle"
    assert by_pair[("P6", "intact")]["insufficiency_boundary_present"] is True
    assert by_pair[("P6", "corrupted")]["group_reading"] == (
        "jointly_sufficient_conjunction"
    )
    assert by_pair[("P6", "corrupted")]["insufficiency_boundary_present"] is False


def test_review_scoring_requires_every_controlled_field() -> None:
    packets, _ = build_review_packets(_valid_batch(), reviewer_label="b")
    perfect = _perfect_review(packets)
    assert _review_failures(packets, perfect) == []

    changed = deepcopy(perfect.model_dump())
    changed["answers"][0]["causal_claim"] = not changed["answers"][0]["causal_claim"]
    failures = _review_failures(packets, ReconstructionBatch.model_validate(changed))
    assert failures == [f"{packets[0].packet_id}:causal_claim"]

    reordered = perfect.model_dump()
    reordered["answers"].reverse()
    assert _review_failures(
        packets, ReconstructionBatch.model_validate(reordered)
    ) == ["reviewer packet IDs or order changed"]


def test_receipt_serialization_excludes_raw_provider_object() -> None:
    receipt = SimpleNamespace(
        usage={"total_tokens": 12},
        cost=0.0,
        model="model",
        requested_model="requested",
        resolved_model="resolved",
        execution_model="resolved",
        logical_call_id="call-1",
        routing_trace=None,
        finish_reason="stop",
        warnings=[],
        warning_records=[],
        cost_source="subscription",
        billing_mode="subscription_included",
        marginal_cost=0.0,
        cost_covers_all_attempts=True,
        cache_hit=False,
        raw_response=object(),
    )
    payload = _receipt_payload(receipt)
    assert payload["logical_call_id"] == "call-1"
    assert "raw_response" not in payload


def test_failed_encoder_gate_stops_before_reviewers_and_replays(tmp_path: Path) -> None:
    valid = _valid_batch()
    invalid_payload = valid.model_dump()
    invalid_payload["encodings"][2]["nested_relations"] = []
    invalid = IndependentEncodingBatch.model_validate(invalid_payload)
    protocol_path = tmp_path / "protocol.json"
    protocol_path.write_text("{}", encoding="utf-8")
    result = _encoder_gate_result(
        repo_root=Path(__file__).resolve().parents[1],
        protocol_path=protocol_path,
        encoder_models=("encoder-a", "encoder-b"),
        encoder_prompts=["prompt-a", "prompt-b"],
        encoder_batches=[valid, invalid],
        encoder_failures=[_encoder_failures(valid), _encoder_failures(invalid)],
        encoder_receipts=[{}, {}],
        trace_prefix="trace",
        recovered_from_observability=False,
    )
    (tmp_path / "run_summary.json").write_text(json.dumps(result), encoding="utf-8")
    assert result["reviewer_runs"] == []
    assert verify_result(tmp_path) == {
        "passed": False,
        "decision": "revise_representation",
    }
