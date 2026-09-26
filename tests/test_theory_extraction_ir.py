from __future__ import annotations

import pytest
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from qc_clean.core.theory_extraction_ir import (
    CORE_COLLECTION_SIGNATURES,
    CORE_PREDICATE_ROLES,
    CORE_PREDICATE_SIGNATURES,
    CORE_QUALIFIER_SIGNATURES,
    CoreTheoryExtractionIR,
    ExtractedConcept,
    ExtractedExpression,
    ExtractedParticipant,
    ExtractedProposition,
    ExtractedQualifier,
    ExtractedReference,
    ExtractedRelation,
    TheoryExtractionIR,
    compile_theory_extraction,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ExpressionComponent,
    ExpressionExpectation,
    QualifierComponent,
    ReferenceComponent,
    SemanticContract,
    SemanticTerm,
    assert_semantic_contract,
)


def concept(key: str) -> ExtractedConcept:
    return ExtractedConcept(key=key, label=key.replace("_", " "))


def ref(
    key: str,
    *,
    kind: str = "concept",
    denotation: str | None = None,
) -> ExtractedReference:
    return ExtractedReference(
        referent_key=key,
        referent_kind=kind,
        proposition_denotation=denotation,
        version_scope="same_theory_version" if kind == "proposition" else None,
    )


def prospect_ir(*, corrupt_operator: bool = False) -> TheoryExtractionIR:
    product = ExtractedExpression(
        operator="sum" if corrupt_operator else "multiply",
        operands=[
            ExtractedParticipant(role="factor", node=ref("decision_weight")),
            ExtractedParticipant(role="factor", node=ref("subjective_value")),
        ],
        result=ref("weighted_value"),
        notation="pi(p) * v(x)",
        qualifiers=[
            ExtractedQualifier(
                qualifier_kind="reference_boundary",
                effect="relative_to_reference_point",
                source=ref("reference_point"),
            )
        ],
    )
    return TheoryExtractionIR(
        theory_id="prospect_probe",
        version="1",
        authoritative_sources=["development_fixture"],
        concepts=[
            concept("decision_weight"),
            concept("subjective_value"),
            concept("weighted_value"),
            concept("reference_point"),
        ],
        propositions=[
            ExtractedProposition(
                key="weighted_value_claim",
                authoritative_statement=(
                    "Decision weight and subjective value multiply to produce a "
                    "weighted value relative to a reference point."
                ),
                epistemic_status="theoretical",
                root=product,
            )
        ],
    )


def test_compiler_owns_ids_vocabulary_and_graph_closure() -> None:
    ir = prospect_ir()
    assert "component_ref" not in ir.model_dump_json()
    assert '"id"' not in ir.model_dump_json()
    assert "vocabularies" not in ir.model_dump_json()

    compiled = compile_theory_extraction(ir)

    proposition = compiled.propositions[0]
    by_id = {component.id: component for component in proposition.components}
    root = by_id[proposition.root_component_ref]
    assert isinstance(root, ExpressionComponent)
    assert root.operator.term == "multiply"
    assert isinstance(by_id[root.result_ref], ReferenceComponent)
    assert by_id[root.result_ref].referent_ref == "weighted_value"
    qualifier = next(
        component
        for component in proposition.components
        if isinstance(component, QualifierComponent)
    )
    assert qualifier.target_ref == root.id
    declared = {term for vocab in compiled.vocabularies for term in vocab.terms}
    assert {"multiply", "factor", "reference_boundary"} <= declared


def test_compilation_is_deterministic() -> None:
    ir = prospect_ir()
    assert compile_theory_extraction(ir) == compile_theory_extraction(ir)


def test_semantic_corruption_is_preserved_not_silently_repaired() -> None:
    compiled = compile_theory_extraction(prospect_ir(corrupt_operator=True))
    contract = SemanticContract(
        required_expressions=[
            ExpressionExpectation(
                operator=SemanticTerm(namespace="theory", term="multiply"),
                operand_referent_refs=["decision_weight", "subjective_value"],
                result_referent_ref="weighted_value",
            )
        ]
    )
    with pytest.raises(ValueError, match="missing multiply expression"):
        assert_semantic_contract(compiled, contract)


