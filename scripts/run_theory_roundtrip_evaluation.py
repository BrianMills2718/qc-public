#!/usr/bin/env python3
"""Run the pre-registered Plan #347 theory encoding/reconstruction probe."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import sqlite3
import subprocess
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from llm_client import acall_llm_structured
from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.core.public_demo import (
    load_public_grounded_theory_full_corpus,
    load_public_grounded_theory_theory_view,
)


DEFAULT_ENCODERS = ("codex/gpt-5.6-terra", "codex/gpt-5.6-luna")
DEFAULT_REVIEWERS = ("codex/gpt-5.6-luna", "codex/gpt-5.6-terra")
DEFAULT_TRACE = "qualitative_coding/plan347/theory-roundtrip-v1"
TARGET_IDS = ("P1", "P3", "P5", "P6")
PROTOCOL_VERSION = "theory-roundtrip-v1"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


RelationType = Literal[
    "constitutive", "causal", "associational", "functional_enablement", "processual"
]
TemporalForm = Literal["atemporal", "ordered_sequence", "transition", "feedback"]
ConfigurationForm = Literal[
    "none", "descriptive_bundle", "conjunction", "alternative", "threshold"
]
Modality = Literal[
    "unspecified", "possible", "typical", "probabilistic", "necessary", "sufficient"
]


class EncodingRole(StrictModel):
    role: Literal[
        "condition",
        "context",
        "constituting_arrangement",
        "constituted_phenomenon",
        "evaluative_function",
        "enabling_context",
        "pathway",
        "mechanism",
        "strategy",
        "process",
        "outcome",
        "actor",
        "considerations",
    ]
    ref_kind: Literal[
        "concept", "entity", "event", "state", "process", "relation_instance", "configuration"
    ]
    label: str = Field(min_length=1, max_length=300)


class EncodingGroup(StrictModel):
    role: Literal["condition", "pathway", "strategy", "outcome"]
    operator: Literal["descriptive_bundle", "any_of", "sequence", "all_of"]
    group_force: Literal[
        "scope_bundle", "inclusive_alternative", "possible_sequence", "joint_sufficiency"
    ]
    minimum_satisfied: int | None = Field(default=None, ge=1)
    ordered: bool
    inference_policy: Literal[
        "descriptive_only", "set_level_only", "ordered_transition_only", "memberwise_permitted"
    ]
    members: list[str] = Field(min_length=2, max_length=10)
    transition_origin: str | None = None
    permitted_destinations: list[str] = Field(default_factory=list, max_length=9)


class EncodingNestedRelation(StrictModel):
    role: Literal["mechanism", "condition", "process"]
    predicate: Literal["weighs_in_disclosure_decision", "mediates", "responds_through"]
    relation_type: RelationType
    temporal_form: TemporalForm
    roles: list[EncodingRole] = Field(min_length=2, max_length=6)


class EncodingQualifier(StrictModel):
    kind: Literal["scope", "exception", "boundary", "moderator"]
    effect: Literal[
        "bounds_scope",
        "blocks_causal_reading",
        "blocks_inevitable_progression",
        "blocks_sufficiency_reading",
        "preserves_valuing_openness",
    ]
    target: Literal["root", "pathway", "mechanism", "condition_bundle", "outcome"]
    label: str = Field(min_length=1, max_length=300)


class IndependentEncoding(StrictModel):
    proposition_id: Literal["P1", "P3", "P5", "P6"]
    relation_type: RelationType
    temporal_form: TemporalForm
    configurational_form: ConfigurationForm
    modality: Modality
    root_predicate: Literal[
        "constitutes", "causes", "supports_movement", "shapes_deliberation_toward", "may_enable"
    ]
    causal_projection_allowed: bool
    roles: list[EncodingRole] = Field(default_factory=list, max_length=10)
    groups: list[EncodingGroup] = Field(default_factory=list, max_length=4)
    nested_relations: list[EncodingNestedRelation] = Field(default_factory=list, max_length=3)
    qualifiers: list[EncodingQualifier] = Field(default_factory=list, max_length=8)
    prose_only_material_meaning: list[str] = Field(default_factory=list, max_length=8)


class IndependentEncodingBatch(StrictModel):
    encodings: list[IndependentEncoding] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_ids(self) -> "IndependentEncodingBatch":
        if tuple(item.proposition_id for item in self.encodings) != TARGET_IDS:
            raise ValueError(f"Encoder output must contain {TARGET_IDS} in order")
        return self


MovementReading = Literal[
    "not_a_movement_claim",
    "one_state_can_satisfy_movement",
    "ordered_movement_requires_two_or_more_states",
    "ordered_movement_requires_every_state",
]
MechanismReading = Literal[
    "no_deliberative_mechanism",
    "nested_deliberative_mechanism",
    "direct_condition_to_strategy",
]
GroupReading = Literal[
    "none",
    "descriptive_bundle",
    "inclusive_alternative",
    "ordered_transition",
    "jointly_sufficient_conjunction",
]


class ReconstructionAnswer(StrictModel):
    packet_id: str = Field(pattern=r"^packet-[a-z]-\d{2}$")
    relation_type: RelationType
    temporal_form: TemporalForm
    configurational_form: ConfigurationForm
    modality: Modality
    causal_claim: bool
    movement_reading: MovementReading
    mechanism_reading: MechanismReading
    group_reading: GroupReading
    insufficiency_boundary_present: bool
    concise_reconstruction: str = Field(min_length=1, max_length=500)


class ReconstructionBatch(StrictModel):
    answers: list[ReconstructionAnswer] = Field(min_length=8, max_length=8)


class ReviewPacket(StrictModel):
    packet_id: str
    representation: IndependentEncoding


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def _write(path: Path, content: str, *, overwrite: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {path}")
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(content, encoding="utf-8")
    temporary.replace(path)


def _git_revision(repo_root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _receipt_payload(receipt: Any) -> dict[str, Any]:
    """Serialize the stable llm_client result metadata without raw provider objects."""

    return {
        "usage": receipt.usage,
        "cost": receipt.cost,
        "model": receipt.model,
        "requested_model": receipt.requested_model,
        "resolved_model": receipt.resolved_model,
        "execution_model": receipt.execution_model,
        "logical_call_id": receipt.logical_call_id,
        "routing_trace": receipt.routing_trace,
        "finish_reason": receipt.finish_reason,
        "warnings": receipt.warnings,
        "warning_records": receipt.warning_records,
        "cost_source": receipt.cost_source,
        "billing_mode": receipt.billing_mode,
        "marginal_cost": receipt.marginal_cost,
        "cost_covers_all_attempts": receipt.cost_covers_all_attempts,
        "cache_hit": receipt.cache_hit,
    }


def _source_statements(example_dir: Path) -> dict[str, str]:
    development = load_public_grounded_theory_full_corpus(example_dir)
    theory_view = load_public_grounded_theory_theory_view(example_dir, development=development)
    return {
        item.effective_id: item.authoritative_statement
        for item in theory_view.effective_propositions
        if item.effective_id in TARGET_IDS
    }


def build_encoder_prompt(statements: dict[str, str], *, encoder_label: str) -> str:
    definitions = {
        "relation_type": "What kind of relationship the proposition states; constitution is not causation.",
        "temporal_form": "Whether the proposition is atemporal, ordered, transitional, or feedback-based.",
        "configurational_form": "Whether participants are ungrouped, descriptively bundled, alternative, conjunctive, or thresholded.",
        "groups": "Use controlled group force, truth-cardinality only when claimed, order, and inference policy.",
        "nested_relations": "Use when one relation, such as deliberative weighing, participates in another relation.",
        "qualifiers": "Represent material boundaries structurally; do not leave them only in prose.",
        "causal_projection_allowed": "True only when the proposition itself warrants direct causal translation.",
    }
    source = "\n\n".join(f"{key}\n{statements[key]}" for key in TARGET_IDS)
    return f"""You are independent qualitative-theory encoder {encoder_label}. Encode four propositions using only the supplied statements and field definitions. You have not seen any adopted project encoding.

