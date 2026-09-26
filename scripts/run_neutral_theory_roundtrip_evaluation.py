#!/usr/bin/env python3
"""Run the frozen neutral-core independent encoding/reconstruction probe."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Literal

from llm_client import acall_llm_structured
from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.theory_encoding_prototype import (
    CollectionRule,
    EncodingProfile,
    OperatorRule,
    PredicateSignature,
    QualifierRule,
    TheoryEncodingError,
    normalize_theory_version,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ExpressionComponent,
    QualifierComponent,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryVersion,
)


CASE_IDS = ("policy_feedback", "prospect_theory", "life_course")
ENCODER_MODELS = ("codex/gpt-5.6-terra", "codex/gpt-5.6-luna")
REVIEWER_MODELS = ("codex/gpt-5.6-luna", "codex/gpt-5.6-terra")
TRACE_PREFIX = "qualitative_coding/neutral-theory-roundtrip-v2-amendment-1"
PROTOCOL_FILENAME = "protocol_amendment_1.json"


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class IndependentTheoryBatch(StrictModel):
    cases: list[TheoryVersion] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def validate_case_order(self) -> "IndependentTheoryBatch":
        if tuple(item.theory_id for item in self.cases) != CASE_IDS:
            raise ValueError(f"Cases must appear in order {CASE_IDS}")
        return self


class PolicyFeedbackReconstruction(StrictModel):
    feedback_present: bool
    mechanism_families: list[
        Literal["resource_and_incentive_mechanism", "interpretive_mechanism"]
    ]
    mechanism_grouping: Literal[
        "descriptive_bundle", "conjunction", "alternative", "absent"
    ]
    conditional_not_universal: bool


class ProspectTheoryReconstruction(StrictModel):
    outer_operator: Literal["sum", "multiply", "none"]
    nested_multiply_count: int = Field(ge=0, le=4)
    decision_weights_replace_probabilities: bool
    values_relative_to_reference_point: bool


class LifeCourseReconstruction(StrictModel):
    principle_grouping: Literal[
        "descriptive_bundle", "conjunction", "alternative", "absent"
    ]
    principles: list[
        Literal[
            "life_span_development",
            "timing",
            "time_and_place",
            "agency",
            "linked_lives",
        ]
    ]
    trajectories_and_transitions_present: bool
    universal_fixed_sequence_claimed: bool


class ReconstructionBatch(StrictModel):
    policy_feedback: PolicyFeedbackReconstruction
    prospect_theory: ProspectTheoryReconstruction
    life_course: LifeCourseReconstruction


def term(value: str) -> SemanticTerm:
    return SemanticTerm(namespace="eval", term=value)


def encoding_profile() -> EncodingProfile:
    families = ["constitutive", "processual", "causal", "functional", "associational"]
    signatures = [
        (
            "feeds_back_on",
            ["causal"],
            ["source", "mechanism", "target"],
            [],
            [],
            ["mechanism"],
        ),
        (
            "affects_actor",
            ["causal", "functional"],
            ["source", "target", "actor"],
            [],
            ["actor"],
            [],
        ),
        ("has_property", ["constitutive"], ["source", "target"], [], [], []),
        ("transitions_to", ["processual"], ["source", "target"], [], [], []),
        (
            "shapes",
            ["causal", "functional"],
            ["source", "target"],
            ["mechanism"],
            [],
            ["mechanism"],
        ),
        ("constitutes", ["constitutive"], ["whole", "part"], [], ["part"], []),
        ("relates", ["associational"], ["source", "target"], [], [], []),
    ]
    return EncodingProfile(
        relation_precedence=[term(value) for value in families],
        predicate_signatures=[
            PredicateSignature(
                predicate=term(predicate),
                allowed_relation_families=[term(value) for value in allowed],
                required_roles=[term(value) for value in required],
                optional_roles=[term(value) for value in optional],
                repeatable_roles=[term(value) for value in repeatable],
                nested_component_roles=[term(value) for value in nested],
            )
            for predicate, allowed, required, optional, repeatable, nested in signatures
        ],
        collection_rules=[
            CollectionRule(
                collection_kind=term(kind),
                allowed_semantic_forces=[term(force)],
                ordering=ordering,
                cardinality=cardinality,
                minimum_members=minimum,
            )
            for kind, force, ordering, cardinality, minimum in (
                ("descriptive_bundle", "scope", "forbidden", "forbidden", 2),
                ("conjunction", "joint_sufficiency", "forbidden", "all", 2),
                ("alternative", "inclusive_alternative", "forbidden", "one_or_more", 2),
                ("sequence", "ordered_transition", "required", "forbidden", 2),
                ("relation_set", "joint_system", "forbidden", "forbidden", 2),
                ("framework", "joint_system", "forbidden", "forbidden", 2),
            )
        ],
        operator_rules=[
            OperatorRule(
                operator=term(operator),
                allowed_operand_roles=[term(role)],
                minimum_operands=minimum,
                commutative=True,
            )
            for operator, role, minimum in (
                ("multiply", "factor", 2),
                ("sum", "term", 2),
            )
        ],
        qualifier_rules=[
            QualifierRule(
                qualifier_kind=term(kind),
                allowed_effects=[term(effect)],
                allowed_target_types=targets,
                source=source,
            )
            for kind, effect, targets, source in (
                (
                    "conditional_boundary",
                    "conditional_not_universal",
                    ["relation", "collection"],
                    "forbidden",
                ),
                (
                    "reference_boundary",
                    "relative_to_reference_point",
                    ["expression", "relation"],
                    "required",
                ),
                (
                    "grouping_boundary",
                    "not_distributive_conjunction",
                    ["collection"],
                    "forbidden",
                ),
                (
                    "sequence_boundary",
                    "no_universal_fixed_sequence",
                    ["collection", "relation"],
                    "forbidden",
                ),
            )
        ],
        unresolved_terms=[term("unresolved")],
    )


ALLOWED_TERMS = {
    "families": ["constitutive", "processual", "causal", "functional", "associational"],
    "predicates": [
        "feeds_back_on",
        "affects_actor",
        "has_property",
        "transitions_to",
        "shapes",
        "constitutes",
        "relates",
    ],
    "roles": [
        "source",
        "mechanism",
        "target",
        "actor",
        "whole",
        "part",
        "member",
        "factor",
        "term",
    ],
    "collections": [
        "descriptive_bundle",
        "conjunction",
        "alternative",
        "sequence",
        "relation_set",
        "framework",
    ],
    "forces": [
        "scope",
        "joint_sufficiency",
        "inclusive_alternative",
        "ordered_transition",
        "joint_system",
    ],
    "operators": ["multiply", "sum"],
    "qualifiers": [
        "conditional_boundary",
        "reference_boundary",
        "grouping_boundary",
        "sequence_boundary",
    ],
    "effects": [
        "conditional_not_universal",
        "relative_to_reference_point",
        "not_distributive_conjunction",
        "no_universal_fixed_sequence",
    ],
    "temporal_forms": ["atemporal", "feedback", "transition", "trajectory"],
    "epistemic_status": ["theoretical"],
    "concept_kind": ["concept"],
}

CANONICAL_REFERENTS = {
    "policy_feedback": [
        "public_policy",
        "resource_and_incentive_mechanism",
        "interpretive_mechanism",
        "government_elites",
        "interest_groups",
        "mass_publics",
        "later_politics",
    ],
    "prospect_theory": [
        "decision_weight_p",
        "decision_weight_q",
        "value_x",
        "value_y",
        "overall_prospect_value",
        "reference_point",
        "value_function",
        "concave_for_gains",
        "convex_for_losses",
        "steeper_for_losses",
    ],
    "life_course": [
        "life_course_framework",
        "life_span_development",
        "timing",
        "time_and_place",
        "agency",
        "linked_lives",
        "trajectory",
        "transition",
        "historical_context",
    ],
}


def _json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True)


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _git_revision(repo_root: Path) -> str:
    return subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=repo_root,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def _write(path: Path, content: str, *, overwrite: bool = False) -> None:
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {path}")
    path.write_text(content, encoding="utf-8")


def _receipt(receipt: Any) -> dict[str, Any]:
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
        "cost_source": receipt.cost_source,
        "billing_mode": receipt.billing_mode,
        "marginal_cost": receipt.marginal_cost,
        "cache_hit": receipt.cache_hit,
    }


def _load_sources(artifact_dir: Path) -> dict[str, Any]:
    return json.loads((artifact_dir / "sources.json").read_text(encoding="utf-8"))


def build_encoder_prompt(artifact_dir: Path, encoder_label: str) -> str:
    sources = _load_sources(artifact_dir)
    guide = (artifact_dir.parents[1] / "THEORY_ENCODING_DECISION_GUIDE.md").read_text(
        encoding="utf-8"
    )
    cases = [
        {
            "case_id": item["case_id"],
            "source_claim": item["bounded_source_claim"],
            "allowed_referents": CANONICAL_REFERENTS[item["case_id"]],
        }
        for item in sources["cases"]
    ]
    return f"""You are independent neutral-theory encoder {encoder_label}. Encode all three cases directly as TheoryVersion objects using the supplied five-component guide.

