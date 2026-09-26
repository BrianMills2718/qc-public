"""Focused controls for the neutral-core encoding guide and normalizer."""

from __future__ import annotations

import pytest

from qc_clean.core.theory_encoding_prototype import (
    CollectionRule,
    EncodingProfile,
    OperatorRule,
    PredicateSignature,
    QualifierRule,
    TheoryEncodingError,
    normalize_proposition,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ComponentLink,
    ExpressionComponent,
    Proposition,
    QualifierComponent,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
)


def term(value: str) -> SemanticTerm:
    return SemanticTerm(namespace="guide", term=value)


def link(role: str, component_ref: str, order: int | None = None) -> ComponentLink:
    return ComponentLink(role=term(role), component_ref=component_ref, order=order)


def reference(component_id: str, referent: str) -> ReferenceComponent:
    return ReferenceComponent(id=component_id, referent_ref=referent)


def profile() -> EncodingProfile:
    return EncodingProfile(
        relation_precedence=[
            term("constitutive"),
            term("processual"),
            term("causal"),
            term("functional_enablement"),
            term("associational"),
        ],
        predicate_signatures=[
            PredicateSignature(
                predicate=term("influences"),
                allowed_relation_families=[term("causal")],
                required_roles=[term("source"), term("target")],
            ),
            PredicateSignature(
                predicate=term("transitions_to"),
                allowed_relation_families=[term("processual")],
                required_roles=[term("source"), term("target")],
            ),
            PredicateSignature(
                predicate=term("shapes"),
                allowed_relation_families=[term("processual")],
                required_roles=[term("mechanism"), term("target")],
                nested_component_roles=[term("mechanism")],
            ),
        ],
        collection_rules=[
            CollectionRule(
                collection_kind=term("descriptive_bundle"),
                allowed_semantic_forces=[term("scope")],
                ordering="forbidden",
                cardinality="forbidden",
                minimum_members=2,
            ),
            CollectionRule(
                collection_kind=term("conjunction"),
                allowed_semantic_forces=[term("joint_sufficiency")],
                ordering="forbidden",
                cardinality="all",
                minimum_members=2,
            ),
            CollectionRule(
                collection_kind=term("alternative"),
                allowed_semantic_forces=[term("inclusive_alternative")],
                ordering="forbidden",
                cardinality="one_or_more",
                minimum_members=2,
            ),
            CollectionRule(
                collection_kind=term("sequence"),
                allowed_semantic_forces=[term("ordered_transition")],
                ordering="required",
                cardinality="forbidden",
                minimum_members=2,
            ),
            CollectionRule(
                collection_kind=term("relation_set"),
                allowed_semantic_forces=[term("joint_system")],
                ordering="forbidden",
                cardinality="forbidden",
                minimum_members=2,
            ),
        ],
        operator_rules=[
            OperatorRule(
                operator=term("multiply"),
                allowed_operand_roles=[term("factor")],
                minimum_operands=2,
                commutative=True,
            ),
            OperatorRule(
                operator=term("sum"),
                allowed_operand_roles=[term("term")],
                minimum_operands=1,
                commutative=True,
            ),
            OperatorRule(
                operator=term("subtract"),
                allowed_operand_roles=[term("minuend"), term("subtrahend")],
                minimum_operands=2,
                commutative=False,
            ),
        ],
        qualifier_rules=[
            QualifierRule(
                qualifier_kind=term("moderator"),
                allowed_effects=[term("strengthens")],
                allowed_target_types=["relation"],
                source="required",
            ),
            QualifierRule(
                qualifier_kind=term("boundary"),
                allowed_effects=[term("blocks_sufficiency")],
                allowed_target_types=["relation", "collection"],
                source="forbidden",
            ),
        ],
        unresolved_terms=[term("unresolved")],
    )


