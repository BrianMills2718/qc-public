"""Shallow semantic extraction IR and deterministic neutral-core compiler.

The extraction IR owns source interpretation: concepts, proposition wording,
relation/operator/grouping choices, participant roles, and qualifiers attached
to the exact semantic node they constrain.  It deliberately has no component
IDs, vocabulary declarations, root references, or graph links.

The compiler owns that bookkeeping and emits the disposable neutral
``TheoryVersion`` carrier.  This is a prototype seam, not a production schema
or a claim that arbitrary theories can be compiled faithfully.
"""

from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass
from typing import Annotated, Any, Literal, get_args

from pydantic import BaseModel, ConfigDict, Field, GetJsonSchemaHandler, model_validator
from pydantic.json_schema import JsonSchemaValue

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
    TheoryComponent,
    TheoryVersion,
)


_ATOM_PATTERN = r"^[a-z][a-z0-9_]*$"
SemanticAtom = Annotated[str, Field(min_length=1, pattern=_ATOM_PATTERN)]


# The namespace already carries ``core``. Keeping the registry here prevents
# extractors from inventing aliases such as ``core_inhibits`` and makes the
# compiler boundary, rather than a prompt, authoritative for shared semantics.
CORE_PREDICATE_ROLES: dict[str, frozenset[str]] = {
    "constitutes": frozenset({"constituent", "constituted"}),
    "defines": frozenset({"definiens", "defined"}),
    "causes": frozenset({"cause", "effect"}),
    "influences": frozenset({"source", "target"}),
    "contributes_to": frozenset({"contributor", "outcome"}),
    "enables": frozenset({"enabler", "enabled"}),
    "characterizes": frozenset({"subject", "property"}),
    "occurs_in": frozenset({"process", "episode"}),
    "interacts_with": frozenset({"participant"}),
    "precedes": frozenset({"earlier", "later"}),
    "feeds_back_to": frozenset({"later_process", "earlier_process"}),
    "promotes": frozenset({"influence", "process"}),
    "inhibits": frozenset({"influence", "process"}),
}


@dataclass(frozen=True)
class CorePredicateSignature:
    """Executable meaning boundary for one canonical probe predicate."""

    role_cardinality: dict[str, tuple[int, int | None]]
    allowed_node_types_by_role: dict[str, frozenset[str]]
    allowed_relation_families: frozenset[str]
    allowed_temporal_forms: frozenset[str | None]
    allowed_polarities: frozenset[str | None] = frozenset(
        {None, "positive", "negative"}
    )
    allowed_modalities: frozenset[str | None] = frozenset(
        {
            None,
            "possible",
            "typical",
            "necessary",
            "sufficient",
            "obligatory",
            "prohibited",
        }
    )
    allowed_proposition_denotations: frozenset[str] = frozenset()
    arguments_ordered: bool = False
    distributes_over_collections: bool = False


_ANY_NODE = frozenset(
    {"reference", "relation", "collection", "ordered_collection", "expression"}
)
_REFERENCE_NODE = frozenset({"reference"})


def _binary_signature(
    first_role: str,
    second_role: str,
    *,
    families: frozenset[str],
    temporal: frozenset[str | None] = frozenset({None, "atemporal"}),
    first_nodes: frozenset[str] = _ANY_NODE,
    second_nodes: frozenset[str] = _ANY_NODE,
    proposition_denotations: frozenset[str] = frozenset(),
) -> CorePredicateSignature:
    return CorePredicateSignature(
        role_cardinality={first_role: (1, 1), second_role: (1, 1)},
        allowed_node_types_by_role={
            first_role: first_nodes,
            second_role: second_nodes,
        },
        allowed_relation_families=families,
        allowed_temporal_forms=temporal,
        allowed_proposition_denotations=proposition_denotations,
    )