def test_unknown_concept_reference_fails_before_compilation() -> None:
    data = prospect_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["operands"][0]["node"]["referent_key"] = (
        "missing_concept"
    )
    with pytest.raises(ValidationError, match="unknown concept"):
        TheoryExtractionIR.model_validate(data)


def test_cross_proposition_process_reference_compiles_with_version_pin() -> None:
    base = prospect_ir()
    feedback = ExtractedRelation(
        predicate="feeds_back_to",
        relation_family="directional",
        participants=[
            ExtractedParticipant(
                role="source",
                node=ref(
                    "weighted_value_claim",
                    kind="proposition",
                    denotation="asserted_process",
                ),
            ),
            ExtractedParticipant(role="target", node=ref("reference_point")),
        ],
    )
    expanded = base.model_copy(
        update={
            "propositions": [
                *base.propositions,
                ExtractedProposition(
                    key="feedback_claim",
                    authoritative_statement=(
                        "The prior weighted-value claim feeds back to the reference point."
                    ),
                    epistemic_status="theoretical",
                    root=feedback,
                ),
            ]
        }
    )
    compiled = compile_theory_extraction(expanded)
    proposition_ref = next(
        component
        for component in compiled.propositions[1].components
        if isinstance(component, ReferenceComponent)
        and component.referent_kind == "proposition"
    )
    assert proposition_ref.referent_ref == "weighted_value_claim"
    assert proposition_ref.proposition_denotation == "asserted_process"
    assert proposition_ref.theory_version_ref == compiled.id


def test_proposition_reference_requires_denotation_and_version_scope() -> None:
    with pytest.raises(ValidationError, match="require proposition_denotation"):
        ExtractedReference(
            referent_kind="proposition",
            referent_key="weighted_value_claim",
        )


def test_cross_proposition_reference_cycle_fails_before_compilation() -> None:
    cycle = {
        "theory_id": "cycle_probe",
        "version": "1",
        "authoritative_sources": ["synthetic"],
        "concepts": [concept("placeholder").model_dump(mode="json")],
        "propositions": [
            {
                "key": "p1",
                "authoritative_statement": "P1 refers to the process asserted by P2.",
                "epistemic_status": "theoretical",
                "root": ref(
                    "p2", kind="proposition", denotation="asserted_process"
                ).model_dump(mode="json"),
            },
            {
                "key": "p2",
                "authoritative_statement": "P2 refers to the process asserted by P1.",
                "epistemic_status": "theoretical",
                "root": ref(
                    "p1", kind="proposition", denotation="asserted_process"
                ).model_dump(mode="json"),
            },
        ],
    }
    with pytest.raises(ValidationError, match="cross-proposition reference cycle"):
        TheoryExtractionIR.model_validate(cycle)


def test_core_namespace_rejects_redundantly_prefixed_predicate() -> None:
    data = prospect_ir().model_dump(mode="json")
    data["vocabulary_namespace"] = "core"
    data["propositions"][0]["root"] = {
        "node_type": "relation",
        "predicate": "core_inhibits",
        "relation_family": "directional",
        "participants": [
            {
                "role": "core_influence",
                "node": {"node_type": "reference", "referent_key": "decision_weight"},
            },
            {
                "role": "core_process",
                "node": {"node_type": "reference", "referent_key": "weighted_value"},
            },
        ],
    }
    with pytest.raises(
        ValidationError, match="noncanonical core predicate 'core_inhibits'"
    ):
        TheoryExtractionIR.model_validate(data)


def test_core_namespace_enforces_canonical_predicate_roles() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["participants"][0]["role"] = "source"
    with pytest.raises(ValidationError, match="requires roles.*influence.*process"):
        TheoryExtractionIR.model_validate(data)


def test_core_registry_rejects_incompatible_relation_family() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["relation_family"] = "constitutive"
    with pytest.raises(ValidationError, match="does not permit relation family"):
        CoreTheoryExtractionIR.model_validate(data)


