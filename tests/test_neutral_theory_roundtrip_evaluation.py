"""Build-adequacy and control tests for neutral theory roundtrip v2."""

from __future__ import annotations

from pathlib import Path

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ComponentLink,
    Concept,
    ExpressionComponent,
    Proposition,
    QualifierComponent,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryVersion,
    Vocabulary,
)
from scripts.run_neutral_theory_roundtrip_evaluation import (
    ALLOWED_TERMS,
    IndependentTheoryBatch,
    LifeCourseReconstruction,
    PolicyFeedbackReconstruction,
    ProspectTheoryReconstruction,
    ReconstructionBatch,
    build_encoder_prompt,
    encoder_failures,
    reviewer_failures,
)


def term(value: str) -> SemanticTerm:
    return SemanticTerm(namespace="eval", term=value)


def link(role: str, ref: str, order: int | None = None) -> ComponentLink:
    return ComponentLink(role=term(role), component_ref=ref, order=order)


def reference(value: str) -> ReferenceComponent:
    return ReferenceComponent(id=f"ref_{value}", referent_ref=value)


def make_version(case_id: str, root, components) -> TheoryVersion:
    referents = sorted(
        {item.referent_ref for item in components if isinstance(item, ReferenceComponent)}
    )
    terms = sorted(
        {
            "concept",
            "theoretical",
            *(item for values in ALLOWED_TERMS.values() for item in values),
        }
    )
    return TheoryVersion(
        id=f"{case_id}_v1",
        theory_id=case_id,
        version="1",
        status="draft",
        vocabularies=[Vocabulary(namespace="eval", terms=terms)],
        authoritative_sources=[case_id],
        concepts=[Concept(id=value, label=value, kind=term("concept")) for value in referents],
        propositions=[
            Proposition(
                id=f"{case_id}_p1",
                authoritative_statement="Heldout source wording.",
                root_component_ref=root.id,
                epistemic_status=term("theoretical"),
                components=[root, *components],
            )
        ],
    )


def policy_feedback() -> TheoryVersion:
    names = [
        "public_policy",
        "resource_and_incentive_mechanism",
        "interpretive_mechanism",
        "government_elites",
        "interest_groups",
        "mass_publics",
        "later_politics",
    ]
    refs = {name: reference(name) for name in names}
    mechanisms = []
    for index, target in enumerate(
        ("resource_and_incentive_mechanism", "interpretive_mechanism"), 1
    ):
        mechanisms.append(
            RelationComponent(
                id=f"mechanism_{index}",
                predicate=term("affects_actor"),
                relation_family=term("causal"),
                participants=[
                    link("source", refs["public_policy"].id),
                    link("target", refs[target].id),
                    *[
                        link("actor", refs[actor].id)
                        for actor in ("government_elites", "interest_groups", "mass_publics")
                    ],
                ],
            )
        )
    bundle = CollectionComponent(
        id="mechanism_bundle",
        collection_kind=term("descriptive_bundle"),
        semantic_force=term("scope"),
        members=[link("member", item.id) for item in mechanisms],
    )
    feedback = RelationComponent(
        id="feedback",
        predicate=term("feeds_back_on"),
        relation_family=term("causal"),
        temporal_form=term("feedback"),
        participants=[
            link("source", refs["public_policy"].id),
            link("mechanism", bundle.id),
            link("target", refs["later_politics"].id),
        ],
    )
    boundary = QualifierComponent(
        id="conditional",
        qualifier_kind=term("conditional_boundary"),
        target_ref=feedback.id,
        effect=term("conditional_not_universal"),
    )
    root = CollectionComponent(
        id="policy_framework",
        collection_kind=term("framework"),
        semantic_force=term("joint_system"),
        members=[link("member", feedback.id), link("member", boundary.id)],
    )
    return make_version(
        "policy_feedback",
        root,
        [feedback, boundary, bundle, *mechanisms, *refs.values()],
    )


def prospect_theory() -> TheoryVersion:
    names = [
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
    ]
    refs = {name: reference(name) for name in names}
    products = [
        ExpressionComponent(
            id=f"product_{index}",
            operator=term("multiply"),
            operands=[link("factor", refs[weight].id), link("factor", refs[value].id)],
            result_ref=refs[value].id,
        )
        for index, (weight, value) in enumerate(
            (("decision_weight_p", "value_x"), ("decision_weight_q", "value_y")), 1
        )
    ]
    formula = ExpressionComponent(
        id="formula",
        operator=term("sum"),
        operands=[link("term", item.id) for item in products],
        result_ref=refs["overall_prospect_value"].id,
    )
    boundary = QualifierComponent(
        id="reference_boundary",
        qualifier_kind=term("reference_boundary"),
        target_ref=formula.id,
        source_ref=refs["reference_point"].id,
        effect=term("relative_to_reference_point"),
    )
    properties = [
        RelationComponent(
            id=f"property_{index}",
            predicate=term("has_property"),
            relation_family=term("constitutive"),
            participants=[
                link("source", refs["value_function"].id),
                link("target", refs[value].id),
            ],
        )
        for index, value in enumerate(
            ("concave_for_gains", "convex_for_losses", "steeper_for_losses"), 1
        )
    ]
    property_set = CollectionComponent(
        id="property_set",
        collection_kind=term("relation_set"),
        semantic_force=term("joint_system"),
        members=[link("member", item.id) for item in properties],
    )
    root = CollectionComponent(
        id="prospect_framework",
        collection_kind=term("framework"),
        semantic_force=term("joint_system"),
        members=[
            link("member", formula.id),
            link("member", boundary.id),
            link("member", property_set.id),
        ],
    )
    return make_version(
        "prospect_theory",
        root,
        [formula, boundary, property_set, *products, *properties, *refs.values()],
    )