CORE_PREDICATE_SIGNATURES: dict[str, CorePredicateSignature] = {
    "constitutes": CorePredicateSignature(
        role_cardinality={"constituent": (1, None), "constituted": (1, 1)},
        allowed_node_types_by_role={
            "constituent": _ANY_NODE,
            "constituted": _REFERENCE_NODE,
        },
        allowed_relation_families=frozenset({"constitutive"}),
        allowed_temporal_forms=frozenset({None, "atemporal"}),
    ),
    "defines": _binary_signature(
        "definiens",
        "defined",
        families=frozenset({"definitional"}),
        second_nodes=_REFERENCE_NODE,
    ),
    "causes": _binary_signature(
        "cause",
        "effect",
        families=frozenset({"causal"}),
        temporal=frozenset({None, "atemporal", "ordered", "transition"}),
        proposition_denotations=frozenset(
            {"asserted_process", "asserted_configuration"}
        ),
    ),
    "influences": _binary_signature(
        "source",
        "target",
        families=frozenset({"directional", "causal"}),
        temporal=frozenset({None, "atemporal", "ordered", "transition"}),
        proposition_denotations=frozenset(
            {"asserted_process", "asserted_configuration"}
        ),
    ),
    "contributes_to": _binary_signature(
        "contributor",
        "outcome",
        families=frozenset({"directional", "functional"}),
        temporal=frozenset({None, "atemporal", "ordered", "transition"}),
        proposition_denotations=frozenset(
            {"asserted_process", "asserted_configuration"}
        ),
    ),
    "enables": _binary_signature(
        "enabler",
        "enabled",
        families=frozenset({"functional"}),
        proposition_denotations=frozenset(
            {"asserted_process", "asserted_configuration"}
        ),
    ),
    "characterizes": _binary_signature(
        "subject",
        "property",
        families=frozenset({"descriptive"}),
        first_nodes=_REFERENCE_NODE,
        second_nodes=_REFERENCE_NODE,
    ),
    "occurs_in": CorePredicateSignature(
        role_cardinality={"process": (1, 1), "episode": (1, 1)},
        allowed_node_types_by_role={
            "process": _REFERENCE_NODE,
            "episode": _REFERENCE_NODE,
        },
        allowed_relation_families=frozenset({"descriptive"}),
        allowed_temporal_forms=frozenset({None, "atemporal"}),
        allowed_polarities=frozenset({"negative"}),
    ),
    "interacts_with": CorePredicateSignature(
        role_cardinality={"participant": (2, None)},
        allowed_node_types_by_role={"participant": _REFERENCE_NODE},
        allowed_relation_families=frozenset({"directional", "descriptive"}),
        allowed_temporal_forms=frozenset({None, "atemporal", "transition"}),
    ),
    "precedes": _binary_signature(
        "earlier",
        "later",
        families=frozenset({"temporal"}),
        temporal=frozenset({"ordered"}),
        proposition_denotations=frozenset(
            {"asserted_process", "asserted_configuration"}
        ),
    ),
    "feeds_back_to": _binary_signature(
        "later_process",
        "earlier_process",
        families=frozenset({"feedback"}),
        temporal=frozenset({"feedback", "cycle"}),
        proposition_denotations=frozenset({"asserted_process"}),
    ),
    "promotes": _binary_signature(
        "influence",
        "process",
        families=frozenset({"functional", "directional"}),
        proposition_denotations=frozenset({"asserted_process"}),
    ),
    "inhibits": _binary_signature(
        "influence",
        "process",
        families=frozenset({"functional", "directional"}),
        proposition_denotations=frozenset({"asserted_process"}),
    ),
}
CorePredicate = Literal[
    "constitutes",
    "defines",
    "causes",
    "influences",
    "contributes_to",
    "enables",
    "characterizes",
    "occurs_in",
    "interacts_with",
    "precedes",
    "feeds_back_to",
    "promotes",
    "inhibits",
]
CoreRelationRole = Literal[
    "constituent",
    "constituted",
    "definiens",
    "defined",
    "cause",
    "effect",
    "source",
    "target",
    "contributor",
    "outcome",
    "enabler",
    "enabled",
    "subject",
    "property",
    "episode",
    "participant",
    "earlier",
    "later",
    "later_process",
    "earlier_process",
    "influence",
    "process",
]
CoreRelationFamily = Literal[
    "constitutive",
    "definitional",
    "causal",
    "directional",
    "functional",
    "descriptive",
    "temporal",
    "feedback",
]
CoreTemporalForm = Literal["atemporal", "ordered", "transition", "cycle", "feedback"]
CorePolarity = Literal["positive", "negative"]
CoreModality = Literal[
    "possible", "typical", "necessary", "sufficient", "obligatory", "prohibited"
]
CoreCollectionKind = Literal[
    "descriptive_bundle",
    "sequence",
    "cycle",
    "inclusive_alternative",
    "conjunction",
    "taxonomy",
]
CoreUnorderedCollectionKind = Literal[
    "descriptive_bundle", "inclusive_alternative", "conjunction", "taxonomy"
]
CoreOrderedCollectionKind = Literal["sequence", "cycle"]
CoreCollectionSemanticForce = Literal[
    "descriptive_only",
    "ordered_only",
    "feedback_loop",
    "inclusive_one_or_more",
    "assertoric_all",
    "jointly_required",
    "type_structure",
]
CoreUnorderedCollectionSemanticForce = Literal[
    "descriptive_only",
    "inclusive_one_or_more",
    "assertoric_all",
    "jointly_required",
    "type_structure",
]
CoreOrderedCollectionSemanticForce = Literal["ordered_only", "feedback_loop"]
CoreQualifierKind = Literal[
    "context",
    "scope",
    "exception",
    "moderator",
    "insufficiency",
    "boundary",
    "pathway_status",
]
CoreQualifierEffect = Literal[
    "bounds_scope",
    "narrows",
    "excludes",
    "weakens",
    "insufficient_alone",
    "alternative_to",
]