def test_core_registry_enforces_role_cardinality_not_only_role_names() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["participants"].append(
        {
            "role": "influence",
            "node": {"node_type": "reference", "referent_key": "influence"},
        }
    )
    with pytest.raises(ValidationError, match="cardinality 1..1, got 2"):
        CoreTheoryExtractionIR.model_validate(data)


def test_core_registry_rejects_claim_as_process_participant() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"].append(
        {
            "key": "feedback_claim",
            "authoritative_statement": "The prior process feeds back to the process.",
            "epistemic_status": "theoretical",
            "root": {
                "node_type": "relation",
                "predicate": "feeds_back_to",
                "relation_family": "feedback",
                "temporal_form": "feedback",
                "participants": [
                    {
                        "role": "later_process",
                        "node": {
                            "node_type": "reference",
                            "referent_kind": "proposition",
                            "referent_key": "inhibition_claim",
                            "proposition_denotation": "claim",
                            "version_scope": "same_theory_version",
                        },
                    },
                    {
                        "role": "earlier_process",
                        "node": {
                            "node_type": "reference",
                            "referent_key": "process",
                        },
                    },
                ],
            },
        }
    )
    with pytest.raises(
        ValidationError, match="does not permit proposition denotation 'claim'"
    ):
        CoreTheoryExtractionIR.model_validate(data)


def test_core_registry_rejects_qualifier_without_required_source() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["qualifiers"] = [
        {"qualifier_kind": "moderator", "effect": "weakens"}
    ]
    with pytest.raises(ValidationError, match="moderator.*requires a source"):
        CoreTheoryExtractionIR.model_validate(data)


def test_core_registry_declares_non_distributive_probe_semantics() -> None:
    assert all(
        not signature.distributes_over_collections
        for signature in CORE_PREDICATE_SIGNATURES.values()
    )
    assert all(
        not signature.distributes_to_member_pairs
        for signature in CORE_COLLECTION_SIGNATURES.values()
    )
    assert CORE_QUALIFIER_SIGNATURES["moderator"].allowed_target_types == {"relation"}


def test_noncore_namespace_retains_domain_specific_predicates() -> None:
    ir = prospect_ir()
    assert ir.vocabulary_namespace == "theory"
    assert compile_theory_extraction(ir).propositions


def test_model_facing_core_schema_exposes_predicate_and_role_enums() -> None:
    definitions = CoreTheoryExtractionIR.model_json_schema()["$defs"]
    predicates = definitions["CoreExtractedRelation"]["properties"]["predicate"]
    roles = definitions["CoreExtractedRelationParticipant"]["properties"]["role"]

    assert set(predicates["enum"]) == set(CORE_PREDICATE_ROLES)
    assert set(roles["enum"]) == set().union(*CORE_PREDICATE_ROLES.values())
    assert "CoreExtractedRelation" in definitions
    assert "ExtractedRelation" not in definitions


def test_model_facing_core_schema_rejects_prefixed_terms_before_compilation() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["propositions"][0]["root"]["predicate"] = "core_inhibits"
    data["propositions"][0]["root"]["participants"][0]["role"] = "core_influence"

    with pytest.raises(ValidationError, match="Input should be"):
        CoreTheoryExtractionIR.model_validate(data)


def test_model_facing_core_ir_uses_the_shared_compiler() -> None:
    core_ir = CoreTheoryExtractionIR.model_validate(
        development_relation_ir().model_dump(mode="json")
    )
    compiled = compile_theory_extraction(core_ir)

    relation = next(
        component
        for component in compiled.propositions[0].components
        if getattr(component, "component_type", None) == "relation"
    )
    assert relation.predicate == SemanticTerm(namespace="core", term="inhibits")


