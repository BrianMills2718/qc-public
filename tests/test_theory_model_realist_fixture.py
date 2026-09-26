"""Adversarial realist-process fixture for the disposable neutral carrier.

The fixture is synthetic. It tests representation shape, not an empirical
claim about clinics or a validated realist explanation.
"""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ComponentLink,
    Concept,
    Proposition,
    QualifierComponent,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryVersion,
)

REALIST_VERSION_ID = "synthetic_realist_process_v1"


def core(term: str) -> SemanticTerm:
    return SemanticTerm(namespace="core", term=term)


def realist(term: str) -> SemanticTerm:
    return SemanticTerm(namespace="realist", term=term)


def link(role: str, component_ref: str, *, order: int | None = None) -> ComponentLink:
    return ComponentLink(role=realist(role), component_ref=component_ref, order=order)


def ref(
    component_id: str,
    referent_ref: str,
    *,
    kind: str = "concept",
    denotation: str | None = None,
) -> ReferenceComponent:
    return ReferenceComponent(
        id=component_id,
        referent_ref=referent_ref,
        referent_kind=kind,
        proposition_denotation=denotation,
        theory_version_ref=REALIST_VERSION_ID if kind == "proposition" else None,
    )


def concept(concept_id: str, definition: str) -> Concept:
    return Concept(
        id=concept_id,
        label=concept_id.replace("_", " "),
        definition=definition,
        kind=realist("concept"),
    )