def _enum_with_null(values: frozenset[str | None]) -> dict[str, Any]:
    return {
        "type": ["string", "null"] if None in values else "string",
        "enum": sorted(values, key=lambda value: "" if value is None else value),
    }


def _predicate_schema_branch(
    predicate: str,
    signature: CorePredicateSignature,
    base_properties: dict[str, Any],
) -> dict[str, Any]:
    properties = deepcopy(base_properties)
    minimum_items = sum(bounds[0] for bounds in signature.role_cardinality.values())
    maxima = [bounds[1] for bounds in signature.role_cardinality.values()]
    maximum_items = None if any(value is None for value in maxima) else sum(maxima)  # type: ignore[arg-type]
    participants = properties["participants"]
    participants["minItems"] = minimum_items
    if maximum_items is not None:
        participants["maxItems"] = maximum_items
    required = ["polarity"] if None not in signature.allowed_polarities else []
    if None not in signature.allowed_temporal_forms:
        required.append("temporal_form")
    properties.update(
        {
            "predicate": {"type": "string", "const": predicate},
            "relation_family": {
                "type": "string",
                "enum": sorted(signature.allowed_relation_families),
            },
            "participants": participants,
            "temporal_form": _enum_with_null(signature.allowed_temporal_forms),
            "polarity": _enum_with_null(signature.allowed_polarities),
            "modality": _enum_with_null(signature.allowed_modalities),
        }
    )
    branch = {
        "title": f"{predicate} relation",
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }
    if required and not set(required).issubset(branch["required"]):  # pragma: no cover
        raise RuntimeError("Predicate-required fields drifted from relation schema")
    return branch


@dataclass(frozen=True)
class CoreCollectionSignature:
    ordered: bool
    allowed_forces: frozenset[str]
    minimum_members: int
    minimum_satisfied_rule: Literal["none", "one", "all"]
    distributes_to_member_pairs: bool = False


CORE_COLLECTION_SIGNATURES: dict[str, CoreCollectionSignature] = {
    "descriptive_bundle": CoreCollectionSignature(
        ordered=False,
        allowed_forces=frozenset({"descriptive_only"}),
        minimum_members=1,
        minimum_satisfied_rule="none",
    ),
    "sequence": CoreCollectionSignature(
        ordered=True,
        allowed_forces=frozenset({"ordered_only"}),
        minimum_members=2,
        minimum_satisfied_rule="none",
    ),
    "cycle": CoreCollectionSignature(
        ordered=True,
        allowed_forces=frozenset({"feedback_loop"}),
        minimum_members=2,
        minimum_satisfied_rule="none",
    ),
    "inclusive_alternative": CoreCollectionSignature(
        ordered=False,
        allowed_forces=frozenset({"inclusive_one_or_more"}),
        minimum_members=2,
        minimum_satisfied_rule="one",
    ),
    "conjunction": CoreCollectionSignature(
        ordered=False,
        allowed_forces=frozenset({"assertoric_all", "jointly_required"}),
        minimum_members=2,
        minimum_satisfied_rule="all",
    ),
    "taxonomy": CoreCollectionSignature(
        ordered=False,
        allowed_forces=frozenset({"type_structure"}),
        minimum_members=2,
        minimum_satisfied_rule="none",
    ),
}


@dataclass(frozen=True)
class CoreQualifierSignature:
    allowed_effects: frozenset[str]
    allowed_target_types: frozenset[str]
    source_required: bool


_QUALIFIABLE_NODES = frozenset(
    {"relation", "collection", "ordered_collection", "expression"}
)
CORE_QUALIFIER_SIGNATURES: dict[str, CoreQualifierSignature] = {
    "context": CoreQualifierSignature(
        frozenset({"bounds_scope"}), _QUALIFIABLE_NODES, True
    ),
    "scope": CoreQualifierSignature(
        frozenset({"bounds_scope", "narrows"}), _QUALIFIABLE_NODES, True
    ),
    "exception": CoreQualifierSignature(
        frozenset({"excludes"}),
        frozenset({"relation", "collection", "ordered_collection"}),
        True,
    ),
    "moderator": CoreQualifierSignature(
        frozenset({"weakens"}), frozenset({"relation"}), True
    ),
    "insufficiency": CoreQualifierSignature(
        frozenset({"insufficient_alone"}), frozenset({"relation", "collection"}), False
    ),
    "boundary": CoreQualifierSignature(
        frozenset({"bounds_scope", "narrows", "excludes"}), _QUALIFIABLE_NODES, False
    ),
    "pathway_status": CoreQualifierSignature(
        frozenset({"alternative_to"}),
        frozenset({"relation", "collection", "ordered_collection"}),
        True,
    ),
}