def test_model_facing_collection_schema_makes_ordering_states_unambiguous() -> None:
    definitions = CoreTheoryExtractionIR.model_json_schema()["$defs"]
    unordered_order = definitions["CoreExtractedUnorderedCollectionMember"][
        "properties"
    ]["order"]
    ordered_order = definitions["CoreExtractedOrderedCollectionMember"]["properties"][
        "order"
    ]

    assert unordered_order["const"] is None
    assert ordered_order["minimum"] == 1
    assert (
        definitions["CoreExtractedUnorderedCollection"]["properties"]["ordered"][
            "const"
        ]
        is False
    )
    assert (
        definitions["CoreExtractedOrderedCollection"]["properties"]["ordered"]["const"]
        is True
    )


def test_ordered_model_facing_collection_uses_shared_compiler() -> None:
    data = development_relation_ir().model_dump(mode="json")
    data["concepts"].append(concept("second_influence").model_dump(mode="json"))
    data["propositions"][0]["root"]["participants"][0]["node"] = {
        "node_type": "ordered_collection",
        "collection_kind": "sequence",
        "semantic_force": "ordered_only",
        "ordered": True,
        "minimum_satisfied": None,
        "members": [
            {
                "role": "member",
                "order": 1,
                "node": {"node_type": "reference", "referent_key": "influence"},
            },
            {
                "role": "member",
                "order": 2,
                "node": {
                    "node_type": "reference",
                    "referent_key": "second_influence",
                },
            },
        ],
    }
    core_ir = CoreTheoryExtractionIR.model_validate(data)
    compiled = compile_theory_extraction(core_ir)

    collection = next(
        component
        for component in compiled.propositions[0].components
        if isinstance(component, CollectionComponent)
    )
    assert collection.ordered is True
    assert [member.order for member in collection.members] == [1, 2]


def test_model_facing_schema_exposes_predicate_specific_relation_variants() -> None:
    schema = CoreTheoryExtractionIR.model_json_schema()
    Draft202012Validator.check_schema(schema)
    relation = schema["$defs"]["CoreExtractedRelation"]
    branches = {
        branch["properties"]["predicate"]["const"]: branch
        for branch in relation["anyOf"]
    }

    contributes = branches["contributes_to"]["properties"]
    assert contributes["predicate"] == {
        "type": "string",
        "const": "contributes_to",
    }
    assert contributes["relation_family"]["enum"] == ["directional", "functional"]
    assert contributes["relation_family"]["type"] == "string"
    assert "causal" not in contributes["relation_family"]["enum"]
    assert contributes["participants"]["minItems"] == 2
    assert contributes["participants"]["maxItems"] == 2
    occurs_in = branches["occurs_in"]
    assert set(occurs_in["required"]) == set(occurs_in["properties"])
    assert occurs_in["additionalProperties"] is False
    assert occurs_in["properties"]["polarity"]["enum"] == ["negative"]
    assert occurs_in["properties"]["polarity"]["type"] == "string"

    constitutes = branches["constitutes"]["properties"]["participants"]
    assert constitutes["minItems"] == 2
    assert "maxItems" not in constitutes


def test_model_facing_json_schema_rejects_incompatible_predicate_family_pair() -> None:
    schema = CoreTheoryExtractionIR.model_json_schema()
    validator = Draft202012Validator(schema)
    valid = development_relation_ir().model_dump(mode="json")
    assert validator.is_valid(valid)

    invalid = development_relation_ir().model_dump(mode="json")
    invalid["propositions"][0]["root"]["relation_family"] = "causal"
    assert not validator.is_valid(invalid)


def development_relation_ir() -> TheoryExtractionIR:
    return TheoryExtractionIR(
        theory_id="core_relation_probe",
        version="1",
        vocabulary_namespace="core",
        authoritative_sources=["development_fixture"],
        concepts=[concept("influence"), concept("process")],
        propositions=[
            ExtractedProposition(
                key="inhibition_claim",
                authoritative_statement="The influence inhibits the process.",
                epistemic_status="theoretical",
                root=ExtractedRelation(
                    predicate="inhibits",
                    relation_family="directional",
                    participants=[
                        ExtractedParticipant(role="influence", node=ref("influence")),
                        ExtractedParticipant(role="process", node=ref("process")),
                    ],
                ),
            )
        ],
    )