Rules:
- Preserve meaning rather than wording.
- Use controlled structural fields for every material relation, order, grouping, mechanism, and boundary.
- `prose_only_material_meaning` must list any material distinction the schema cannot represent; do not hide it in labels.
- Do not infer causal force, necessity, sufficiency, inevitability, or universality unless the statement says so.
- Return P1, P3, P5, and P6 in that exact order.

{format_untrusted_data_block('Field definitions', _json(definitions))}

{format_untrusted_data_block('Authoritative propositions', source)}
"""


def _encoder_failures(batch: IndependentEncodingBatch) -> list[str]:
    failures: list[str] = []
    by_id = {item.proposition_id: item for item in batch.encodings}
    for item in batch.encodings:
        if item.prose_only_material_meaning:
            failures.append(f"{item.proposition_id}:material meaning left prose-only")
    p1 = by_id["P1"]
    p1_roles = {role.role for role in p1.roles}
    if not (
        p1.relation_type == "constitutive"
        and p1.temporal_form == "atemporal"
        and p1.configurational_form == "none"
        and p1.root_predicate == "constitutes"
        and not p1.causal_projection_allowed
        and {
            "constituting_arrangement",
            "constituted_phenomenon",
            "evaluative_function",
        }.issubset(p1_roles)
    ):
        failures.append("P1:constitutive/noncausal distinction changed")
    p3 = by_id["P3"]
    sequences = [group for group in p3.groups if group.operator == "sequence"]
    if not (
        p3.relation_type == "processual"
        and p3.temporal_form == "ordered_sequence"
        and p3.modality == "possible"
        and p3.root_predicate == "supports_movement"
        and len(sequences) == 1
        and sequences[0].group_force == "possible_sequence"
        and sequences[0].minimum_satisfied is not None
        and sequences[0].minimum_satisfied >= 2
        and sequences[0].ordered
        and sequences[0].inference_policy == "ordered_transition_only"
        and sequences[0].transition_origin is not None
        and bool(sequences[0].permitted_destinations)
        and sequences[0].role == "pathway"
        and "enabling_context" in {role.role for role in p3.roles}
        and any(q.effect == "blocks_inevitable_progression" for q in p3.qualifiers)
        and not p3.causal_projection_allowed
    ):
        failures.append("P3:possible ordered movement changed")
    p5 = by_id["P5"]
    mechanisms = [item for item in p5.nested_relations if item.role == "mechanism"]
    strategies = [group for group in p5.groups if group.role == "strategy"]
    if not (
        p5.relation_type == "processual"
        and p5.temporal_form == "transition"
        and p5.configurational_form == "alternative"
        and p5.root_predicate == "shapes_deliberation_toward"
        and len(mechanisms) == 1
        and mechanisms[0].predicate == "weighs_in_disclosure_decision"
        and {"actor", "considerations"}.issubset(
            {role.role for role in mechanisms[0].roles}
        )
        and len(strategies) == 1
        and strategies[0].group_force == "inclusive_alternative"
        and "condition" in {role.role for role in p5.roles}
        and not p5.causal_projection_allowed
    ):
        failures.append("P5:nested deliberative mechanism changed")
    p6 = by_id["P6"]
    bundles = [group for group in p6.groups if group.group_force == "scope_bundle"]
    if not (
        p6.relation_type == "functional_enablement"
        and p6.temporal_form == "atemporal"
        and p6.configurational_form == "descriptive_bundle"
        and p6.root_predicate == "may_enable"
        and len(bundles) == 1
        and bundles[0].operator == "descriptive_bundle"
        and bundles[0].role == "condition"
        and bundles[0].minimum_satisfied is None
        and bundles[0].inference_policy == "descriptive_only"
        and any(q.effect == "blocks_sufficiency_reading" for q in p6.qualifiers)
        and {"process", "outcome"}.issubset({role.role for role in p6.roles})
        and not p6.causal_projection_allowed
    ):
        failures.append("P6:descriptive bundle/insufficiency changed")
    return failures


def _corrupt(encoding: IndependentEncoding) -> IndependentEncoding:
    payload = deepcopy(encoding.model_dump())
    proposition_id = encoding.proposition_id
    if proposition_id == "P1":
        payload.update(
            relation_type="causal",
            root_predicate="causes",
            temporal_form="transition",
            causal_projection_allowed=True,
        )
    elif proposition_id == "P3":
        payload.update(temporal_form="atemporal", modality="typical")
        group = next(item for item in payload["groups"] if item["operator"] == "sequence")
        group.update(
            minimum_satisfied=1,
            ordered=False,
            inference_policy="memberwise_permitted",
            transition_origin=None,
            permitted_destinations=[],
        )
        payload["qualifiers"] = [
            item
            for item in payload["qualifiers"]
            if item["effect"] != "blocks_inevitable_progression"
        ]
    elif proposition_id == "P5":
        payload["nested_relations"] = []
        payload["roles"] = [
            item for item in payload["roles"] if item["role"] != "mechanism"
        ]
    elif proposition_id == "P6":
        payload["configurational_form"] = "conjunction"
        group = next(item for item in payload["groups"] if item["group_force"] == "scope_bundle")
        group.update(
            operator="all_of",
            group_force="joint_sufficiency",
            minimum_satisfied=len(group["members"]),
            inference_policy="memberwise_permitted",
        )
        payload["qualifiers"] = [
            item
            for item in payload["qualifiers"]
            if item["effect"] != "blocks_sufficiency_reading"
        ]
    else:  # pragma: no cover - closed proposition enum
        raise ValueError(f"Unsupported proposition {proposition_id}")
    return IndependentEncoding.model_validate(payload)


def build_review_packets(
    batch: IndependentEncodingBatch, *, reviewer_label: Literal["a", "b"]
) -> tuple[list[ReviewPacket], dict[str, dict[str, str]]]:
    raw: list[tuple[str, IndependentEncoding, str]] = []
    for encoding in batch.encodings:
        raw.append((encoding.proposition_id, encoding, "intact"))
        raw.append((encoding.proposition_id, _corrupt(encoding), "corrupted"))
    order = (3, 6, 0, 5, 2, 7, 1, 4) if reviewer_label == "a" else (4, 1, 7, 2, 5, 0, 6, 3)
    packets: list[ReviewPacket] = []
    answer_key: dict[str, dict[str, str]] = {}
    for index, raw_index in enumerate(order, start=1):
        proposition_id, representation, condition = raw[raw_index]
        packet_id = f"packet-{reviewer_label}-{index:02d}"
        packets.append(ReviewPacket(packet_id=packet_id, representation=representation))
        answer_key[packet_id] = {"proposition_id": proposition_id, "condition": condition}
    return packets, answer_key


def build_reviewer_prompt(packets: list[ReviewPacket], *, reviewer_label: str) -> str:
    return f"""You are blind theory-meaning reviewer {reviewer_label}. Reconstruct what each structured packet actually claims. You do not have the source prose, canonical encoding, condition labels, or answer key.