if set(CORE_PREDICATE_SIGNATURES) != set(CORE_PREDICATE_ROLES):  # pragma: no cover
    raise RuntimeError("Core predicate role and semantic registries have drifted")

if set(get_args(CorePredicate)) != set(CORE_PREDICATE_ROLES):  # pragma: no cover
    raise RuntimeError("Core predicate JSON schema and registry have drifted")
if set(get_args(CoreRelationRole)) != set().union(  # pragma: no cover
    *CORE_PREDICATE_ROLES.values()
):
    raise RuntimeError("Core role JSON schema and registry have drifted")


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ExtractedConcept(_StrictModel):
    """One stable referent selected by the semantic extractor."""

    key: SemanticAtom
    label: str = Field(min_length=1)
    definition: str | None = Field(default=None, min_length=1)
    kind: SemanticAtom = "concept"
    aliases: list[str] = Field(default_factory=list)


class ExtractedQualifier(_StrictModel):
    """A boundary attached directly to the node it qualifies."""

    qualifier_kind: SemanticAtom
    effect: SemanticAtom
    source: ExtractedReference | None = None
    condition: ExtractedReference | None = None


class _ExtractedNode(_StrictModel):
    qualifiers: list[ExtractedQualifier] = Field(default_factory=list)


class ExtractedReference(_ExtractedNode):
    node_type: Literal["reference"] = "reference"
    referent_kind: Literal["concept", "proposition", "external"] = "concept"
    referent_key: SemanticAtom
    proposition_denotation: (
        Literal["claim", "asserted_process", "asserted_configuration"] | None
    ) = None
    version_scope: Literal["same_theory_version"] | None = None

    @model_validator(mode="after")
    def validate_reference_semantics(self) -> ExtractedReference:
        if self.referent_kind == "proposition":
            if self.proposition_denotation is None or self.version_scope is None:
                raise ValueError(
                    "Proposition references require proposition_denotation and "
                    "version_scope='same_theory_version'"
                )
        elif self.proposition_denotation is not None or self.version_scope is not None:
            raise ValueError(
                "Only proposition references may declare proposition_denotation or "
                "version_scope"
            )
        return self


class CoreExtractedQualifier(ExtractedQualifier):
    """Probe qualifier vocabulary with executable kind/effect compatibility."""

    qualifier_kind: CoreQualifierKind
    effect: CoreQualifierEffect


class ExtractedParticipant(_StrictModel):
    role: SemanticAtom
    node: ExtractedNode
    order: int | None = Field(default=None, ge=1)


class ExtractedRelation(_ExtractedNode):
    node_type: Literal["relation"] = "relation"
    predicate: SemanticAtom
    relation_family: SemanticAtom
    participants: list[ExtractedParticipant] = Field(min_length=2)
    temporal_form: SemanticAtom | None = None
    polarity: SemanticAtom | None = None
    modality: SemanticAtom | None = None


class ExtractedCollection(_ExtractedNode):
    node_type: Literal["collection"] = "collection"
    collection_kind: SemanticAtom
    semantic_force: SemanticAtom
    members: list[ExtractedParticipant] = Field(min_length=1)
    ordered: bool = False
    minimum_satisfied: int | None = Field(default=None, ge=1)

    @model_validator(mode="after")
    def validate_order_and_cardinality(self) -> ExtractedCollection:
        orders = [member.order for member in self.members]
        if self.ordered and orders != list(range(1, len(self.members) + 1)):
            raise ValueError("Ordered collections require consecutive member order")
        if not self.ordered and any(order is not None for order in orders):
            raise ValueError("Unordered collections cannot assign member order")
        if self.minimum_satisfied is not None and self.minimum_satisfied > len(
            self.members
        ):
            raise ValueError("minimum_satisfied exceeds collection member count")
        return self


class ExtractedExpression(_ExtractedNode):
    node_type: Literal["expression"] = "expression"
    operator: SemanticAtom
    operands: list[ExtractedParticipant] = Field(min_length=1)
    result: ExtractedReference
    notation: str | None = Field(default=None, min_length=1)
    formalism_ref: str | None = Field(default=None, min_length=1)