def life_course() -> TheoryVersion:
    names = [
        "life_span_development",
        "timing",
        "time_and_place",
        "agency",
        "linked_lives",
        "trajectory",
        "transition",
    ]
    refs = {name: reference(name) for name in names}
    principles = CollectionComponent(
        id="principles",
        collection_kind=term("descriptive_bundle"),
        semantic_force=term("scope"),
        members=[
            link("member", refs[value].id)
            for value in (
                "life_span_development",
                "timing",
                "time_and_place",
                "agency",
                "linked_lives",
            )
        ],
    )
    process = RelationComponent(
        id="life_process",
        predicate=term("constitutes"),
        relation_family=term("constitutive"),
        temporal_form=term("trajectory"),
        participants=[
            link("whole", refs["trajectory"].id),
            link("part", refs["transition"].id),
        ],
    )
    boundaries = [
        QualifierComponent(
            id="group_boundary",
            qualifier_kind=term("grouping_boundary"),
            target_ref=principles.id,
            effect=term("not_distributive_conjunction"),
        ),
        QualifierComponent(
            id="sequence_boundary",
            qualifier_kind=term("sequence_boundary"),
            target_ref=process.id,
            effect=term("no_universal_fixed_sequence"),
        ),
    ]
    root = CollectionComponent(
        id="life_framework",
        collection_kind=term("framework"),
        semantic_force=term("joint_system"),
        members=[
            link("member", principles.id),
            link("member", process.id),
            *[link("member", item.id) for item in boundaries],
        ],
    )
    return make_version(
        "life_course", root, [principles, process, *boundaries, *refs.values()]
    )


def test_hand_authored_positive_controls_pass_every_case() -> None:
    failures, normalized = encoder_failures(
        IndependentTheoryBatch(
            cases=[policy_feedback(), prospect_theory(), life_course()]
        )
    )
    assert failures == [[], [], []]
    assert all("error" not in item for item in normalized)


def test_arithmetic_corruption_fails_semantic_gate() -> None:
    version = prospect_theory()
    proposition = version.propositions[0]
    corrupted_components = [
        item.model_copy(update={"operator": term("multiply")})
        if isinstance(item, ExpressionComponent) and item.id == "formula"
        else item
        for item in proposition.components
    ]
    corrupted = version.model_copy(
        update={
            "propositions": [
                proposition.model_copy(update={"components": corrupted_components})
            ]
        }
    )
    failures, _ = encoder_failures(
        IndependentTheoryBatch(cases=[policy_feedback(), corrupted, life_course()])
    )
    assert "prospect_theory:sum expression missing" in failures[1]


def test_encoder_prompt_excludes_gold_answers() -> None:
    artifact_dir = (
        Path(__file__).resolve().parents[1]
        / "docs/benchmarks/neutral_theory_roundtrip_v2_2026_08_05"
    )
    prompt = build_encoder_prompt(artifact_dir, "A")
    assert "gold_rubric" not in prompt
    assert "root_component_type" not in prompt
    assert "mechanisms_as_jointly_necessary" not in prompt
    assert "arithmetic_replaced_by_influence" not in prompt
    assert "one_fixed_order_for_all_lives" not in prompt


def test_reconstruction_positive_control() -> None:
    result = ReconstructionBatch(
        policy_feedback=PolicyFeedbackReconstruction(
            feedback_present=True,
            mechanism_families=[
                "resource_and_incentive_mechanism",
                "interpretive_mechanism",
            ],
            mechanism_grouping="descriptive_bundle",
            conditional_not_universal=True,
        ),
        prospect_theory=ProspectTheoryReconstruction(
            outer_operator="sum",
            nested_multiply_count=2,
            decision_weights_replace_probabilities=True,
            values_relative_to_reference_point=True,
        ),
        life_course=LifeCourseReconstruction(
            principle_grouping="descriptive_bundle",
            principles=[
                "life_span_development",
                "timing",
                "time_and_place",
                "agency",
                "linked_lives",
            ],
            trajectories_and_transitions_present=True,
            universal_fixed_sequence_claimed=False,
        ),
    )
    assert reviewer_failures(result) == []
