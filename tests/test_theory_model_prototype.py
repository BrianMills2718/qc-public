"""Executable fixtures for the disposable neutral theory-model prototype."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    CollectionExpectation,
    ComponentLink,
    Concept,
    DistinctCollectionExpectation,
    ExpressionComponent,
    ExpressionExpectation,
    NaryRelationExpectation,
    Proposition,
    QualifierComponent,
    QualifierExpectation,
    ReferenceComponent,
    RelationComponent,
    RelationExpectation,
    SemanticContract,
    SemanticTerm,
    TheoryVersion,
    Vocabulary,
    assert_semantic_contract,
)


def term(value: str) -> SemanticTerm:
    return SemanticTerm(namespace="probe", term=value)


TERMS = [
    "actor",
    "aspect_set",
    "association",
    "causal",
    "composite",
    "concept",
    "concurrent",
    "constitutive",
    "cycle",
    "couples",
    "factor",
    "framework",
    "influence",
    "joint_system",
    "member",
    "moderator",
    "multiply",
    "network",
    "part_of",
    "positive",
    "process",
    "qualifies",
    "relation_set",
    "result",
    "sequence",
    "source",
    "strengthens",
    "sum",
    "target",
    "taxonomy",
    "term",
    "temporally_bounds",
    "transition",
    "transitions_to",
    "type_of",
]
VOCABULARY = Vocabulary(namespace="probe", terms=TERMS)


def link(role: str, component_ref: str, order: int | None = None) -> ComponentLink:
    return ComponentLink(role=term(role), component_ref=component_ref, order=order)


def ref(prefix: str, concept_id: str) -> ReferenceComponent:
    return ReferenceComponent(id=f"{prefix}_{concept_id}", referent_ref=concept_id)


def concept(concept_id: str) -> Concept:
    return Concept(
        id=concept_id, label=concept_id.replace("_", " "), kind=term("concept")
    )


def make_version(
    theory_id: str, propositions: list[Proposition], concept_ids: list[str]
) -> TheoryVersion:
    return TheoryVersion(
        id=f"{theory_id}_v1",
        theory_id=theory_id,
        version="1",
        status="published",
        vocabularies=[VOCABULARY],
        authoritative_sources=[f"source:{theory_id}"],
        concepts=[concept(concept_id) for concept_id in concept_ids],
        propositions=propositions,
    )


def open_science_fixture() -> TheoryVersion:
    prefix = "os"
    deliberation = RelationComponent(
        id="os_deliberation",
        predicate=term("process"),
        relation_family=term("constitutive"),
        participants=[
            link("source", "os_infrastructure"),
            link("target", "os_shared_interpretation"),
        ],
    )
    root = RelationComponent(
        id="os_nested_mechanism",
        predicate=term("influence"),
        relation_family=term("causal"),
        participants=[
            link("source", deliberation.id),
            link("target", "os_collective_understanding"),
        ],
    )
    proposition = Proposition(
        id="open_science_p5",
        authoritative_statement=(
            "Infrastructure-supported deliberation helps a community form collective "
            "understanding through a shared interpretive process."
        ),
        root_component_ref=root.id,
        epistemic_status=term("association"),
        components=[
            root,
            deliberation,
            ref(prefix, "infrastructure"),
            ref(prefix, "shared_interpretation"),
            ref(prefix, "collective_understanding"),
        ],
    )
    return make_version(
        "open_science",
        [proposition],
        ["infrastructure", "shared_interpretation", "collective_understanding"],
    )


def tpb_spine_fixture() -> TheoryVersion:
    relation = RelationComponent(
        id="tpbs_intention_to_behaviour",
        predicate=term("influence"),
        relation_family=term("causal"),
        polarity=term("positive"),
        participants=[
            link("source", "tpbs_intention"),
            link("target", "tpbs_behaviour"),
        ],
    )
    proposition = Proposition(
        id="tpb_causal_spine",
        authoritative_statement="Intention positively influences behaviour.",
        root_component_ref=relation.id,
        epistemic_status=term("causal"),
        components=[relation, ref("tpbs", "intention"), ref("tpbs", "behaviour")],
    )
    return make_version("tpb_spine", [proposition], ["intention", "behaviour"])


TPB_SPINE_CONTRACT = SemanticContract(
    required_relations=[
        RelationExpectation(
            predicate=term("influence"),
            source_referent_ref="intention",
            target_referent_ref="behaviour",
            polarity=term("positive"),
        )
    ]
)


def tpb_belief_fixture(*, corrupt: bool = False) -> TheoryVersion:
    concept_ids = [
        "belief_strength_1",
        "outcome_evaluation_1",
        "belief_1",
        "belief_strength_2",
        "outcome_evaluation_2",
        "belief_2",
        "belief_composite",
    ]
    refs = [ref("tpbb", concept_id) for concept_id in concept_ids]
    if corrupt:
        relations = [
            RelationComponent(
                id=f"tpbb_corrupt_{index}",
                predicate=term("influence"),
                relation_family=term("causal"),
                polarity=term("positive"),
                participants=[link("source", source), link("target", target)],
            )
            for index, (source, target) in enumerate(
                [
                    ("tpbb_belief_strength_1", "tpbb_belief_1"),
                    ("tpbb_outcome_evaluation_1", "tpbb_belief_1"),
                    ("tpbb_belief_strength_2", "tpbb_belief_2"),
                    ("tpbb_outcome_evaluation_2", "tpbb_belief_2"),
                    ("tpbb_belief_1", "tpbb_belief_composite"),
                    ("tpbb_belief_2", "tpbb_belief_composite"),
                ]
            )
        ]
        root = CollectionComponent(
            id="tpbb_corrupt_root",
            collection_kind=term("relation_set"),
            semantic_force=term("joint_system"),
            members=[link("member", relation.id) for relation in relations],
        )
        components = [root, *relations, *refs]
    else:
        multiply_1 = ExpressionComponent(
            id="tpbb_multiply_1",
            operator=term("multiply"),
            operands=[
                link("factor", "tpbb_belief_strength_1", 1),
                link("factor", "tpbb_outcome_evaluation_1", 2),
            ],
            result_ref="tpbb_belief_1",
            notation="b1 × e1",
        )
        multiply_2 = ExpressionComponent(
            id="tpbb_multiply_2",
            operator=term("multiply"),
            operands=[
                link("factor", "tpbb_belief_strength_2", 1),
                link("factor", "tpbb_outcome_evaluation_2", 2),
            ],
            result_ref="tpbb_belief_2",
            notation="b2 × e2",
        )
        root = ExpressionComponent(
            id="tpbb_sum",
            operator=term("sum"),
            operands=[link("term", multiply_1.id, 1), link("term", multiply_2.id, 2)],
            result_ref="tpbb_belief_composite",
            notation="Σ(bᵢ × eᵢ)",
        )
        components = [root, multiply_1, multiply_2, *refs]
    proposition = Proposition(
        id="tpb_belief_construction",
        authoritative_statement=(
            "Each belief contribution is belief strength multiplied by outcome "
            "evaluation, and contributions are summed into the composite."
        ),
        root_component_ref=root.id,
        epistemic_status=term("constitutive"),
        components=components,
    )
    return make_version("tpb_belief", [proposition], concept_ids)


TPB_BELIEF_CONTRACT = SemanticContract(
    required_expressions=[
        ExpressionExpectation(
            operator=term("multiply"),
            operand_referent_refs=["belief_strength_1", "outcome_evaluation_1"],
            result_referent_ref="belief_1",
        ),
        ExpressionExpectation(
            operator=term("sum"),
            operand_referent_refs=["belief_1", "belief_2"],
            result_referent_ref="belief_composite",
        ),
    ]
)


def change_theory_fixture(*, corrupt: bool = False) -> TheoryVersion:
    states = ["equilibrium", "unfreezing", "moving", "freezing"]
    state_refs = [ref("chg", state) for state in states]
    transitions = []
    for index, (source, target) in enumerate(
        zip(states, [*states[1:], states[0]], strict=True), start=1
    ):
        transitions.append(
            RelationComponent(
                id=f"chg_t{index}",
                predicate=term("transitions_to"),
                relation_family=term("process"),
                temporal_form=term("transition"),
                participants=[
                    link("source", f"chg_{source}"),
                    link("target", f"chg_{target}"),
                ],
            )
        )
    cycle = CollectionComponent(
        id="chg_cycle",
        collection_kind=term("cycle"),
        semantic_force=term("process"),
        ordered=True,
        members=[
            link("member", transition.id, index)
            for index, transition in enumerate(transitions, 1)
        ],
    )
    driving = ref("chg", "driving_forces")
    if corrupt:
        force_effect: RelationComponent | QualifierComponent = RelationComponent(
            id="chg_flattened_force",
            predicate=term("influence"),
            relation_family=term("causal"),
            polarity=term("positive"),
            participants=[link("source", driving.id), link("target", "chg_unfreezing")],
        )
    else:
        force_effect = QualifierComponent(
            id="chg_force_on_transition",
            qualifier_kind=term("moderator"),
            target_ref="chg_t1",
            source_ref=driving.id,
            effect=term("strengthens"),
        )
    root = CollectionComponent(
        id="chg_model",
        collection_kind=term("framework"),
        semantic_force=term("joint_system"),
        members=[link("member", cycle.id), link("member", force_effect.id)],
    )
    proposition = Proposition(
        id="change_cycle",
        authoritative_statement=(
            "Change cycles through unfreezing, moving, freezing, and equilibrium; "
            "driving forces strengthen the transition into unfreezing."
        ),
        root_component_ref=root.id,
        epistemic_status=term("process"),
        components=[root, cycle, force_effect, driving, *transitions, *state_refs],
    )
    return make_version("change_theory", [proposition], [*states, "driving_forces"])


CHANGE_CONTRACT = SemanticContract(
    forbidden_relations=[
        RelationExpectation(
            predicate=term("influence"),
            source_referent_ref="driving_forces",
            target_referent_ref="unfreezing",
        )
    ],
    required_qualifiers=[
        QualifierExpectation(
            source_referent_ref="driving_forces",
            target_predicate=term("transitions_to"),
            effect=term("strengthens"),
        )
    ],
    required_collections=[
        CollectionExpectation(collection_kind=term("cycle"), minimum_members=4)
    ],
)


def social_cognitive_fixture() -> TheoryVersion:
    concept_ids = ["behaviour", "environment", "personal_factors", "self_efficacy"]
    refs = [ref("sct", concept_id) for concept_id in concept_ids]
    pairs = [
        ("behaviour", "environment"),
        ("environment", "behaviour"),
        ("behaviour", "personal_factors"),
        ("personal_factors", "behaviour"),
        ("environment", "personal_factors"),
        ("personal_factors", "environment"),
    ]
    relations = [
        RelationComponent(
            id=f"sct_reciprocal_{index}",
            predicate=term("influence"),
            relation_family=term("causal"),
            participants=[
                link("source", f"sct_{source}"),
                link("target", f"sct_{target}"),
            ],
        )
        for index, (source, target) in enumerate(pairs, 1)
    ]
    hierarchy = RelationComponent(
        id="sct_self_efficacy_part",
        predicate=term("part_of"),
        relation_family=term("constitutive"),
        participants=[
            link("source", "sct_self_efficacy"),
            link("target", "sct_personal_factors"),
        ],
    )
    root = CollectionComponent(
        id="sct_system",
        collection_kind=term("relation_set"),
        semantic_force=term("joint_system"),
        members=[link("member", relation.id) for relation in [*relations, hierarchy]],
    )
    proposition = Proposition(
        id="sct_reciprocal_determinism",
        authoritative_statement=(
            "Behaviour, environment, and personal factors reciprocally influence one "
            "another, while self-efficacy is part of personal factors."
        ),
        root_component_ref=root.id,
        epistemic_status=term("causal"),
        components=[root, *relations, hierarchy, *refs],
    )
    return make_version("social_cognitive", [proposition], concept_ids)


SCT_CONTRACT = SemanticContract(
    required_collections=[
        CollectionExpectation(collection_kind=term("relation_set"), minimum_members=7)
    ],
    required_relations=[
        RelationExpectation(
            predicate=term("influence"),
            source_referent_ref="behaviour",
            target_referent_ref="environment",
        ),
        RelationExpectation(
            predicate=term("influence"),
            source_referent_ref="environment",
            target_referent_ref="behaviour",
        ),
    ],
)


def diffusion_fixture(*, corrupt: bool = False) -> TheoryVersion:
    concept_ids = [
        "knowledge",
        "persuasion",
        "decision",
        "implementation",
        "confirmation",
        "relative_advantage",
        "compatibility",
        "innovation_characteristic",
        "communication_channels",
        "adoption",
    ]
    if corrupt:
        refs = [
            ref("doi_bad", value) for value in ["communication_channels", "adoption"]
        ]
        relation = RelationComponent(
            id="doi_bad_graph",
            predicate=term("influence"),
            relation_family=term("network"),
            participants=[
                link("source", "doi_bad_communication_channels"),
                link("target", "doi_bad_adoption"),
            ],
        )
        proposition = Proposition(
            id="doi_only_graph",
            authoritative_statement="Diffusion is represented as one influence graph.",
            root_component_ref=relation.id,
            epistemic_status=term("association"),
            components=[relation, *refs],
        )
        return make_version("diffusion", [proposition], concept_ids)

    sequence_refs = [ref("doi_seq", value) for value in concept_ids[:5]]
    sequence = CollectionComponent(
        id="doi_decision_sequence",
        collection_kind=term("sequence"),
        semantic_force=term("process"),
        ordered=True,
        members=[
            link("member", item.id, index)
            for index, item in enumerate(sequence_refs, 1)
        ],
    )
    sequence_prop = Proposition(
        id="doi_sequence",
        authoritative_statement=(
            "The innovation-decision process proceeds from knowledge through persuasion, "
            "decision, implementation, and confirmation."
        ),
        root_component_ref=sequence.id,
        epistemic_status=term("process"),
        components=[sequence, *sequence_refs],
    )
    taxonomy_refs = [ref("doi_tax", value) for value in concept_ids[5:8]]
    taxonomy_relations = [
        RelationComponent(
            id=f"doi_taxonomy_{index}",
            predicate=term("type_of"),
            relation_family=term("constitutive"),
            participants=[
                link("source", item.id),
                link("target", "doi_tax_innovation_characteristic"),
            ],
        )
        for index, item in enumerate(taxonomy_refs[:2], 1)
    ]
    taxonomy = CollectionComponent(
        id="doi_characteristics",
        collection_kind=term("taxonomy"),
        semantic_force=term("joint_system"),
        members=[link("member", relation.id) for relation in taxonomy_relations],
    )
    taxonomy_prop = Proposition(
        id="doi_taxonomy",
        authoritative_statement="Relative advantage and compatibility are innovation characteristics.",
        root_component_ref=taxonomy.id,
        epistemic_status=term("constitutive"),
        components=[taxonomy, *taxonomy_relations, *taxonomy_refs],
    )
    network_refs = [ref("doi_net", value) for value in concept_ids[8:]]
    network = RelationComponent(
        id="doi_network_influence",
        predicate=term("influence"),
        relation_family=term("network"),
        participants=[
            link("source", network_refs[0].id),
            link("target", network_refs[1].id),
        ],
    )
    network_prop = Proposition(
        id="doi_network",
        authoritative_statement="Communication channels influence adoption across levels.",
        root_component_ref=network.id,
        epistemic_status=term("association"),
        components=[network, *network_refs],
    )
    return make_version(
        "diffusion", [sequence_prop, taxonomy_prop, network_prop], concept_ids
    )


DIFFUSION_CONTRACT = SemanticContract(
    required_collections=[
        CollectionExpectation(collection_kind=term("sequence"), minimum_members=5),
        CollectionExpectation(collection_kind=term("taxonomy"), minimum_members=2),
    ],
    required_relations=[
        RelationExpectation(
            predicate=term("influence"),
            source_referent_ref="communication_channels",
            target_referent_ref="adoption",
        )
    ],
)


def multiple_streams_heldout_fixture() -> TheoryVersion:
    """Encode the held-out MSF only after the development suite was green."""

    stream_members = {
        "problem": ["condition", "recognized_problem"],
        "policy": ["proposal", "viable_solution"],
        "politics": ["political_mood", "political_support"],
    }
    stream_collections: list[CollectionComponent] = []
    stream_refs: list[ReferenceComponent] = []
    stream_identity_refs: list[ReferenceComponent] = []
    for stream_name, members in stream_members.items():
        identity_ref = ref("msf", f"{stream_name}_stream")
        stream_identity_refs.append(identity_ref)
        member_refs = [ref(f"msf_{stream_name}", member) for member in members]
        stream_refs.extend(member_refs)
        stream_collections.append(
            CollectionComponent(
                id=f"msf_{stream_name}_flow",
                collection_kind=term("process"),
                semantic_force=term("concurrent"),
                ordered=True,
                members=[
                    link("member", member_ref.id, index)
                    for index, member_ref in enumerate([identity_ref, *member_refs], 1)
                ],
            )
        )

    entrepreneur = ref("msf", "policy_entrepreneur")
    window = ref("msf", "policy_window")
    coupling = RelationComponent(
        id="msf_actor_mediated_coupling",
        predicate=term("couples"),
        relation_family=term("process"),
        participants=[
            link("actor", entrepreneur.id, 1),
            *[
                link("member", stream_ref.id, index)
                for index, stream_ref in enumerate(stream_identity_refs, 2)
            ],
        ],
    )
    window_qualifier = QualifierComponent(
        id="msf_window_bounds_coupling",
        qualifier_kind=term("temporally_bounds"),
        target_ref=coupling.id,
        source_ref=window.id,
        effect=term("qualifies"),
    )
    root = CollectionComponent(
        id="msf_framework",
        collection_kind=term("framework"),
        semantic_force=term("concurrent"),
        members=[
            *[link("member", stream.id) for stream in stream_collections],
            link("member", coupling.id),
            link("member", window_qualifier.id),
        ],
    )
    proposition = Proposition(
        id="msf_stream_coupling",
        authoritative_statement=(
            "Problem, policy, and politics streams develop with their own dynamics; "
            "a policy entrepreneur may couple them during a bounded policy window."
        ),
        root_component_ref=root.id,
        epistemic_status=term("process"),
        components=[
            root,
            *stream_collections,
            coupling,
            window_qualifier,
            entrepreneur,
            window,
            *stream_identity_refs,
            *stream_refs,
        ],
        provenance_refs=[
            "https://pmc.ncbi.nlm.nih.gov/articles/PMC8861624/",
            "https://www.taylorfrancis.com/chapters/edit/10.1081/E-EPAP3-120053581/",
        ],
    )
    concept_ids = [
        *(member for members in stream_members.values() for member in members),
        *(f"{stream_name}_stream" for stream_name in stream_members),
        "policy_entrepreneur",
        "policy_window",
    ]
    return make_version("multiple_streams", [proposition], concept_ids)


MULTIPLE_STREAMS_CONTRACT = SemanticContract(
    required_nary_relations=[
        NaryRelationExpectation(
            predicate=term("couples"),
            participant_referent_refs=[
                "policy_entrepreneur",
                "problem_stream",
                "policy_stream",
                "politics_stream",
            ],
        )
    ],
    required_qualifiers=[
        QualifierExpectation(
            source_referent_ref="policy_window",
            target_predicate=term("couples"),
            effect=term("qualifies"),
        )
    ],
    required_collections=[
        CollectionExpectation(
            collection_kind=term("process"),
            minimum_members=2,
            minimum_occurrences=3,
        )
    ],
    required_distinct_collections=[
        DistinctCollectionExpectation(
            collection_kind=term("process"),
            required_member_referent_refs=[
                "problem_stream",
                "policy_stream",
                "politics_stream",
            ],
            minimum_members_each=3,
        )
    ],
)


@pytest.mark.parametrize(
    ("builder", "contract"),
    [
        (open_science_fixture, SemanticContract()),
        (tpb_spine_fixture, TPB_SPINE_CONTRACT),
        (tpb_belief_fixture, TPB_BELIEF_CONTRACT),
        (change_theory_fixture, CHANGE_CONTRACT),
        (social_cognitive_fixture, SCT_CONTRACT),
        (diffusion_fixture, DIFFUSION_CONTRACT),
    ],
)
def test_six_development_fixtures_preserve_decisive_structure(
    builder, contract
) -> None:
    version = builder()
    assert_semantic_contract(version, contract)


@pytest.mark.parametrize(
    ("corrupt_version", "contract", "message"),
    [
        (change_theory_fixture(corrupt=True), CHANGE_CONTRACT, "missing qualifier"),
        (
            tpb_belief_fixture(corrupt=True),
            TPB_BELIEF_CONTRACT,
            "missing multiply expression",
        ),
        (
            diffusion_fixture(corrupt=True),
            DIFFUSION_CONTRACT,
            "missing sequence collection",
        ),
    ],
)
def test_semantic_corruptions_fail_visibly(corrupt_version, contract, message) -> None:
    with pytest.raises(ValueError, match=message):
        assert_semantic_contract(corrupt_version, contract)


def test_positive_control_is_straightforward() -> None:
    assert_semantic_contract(tpb_spine_fixture(), TPB_SPINE_CONTRACT)


def test_frozen_multiple_streams_heldout_case() -> None:
    version = multiple_streams_heldout_fixture()
    assert_semantic_contract(version, MULTIPLE_STREAMS_CONTRACT)


def test_multiple_streams_oracle_rejects_duplicated_stream_contents() -> None:
    version = multiple_streams_heldout_fixture()
    proposition = version.propositions[0]
    corrupted_components = [
        component.model_copy(
            update={
                "members": [
                    link("member", "msf_problem_condition", 1),
                    link("member", "msf_problem_condition", 2),
                ]
            }
        )
        if isinstance(component, CollectionComponent) and component.id.endswith("_flow")
        else component
        for component in proposition.components
    ]
    corrupted = version.model_copy(
        update={
            "propositions": [
                proposition.model_copy(update={"components": corrupted_components})
            ]
        }
    )

    with pytest.raises(ValueError, match="anchored by problem_stream"):
        assert_semantic_contract(corrupted, MULTIPLE_STREAMS_CONTRACT)


def test_component_graph_rejects_missing_reference() -> None:
    with pytest.raises(ValidationError, match="references missing components"):
        Proposition(
            id="invalid",
            authoritative_statement="A affects a missing B.",
            root_component_ref="relation",
            epistemic_status=term("causal"),
            components=[
                RelationComponent(
                    id="relation",
                    predicate=term("influence"),
                    relation_family=term("causal"),
                    participants=[
                        link("source", "missing_a"),
                        link("target", "missing_b"),
                    ],
                )
            ],
        )


def test_component_graph_accepts_inbound_qualifier_on_relation_root() -> None:
    relation = RelationComponent(
        id="relation",
        predicate=term("influence"),
        relation_family=term("causal"),
        participants=[link("source", "source_ref"), link("target", "target_ref")],
    )
    Proposition(
        id="qualified_relation",
        authoritative_statement="A condition qualifies the relation from source to target.",
        root_component_ref=relation.id,
        epistemic_status=term("causal"),
        components=[
            relation,
            ReferenceComponent(id="source_ref", referent_ref="source"),
            ReferenceComponent(id="target_ref", referent_ref="target"),
            ReferenceComponent(id="condition_ref", referent_ref="condition"),
            QualifierComponent(
                id="condition_qualifier",
                qualifier_kind=term("qualifies"),
                target_ref=relation.id,
                condition_ref="condition_ref",
                effect=term("temporally_bounds"),
            ),
        ],
    )


def test_component_graph_rejects_disconnected_component() -> None:
    with pytest.raises(ValidationError, match="components disconnected from its root"):
        Proposition(
            id="disconnected",
            authoritative_statement="A influences B; an unused component is invalid.",
            root_component_ref="relation",
            epistemic_status=term("causal"),
            components=[
                RelationComponent(
                    id="relation",
                    predicate=term("influence"),
                    relation_family=term("causal"),
                    participants=[
                        link("source", "source_ref"),
                        link("target", "target_ref"),
                    ],
                ),
                ReferenceComponent(id="source_ref", referent_ref="source"),
                ReferenceComponent(id="target_ref", referent_ref="target"),
                ReferenceComponent(id="orphan", referent_ref="unused"),
            ],
        )


def test_term_declarations_are_derived_from_used_semantics() -> None:
    version = tpb_spine_fixture()
    data = version.model_dump()
    data["propositions"][0]["components"][0]["predicate"]["term"] = "undeclared"
    data["vocabularies"] = []
    normalized = TheoryVersion.model_validate(data)
    declared = {
        vocabulary.namespace: vocabulary.terms
        for vocabulary in normalized.vocabularies
    }
    assert "undeclared" in declared["probe"]


def test_vocabulary_normalizes_duplicate_declarations() -> None:
    vocabulary = Vocabulary(namespace="probe", terms=["source", "target", "source"])
    assert vocabulary.terms == ["source", "target"]


def test_theory_version_merges_duplicate_vocabulary_namespaces() -> None:
    data = tpb_spine_fixture().model_dump()
    data["vocabularies"] = [
        {"namespace": "probe", "terms": ["source"]},
        {"namespace": "probe", "terms": ["target"]},
    ]
    normalized = TheoryVersion.model_validate(data)
    probe = next(item for item in normalized.vocabularies if item.namespace == "probe")
    assert "source" in probe.terms
    assert "target" in probe.terms
    assert "influence" in probe.terms


def test_core_has_no_method_or_projection_fields() -> None:
    dumped = open_science_fixture().model_dump()
    serialized_names = str(dumped.keys()) + str(dumped["propositions"][0].keys())
    for forbidden in ("category", "source_unit", "extraction", "sem", "projection"):
        assert forbidden not in serialized_names.casefold()