ExtractedNode = Annotated[
    ExtractedReference | ExtractedRelation | ExtractedCollection | ExtractedExpression,
    Field(discriminator="node_type"),
]


class CoreExtractedRelationParticipant(_StrictModel):
    """A model-facing relation participant constrained to canonical core roles."""

    role: CoreRelationRole
    node: CoreExtractedNode
    order: int | None = Field(default=None, ge=1)


class CoreExtractedUnorderedCollectionMember(_StrictModel):
    role: SemanticAtom
    node: CoreExtractedNode
    order: Literal[None] = None


class CoreExtractedOrderedCollectionMember(_StrictModel):
    role: SemanticAtom
    node: CoreExtractedNode
    order: int = Field(ge=1)


class CoreExtractedExpressionOperand(_StrictModel):
    role: SemanticAtom
    node: CoreExtractedNode
    order: int | None = Field(default=None, ge=1)


class CoreExtractedRelation(ExtractedRelation):
    """A recursive relation whose predicate and relation roles are schema-owned."""

    predicate: CorePredicate
    relation_family: CoreRelationFamily
    participants: list[CoreExtractedRelationParticipant] = Field(min_length=2)
    temporal_form: CoreTemporalForm | None = None
    polarity: CorePolarity | None = None
    modality: CoreModality | None = None
    qualifiers: list[CoreExtractedQualifier] = Field(default_factory=list)

    @classmethod
    def __get_pydantic_json_schema__(
        cls, core_schema: Any, handler: GetJsonSchemaHandler
    ) -> JsonSchemaValue:
        schema = handler(core_schema)
        schema["anyOf"] = [
            _predicate_schema_branch(predicate, signature, schema["properties"])
            for predicate, signature in CORE_PREDICATE_SIGNATURES.items()
        ]
        return schema


class CoreExtractedUnorderedCollection(ExtractedCollection):
    collection_kind: CoreUnorderedCollectionKind
    semantic_force: CoreUnorderedCollectionSemanticForce
    members: list[CoreExtractedUnorderedCollectionMember] = Field(min_length=1)
    ordered: Literal[False] = False
    qualifiers: list[CoreExtractedQualifier] = Field(default_factory=list)


class CoreExtractedOrderedCollection(ExtractedCollection):
    node_type: Literal["ordered_collection"] = "ordered_collection"  # type: ignore[assignment]
    collection_kind: CoreOrderedCollectionKind
    semantic_force: CoreOrderedCollectionSemanticForce
    members: list[CoreExtractedOrderedCollectionMember] = Field(min_length=1)
    ordered: Literal[True] = True
    qualifiers: list[CoreExtractedQualifier] = Field(default_factory=list)


class CoreExtractedExpression(ExtractedExpression):
    operands: list[CoreExtractedExpressionOperand] = Field(min_length=1)
    qualifiers: list[CoreExtractedQualifier] = Field(default_factory=list)


CoreExtractedNode = Annotated[
    ExtractedReference
    | CoreExtractedRelation
    | CoreExtractedUnorderedCollection
    | CoreExtractedOrderedCollection
    | CoreExtractedExpression,
    Field(discriminator="node_type"),
]


class ExtractedProposition(_StrictModel):
    key: SemanticAtom
    authoritative_statement: str = Field(min_length=1)
    epistemic_status: SemanticAtom
    root: ExtractedNode
    scope_concept_keys: list[SemanticAtom] = Field(default_factory=list)
    provenance_refs: list[str] = Field(default_factory=list)


class CoreExtractedProposition(ExtractedProposition):
    root: CoreExtractedNode