def proposition(root, components) -> Proposition:
    return Proposition(
        id="p1",
        authoritative_statement="Authoritative wording is retained but not normalized.",
        root_component_ref=root.id,
        epistemic_status=term("associational"),
        components=[root, *components],
    )


def test_relation_normalization_ignores_component_ids_and_unordered_input() -> None:
    left_a = reference("left_a", "intention")
    right_a = reference("right_a", "behaviour")
    relation_a = RelationComponent(
        id="relation_a",
        predicate=term("influences"),
        relation_family=term("causal"),
        participants=[link("target", right_a.id), link("source", left_a.id)],
    )
    left_b = reference("x", "intention")
    right_b = reference("y", "behaviour")
    relation_b = RelationComponent(
        id="z",
        predicate=term("influences"),
        relation_family=term("causal"),
        participants=[link("source", left_b.id), link("target", right_b.id)],
    )

    normalized_a = normalize_proposition(
        proposition(relation_a, [left_a, right_a]), profile()
    )
    normalized_b = normalize_proposition(
        proposition(relation_b, [right_b, left_b]), profile()
    )

    assert normalized_a.semantic_tree == normalized_b.semantic_tree
    assert normalized_a.semantic_sha256 == normalized_b.semantic_sha256


def test_proposition_level_epistemic_status_changes_fingerprint() -> None:
    source = reference("source", "intention")
    target = reference("target", "behaviour")
    relation = RelationComponent(
        id="relation",
        predicate=term("influences"),
        relation_family=term("causal"),
        participants=[link("source", source.id), link("target", target.id)],
    )
    causal = proposition(relation, [source, target])
    hypothetical = causal.model_copy(update={"epistemic_status": term("hypothetical")})

    assert (
        normalize_proposition(causal, profile()).semantic_sha256
        != normalize_proposition(hypothetical, profile()).semantic_sha256
    )


def test_missing_required_predicate_role_fails_visibly() -> None:
    source_a = reference("source_a", "a")
    source_b = reference("source_b", "b")
    relation = RelationComponent(
        id="bad_relation",
        predicate=term("influences"),
        relation_family=term("causal"),
        participants=[link("source", source_a.id), link("source", source_b.id)],
    )

    with pytest.raises(
        TheoryEncodingError, match="missing=.*target.*repeated=.*source"
    ):
        normalize_proposition(proposition(relation, [source_a, source_b]), profile())


def test_nested_relation_is_allowed_only_in_declared_role() -> None:
    actor = reference("actor", "researcher")
    choice = reference("choice", "disclosure_choice")
    deliberation = RelationComponent(
        id="deliberation",
        predicate=term("influences"),
        relation_family=term("causal"),
        participants=[link("source", actor.id), link("target", choice.id)],
    )
    outcome = reference("outcome", "restricted_disclosure")
    faithful = RelationComponent(
        id="faithful",
        predicate=term("shapes"),
        relation_family=term("processual"),
        participants=[link("mechanism", deliberation.id), link("target", outcome.id)],
    )
    normalize_proposition(
        proposition(faithful, [deliberation, actor, choice, outcome]), profile()
    )

    flattened_role = faithful.model_copy(
        update={
            "participants": [
                link("target", deliberation.id),
                link("mechanism", outcome.id),
            ]
        }
    )
    with pytest.raises(
        TheoryEncodingError, match="target.*cannot contain nested relation"
    ):
        normalize_proposition(
            proposition(flattened_role, [deliberation, actor, choice, outcome]),
            profile(),
        )


def test_descriptive_bundle_cannot_be_given_conjunctive_cardinality() -> None:
    members = [reference("a", "access"), reference("b", "intelligibility")]
    corrupted = CollectionComponent(
        id="bundle",
        collection_kind=term("descriptive_bundle"),
        semantic_force=term("scope"),
        members=[link("member", item.id) for item in members],
        minimum_satisfied=2,
    )

    with pytest.raises(TheoryEncodingError, match="cannot imply truth cardinality"):
        normalize_proposition(proposition(corrupted, members), profile())