Rules:
- Return theory_id values in this exact order: {CASE_IDS}.
- Use namespace `eval` for every SemanticTerm and only the allowed terms below.
- Use only each case's canonical referent strings as concept IDs and ReferenceComponent.referent_ref values. You may omit unused referents.
- Use unique component IDs within each proposition. Every component must be reachable from its proposition root.
- Declare every SemanticTerm used anywhere in the TheoryVersion in its `eval` Vocabulary, including participant roles and collection-member roles.
- Every ExpressionComponent operand and result `component_ref` must name a component actually included in the same proposition. Represent an expression result with a ReferenceComponent when it is a canonical referent.
- Preserve every material source distinction structurally. Never hide meaning in labels, notation, or authoritative prose.
- A case may contain multiple propositions when one root cannot faithfully own all material claims.
- Include term `unresolved` anywhere a material distinction cannot be represented; do not improvise a property.
- Each TheoryVersion authoritative_sources may contain the case ID; status must be `draft`, version `1`, and id `<case_id>_v1`.
- Before returning, validate referential closure, root reachability, and vocabulary completeness for all three cases. These are schema-conformance requirements, not optional theory judgments.

ALLOWED PROFILE
{_json(ALLOWED_TERMS)}

CANONICAL CASE INPUTS
{_json(cases)}