def adversarial_realist_fixture() -> TheoryVersion:
    """Return a compact CMO-style theory with a rival path and feedback."""

    concepts = [
        concept("under_resourced_clinic", "The organizational setting in scope."),
        concept("clinic_team", "The collective actor interpreting the resource."),
        concept("protected_reflection_time", "Time protected for collective reflection."),
        concept("legitimate_permission", "The team's interpretation that reflection is authorized."),
        concept("surveillance_signal", "The rival interpretation that reflection time is monitoring."),
        concept("collective_learning", "The proposed positive mechanism."),
        concept("defensive_documentation", "The proposed rival mechanism."),
        concept("improved_coordination", "The positive team-level outcome."),
        concept("surface_compliance", "The positive state asserted in the rival outcome."),
        concept("rival_pathway_episode", "The same scoped occurrence in which rival outcomes are assessed."),
        concept("managerial_trust", "An organizational condition that may be reinforced by coordination."),
    ]

    p1_interpretation = RelationComponent(
        id="p1_interpretation",
        predicate=realist("interprets_as"),
        relation_family=realist("interpretive"),
        participants=[
            link("actor", "p1_team"),
            link("resource", "p1_time"),
            link("meaning", "p1_permission"),
        ],
    )
    p1_mechanism = RelationComponent(
        id="p1_mechanism",
        predicate=realist("activates"),
        relation_family=realist("mechanism_hypothesis"),
        participants=[
            link("trigger", p1_interpretation.id),
            link("mechanism", "p1_learning"),
        ],
    )
    p1_root = RelationComponent(
        id="p1_root",
        predicate=core("contributes_to"),
        relation_family=core("directional"),
        participants=[
            link("contributor", p1_mechanism.id),
            link("outcome", "p1_coordination"),
        ],
        modality=core("possible"),
    )
    p1_context = QualifierComponent(
        id="p1_context_qualifier",
        qualifier_kind=realist("organizational_context"),
        target_ref=p1_root.id,
        source_ref="p1_context",
        effect=realist("bounds_scope"),
    )
    p1 = Proposition(
        id="realist_p1_positive_path",
        authoritative_statement=(
            "In under-resourced clinics, protected reflection time can contribute "
            "to improved coordination when clinic teams interpret it as legitimate "
            "permission and that interpretation activates collective learning."
        ),
        root_component_ref=p1_root.id,
        epistemic_status=realist("mechanism_hypothesis"),
        scope_refs=["under_resourced_clinic", "clinic_team"],
        components=[
            p1_root,
            p1_mechanism,
            p1_interpretation,
            p1_context,
            ref("p1_context", "under_resourced_clinic"),
            ref("p1_team", "clinic_team"),
            ref("p1_time", "protected_reflection_time"),
            ref("p1_permission", "legitimate_permission"),
            ref("p1_learning", "collective_learning"),
            ref("p1_coordination", "improved_coordination"),
        ],
    )

    p2_interpretation = RelationComponent(
        id="p2_interpretation",
        predicate=realist("interprets_as"),
        relation_family=realist("interpretive"),
        participants=[
            link("actor", "p2_team"),
            link("resource", "p2_time"),
            link("meaning", "p2_surveillance"),
        ],
    )
    p2_mechanism = RelationComponent(
        id="p2_mechanism",
        predicate=realist("activates"),
        relation_family=realist("rival_mechanism_hypothesis"),
        participants=[
            link("trigger", p2_interpretation.id),
            link("mechanism", "p2_defensive_documentation"),
        ],
    )
    p2_compliance_state = RelationComponent(
        id="p2_compliance_state",
        predicate=core("characterizes"),
        relation_family=core("descriptive"),
        participants=[
            link("subject", "p2_episode"),
            link("property", "p2_compliance"),
        ],
        polarity=core("positive"),
    )
    p2_learning_state = RelationComponent(
        id="p2_learning_state",
        predicate=core("occurs_in"),
        relation_family=core("descriptive"),
        participants=[
            link("process", "p2_learning"),
            link("episode", "p2_episode"),
        ],
        polarity=core("negative"),
    )
    p2_outcomes = CollectionComponent(
        id="p2_asserted_outcomes",
        collection_kind=core("conjunction"),
        semantic_force=core("assertoric_all"),
        members=[
            link("asserted_state", p2_compliance_state.id),
            link("asserted_state", p2_learning_state.id),
        ],
        minimum_satisfied=2,
    )
    p2_root = RelationComponent(
        id="p2_root",
        predicate=core("contributes_to"),
        relation_family=core("directional"),
        participants=[
            link("contributor", p2_mechanism.id),
            link("outcome", p2_outcomes.id),
        ],
        modality=core("possible"),
    )
    p2_context = QualifierComponent(
        id="p2_context_qualifier",
        qualifier_kind=realist("organizational_context"),
        target_ref=p2_root.id,
        source_ref="p2_context",
        effect=realist("bounds_scope"),
    )
    p2_rival = QualifierComponent(
        id="p2_rival_qualifier",
        qualifier_kind=realist("pathway_status"),
        target_ref=p2_root.id,
        source_ref="p2_positive_path",
        effect=realist("alternative_to"),
    )
    p2 = Proposition(
        id="realist_p2_rival_path",
        authoritative_statement=(
            "In the same setting, protected reflection time can instead produce "
            "surface compliance without collective learning when clinic teams "
            "interpret it as surveillance and defensive documentation is activated."
        ),
        root_component_ref=p2_root.id,
        epistemic_status=realist("rival_mechanism_hypothesis"),
        scope_refs=["under_resourced_clinic", "clinic_team"],
        components=[
            p2_root,
            p2_mechanism,
            p2_interpretation,
            p2_outcomes,
            p2_compliance_state,
            p2_learning_state,
            p2_context,
            p2_rival,
            ref("p2_context", "under_resourced_clinic"),
            ref("p2_team", "clinic_team"),
            ref("p2_time", "protected_reflection_time"),
            ref("p2_surveillance", "surveillance_signal"),
            ref("p2_defensive_documentation", "defensive_documentation"),
            ref("p2_episode", "rival_pathway_episode"),
            ref("p2_compliance", "surface_compliance"),
            ref("p2_learning", "collective_learning"),
            ref(
                "p2_positive_path",
                "realist_p1_positive_path",
                kind="proposition",
                denotation="asserted_process",
            ),
        ],
    )

    p3_trust = RelationComponent(
        id="p3_coordination_reinforces_trust",
        predicate=realist("reinforces"),
        relation_family=core("directional"),
        participants=[
            link("source", "p3_coordination"),
            link("target", "p3_trust"),
        ],
        temporal_form=core("ordered"),
    )
    p3_time = RelationComponent(
        id="p3_trust_sustains_time",
        predicate=realist("sustains"),
        relation_family=core("feedback"),
        participants=[
            link("source", "p3_trust"),
            link("target", "p3_time"),
        ],
        temporal_form=core("feedback"),
    )
    p3_root = CollectionComponent(
        id="p3_feedback_cycle",
        collection_kind=core("cycle"),
        semantic_force=realist("feedback_loop"),
        ordered=True,
        members=[
            link("cycle_step", "p3_positive_path", order=1),
            link("cycle_step", p3_trust.id, order=2),
            link("cycle_step", p3_time.id, order=3),
        ],
    )
    p3 = Proposition(
        id="realist_p3_feedback",
        authoritative_statement=(
            "When the positive pathway improves coordination, that outcome can "
            "reinforce managerial trust, which can sustain later protected "
            "reflection time and feed back into the pathway."
        ),
        root_component_ref=p3_root.id,
        epistemic_status=realist("feedback_hypothesis"),
        scope_refs=["under_resourced_clinic", "clinic_team"],
        components=[
            p3_root,
            p3_trust,
            p3_time,
            ref(
                "p3_positive_path",
                "realist_p1_positive_path",
                kind="proposition",
                denotation="asserted_process",
            ),
            ref("p3_coordination", "improved_coordination"),
            ref("p3_trust", "managerial_trust"),
            ref("p3_time", "protected_reflection_time"),
        ],
    )

    return TheoryVersion(
        id=REALIST_VERSION_ID,
        theory_id="synthetic_realist_process",
        version="1",
        status="draft",
        authoritative_sources=["synthetic:adversarial-realist-process-fixture"],
        concepts=concepts,
        propositions=[p1, p2, p3],
    )


