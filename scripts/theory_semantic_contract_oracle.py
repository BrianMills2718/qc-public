"""Semantic oracle for the disclosed scoped-nonoccurrence control.

This fixture-specific evaluator deliberately ignores generated proposition and
component identifiers. It checks their referential consistency and material
meaning instead.
"""

from __future__ import annotations

from typing import Any

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ReferenceComponent,
    RelationComponent,
    TheoryVersion,
)


def semantic_failures(version: TheoryVersion) -> list[str]:
    failures: list[str] = []
    scoped = version.propositions[0]
    by_id = {component.id: component for component in scoped.components}
    root = by_id[scoped.root_component_ref]
    if not isinstance(root, CollectionComponent):
        failures.append("scoped states are not grouped")
    else:
        observed: set[
            tuple[str, tuple[tuple[str, str | None], ...], str | None]
        ] = set()
        for member in root.members:
            relation = by_id[member.component_ref]
            if not isinstance(relation, RelationComponent):
                continue
            participants = tuple(
                sorted(
                    (
                        link.role.term,
                        by_id[link.component_ref].referent_ref
                        if isinstance(by_id[link.component_ref], ReferenceComponent)
                        else None,
                    )
                    for link in relation.participants
                )
            )
            observed.add(
                (
                    relation.predicate.term,
                    participants,
                    relation.polarity.term if relation.polarity else None,
                )
            )
        required = {
            (
                "characterizes",
                (("property", "surface_compliance"), ("subject", "bounded_episode")),
                "positive",
            ),
            (
                "occurs_in",
                (("episode", "bounded_episode"), ("process", "reflective_learning")),
                "negative",
            ),
        }
        if observed != required:
            failures.append("scoped positive state/non-occurrence pair is not exact")

    contribution = version.propositions[1]
    by_id = {component.id: component for component in contribution.components}
    root = by_id[contribution.root_component_ref]
    proposition_refs = [
        component
        for component in by_id.values()
        if isinstance(component, ReferenceComponent)
        and component.referent_kind == "proposition"
    ]
    if (
        not isinstance(root, RelationComponent)
        or root.predicate.term != "contributes_to"
    ):
        failures.append("configuration contribution relation is missing")
    if len(proposition_refs) != 1 or (
        proposition_refs[0].referent_ref,
        proposition_refs[0].proposition_denotation,
        proposition_refs[0].theory_version_ref,
    ) != (scoped.id, "asserted_configuration", version.id):
        failures.append("proposition denotation/version pin is not exact")
    return failures


def harmless_equivalent(version: TheoryVersion) -> TheoryVersion:
    """Rename graph IDs and reorder unordered serialization without meaning loss."""

    data = version.model_dump(mode="json")
    proposition_id_map = {
        proposition["id"]: f"equivalent_proposition_{index}"
        for index, proposition in enumerate(data["propositions"], start=1)
    }
    for proposition_index, proposition in enumerate(data["propositions"], start=1):
        proposition["id"] = proposition_id_map[proposition["id"]]
        id_map = {
            component["id"]: f"equivalent_{proposition_index}_{index}"
            for index, component in enumerate(proposition["components"], start=1)
        }
        proposition["root_component_ref"] = id_map[proposition["root_component_ref"]]
        for component in proposition["components"]:
            component["id"] = id_map[component["id"]]
            if (
                component.get("component_type") == "reference"
                and component.get("referent_kind") == "proposition"
            ):
                component["referent_ref"] = proposition_id_map[
                    component["referent_ref"]
                ]
            for field in ("participants", "members", "operands"):
                for link in component.get(field, []):
                    link["component_ref"] = id_map[link["component_ref"]]
            for field in ("target_ref", "source_ref", "condition_ref", "result_ref"):
                if component.get(field) in id_map:
                    component[field] = id_map[component[field]]
            if (
                component.get("component_type") == "collection"
                and component.get("semantic_force", {}).get("term") == "assertoric_all"
            ):
                component["members"].reverse()
        proposition["components"].reverse()
    return TheoryVersion.model_validate(data)


def corrupt_nonoccurrence(version: TheoryVersion) -> TheoryVersion:
    data: dict[str, Any] = version.model_dump(mode="json")
    for component in data["propositions"][0]["components"]:
        predicate = component.get("predicate")
        if predicate and predicate["term"] == "occurs_in":
            component["polarity"]["term"] = "positive"
    return TheoryVersion.model_validate(data)