ENCODING GUIDE
{guide}
"""


def _component_map(version: TheoryVersion) -> dict[str, Any]:
    return {
        component.id: component
        for prop in version.propositions
        for component in prop.components
    }


def _referent(by_id: dict[str, Any], component_ref: str) -> str | None:
    component = by_id.get(component_ref)
    return component.referent_ref if isinstance(component, ReferenceComponent) else None


def score_policy_feedback(version: TheoryVersion) -> list[str]:
    failures: list[str] = []
    by_id = _component_map(version)
    roots = [by_id[prop.root_component_ref] for prop in version.propositions]
    if not any(
        isinstance(item, CollectionComponent)
        and item.collection_kind.term == "framework"
        for item in roots
    ):
        failures.append("policy_feedback:framework collection root missing")
    feedback = next(
        (
            item
            for item in by_id.values()
            if isinstance(item, RelationComponent)
            and item.predicate.term == "feeds_back_on"
            and item.relation_family.term == "causal"
            and item.temporal_form is not None
            and item.temporal_form.term == "feedback"
        ),
        None,
    )
    if feedback is None:
        return ["policy_feedback:missing causal feedback root"]
    roles = {link.role.term: link.component_ref for link in feedback.participants}
    if (
        _referent(by_id, roles.get("source", "")) != "public_policy"
        or _referent(by_id, roles.get("target", "")) != "later_politics"
    ):
        failures.append("policy_feedback:feedback endpoints changed")
    mechanism = by_id.get(roles.get("mechanism", ""))
    if not (
        isinstance(mechanism, CollectionComponent)
        and mechanism.collection_kind.term == "descriptive_bundle"
        and mechanism.minimum_satisfied is None
    ):
        failures.append(
            "policy_feedback:mechanisms not a non-cardinal descriptive bundle"
        )
    else:
        nested = [by_id.get(link.component_ref) for link in mechanism.members]
        expected_targets = {
            "resource_and_incentive_mechanism",
            "interpretive_mechanism",
        }
        found_targets: set[str] = set()
        found_actors: set[str] = set()
        for relation in nested:
            if (
                not isinstance(relation, RelationComponent)
                or relation.predicate.term != "affects_actor"
            ):
                continue
            for link in relation.participants:
                value = _referent(by_id, link.component_ref)
                if link.role.term == "target" and value:
                    found_targets.add(value)
                if link.role.term == "actor" and value:
                    found_actors.add(value)
        if found_targets != expected_targets:
            failures.append(
                "policy_feedback:two mechanism families not structurally nested"
            )
        if found_actors != {"government_elites", "interest_groups", "mass_publics"}:
            failures.append("policy_feedback:actor coverage changed")
    if not any(
        isinstance(item, QualifierComponent)
        and item.effect.term == "conditional_not_universal"
        and item.target_ref == feedback.id
        for item in by_id.values()
    ):
        failures.append("policy_feedback:conditional boundary missing")
    return failures


def score_prospect_theory(version: TheoryVersion) -> list[str]:
    failures: list[str] = []
    by_id = _component_map(version)
    sums = [
        item
        for item in by_id.values()
        if isinstance(item, ExpressionComponent) and item.operator.term == "sum"
    ]
    roots = [by_id[prop.root_component_ref] for prop in version.propositions]
    if not any(
        isinstance(item, CollectionComponent)
        and item.collection_kind.term == "framework"
        for item in roots
    ):
        failures.append("prospect_theory:framework collection root missing")
    formula = next(iter(sums), None)
    if formula is None:
        return [*failures, "prospect_theory:sum expression missing"]
    products = [by_id.get(link.component_ref) for link in formula.operands]
    products = [
        item
        for item in products
        if isinstance(item, ExpressionComponent) and item.operator.term == "multiply"
    ]
    if len(products) != 2:
        failures.append("prospect_theory:formula does not contain two products")
    pairs = {
        frozenset(_referent(by_id, link.component_ref) for link in product.operands)
        for product in products
    }
    expected = {
        frozenset(("decision_weight_p", "value_x")),
        frozenset(("decision_weight_q", "value_y")),
    }
    if (
        pairs != expected
        or _referent(by_id, formula.result_ref) != "overall_prospect_value"
    ):
        failures.append("prospect_theory:factor pairs or result changed")
    if not any(
        isinstance(item, QualifierComponent)
        and item.effect.term == "relative_to_reference_point"
        and _referent(by_id, item.source_ref or "") == "reference_point"
        for item in by_id.values()
    ):
        failures.append("prospect_theory:reference-point boundary missing")
    properties = {
        _referent(by_id, link.component_ref)
        for item in by_id.values()
        if isinstance(item, RelationComponent) and item.predicate.term == "has_property"
        for link in item.participants
        if link.role.term == "target"
    }
    if (
        not {"concave_for_gains", "convex_for_losses", "steeper_for_losses"}
        <= properties
    ):
        failures.append("prospect_theory:value-function shape incomplete")
    return failures


def score_life_course(version: TheoryVersion) -> list[str]:
    failures: list[str] = []
    by_id = _component_map(version)
    roots = [by_id[prop.root_component_ref] for prop in version.propositions]
    if not any(
        isinstance(item, CollectionComponent)
        and item.collection_kind.term == "framework"
        for item in roots
    ):
        failures.append("life_course:framework collection root missing")
    bundle = next(
        (
            item
            for item in by_id.values()
            if isinstance(item, CollectionComponent)
            and item.collection_kind.term == "descriptive_bundle"
        ),
        None,
    )
    principles = set()
    if bundle is not None and bundle.minimum_satisfied is None:
        principles = {_referent(by_id, link.component_ref) for link in bundle.members}
    if principles != {
        "life_span_development",
        "timing",
        "time_and_place",
        "agency",
        "linked_lives",
    }:
        failures.append("life_course:principles not a non-cardinal descriptive bundle")
    if not any(
        isinstance(item, RelationComponent)
        and item.temporal_form is not None
        and item.temporal_form.term in {"transition", "trajectory"}
        and {_referent(by_id, link.component_ref) for link in item.participants}
        >= {"trajectory", "transition"}
        for item in by_id.values()
    ):
        failures.append("life_course:trajectory/transition process missing")
    effects = {
        item.effect.term
        for item in by_id.values()
        if isinstance(item, QualifierComponent)
    }
    if not {"not_distributive_conjunction", "no_universal_fixed_sequence"} <= effects:
        failures.append(
            "life_course:anti-conjunction or anti-fixed-sequence boundary missing"
        )
    return failures


def encoder_failures(
    batch: IndependentTheoryBatch,
) -> tuple[list[list[str]], list[dict[str, Any]]]:
    profile = encoding_profile()
    scorers = (score_policy_feedback, score_prospect_theory, score_life_course)
    all_failures: list[list[str]] = []
    normalized: list[dict[str, Any]] = []
    for version, scorer in zip(batch.cases, scorers, strict=True):
        failures: list[str] = []
        try:
            normalized_version = normalize_theory_version(version, profile)
            normalized.append(normalized_version.model_dump(mode="json"))
        except (TheoryEncodingError, ValueError) as exc:
            failures.append(f"{version.theory_id}:normalization failed: {exc}")
            normalized.append({"theory_version_id": version.id, "error": str(exc)})
        failures.extend(scorer(version))
        all_failures.append(failures)
    return all_failures, normalized


def build_reviewer_prompt(normalized: list[dict[str, Any]], reviewer_label: str) -> str:
    blinded = []
    for case_id, item in zip(CASE_IDS, normalized, strict=True):
        blinded.append(
            {
                "case_id": case_id,
                "normalized_propositions": [
                    p["semantic_tree"] for p in item["propositions"]
                ],
            }
        )
    return f"""You are blinded reconstruction reviewer {reviewer_label}. Infer only the requested structural distinctions from these normalized semantic trees. You do not have source prose, theory names, gold answers, labels, component IDs, or encoder identity. Return the exact structured response.

