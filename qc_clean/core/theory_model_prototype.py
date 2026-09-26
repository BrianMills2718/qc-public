"""Disposable neutral theory-model prototype.

This module is an architecture probe, not a production schema or migration
target. It intentionally owns only semantic theory structure. Qualitative
coding evidence, extraction lineage, executable formalisms, and projections
belong in profiles outside this prototype.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SemanticTerm(_StrictModel):
    """One term whose meaning is declared by a named vocabulary."""

    namespace: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_.-]*$")
    term: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_]*$")

    @property
    def qualified_name(self) -> str:
        return f"{self.namespace}:{self.term}"


class Vocabulary(_StrictModel):
    namespace: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_.-]*$")
    terms: list[str] = Field(min_length=1)

    @field_validator("terms")
    @classmethod
    def normalize_terms(cls, terms: list[str]) -> list[str]:
        """Remove harmless repeated declarations while retaining first-seen order."""

        return list(dict.fromkeys(terms))

    @model_validator(mode="after")
    def validate_terms(self) -> "Vocabulary":
        invalid = [
            term
            for term in self.terms
            if not term or not term.replace("_", "a").isalnum()
        ]
        if invalid:
            raise ValueError(
                f"Vocabulary {self.namespace!r} has invalid terms: {invalid}"
            )
        return self


class Concept(_StrictModel):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    definition: str | None = Field(default=None, min_length=1)
    kind: SemanticTerm
    aliases: list[str] = Field(default_factory=list)


class ComponentLink(_StrictModel):
    role: SemanticTerm
    component_ref: str = Field(min_length=1)
    order: int | None = Field(default=None, ge=1)


class _Component(_StrictModel):
    id: str = Field(min_length=1)

    def component_refs(self) -> Iterable[str]:
        return ()


class ReferenceComponent(_Component):
    component_type: Literal["reference"] = "reference"
    referent_ref: str = Field(min_length=1)
    referent_kind: Literal["concept", "proposition", "external"] = "concept"
    proposition_denotation: Literal[
        "claim", "asserted_process", "asserted_configuration"
    ] | None = None
    theory_version_ref: str | None = Field(default=None, min_length=1)
    label: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def validate_reference_semantics(self) -> "ReferenceComponent":
        if self.referent_kind == "proposition":
            if self.proposition_denotation is None or self.theory_version_ref is None:
                raise ValueError(
                    "Proposition references require an explicit denotation and "
                    "theory_version_ref"
                )
        elif self.proposition_denotation is not None or self.theory_version_ref is not None:
            raise ValueError(
                "Only proposition references may declare proposition denotation or "
                "theory_version_ref"
            )
        return self


class RelationComponent(_Component):
    component_type: Literal["relation"] = "relation"
    predicate: SemanticTerm
    relation_family: SemanticTerm
    participants: list[ComponentLink] = Field(min_length=2)
    temporal_form: SemanticTerm | None = None
    polarity: SemanticTerm | None = None
    modality: SemanticTerm | None = None

    def component_refs(self) -> Iterable[str]:
        return (link.component_ref for link in self.participants)


class CollectionComponent(_Component):
    component_type: Literal["collection"] = "collection"
    collection_kind: SemanticTerm
    semantic_force: SemanticTerm
    members: list[ComponentLink] = Field(min_length=1)
    ordered: bool = False
    minimum_satisfied: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_member_semantics(self) -> "CollectionComponent":
        orders = [member.order for member in self.members]
        if self.ordered and orders != list(range(1, len(self.members) + 1)):
            raise ValueError(
                f"Ordered collection {self.id!r} requires consecutive member order from 1"
            )
        if not self.ordered and any(order is not None for order in orders):
            raise ValueError(
                f"Unordered collection {self.id!r} cannot assign member order"
            )
        if self.minimum_satisfied is not None and self.minimum_satisfied > len(
            self.members
        ):
            raise ValueError(
                f"Collection {self.id!r} minimum_satisfied exceeds member count"
            )
        return self

    def component_refs(self) -> Iterable[str]:
        return (link.component_ref for link in self.members)


class QualifierComponent(_Component):
    component_type: Literal["qualifier"] = "qualifier"
    qualifier_kind: SemanticTerm
    target_ref: str = Field(min_length=1)
    effect: SemanticTerm
    source_ref: str | None = Field(default=None, min_length=1)
    condition_ref: str | None = Field(default=None, min_length=1)

    def component_refs(self) -> Iterable[str]:
        return (
            ref
            for ref in (self.target_ref, self.source_ref, self.condition_ref)
            if ref is not None
        )


class ExpressionComponent(_Component):
    component_type: Literal["expression"] = "expression"
    operator: SemanticTerm
    operands: list[ComponentLink] = Field(min_length=1)
    result_ref: str = Field(min_length=1)
    notation: str | None = Field(default=None, min_length=1)
    formalism_ref: str | None = Field(default=None, min_length=1)

    def component_refs(self) -> Iterable[str]:
        return (
            *(link.component_ref for link in self.operands),
            self.result_ref,
        )


TheoryComponent = Annotated[
    ReferenceComponent
    | RelationComponent
    | CollectionComponent
    | QualifierComponent
    | ExpressionComponent,
    Field(discriminator="component_type"),
]


class Proposition(_StrictModel):
    id: str = Field(min_length=1)
    authoritative_statement: str = Field(min_length=1)
    root_component_ref: str = Field(min_length=1)
    epistemic_status: SemanticTerm
    components: list[TheoryComponent] = Field(min_length=1)
    scope_refs: list[str] = Field(default_factory=list)
    provenance_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_component_graph(self) -> "Proposition":
        by_id = {component.id: component for component in self.components}
        if len(by_id) != len(self.components):
            raise ValueError(
                f"Proposition {self.id!r} contains duplicate component IDs"
            )
        if self.root_component_ref not in by_id:
            raise ValueError(
                f"Proposition {self.id!r} root {self.root_component_ref!r} does not exist"
            )

        for component in self.components:
            missing = sorted(set(component.component_refs()) - by_id.keys())
            if missing:
                raise ValueError(
                    f"Component {component.id!r} references missing components: {missing}"
                )
            links: list[ComponentLink] = []
            if isinstance(component, RelationComponent):
                links = component.participants
            elif isinstance(component, CollectionComponent):
                links = component.members
            elif isinstance(component, ExpressionComponent):
                links = component.operands
            ordered_values = [link.order for link in links if link.order is not None]
            if len(ordered_values) != len(set(ordered_values)):
                raise ValueError(
                    f"Component {component.id!r} contains duplicate link order"
                )

        visiting: set[str] = set()
        directed_visited: set[str] = set()

        def visit_directed(component_id: str) -> None:
            if component_id in visiting:
                raise ValueError(
                    f"Proposition {self.id!r} contains a component-reference cycle at {component_id!r}"
                )
            if component_id in directed_visited:
                return
            visiting.add(component_id)
            for child_id in by_id[component_id].component_refs():
                visit_directed(child_id)
            visiting.remove(component_id)
            directed_visited.add(component_id)

        for component_id in by_id:
            visit_directed(component_id)

        # Qualifiers naturally point into the relation they qualify. Requiring
        # one-way traversal from a relation root therefore rejects a connected
        # proposition merely because its semantic annotation is inbound. The
        # root must anchor one weakly connected component graph; direction is
        # still retained above for reference and cycle validation.
        adjacency = {component_id: set() for component_id in by_id}
        for component in self.components:
            for referenced_id in component.component_refs():
                adjacency[component.id].add(referenced_id)
                adjacency[referenced_id].add(component.id)
        connected: set[str] = set()
        pending = [self.root_component_ref]
        while pending:
            component_id = pending.pop()
            if component_id in connected:
                continue
            connected.add(component_id)
            pending.extend(adjacency[component_id] - connected)
        disconnected = sorted(by_id.keys() - connected)
        if disconnected:
            raise ValueError(
                f"Proposition {self.id!r} has components disconnected from its root: {disconnected}"
            )
        return self


class TheoryVersion(_StrictModel):
    id: str = Field(min_length=1)
    theory_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    status: Literal["draft", "published", "retired"]
    vocabularies: list[Vocabulary] = Field(default_factory=list)
    authoritative_sources: list[str] = Field(min_length=1)
    concepts: list[Concept] = Field(min_length=1)
    propositions: list[Proposition] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_version(self) -> "TheoryVersion":
        concept_ids = [concept.id for concept in self.concepts]
        proposition_ids = [proposition.id for proposition in self.propositions]
        if len(concept_ids) != len(set(concept_ids)):
            raise ValueError(
                f"Theory version {self.id!r} contains duplicate concept IDs"
            )
        if len(proposition_ids) != len(set(proposition_ids)):
            raise ValueError(
                f"Theory version {self.id!r} contains duplicate proposition IDs"
            )

        concept_id_set = set(concept_ids)
        proposition_id_set = set(proposition_ids)
        for proposition in self.propositions:
            missing_scope = sorted(set(proposition.scope_refs) - concept_id_set)
            if missing_scope:
                raise ValueError(
                    f"Proposition {proposition.id!r} has missing scope concepts: {missing_scope}"
                )
            for component in proposition.components:
                if not isinstance(component, ReferenceComponent):
                    continue
                target_set = {
                    "concept": concept_id_set,
                    "proposition": proposition_id_set,
                    "external": {component.referent_ref},
                }[component.referent_kind]
                if component.referent_ref not in target_set:
                    raise ValueError(
                        f"Reference {component.id!r} points to unknown "
                        f"{component.referent_kind} {component.referent_ref!r}"
                    )
                if (
                    component.referent_kind == "proposition"
                    and component.theory_version_ref != self.id
                ):
                    raise ValueError(
                        f"Reference {component.id!r} must pin proposition "
                        f"{component.referent_ref!r} to containing theory version "
                        f"{self.id!r}"
                    )

        declared: dict[str, list[str]] = {}
        for vocabulary in self.vocabularies:
            terms = declared.setdefault(vocabulary.namespace, [])
            terms.extend(term for term in vocabulary.terms if term not in terms)
        for semantic_term in _walk_semantic_terms(self):
            terms = declared.setdefault(semantic_term.namespace, [])
            if semantic_term.term not in terms:
                terms.append(semantic_term.term)
        object.__setattr__(
            self,
            "vocabularies",
            [
                Vocabulary(namespace=namespace, terms=terms)
                for namespace, terms in declared.items()
            ],
        )
        return self


class Theory(_StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    description: str = Field(min_length=1)
    versions: list[TheoryVersion] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_versions(self) -> "Theory":
        version_ids = [version.id for version in self.versions]
        if len(version_ids) != len(set(version_ids)):
            raise ValueError(f"Theory {self.id!r} contains duplicate version IDs")
        if any(version.theory_id != self.id for version in self.versions):
            raise ValueError(
                f"Every version of theory {self.id!r} must reference that theory"
            )
        return self


def _walk_semantic_terms(value: object) -> Iterable[SemanticTerm]:
    if isinstance(value, SemanticTerm):
        yield value
        return
    if isinstance(value, Vocabulary):
        return
    if isinstance(value, BaseModel):
        for field_name in type(value).model_fields:
            yield from _walk_semantic_terms(getattr(value, field_name))
    elif isinstance(value, (list, tuple)):
        for item in value:
            yield from _walk_semantic_terms(item)


# The remaining types are an evaluation oracle, deliberately separate from the
# neutral data contract above. They describe expected meaning for a fixture and
# make semantic corruptions fail visibly; they are not serialized with theories.


class RelationExpectation(_StrictModel):
    predicate: SemanticTerm
    source_referent_ref: str
    target_referent_ref: str
    polarity: SemanticTerm | None = None


class NaryRelationExpectation(_StrictModel):
    predicate: SemanticTerm
    participant_referent_refs: list[str] = Field(min_length=2)


class ExpressionExpectation(_StrictModel):
    operator: SemanticTerm
    operand_referent_refs: list[str] = Field(min_length=1)
    result_referent_ref: str


class QualifierExpectation(_StrictModel):
    source_referent_ref: str
    target_predicate: SemanticTerm
    effect: SemanticTerm


class CollectionExpectation(_StrictModel):
    collection_kind: SemanticTerm
    minimum_members: int = Field(ge=1)
    minimum_occurrences: int = Field(default=1, ge=1)


class DistinctCollectionExpectation(_StrictModel):
    """Require separate collections anchored by separate stable referents."""

    collection_kind: SemanticTerm
    required_member_referent_refs: list[str] = Field(min_length=2)
    minimum_members_each: int = Field(ge=1)


class SemanticContract(_StrictModel):
    required_relations: list[RelationExpectation] = Field(default_factory=list)
    required_nary_relations: list[NaryRelationExpectation] = Field(default_factory=list)
    forbidden_relations: list[RelationExpectation] = Field(default_factory=list)
    required_expressions: list[ExpressionExpectation] = Field(default_factory=list)
    required_qualifiers: list[QualifierExpectation] = Field(default_factory=list)
    required_collections: list[CollectionExpectation] = Field(default_factory=list)
    required_distinct_collections: list[DistinctCollectionExpectation] = Field(
        default_factory=list
    )


def assert_semantic_contract(
    version: TheoryVersion, contract: SemanticContract
) -> None:
    """Raise ``ValueError`` when a fixture omits or corrupts expected meaning."""

    components = [
        component
        for proposition in version.propositions
        for component in proposition.components
    ]
    by_id = {component.id: component for component in components}

    def referent(component_ref: str) -> str | None:
        component = by_id.get(component_ref)
        if isinstance(component, ReferenceComponent):
            return component.referent_ref
        if isinstance(component, ExpressionComponent):
            return referent(component.result_ref)
        return None

    def relation_matches(
        component: TheoryComponent, expectation: RelationExpectation
    ) -> bool:
        if not isinstance(component, RelationComponent):
            return False
        roles = {
            link.role.term: referent(link.component_ref)
            for link in component.participants
        }
        return (
            component.predicate == expectation.predicate
            and roles.get("source") == expectation.source_referent_ref
            and roles.get("target") == expectation.target_referent_ref
            and (
                expectation.polarity is None
                or component.polarity == expectation.polarity
            )
        )

    errors: list[str] = []
    for expectation in contract.required_relations:
        if not any(
            relation_matches(component, expectation) for component in components
        ):
            errors.append(
                "missing relation "
                f"{expectation.source_referent_ref} -{expectation.predicate.term}-> "
                f"{expectation.target_referent_ref}"
            )
    for expectation in contract.forbidden_relations:
        if any(relation_matches(component, expectation) for component in components):
            errors.append(
                "forbidden relation present "
                f"{expectation.source_referent_ref} -{expectation.predicate.term}-> "
                f"{expectation.target_referent_ref}"
            )

    for expectation in contract.required_nary_relations:
        if not any(
            isinstance(component, RelationComponent)
            and component.predicate == expectation.predicate
            and [referent(link.component_ref) for link in component.participants]
            == expectation.participant_referent_refs
            for component in components
        ):
            errors.append(
                f"missing n-ary {expectation.predicate.term} relation over "
                f"{expectation.participant_referent_refs}"
            )

    for expectation in contract.required_expressions:
        found = False
        for component in components:
            if (
                not isinstance(component, ExpressionComponent)
                or component.operator != expectation.operator
            ):
                continue
            operands = [referent(link.component_ref) for link in component.operands]
            if (
                operands == expectation.operand_referent_refs
                and referent(component.result_ref) == expectation.result_referent_ref
            ):
                found = True
                break
        if not found:
            errors.append(
                f"missing {expectation.operator.term} expression over "
                f"{expectation.operand_referent_refs}"
            )

    for expectation in contract.required_qualifiers:
        found = False
        for component in components:
            if not isinstance(component, QualifierComponent):
                continue
            target = by_id.get(component.target_ref)
            if (
                referent(component.source_ref or "") == expectation.source_referent_ref
                and isinstance(target, RelationComponent)
                and target.predicate == expectation.target_predicate
                and component.effect == expectation.effect
            ):
                found = True
                break
        if not found:
            errors.append(
                f"missing qualifier from {expectation.source_referent_ref} onto "
                f"{expectation.target_predicate.term} relation"
            )

    for expectation in contract.required_collections:
        occurrences = sum(
            isinstance(component, CollectionComponent)
            and component.collection_kind == expectation.collection_kind
            and len(component.members) >= expectation.minimum_members
            for component in components
        )
        if occurrences < expectation.minimum_occurrences:
            errors.append(
                f"missing {expectation.collection_kind.term} collection with at least "
                f"{expectation.minimum_members} members "
                f"({occurrences}/{expectation.minimum_occurrences} occurrences)"
            )

    for expectation in contract.required_distinct_collections:
        matched_collection_ids: list[str] = []
        for required_referent in expectation.required_member_referent_refs:
            match = next(
                (
                    component
                    for component in components
                    if isinstance(component, CollectionComponent)
                    and component.collection_kind == expectation.collection_kind
                    and len(component.members) >= expectation.minimum_members_each
                    and len({member.component_ref for member in component.members})
                    == len(component.members)
                    and required_referent
                    in {referent(member.component_ref) for member in component.members}
                ),
                None,
            )
            if match is None:
                errors.append(
                    f"missing distinct {expectation.collection_kind.term} collection "
                    f"anchored by {required_referent}"
                )
                continue
            matched_collection_ids.append(match.id)
        if len(matched_collection_ids) != len(set(matched_collection_ids)):
            errors.append(
                f"{expectation.collection_kind.term} collection anchors must resolve "
                "to separate collections"
            )

    if errors:
        raise ValueError("Semantic contract failed: " + "; ".join(errors))