class TheoryExtractionIR(_StrictModel):
    """Semantic decisions needed to compile one neutral theory version."""

    theory_id: SemanticAtom
    version: str = Field(min_length=1)
    status: Literal["draft", "published", "retired"] = "draft"
    authoritative_sources: list[str] = Field(min_length=1)
    concepts: list[ExtractedConcept] = Field(min_length=1)
    propositions: list[ExtractedProposition] = Field(min_length=1)
    vocabulary_namespace: str = Field(default="theory", pattern=r"^[a-z][a-z0-9_.-]*$")

    @model_validator(mode="after")
    def validate_semantic_references(self) -> TheoryExtractionIR:
        concept_keys = [concept.key for concept in self.concepts]
        proposition_keys = [proposition.key for proposition in self.propositions]
        if len(concept_keys) != len(set(concept_keys)):
            raise ValueError("Extraction IR contains duplicate concept keys")
        if len(proposition_keys) != len(set(proposition_keys)):
            raise ValueError("Extraction IR contains duplicate proposition keys")

        concepts = set(concept_keys)
        propositions = set(proposition_keys)
        proposition_dependencies: dict[str, set[str]] = {
            key: set() for key in proposition_keys
        }
        for proposition in self.propositions:
            missing_scope = sorted(set(proposition.scope_concept_keys) - concepts)
            if missing_scope:
                raise ValueError(
                    f"Proposition {proposition.key!r} has unknown scope concepts: "
                    f"{missing_scope}"
                )
            for reference in _walk_references(proposition.root):
                known = {
                    "concept": concepts,
                    "proposition": propositions,
                    "external": {reference.referent_key},
                }[reference.referent_kind]
                if reference.referent_key not in known:
                    raise ValueError(
                        f"Proposition {proposition.key!r} references unknown "
                        f"{reference.referent_kind} {reference.referent_key!r}"
                    )
                if reference.referent_kind == "proposition":
                    proposition_dependencies[proposition.key].add(
                        reference.referent_key
                    )
            if self.vocabulary_namespace == "core":
                for node in _walk_nodes(proposition.root):
                    _validate_core_node(proposition.key, node)

        visiting: set[str] = set()
        visited: set[str] = set()

        def visit(proposition_key: str) -> None:
            if proposition_key in visiting:
                raise ValueError(
                    "Theory contains a cross-proposition reference cycle at "
                    f"{proposition_key!r}"
                )
            if proposition_key in visited:
                return
            visiting.add(proposition_key)
            for dependency in proposition_dependencies[proposition_key]:
                visit(dependency)
            visiting.remove(proposition_key)
            visited.add(proposition_key)

        for proposition_key in proposition_keys:
            visit(proposition_key)
        return self


class CoreTheoryExtractionIR(TheoryExtractionIR):
    """Model-facing core IR with recursive predicate and relation-role enums."""

    propositions: list[CoreExtractedProposition] = Field(min_length=1)
    vocabulary_namespace: Literal["core"] = "core"


ExtractedQualifier.model_rebuild()
ExtractedParticipant.model_rebuild()
ExtractedRelation.model_rebuild()
ExtractedCollection.model_rebuild()
ExtractedExpression.model_rebuild()
ExtractedProposition.model_rebuild()
TheoryExtractionIR.model_rebuild()
CoreExtractedQualifier.model_rebuild()
CoreExtractedRelationParticipant.model_rebuild()
CoreExtractedUnorderedCollectionMember.model_rebuild()
CoreExtractedOrderedCollectionMember.model_rebuild()
CoreExtractedExpressionOperand.model_rebuild()
CoreExtractedRelation.model_rebuild()
CoreExtractedUnorderedCollection.model_rebuild()
CoreExtractedOrderedCollection.model_rebuild()
CoreExtractedExpression.model_rebuild()
CoreExtractedProposition.model_rebuild()
CoreTheoryExtractionIR.model_rebuild()


def _walk_references(node: ExtractedNode):
    if isinstance(node, ExtractedReference):
        yield node
    elif isinstance(node, (ExtractedRelation, ExtractedCollection)):
        for participant in (
            node.participants if isinstance(node, ExtractedRelation) else node.members
        ):
            yield from _walk_references(participant.node)
    elif isinstance(node, ExtractedExpression):
        for operand in node.operands:
            yield from _walk_references(operand.node)
        yield from _walk_references(node.result)
    for qualifier in node.qualifiers:
        if qualifier.source is not None:
            yield from _walk_references(qualifier.source)
        if qualifier.condition is not None:
            yield from _walk_references(qualifier.condition)


def _walk_nodes(node: ExtractedNode):
    yield node
    if isinstance(node, (ExtractedRelation, ExtractedCollection)):
        participants = (
            node.participants if isinstance(node, ExtractedRelation) else node.members
        )
        for participant in participants:
            yield from _walk_nodes(participant.node)
    elif isinstance(node, ExtractedExpression):
        for operand in node.operands:
            yield from _walk_nodes(operand.node)
        yield from _walk_nodes(node.result)