def test_conjunction_requires_every_member() -> None:
    members = [reference("a", "condition_a"), reference("b", "condition_b")]
    conjunction = CollectionComponent(
        id="conjunction",
        collection_kind=term("conjunction"),
        semantic_force=term("joint_sufficiency"),
        members=[link("member", item.id) for item in members],
        minimum_satisfied=2,
    )
    normalize_proposition(proposition(conjunction, members), profile())

    corrupted = conjunction.model_copy(update={"minimum_satisfied": 1})
    with pytest.raises(TheoryEncodingError, match="must require every member"):
        normalize_proposition(proposition(corrupted, members), profile())


def test_sequence_requires_distinct_ordered_members() -> None:
    start = reference("start", "unfreezing")
    end = reference("end", "moving")
    sequence = CollectionComponent(
        id="sequence",
        collection_kind=term("sequence"),
        semantic_force=term("ordered_transition"),
        ordered=True,
        members=[link("member", start.id, 1), link("member", end.id, 2)],
    )
    normalize_proposition(proposition(sequence, [start, end]), profile())

    duplicated = sequence.model_copy(
        update={"members": [link("member", start.id, 1), link("member", start.id, 2)]}
    )
    with pytest.raises(TheoryEncodingError, match="cannot repeat"):
        normalize_proposition(proposition(duplicated, [start]), profile())


def test_commutative_expression_has_order_invariant_fingerprint() -> None:
    first = reference("first", "belief_strength")
    second = reference("second", "outcome_evaluation")
    result = reference("result", "belief_contribution")
    expression_a = ExpressionComponent(
        id="multiply_a",
        operator=term("multiply"),
        operands=[link("factor", first.id), link("factor", second.id)],
        result_ref=result.id,
    )
    expression_b = expression_a.model_copy(
        update={
            "id": "multiply_b",
            "operands": [link("factor", second.id), link("factor", first.id)],
        }
    )

    normalized_a = normalize_proposition(
        proposition(expression_a, [first, second, result]), profile()
    )
    normalized_b = normalize_proposition(
        proposition(expression_b, [second, first, result]), profile()
    )
    assert normalized_a.semantic_sha256 == normalized_b.semantic_sha256


def test_noncommutative_expression_requires_explicit_operand_order() -> None:
    first = reference("first", "gross_value")
    second = reference("second", "cost")
    result = reference("result", "net_value")
    expression = ExpressionComponent(
        id="subtract",
        operator=term("subtract"),
        operands=[link("minuend", first.id), link("subtrahend", second.id)],
        result_ref=result.id,
    )

    with pytest.raises(TheoryEncodingError, match="requires consecutive operand order"):
        normalize_proposition(
            proposition(expression, [first, second, result]), profile()
        )


def test_relation_targeted_qualifier_requires_source() -> None:
    start = reference("start", "equilibrium")
    end = reference("end", "unfreezing")
    transition = RelationComponent(
        id="transition",
        predicate=term("transitions_to"),
        relation_family=term("processual"),
        participants=[link("source", start.id), link("target", end.id)],
    )
    qualifier = QualifierComponent(
        id="force_effect",
        qualifier_kind=term("moderator"),
        target_ref=transition.id,
        effect=term("strengthens"),
    )

    with pytest.raises(TheoryEncodingError, match="requires source_ref"):
        normalize_proposition(
            proposition(qualifier, [transition, start, end]), profile()
        )


def test_unresolved_semantic_term_fails_before_fingerprinting() -> None:
    source = reference("source", "a")
    target = reference("target", "b")
    relation = RelationComponent(
        id="relation",
        predicate=term("influences"),
        relation_family=term("causal"),
        temporal_form=term("unresolved"),
        participants=[link("source", source.id), link("target", target.id)],
    )

    with pytest.raises(TheoryEncodingError, match="uses unresolved term"):
        normalize_proposition(proposition(relation, [source, target]), profile())