def realist_semantic_failures(version: TheoryVersion) -> list[str]:
    """Source-specific oracle, separate from general carrier validity."""

    failures: list[str] = []
    propositions = {proposition.id: proposition for proposition in version.propositions}
    components = {
        component.id: component
        for proposition in version.propositions
        for component in proposition.components
    }
    p1_root = components.get("p1_root")
    if not isinstance(p1_root, RelationComponent) or p1_root.modality != core("possible"):
        failures.append("positive_path_modality")
    p2_learning = components.get("p2_learning_state")
    if (
        not isinstance(p2_learning, RelationComponent)
        or p2_learning.predicate != core("occurs_in")
        or p2_learning.polarity != core("negative")
    ):
        failures.append("scoped_learning_negation")
    p2_rival = components.get("p2_rival_qualifier")
    if (
        not isinstance(p2_rival, QualifierComponent)
        or p2_rival.target_ref != "p2_root"
    ):
        failures.append("rival_path_attachment")
    if set(propositions["realist_p1_positive_path"].scope_refs) != {
        "under_resourced_clinic",
        "clinic_team",
    }:
        failures.append("analytic_levels")
    p3_trust = components.get("p3_coordination_reinforces_trust")
    if isinstance(p3_trust, RelationComponent):
        role_refs = {link.role.term: link.component_ref for link in p3_trust.participants}
        if role_refs != {"source": "p3_coordination", "target": "p3_trust"}:
            failures.append("feedback_direction")
    else:
        failures.append("feedback_direction")
    process_refs = [
        component
        for component in components.values()
        if isinstance(component, ReferenceComponent)
        and component.referent_kind == "proposition"
    ]
    if not process_refs or any(
        component.proposition_denotation != "asserted_process"
        or component.theory_version_ref != version.id
        for component in process_refs
    ):
        failures.append("proposition_process_denotation")
    return failures


def test_adversarial_realist_fixture_uses_only_neutral_components() -> None:
    version = adversarial_realist_fixture()

    assert realist_semantic_failures(version) == []

    component_types = {
        component.component_type
        for proposition in version.propositions
        for component in proposition.components
    }
    assert component_types == {"reference", "relation", "collection", "qualifier"}
    assert "expression" not in component_types