def _validate_core_node(proposition_key: str, node: ExtractedNode) -> None:
    """Apply the bounded executable semantic profile used by the probe."""

    if isinstance(node, ExtractedReference):
        if node.qualifiers:
            raise ValueError(
                f"Core reference in proposition {proposition_key!r} cannot carry "
                "a qualifier directly"
            )
        return

    if isinstance(node, ExtractedRelation):
        signature = CORE_PREDICATE_SIGNATURES.get(node.predicate)
        if signature is None:
            raise ValueError(
                f"Proposition {proposition_key!r} uses noncanonical core predicate "
                f"{node.predicate!r}"
            )
        counts = Counter(participant.role for participant in node.participants)
        if set(counts) != set(signature.role_cardinality):
            raise ValueError(
                f"Core predicate {node.predicate!r} requires roles "
                f"{sorted(signature.role_cardinality)}, got {sorted(counts)}"
            )
        for role, (minimum, maximum) in signature.role_cardinality.items():
            count = counts[role]
            if count < minimum or (maximum is not None and count > maximum):
                raise ValueError(
                    f"Core predicate {node.predicate!r} role {role!r} requires "
                    f"cardinality {minimum}..{maximum or '*'}, got {count}"
                )
        for participant in node.participants:
            if participant.order is not None and not signature.arguments_ordered:
                raise ValueError(
                    f"Core predicate {node.predicate!r} does not permit ordered arguments"
                )
            if (
                participant.node.node_type
                not in signature.allowed_node_types_by_role[participant.role]
            ):
                raise ValueError(
                    f"Core predicate {node.predicate!r} role {participant.role!r} "
                    f"does not permit {participant.node.node_type!r} participants"
                )
            if (
                isinstance(participant.node, ExtractedReference)
                and participant.node.referent_kind == "proposition"
                and participant.node.proposition_denotation
                not in signature.allowed_proposition_denotations
            ):
                raise ValueError(
                    f"Core predicate {node.predicate!r} does not permit proposition "
                    f"denotation {participant.node.proposition_denotation!r}"
                )
        if node.relation_family not in signature.allowed_relation_families:
            raise ValueError(
                f"Core predicate {node.predicate!r} does not permit relation family "
                f"{node.relation_family!r}"
            )
        if node.temporal_form not in signature.allowed_temporal_forms:
            raise ValueError(
                f"Core predicate {node.predicate!r} does not permit temporal form "
                f"{node.temporal_form!r}"
            )
        if node.polarity not in signature.allowed_polarities:
            raise ValueError(
                f"Core predicate {node.predicate!r} does not permit polarity "
                f"{node.polarity!r}"
            )
        if node.modality not in signature.allowed_modalities:
            raise ValueError(
                f"Core predicate {node.predicate!r} does not permit modality "
                f"{node.modality!r}"
            )

    if isinstance(node, ExtractedCollection):
        signature = CORE_COLLECTION_SIGNATURES.get(node.collection_kind)
        if signature is None:
            raise ValueError(
                f"Proposition {proposition_key!r} uses noncanonical core collection "
                f"{node.collection_kind!r}"
            )
        if node.ordered != signature.ordered:
            raise ValueError(
                f"Core collection {node.collection_kind!r} requires "
                f"ordered={signature.ordered}"
            )
        if node.semantic_force not in signature.allowed_forces:
            raise ValueError(
                f"Core collection {node.collection_kind!r} does not permit semantic "
                f"force {node.semantic_force!r}"
            )
        if len(node.members) < signature.minimum_members:
            raise ValueError(
                f"Core collection {node.collection_kind!r} requires at least "
                f"{signature.minimum_members} members"
            )
        expected_minimum = {
            "none": None,
            "one": 1,
            "all": len(node.members),
        }[signature.minimum_satisfied_rule]
        if node.minimum_satisfied != expected_minimum:
            raise ValueError(
                f"Core collection {node.collection_kind!r} requires "
                f"minimum_satisfied={expected_minimum!r}"
            )

    for qualifier in node.qualifiers:
        signature = CORE_QUALIFIER_SIGNATURES.get(qualifier.qualifier_kind)
        if signature is None:
            raise ValueError(
                f"Proposition {proposition_key!r} uses noncanonical core qualifier "
                f"{qualifier.qualifier_kind!r}"
            )
        if qualifier.effect not in signature.allowed_effects:
            raise ValueError(
                f"Core qualifier {qualifier.qualifier_kind!r} does not permit effect "
                f"{qualifier.effect!r}"
            )
        if node.node_type not in signature.allowed_target_types:
            raise ValueError(
                f"Core qualifier {qualifier.qualifier_kind!r} cannot target "
                f"{node.node_type!r}"
            )
        if signature.source_required and qualifier.source is None:
            raise ValueError(
                f"Core qualifier {qualifier.qualifier_kind!r} requires a source"
            )