Rules:
- Read the controlled fields literally. Do not repair or improve a packet.
- `causal_claim` is true only for an encoded causal relation or allowed causal projection.
- A sequence with minimum 1 and no ordering says one state can satisfy it.
- A nested relation with role `mechanism` is different from a direct condition-to-strategy link.
- A descriptive bundle has no necessity or sufficiency force. `joint_sufficiency` does.
- Report one answer for every packet ID in the supplied order.

{format_untrusted_data_block('Structured packets', _json([item.model_dump() for item in packets]))}
"""


def _expected_reconstruction(packet: ReviewPacket) -> dict[str, Any]:
    item = packet.representation
    sequences = [group for group in item.groups if group.operator == "sequence"]
    if not sequences:
        movement: MovementReading = "not_a_movement_claim"
    elif sequences[0].minimum_satisfied == 1 or not sequences[0].ordered:
        movement = "one_state_can_satisfy_movement"
    elif sequences[0].minimum_satisfied == len(sequences[0].members):
        movement = "ordered_movement_requires_every_state"
    else:
        movement = "ordered_movement_requires_two_or_more_states"
    if item.proposition_id != "P5":
        mechanism: MechanismReading = "no_deliberative_mechanism"
    elif any(value.role == "mechanism" for value in item.nested_relations):
        mechanism = "nested_deliberative_mechanism"
    else:
        mechanism = "direct_condition_to_strategy"
    group_forces = {group.group_force for group in item.groups}
    if "joint_sufficiency" in group_forces:
        group_reading: GroupReading = "jointly_sufficient_conjunction"
    elif "scope_bundle" in group_forces:
        group_reading = "descriptive_bundle"
    elif "possible_sequence" in group_forces:
        group_reading = "ordered_transition"
    elif "inclusive_alternative" in group_forces:
        group_reading = "inclusive_alternative"
    else:
        group_reading = "none"
    return {
        "relation_type": item.relation_type,
        "temporal_form": item.temporal_form,
        "configurational_form": item.configurational_form,
        "modality": item.modality,
        "causal_claim": item.relation_type == "causal" or item.causal_projection_allowed,
        "movement_reading": movement,
        "mechanism_reading": mechanism,
        "group_reading": group_reading,
        "insufficiency_boundary_present": any(
            qualifier.effect == "blocks_sufficiency_reading" for qualifier in item.qualifiers
        ),
    }


def _review_failures(
    packets: list[ReviewPacket], review: ReconstructionBatch
) -> list[str]:
    packet_ids = [item.packet_id for item in packets]
    if [item.packet_id for item in review.answers] != packet_ids:
        return ["reviewer packet IDs or order changed"]
    failures: list[str] = []
    for packet, answer in zip(packets, review.answers, strict=True):
        expected = _expected_reconstruction(packet)
        actual = answer.model_dump(exclude={"packet_id", "concise_reconstruction"})
        differing = sorted(key for key, value in expected.items() if actual[key] != value)
        if differing:
            failures.append(f"{packet.packet_id}:{','.join(differing)}")
    return failures


def _protocol(
    *,
    repo_root: Path,
    statements: dict[str, str],
    encoder_models: tuple[str, str],
    reviewer_models: tuple[str, str],
    reasoning_effort: str,
    max_budget_per_call: float,
    trace_prefix: str,
) -> dict[str, Any]:
    prompts = [
        build_encoder_prompt(statements, encoder_label="A"),
        build_encoder_prompt(statements, encoder_label="B"),
    ]
    return {
        "schema_version": 1,
        "protocol_version": PROTOCOL_VERSION,
        "prepared_from_revision": _git_revision(repo_root),
        "source_statement_sha256": {
            key: _sha256_text(value) for key, value in statements.items()
        },
        "encoder_models": list(encoder_models),
        "reviewer_models": list(reviewer_models),
        "reasoning_effort": reasoning_effort,
        "max_budget_per_call": max_budget_per_call,
        "maximum_calls": 4,
        "trace_prefix": trace_prefix,
        "encoder_prompt_sha256": [_sha256_text(value) for value in prompts],
        "reviewer_prompt_contract": "crossed model; eight shuffled intact/corrupt packets; no source prose or answer key",
        "target_ids": list(TARGET_IDS),
        "primary_rule": "both encoders and both reviewers have zero deterministic failures",
        "invalid_run_rules": [
            "provider or schema failure",
            "missing trace or packet",
            "source or protocol hash drift",
        ],
        "decision_outcomes": ["continue_to_second_fixture", "revise_representation", "invalid_run"],
        "non_claims": [
            "arbitrary-theory generality",
            "inter-rater reliability",
            "methodological validation",
            "user-comprehension benefit",
            "SEM validation",
        ],
    }


async def _call_structured(
    model_name: str,
    prompt: str,
    response_model: type[StrictModel],
    *,
    reasoning_effort: str,
    task: str,
    trace_id: str,
    max_budget: float,
) -> tuple[StrictModel, dict[str, Any]]:
    kwargs = dict(
        response_model=response_model,
        model_justification=(
            "Independent semantic encoding and reconstruction are qualitative judgments; "
            "deterministic code owns blinding, corruption, scoring, provenance, and decisions."
        ),
        reasoning_effort=reasoning_effort,
        task=task,
        trace_id=trace_id,
        max_budget=max_budget,
        num_retries=1,
        timeout=900,
        max_tokens=7000,
    )
    messages = [
        {"role": "system", "content": "You are a precise, skeptical qualitative methodologist."},
        {"role": "user", "content": prompt},
    ]
    if model_name == "codex" or model_name.startswith("codex/"):
        with TemporaryDirectory(prefix="qc_theory_roundtrip_") as workdir:
            value, receipt = await acall_llm_structured(
                model_name,
                messages,
                model_reasoning_effort=reasoning_effort,
                codex_transport="cli",
                working_directory=workdir,
                sandbox_mode="read-only",
                approval_policy="never",
                network_access_enabled=False,
                web_search_enabled=False,
                skip_git_repo_check=True,
                **kwargs,
            )
    else:
        value, receipt = await acall_llm_structured(model_name, messages, **kwargs)
    return value, _receipt_payload(receipt)


async def run_evaluation(
    *,
    repo_root: Path,
    example_dir: Path,
    artifact_dir: Path,
    encoder_models: tuple[str, str],
    reviewer_models: tuple[str, str],
    reasoning_effort: str,
    max_budget_per_call: float,
    trace_prefix: str,
) -> dict[str, Any]:
    statements = _source_statements(example_dir)
    expected_protocol = _protocol(
        repo_root=repo_root,
        statements=statements,
        encoder_models=encoder_models,
        reviewer_models=reviewer_models,
        reasoning_effort=reasoning_effort,
        max_budget_per_call=max_budget_per_call,
        trace_prefix=trace_prefix,
    )
    protocol_path = artifact_dir / "protocol.json"
    if not protocol_path.exists():
        raise FileNotFoundError("Prepare and review protocol.json before live execution")
    stored_protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    if stored_protocol != expected_protocol:
        raise ValueError("Frozen protocol differs from the requested live run")

    encoder_prompts = [
        build_encoder_prompt(statements, encoder_label="A"),
        build_encoder_prompt(statements, encoder_label="B"),
    ]
    encoder_results = await asyncio.gather(
        *(
            _call_structured(
                model,
                prompt,
                IndependentEncodingBatch,
                reasoning_effort=reasoning_effort,
                task="qualitative_coding.theory_roundtrip.encoder",
                trace_id=f"{trace_prefix}/encoder-{label.lower()}",
                max_budget=max_budget_per_call,
            )
            for model, prompt, label in zip(
                encoder_models, encoder_prompts, ("A", "B"), strict=True
            )
        )
    )
    encoder_batches = [result[0] for result in encoder_results]
    encoder_failures = [_encoder_failures(batch) for batch in encoder_batches]

    if any(encoder_failures):
        result = _encoder_gate_result(
            repo_root=repo_root,
            protocol_path=protocol_path,
            encoder_models=encoder_models,
            encoder_prompts=encoder_prompts,
            encoder_batches=encoder_batches,
            encoder_failures=encoder_failures,
            encoder_receipts=[result[1] for result in encoder_results],
            trace_prefix=trace_prefix,
            recovered_from_observability=False,
        )
        for label, prompt in zip(("a", "b"), encoder_prompts, strict=True):
            _write(artifact_dir / f"encoder_{label}_prompt.txt", prompt, overwrite=False)
        _write(artifact_dir / "run_summary.json", _json(result) + "\n", overwrite=False)
        return result

    # Cross models: reviewer A reads encoder B; reviewer B reads encoder A.
    packet_sets: list[list[ReviewPacket]] = []
    answer_keys: list[dict[str, dict[str, str]]] = []
    for source_batch, label in zip(reversed(encoder_batches), ("a", "b"), strict=True):
        packets, answer_key = build_review_packets(source_batch, reviewer_label=label)
        packet_sets.append(packets)
        answer_keys.append(answer_key)
    reviewer_prompts = [
        build_reviewer_prompt(packets, reviewer_label=label.upper())
        for packets, label in zip(packet_sets, ("a", "b"), strict=True)
    ]
    reviewer_results = await asyncio.gather(
        *(
            _call_structured(
                model,
                prompt,
                ReconstructionBatch,
                reasoning_effort=reasoning_effort,
                task="qualitative_coding.theory_roundtrip.reviewer",
                trace_id=f"{trace_prefix}/reviewer-{label}",
                max_budget=max_budget_per_call,
            )
            for model, prompt, label in zip(
                reviewer_models, reviewer_prompts, ("a", "b"), strict=True
            )
        )
    )
    reviewer_batches = [result[0] for result in reviewer_results]
    reviewer_failures = [
        _review_failures(packets, review)
        for packets, review in zip(packet_sets, reviewer_batches, strict=True)
    ]
    passed = not any(encoder_failures) and not any(reviewer_failures)
    result = {
        "schema_version": 1,
        "protocol_sha256": hashlib.sha256(protocol_path.read_bytes()).hexdigest(),
        "executed_revision": _git_revision(repo_root),
        "decision": "continue_to_second_fixture" if passed else "revise_representation",
        "passed": passed,
        "encoder_runs": [
            {
                "label": label,
                "model": model,
                "trace_id": f"{trace_prefix}/encoder-{label.lower()}",
                "prompt_sha256": _sha256_text(prompt),
                "failures": failures,
                "output": batch.model_dump(mode="json"),
                "receipt": receipt,
            }
            for label, model, prompt, failures, batch, (_, receipt) in zip(
                ("A", "B"),
                encoder_models,
                encoder_prompts,
                encoder_failures,
                encoder_batches,
                encoder_results,
                strict=True,
            )
        ],
        "reviewer_runs": [
            {
                "label": label.upper(),
                "model": model,
                "trace_id": f"{trace_prefix}/reviewer-{label}",
                "source_encoder": "B" if label == "a" else "A",
                "prompt_sha256": _sha256_text(prompt),
                "failures": failures,
                "packets": [item.model_dump(mode="json") for item in packets],
                "hidden_answer_key": answer_key,
                "output": review.model_dump(mode="json"),
                "receipt": receipt,
            }
            for label, model, prompt, failures, packets, answer_key, review, (_, receipt) in zip(
                ("a", "b"),
                reviewer_models,
                reviewer_prompts,
                reviewer_failures,
                packet_sets,
                answer_keys,
                reviewer_batches,
                reviewer_results,
                strict=True,
            )
        ],
    }
    for label, prompt in zip(("a", "b"), encoder_prompts, strict=True):
        _write(artifact_dir / f"encoder_{label}_prompt.txt", prompt, overwrite=False)
    for label, prompt in zip(("a", "b"), reviewer_prompts, strict=True):
        _write(artifact_dir / f"reviewer_{label}_prompt.txt", prompt, overwrite=False)
    _write(artifact_dir / "run_summary.json", _json(result) + "\n", overwrite=False)
    return result


def _encoder_gate_result(
    *,
    repo_root: Path,
    protocol_path: Path,
    encoder_models: tuple[str, str],
    encoder_prompts: list[str],
    encoder_batches: list[IndependentEncodingBatch],
    encoder_failures: list[list[str]],
    encoder_receipts: list[dict[str, Any]],
    trace_prefix: str,
    recovered_from_observability: bool,
) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "protocol_sha256": hashlib.sha256(protocol_path.read_bytes()).hexdigest(),
        "executed_revision": _git_revision(repo_root),
        "decision": "revise_representation",
        "passed": False,
        "stopped_before_reviewers": "At least one independent encoder failed the frozen semantic gate.",
        "recovered_from_observability": recovered_from_observability,
        "encoder_runs": [
            {
                "label": label,
                "model": model,
                "trace_id": f"{trace_prefix}/encoder-{label.lower()}",
                "prompt_sha256": _sha256_text(prompt),
                "failures": failures,
                "output": batch.model_dump(mode="json"),
                "receipt": receipt,
            }
            for label, model, prompt, failures, batch, receipt in zip(
                ("A", "B"),
                encoder_models,
                encoder_prompts,
                encoder_failures,
                encoder_batches,
                encoder_receipts,
                strict=True,
            )
        ],
        "reviewer_runs": [],
    }


def recover_encoder_gate_result(
    *,
    repo_root: Path,
    example_dir: Path,
    artifact_dir: Path,
    observability_db: Path,
) -> dict[str, Any]:
    protocol_path = artifact_dir / "protocol.json"
    protocol = json.loads(protocol_path.read_text(encoding="utf-8"))
    trace_prefix = protocol["trace_prefix"]
    encoder_models = tuple(protocol["encoder_models"])
    if len(encoder_models) != 2:
        raise ValueError("Frozen protocol must name exactly two encoders")
    statements = _source_statements(example_dir)
    prompts = [
        build_encoder_prompt(statements, encoder_label="A"),
        build_encoder_prompt(statements, encoder_label="B"),
    ]
    batches: list[IndependentEncodingBatch] = []
    receipts: list[dict[str, Any]] = []
    with sqlite3.connect(f"file:{observability_db}?mode=ro", uri=True) as connection:
        connection.row_factory = sqlite3.Row
        for label in ("a", "b"):
            rows = connection.execute(
                """
                SELECT model, response, usage_details, prompt_tokens, completion_tokens,
                       total_tokens, cost, cost_source, billing_mode, marginal_cost,
                       cache_hit, finish_reason, error, logical_call_id,
                       content_persistence
                FROM llm_calls WHERE trace_id = ? ORDER BY id
                """,
                (f"{trace_prefix}/encoder-{label}",),
            ).fetchall()
            if len(rows) != 1 or rows[0]["error"] is not None:
                raise ValueError(f"Expected one successful observed encoder-{label} call")
            row = rows[0]
            if row["content_persistence"] != "full":
                raise ValueError(f"Encoder-{label} response was not retained in full")
            batches.append(IndependentEncodingBatch.model_validate_json(row["response"]))
            usage = json.loads(row["usage_details"] or "{}")
            usage.update(
                prompt_tokens=row["prompt_tokens"],
                completion_tokens=row["completion_tokens"],
                total_tokens=row["total_tokens"],
            )
            receipts.append(
                {
                    "usage": usage,
                    "cost": row["cost"],
                    "model": row["model"],
                    "logical_call_id": row["logical_call_id"],
                    "finish_reason": row["finish_reason"],
                    "cost_source": row["cost_source"],
                    "billing_mode": row["billing_mode"],
                    "marginal_cost": row["marginal_cost"],
                    "cache_hit": bool(row["cache_hit"]),
                    "content_persistence": row["content_persistence"],
                }
            )
    failures = [_encoder_failures(batch) for batch in batches]
    if not any(failures):
        raise ValueError("Recovery path is only valid for a failed encoder gate")
    result = _encoder_gate_result(
        repo_root=repo_root,
        protocol_path=protocol_path,
        encoder_models=encoder_models,
        encoder_prompts=prompts,
        encoder_batches=batches,
        encoder_failures=failures,
        encoder_receipts=receipts,
        trace_prefix=trace_prefix,
        recovered_from_observability=True,
    )
    for label, prompt in zip(("a", "b"), prompts, strict=True):
        _write(artifact_dir / f"encoder_{label}_prompt.txt", prompt, overwrite=False)
    _write(artifact_dir / "run_summary.json", _json(result) + "\n", overwrite=False)
    return result


def verify_result(artifact_dir: Path) -> dict[str, Any]:
    protocol_bytes = (artifact_dir / "protocol.json").read_bytes()
    result = json.loads((artifact_dir / "run_summary.json").read_text(encoding="utf-8"))
    if result["protocol_sha256"] != hashlib.sha256(protocol_bytes).hexdigest():
        raise ValueError("Result protocol hash does not match protocol.json")
    encoder_failures = []
    for run in result["encoder_runs"]:
        batch = IndependentEncodingBatch.model_validate(run["output"])
        failures = _encoder_failures(batch)
        if failures != run["failures"]:
            raise ValueError(f"Encoder {run['label']} score does not reproduce")
        encoder_failures.append(failures)
    reviewer_failures = []
    for run in result["reviewer_runs"]:
        packets = [ReviewPacket.model_validate(item) for item in run["packets"]]
        review = ReconstructionBatch.model_validate(run["output"])
        failures = _review_failures(packets, review)
        if failures != run["failures"]:
            raise ValueError(f"Reviewer {run['label']} score does not reproduce")
        reviewer_failures.append(failures)
    if any(encoder_failures):
        if result["reviewer_runs"] or not result.get("stopped_before_reviewers"):
            raise ValueError("Failed encoder gate must stop before reviewer calls")
    elif len(result["reviewer_runs"]) != 2:
        raise ValueError("Passing encoder gate requires two reviewer runs")
    passed = not any(encoder_failures) and not any(reviewer_failures)
    expected_decision = "continue_to_second_fixture" if passed else "revise_representation"
    if result["passed"] != passed or result["decision"] != expected_decision:
        raise ValueError("Stored decision does not reproduce")
    return {"passed": passed, "decision": expected_decision}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action", choices=("prepare", "run", "verify", "recover-encoder-failure")
    )
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=Path("docs/benchmarks/theory_roundtrip_plan347_2026_08_05"),
    )
    parser.add_argument(
        "--example-dir", type=Path, default=Path("public_demo_assets/open_science")
    )
    parser.add_argument("--encoder-models", nargs=2, default=DEFAULT_ENCODERS)
    parser.add_argument("--reviewer-models", nargs=2, default=DEFAULT_REVIEWERS)
    parser.add_argument("--reasoning-effort", default="medium")
    parser.add_argument("--max-budget-per-call", type=float, default=0.5)
    parser.add_argument("--trace-prefix", default=DEFAULT_TRACE)
    parser.add_argument(
        "--observability-db",
        type=Path,
        default=Path("~/projects/data/llm_observability.db").expanduser(),
    )
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    artifact_dir = args.artifact_dir.resolve()
    if args.action == "verify":
        print(_json(verify_result(artifact_dir)))
        return
    if args.action == "recover-encoder-failure":
        result = recover_encoder_gate_result(
            repo_root=repo_root,
            example_dir=args.example_dir.resolve(),
            artifact_dir=artifact_dir,
            observability_db=args.observability_db.resolve(),
        )
        print(_json({"passed": result["passed"], "decision": result["decision"]}))
        return
    statements = _source_statements(args.example_dir.resolve())
    protocol = _protocol(
        repo_root=repo_root,
        statements=statements,
        encoder_models=tuple(args.encoder_models),
        reviewer_models=tuple(args.reviewer_models),
        reasoning_effort=args.reasoning_effort,
        max_budget_per_call=args.max_budget_per_call,
        trace_prefix=args.trace_prefix,
    )
    if args.action == "prepare":
        _write(artifact_dir / "protocol.json", _json(protocol) + "\n", overwrite=False)
        print(f"Prepared frozen protocol: {artifact_dir / 'protocol.json'}")
        return
    result = asyncio.run(
        run_evaluation(
            repo_root=repo_root,
            example_dir=args.example_dir.resolve(),
            artifact_dir=artifact_dir,
            encoder_models=tuple(args.encoder_models),
            reviewer_models=tuple(args.reviewer_models),
            reasoning_effort=args.reasoning_effort,
            max_budget_per_call=args.max_budget_per_call,
            trace_prefix=args.trace_prefix,
        )
    )
    print(_json({"passed": result["passed"], "decision": result["decision"]}))


if __name__ == "__main__":
    main()