def test_adversarial_realist_fixture_preserves_rival_path_and_feedback() -> None:
    version = adversarial_realist_fixture()
    by_id = {proposition.id: proposition for proposition in version.propositions}

    positive = by_id["realist_p1_positive_path"]
    rival = by_id["realist_p2_rival_path"]
    feedback = by_id["realist_p3_feedback"]

    assert any(
        isinstance(component, RelationComponent)
        and component.id == "p1_mechanism"
        and any(link.component_ref == "p1_interpretation" for link in component.participants)
        for component in positive.components
    )
    assert any(
        isinstance(component, CollectionComponent)
        and component.collection_kind == core("conjunction")
        and component.semantic_force == core("assertoric_all")
        and component.minimum_satisfied == 2
        for component in rival.components
    )
    rival_relations = {
        component.id: component
        for component in rival.components
        if isinstance(component, RelationComponent)
    }
    assert rival_relations["p2_compliance_state"].polarity == core("positive")
    assert rival_relations["p2_learning_state"].polarity == core("negative")
    compliance_roles = {
        link.role.term: link.component_ref
        for link in rival_relations["p2_compliance_state"].participants
    }
    learning_roles = {
        link.role.term: link.component_ref
        for link in rival_relations["p2_learning_state"].participants
    }
    assert compliance_roles == {"subject": "p2_episode", "property": "p2_compliance"}
    assert learning_roles == {"process": "p2_learning", "episode": "p2_episode"}
    assert any(
        isinstance(component, QualifierComponent)
        and component.id == "p2_rival_qualifier"
        and component.effect == realist("alternative_to")
        for component in rival.components
    )
    assert any(
        isinstance(component, ReferenceComponent)
        and component.referent_kind == "proposition"
        and component.referent_ref == positive.id
        and component.proposition_denotation == "asserted_process"
        and component.theory_version_ref == version.id
        for component in feedback.components
    )
    feedback_cycle = next(
        component
        for component in feedback.components
        if isinstance(component, CollectionComponent)
    )
    assert feedback_cycle.collection_kind == core("cycle")
    assert [member.order for member in feedback_cycle.members] == [1, 2, 3]


def test_adversarial_realist_fixture_keeps_levels_and_reused_roles_explicit() -> None:
    version = adversarial_realist_fixture()

    assert {"under_resourced_clinic", "clinic_team"}.issubset(
        set(version.propositions[0].scope_refs)
    )
    feedback_relations = [
        component
        for component in version.propositions[2].components
        if isinstance(component, RelationComponent)
    ]
    trust_roles = {
        link.role.term
        for relation in feedback_relations
        for link in relation.participants
        if link.component_ref == "p3_trust"
    }
    assert trust_roles == {"source", "target"}


@pytest.mark.parametrize(
    ("component_id", "field", "replacement", "expected_failure"),
    [
        ("p2_learning_state", "polarity", core("positive"), "scoped_learning_negation"),
        ("p2_rival_qualifier", "target_ref", "p2_mechanism", "rival_path_attachment"),
        ("p1_root", "modality", core("typical"), "positive_path_modality"),
    ],
)
def test_realist_semantic_oracle_detects_label_preserving_mutations(
    component_id: str,
    field: str,
    replacement: object,
    expected_failure: str,
) -> None:
    version = adversarial_realist_fixture()
    data = version.model_dump(mode="json")
    for proposition in data["propositions"]:
        for component in proposition["components"]:
            if component["id"] == component_id:
                component[field] = (
                    replacement.model_dump(mode="json")
                    if isinstance(replacement, SemanticTerm)
                    else replacement
                )
    mutated = TheoryVersion.model_validate(data)
    assert expected_failure in realist_semantic_failures(mutated)


def test_realist_semantic_oracle_detects_role_and_level_mutations() -> None:
    version = adversarial_realist_fixture()
    data = version.model_dump(mode="json")
    data["propositions"][0]["scope_refs"] = ["under_resourced_clinic"]
    feedback_relation = next(
        component
        for component in data["propositions"][2]["components"]
        if component["id"] == "p3_coordination_reinforces_trust"
    )
    feedback_relation["participants"][0]["role"], feedback_relation["participants"][1]["role"] = (
        feedback_relation["participants"][1]["role"],
        feedback_relation["participants"][0]["role"],
    )
    mutated = TheoryVersion.model_validate(data)
    assert set(realist_semantic_failures(mutated)) >= {
        "analytic_levels",
        "feedback_direction",
    }


def test_proposition_reference_version_drift_fails_structurally() -> None:
    data = adversarial_realist_fixture().model_dump(mode="json")
    proposition_reference = next(
        component
        for proposition in data["propositions"]
        for component in proposition["components"]
        if component["component_type"] == "reference"
        and component["referent_kind"] == "proposition"
    )
    proposition_reference["theory_version_ref"] = "different_version"
    with pytest.raises(ValidationError, match="must pin proposition"):
        TheoryVersion.model_validate(data)