class _PropositionCompiler:
    def __init__(
        self, *, namespace: str, proposition_index: int, theory_version_id: str
    ) -> None:
        self.namespace = namespace
        self.proposition_index = proposition_index
        self.theory_version_id = theory_version_id
        self.counter = 0
        self.components: list[TheoryComponent] = []

    def term(self, value: str | None) -> SemanticTerm | None:
        if value is None:
            return None
        return SemanticTerm(namespace=self.namespace, term=value)

    def component_id(self, node_type: str) -> str:
        self.counter += 1
        return f"p{self.proposition_index}_{node_type}_{self.counter}"

    def compile_node(self, node: ExtractedNode) -> str:
        if isinstance(node, ExtractedReference):
            component_id = self.component_id("reference")
            component: TheoryComponent = ReferenceComponent(
                id=component_id,
                referent_ref=node.referent_key,
                referent_kind=node.referent_kind,
                proposition_denotation=node.proposition_denotation,
                theory_version_ref=(
                    self.theory_version_id
                    if node.referent_kind == "proposition"
                    else None
                ),
            )
        elif isinstance(node, ExtractedRelation):
            participants = [
                ComponentLink(
                    role=self.term(participant.role),
                    component_ref=self.compile_node(participant.node),
                    order=participant.order,
                )
                for participant in node.participants
            ]
            component_id = self.component_id("relation")
            component = RelationComponent(
                id=component_id,
                predicate=self.term(node.predicate),
                relation_family=self.term(node.relation_family),
                participants=participants,
                temporal_form=self.term(node.temporal_form),
                polarity=self.term(node.polarity),
                modality=self.term(node.modality),
            )
        elif isinstance(node, ExtractedCollection):
            members = [
                ComponentLink(
                    role=self.term(member.role),
                    component_ref=self.compile_node(member.node),
                    order=member.order,
                )
                for member in node.members
            ]
            component_id = self.component_id("collection")
            component = CollectionComponent(
                id=component_id,
                collection_kind=self.term(node.collection_kind),
                semantic_force=self.term(node.semantic_force),
                members=members,
                ordered=node.ordered,
                minimum_satisfied=node.minimum_satisfied,
            )
        elif isinstance(node, ExtractedExpression):
            operands = [
                ComponentLink(
                    role=self.term(operand.role),
                    component_ref=self.compile_node(operand.node),
                    order=operand.order,
                )
                for operand in node.operands
            ]
            result_ref = self.compile_node(node.result)
            component_id = self.component_id("expression")
            component = ExpressionComponent(
                id=component_id,
                operator=self.term(node.operator),
                operands=operands,
                result_ref=result_ref,
                notation=node.notation,
                formalism_ref=node.formalism_ref,
            )
        else:  # pragma: no cover - closed by the discriminated union
            raise TypeError(f"Unsupported extraction node: {type(node).__name__}")

        self.components.append(component)
        for qualifier in node.qualifiers:
            source_ref = (
                self.compile_node(qualifier.source)
                if qualifier.source is not None
                else None
            )
            condition_ref = (
                self.compile_node(qualifier.condition)
                if qualifier.condition is not None
                else None
            )
            self.components.append(
                QualifierComponent(
                    id=self.component_id("qualifier"),
                    qualifier_kind=self.term(qualifier.qualifier_kind),
                    target_ref=component_id,
                    effect=self.term(qualifier.effect),
                    source_ref=source_ref,
                    condition_ref=condition_ref,
                )
            )
        return component_id


def compile_theory_extraction(ir: TheoryExtractionIR) -> TheoryVersion:
    """Compile semantic extraction decisions into a closed neutral carrier."""

    namespace = ir.vocabulary_namespace
    concepts = [
        Concept(
            id=concept.key,
            label=concept.label,
            definition=concept.definition,
            kind=SemanticTerm(namespace=namespace, term=concept.kind),
            aliases=concept.aliases,
        )
        for concept in ir.concepts
    ]
    propositions: list[Proposition] = []
    theory_version_id = f"{ir.theory_id}_v{ir.version}"
    for index, extracted in enumerate(ir.propositions, start=1):
        compiler = _PropositionCompiler(
            namespace=namespace,
            proposition_index=index,
            theory_version_id=theory_version_id,
        )
        root_ref = compiler.compile_node(extracted.root)
        propositions.append(
            Proposition(
                id=extracted.key,
                authoritative_statement=extracted.authoritative_statement,
                root_component_ref=root_ref,
                epistemic_status=SemanticTerm(
                    namespace=namespace,
                    term=extracted.epistemic_status,
                ),
                components=compiler.components,
                scope_refs=extracted.scope_concept_keys,
                provenance_refs=extracted.provenance_refs,
            )
        )
    return TheoryVersion(
        id=theory_version_id,
        theory_id=ir.theory_id,
        version=ir.version,
        status=ir.status,
        authoritative_sources=ir.authoritative_sources,
        concepts=concepts,
        propositions=propositions,
    )