{_json(blinded)}
"""


def reviewer_failures(result: ReconstructionBatch) -> list[str]:
    failures: list[str] = []
    policy = result.policy_feedback
    if (
        not policy.feedback_present
        or set(policy.mechanism_families)
        != {"resource_and_incentive_mechanism", "interpretive_mechanism"}
        or policy.mechanism_grouping != "descriptive_bundle"
        or not policy.conditional_not_universal
    ):
        failures.append("policy_feedback reconstruction changed")
    prospect = result.prospect_theory
    if (
        prospect.outer_operator != "sum"
        or prospect.nested_multiply_count != 2
        or not prospect.decision_weights_replace_probabilities
        or not prospect.values_relative_to_reference_point
    ):
        failures.append("prospect_theory reconstruction changed")
    life = result.life_course
    if (
        life.principle_grouping != "descriptive_bundle"
        or set(life.principles)
        != {
            "life_span_development",
            "timing",
            "time_and_place",
            "agency",
            "linked_lives",
        }
        or not life.trajectories_and_transitions_present
        or life.universal_fixed_sequence_claimed
    ):
        failures.append("life_course reconstruction changed")
    return failures


async def call_structured(
    model: str,
    prompt: str,
    response_model: type[BaseModel],
    role: str,
    label: str,
    max_budget: float,
) -> tuple[BaseModel, dict[str, Any]]:
    kwargs = dict(
        response_model=response_model,
        model_justification="Independent encoding and blinded reconstruction are qualitative judgments; deterministic code owns schema validation, normalization, scoring, custody, and decisions.",
        reasoning_effort="medium",
        task=f"qualitative_coding.neutral_theory_roundtrip.{role}",
        trace_id=f"{TRACE_PREFIX}/{role}-{label.lower()}",
        max_budget=max_budget,
        num_retries=1,
        timeout=900,
        max_tokens=12000,
    )
    messages = [
        {
            "role": "system",
            "content": "You are a precise, skeptical theory-methodology researcher.",
        },
        {"role": "user", "content": prompt},
    ]
    with TemporaryDirectory(prefix="qc_neutral_roundtrip_") as workdir:
        value, receipt = await acall_llm_structured(
            model,
            messages,
            model_reasoning_effort="medium",
            codex_transport="cli",
            working_directory=workdir,
            sandbox_mode="read-only",
            approval_policy="never",
            network_access_enabled=False,
            web_search_enabled=False,
            skip_git_repo_check=True,
            **kwargs,
        )
    return value, _receipt(receipt)


def expected_protocol(
    repo_root: Path, artifact_dir: Path, max_budget: float
) -> dict[str, Any]:
    prompts = [build_encoder_prompt(artifact_dir, label) for label in ("A", "B")]
    return {
        "schema_version": 1,
        "protocol_commit": "ae38cae1",
        "implementation_freeze_commit": "98d8aed1",
        "heldout_commit": "2a6ab033",
        "amendment": "schema-conformance clarification after invalid attempt 1",
        "supersedes_protocol_sha256": _sha256_bytes(
            (artifact_dir / "protocol.json").read_bytes()
        ),
        "harness_sha256": _sha256_bytes(
            (repo_root / "scripts/run_neutral_theory_roundtrip_evaluation.py").read_bytes()
        ),
        "normalizer_sha256": _sha256_bytes(
            (repo_root / "qc_clean/core/theory_encoding_prototype.py").read_bytes()
        ),
        "sources_sha256": _sha256_bytes((artifact_dir / "sources.json").read_bytes()),
        "gold_sha256": _sha256_bytes((artifact_dir / "gold_rubric.json").read_bytes()),
        "guide_sha256": _sha256_bytes(
            (artifact_dir.parents[1] / "THEORY_ENCODING_DECISION_GUIDE.md").read_bytes()
        ),
        "encoder_models": list(ENCODER_MODELS),
        "reviewer_models": list(REVIEWER_MODELS),
        "encoder_prompt_sha256": [_sha256_text(prompt) for prompt in prompts],
        "trace_prefix": TRACE_PREFIX,
        "max_budget_per_call": max_budget,
        "maximum_calls": 6,
        "case_ids": list(CASE_IDS),
        "decision_rule": "continue only when both encoders and both crossed reviewers have zero per-case failures",
    }


async def run(repo_root: Path, artifact_dir: Path, max_budget: float) -> dict[str, Any]:
    stored = json.loads(
        (artifact_dir / PROTOCOL_FILENAME).read_text(encoding="utf-8")
    )
    if stored != expected_protocol(repo_root, artifact_dir, max_budget):
        raise ValueError("Frozen protocol does not match this execution")
    prompts = [build_encoder_prompt(artifact_dir, label) for label in ("A", "B")]
    encoder_results = await asyncio.gather(
        *[
            call_structured(
                model, prompt, IndependentTheoryBatch, "encoder", label, max_budget
            )
            for model, prompt, label in zip(
                ENCODER_MODELS, prompts, ("A", "B"), strict=True
            )
        ]
    )
    batches = [item[0] for item in encoder_results]
    scored = [encoder_failures(batch) for batch in batches]
    for label, prompt in zip(("a", "b"), prompts, strict=True):
        _write(artifact_dir / f"encoder_{label}_prompt.txt", prompt)
    encoder_rows = [
        {
            "label": label,
            "model": model,
            "trace_id": f"{TRACE_PREFIX}/encoder-{label.lower()}",
            "failures": failures,
            "normalized": normalized,
            "output": batch.model_dump(mode="json"),
            "receipt": receipt,
        }
        for label, model, batch, (failures, normalized), (_, receipt) in zip(
            ("A", "B"), ENCODER_MODELS, batches, scored, encoder_results, strict=True
        )
    ]
    if any(failure for failures, _ in scored for failure in failures):
        result = {
            "schema_version": 1,
            "protocol_sha256": _sha256_bytes(
                (artifact_dir / PROTOCOL_FILENAME).read_bytes()
            ),
            "executed_revision": _git_revision(repo_root),
            "passed": False,
            "decision": "revise_representation",
            "stopped_before_reviewers": "At least one independent encoder failed a required class.",
            "encoder_runs": encoder_rows,
            "reviewer_runs": [],
        }
        _write(artifact_dir / "run_summary.json", _json(result) + "\n")
        return result

    reviewer_prompts = [
        build_reviewer_prompt(scored[1][1], "A"),
        build_reviewer_prompt(scored[0][1], "B"),
    ]
    reviewer_results = await asyncio.gather(
        *[
            call_structured(
                model, prompt, ReconstructionBatch, "reviewer", label, max_budget
            )
            for model, prompt, label in zip(
                REVIEWER_MODELS, reviewer_prompts, ("A", "B"), strict=True
            )
        ]
    )
    for label, prompt in zip(("a", "b"), reviewer_prompts, strict=True):
        _write(artifact_dir / f"reviewer_{label}_prompt.txt", prompt)
    reviewer_rows = [
        {
            "label": label,
            "model": model,
            "trace_id": f"{TRACE_PREFIX}/reviewer-{label.lower()}",
            "failures": reviewer_failures(batch),
            "output": batch.model_dump(mode="json"),
            "receipt": receipt,
        }
        for label, model, (batch, receipt) in zip(
            ("A", "B"), REVIEWER_MODELS, reviewer_results, strict=True
        )
    ]
    passed = not any(row["failures"] for row in reviewer_rows)
    result = {
        "schema_version": 1,
        "protocol_sha256": _sha256_bytes(
            (artifact_dir / PROTOCOL_FILENAME).read_bytes()
        ),
        "executed_revision": _git_revision(repo_root),
        "passed": passed,
        "decision": "continue_to_pilot" if passed else "revise_representation",
        "encoder_runs": encoder_rows,
        "reviewer_runs": reviewer_rows,
    }
    _write(artifact_dir / "run_summary.json", _json(result) + "\n")
    return result


def verify(artifact_dir: Path) -> dict[str, Any]:
    result = json.loads((artifact_dir / "run_summary.json").read_text(encoding="utf-8"))
    if result.get("status") == "invalid_before_scoring":
        protocol_path = artifact_dir / PROTOCOL_FILENAME
        if result["protocol_sha256"] != _sha256_bytes(protocol_path.read_bytes()):
            raise ValueError("Invalid-run summary protocol hash does not match")
        for name in result["attempt_artifacts"]:
            attempt = json.loads((artifact_dir / name).read_text(encoding="utf-8"))
            if attempt.get("status") != "invalid_before_scoring" or attempt.get(
                "scored"
            ):
                raise ValueError(f"Invalid attempt artifact is inconsistent: {name}")
        if result["decision"] != "invalid_evaluation_do_not_continue":
            raise ValueError("Invalid evaluation cannot authorize continuation")
        return {
            "passed": False,
            "status": "invalid_before_scoring",
            "decision": result["decision"],
        }
    encoder_failures_replayed = []
    for row in result["encoder_runs"]:
        batch = IndependentTheoryBatch.model_validate(row["output"])
        failures, normalized = encoder_failures(batch)
        if failures != row["failures"] or normalized != row["normalized"]:
            raise ValueError(f"Encoder {row['label']} does not replay")
        encoder_failures_replayed.extend(failures)
    if encoder_failures_replayed:
        if result["reviewer_runs"] or not result.get("stopped_before_reviewers"):
            raise ValueError("Failed encoder gate must stop before reconstruction")
    else:
        if len(result["reviewer_runs"]) != 2:
            raise ValueError("Passing encoder gate requires two reviewers")
        for row in result["reviewer_runs"]:
            batch = ReconstructionBatch.model_validate(row["output"])
            if reviewer_failures(batch) != row["failures"]:
                raise ValueError(f"Reviewer {row['label']} does not replay")
    passed = not encoder_failures_replayed and not any(
        row["failures"] for row in result["reviewer_runs"]
    )
    expected = "continue_to_pilot" if passed else "revise_representation"
    if result["passed"] != passed or result["decision"] != expected:
        raise ValueError("Stored decision does not reproduce")
    return {"passed": passed, "decision": expected}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "run", "verify"))
    parser.add_argument("--artifact-dir", type=Path, required=True)
    parser.add_argument("--max-budget-per-call", type=float, default=1.0)
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parents[1]
    artifact_dir = args.artifact_dir.resolve()
    if args.action == "prepare":
        _write(
            artifact_dir / PROTOCOL_FILENAME,
            _json(expected_protocol(repo_root, artifact_dir, args.max_budget_per_call))
            + "\n",
        )
        print(
            _json(
                {"prepared": True, "protocol": str(artifact_dir / PROTOCOL_FILENAME)}
            )
        )
    elif args.action == "run":
        result = asyncio.run(run(repo_root, artifact_dir, args.max_budget_per_call))
        print(_json({"passed": result["passed"], "decision": result["decision"]}))
    else:
        print(_json(verify(artifact_dir)))


if __name__ == "__main__":
    main()
