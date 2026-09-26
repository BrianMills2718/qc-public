"""Deterministic encoding profile for the disposable neutral theory core.

The neutral core stores theory meaning. This module is a separate, disposable
profile that makes encoder choices explicit and normalizes structurally
equivalent component graphs. It never infers scholarly meaning from prose or
labels; missing or ambiguous decisions fail visibly.
"""

from __future__ import annotations

import hashlib
import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ExpressionComponent,
    Proposition,
    QualifierComponent,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryComponent,
    TheoryVersion,
)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PredicateSignature(_StrictModel):
    predicate: SemanticTerm
    allowed_relation_families: list[SemanticTerm] = Field(min_length=1)
    required_roles: list[SemanticTerm] = Field(min_length=2)
    optional_roles: list[SemanticTerm] = Field(default_factory=list)
    repeatable_roles: list[SemanticTerm] = Field(default_factory=list)
    nested_component_roles: list[SemanticTerm] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_roles(self) -> "PredicateSignature":
        required = set(self.required_roles)
        optional = set(self.optional_roles)
        if len(required) != len(self.required_roles):
            raise ValueError(
                f"Predicate {self.predicate.qualified_name} repeats a required role"
            )
        if len(optional) != len(self.optional_roles):
            raise ValueError(
                f"Predicate {self.predicate.qualified_name} repeats an optional role"
            )
        if required & optional:
            raise ValueError(
                f"Predicate {self.predicate.qualified_name} declares a role required and optional"
            )
        if not set(self.repeatable_roles) <= required | optional:
            raise ValueError(
                f"Predicate {self.predicate.qualified_name} has an undeclared repeatable role"
            )
        if not set(self.nested_component_roles) <= required | optional:
            raise ValueError(
                f"Predicate {self.predicate.qualified_name} has an undeclared nested role"
            )
        return self


class CollectionRule(_StrictModel):
    collection_kind: SemanticTerm
    allowed_semantic_forces: list[SemanticTerm] = Field(min_length=1)
    ordering: Literal["required", "forbidden"]
    cardinality: Literal["forbidden", "one_or_more", "all", "threshold"]
    minimum_members: int = Field(default=1, ge=1)


class OperatorRule(_StrictModel):
    operator: SemanticTerm
    allowed_operand_roles: list[SemanticTerm] = Field(min_length=1)
    minimum_operands: int = Field(default=1, ge=1)
    commutative: bool


class QualifierRule(_StrictModel):
    qualifier_kind: SemanticTerm
    allowed_effects: list[SemanticTerm] = Field(min_length=1)
    allowed_target_types: list[
        Literal["reference", "relation", "collection", "qualifier", "expression"]
    ] = Field(min_length=1)
    source: Literal["required", "optional", "forbidden"]
    condition: Literal["required", "optional", "forbidden"] = "optional"


class EncodingProfile(_StrictModel):
    relation_precedence: list[SemanticTerm] = Field(min_length=1)
    predicate_signatures: list[PredicateSignature] = Field(min_length=1)
    collection_rules: list[CollectionRule] = Field(min_length=1)
    operator_rules: list[OperatorRule] = Field(min_length=1)
    qualifier_rules: list[QualifierRule] = Field(min_length=1)
    unresolved_terms: list[SemanticTerm] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_unique_rules(self) -> "EncodingProfile":
        for label, terms in (
            ("relation precedence", self.relation_precedence),
            ("predicate", [item.predicate for item in self.predicate_signatures]),
            ("collection", [item.collection_kind for item in self.collection_rules]),
            ("operator", [item.operator for item in self.operator_rules]),
            ("qualifier", [item.qualifier_kind for item in self.qualifier_rules]),
        ):
            if len(terms) != len(set(terms)):
                raise ValueError(f"Encoding profile contains duplicate {label} rules")
        declared_families = set(self.relation_precedence)
        undeclared = sorted(
            family.qualified_name
            for signature in self.predicate_signatures
            for family in signature.allowed_relation_families
            if family not in declared_families
        )
        if undeclared:
            raise ValueError(
                f"Predicate signatures use families outside precedence: {undeclared}"
            )
        return self


class NormalizedProposition(_StrictModel):
    proposition_id: str
    semantic_tree: dict[str, object]
    semantic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class NormalizedTheoryVersion(_StrictModel):
    theory_version_id: str
    propositions: list[NormalizedProposition] = Field(min_length=1)
    semantic_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TheoryEncodingError(ValueError):
    """Raised when an encoding is ambiguous or violates its declared profile."""


def _canonical_json(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _sha256(value: object) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


def _term(value: SemanticTerm | None) -> str | None:
    return value.qualified_name if value is not None else None


def _component_type(component: TheoryComponent) -> str:
    return component.component_type


def _require_no_unresolved_terms(
    proposition: Proposition, profile: EncodingProfile
) -> None:
    unresolved = set(profile.unresolved_terms)

    def check(value: object, location: str) -> None:
        if isinstance(value, SemanticTerm) and value in unresolved:
            raise TheoryEncodingError(
                f"{location} uses unresolved term {value.qualified_name}"
            )
        if isinstance(value, BaseModel):
            for field_name in type(value).model_fields:
                check(getattr(value, field_name), f"{location}.{field_name}")
        elif isinstance(value, (list, tuple)):
            for index, item in enumerate(value):
                check(item, f"{location}[{index}]")

    check(proposition, proposition.id)


def _validate_relation(
    component: RelationComponent,
    by_id: dict[str, TheoryComponent],
    profile: EncodingProfile,
) -> PredicateSignature:
    signatures = {item.predicate: item for item in profile.predicate_signatures}
    signature = signatures.get(component.predicate)
    if signature is None:
        raise TheoryEncodingError(
            f"Relation {component.id!r} has no predicate signature for "
            f"{component.predicate.qualified_name}"
        )
    if component.relation_family not in signature.allowed_relation_families:
        allowed = [item.qualified_name for item in signature.allowed_relation_families]
        raise TheoryEncodingError(
            f"Relation {component.id!r} family {_term(component.relation_family)} "
            f"is incompatible with predicate; expected one of {allowed}"
        )
    roles = [link.role for link in component.participants]
    role_set = set(roles)
    missing = [
        role.qualified_name for role in signature.required_roles if role not in role_set
    ]
    unexpected = [
        role.qualified_name
        for role in roles
        if role not in set(signature.required_roles) | set(signature.optional_roles)
    ]
    repeated = [
        role.qualified_name
        for role in role_set
        if roles.count(role) > 1 and role not in signature.repeatable_roles
    ]
    if missing or unexpected or repeated:
        raise TheoryEncodingError(
            f"Relation {component.id!r} role signature failed: "
            f"missing={missing}, unexpected={unexpected}, repeated={repeated}"
        )
    nested_roles = set(signature.nested_component_roles)
    for link in component.participants:
        target = by_id[link.component_ref]
        if not isinstance(target, ReferenceComponent) and link.role not in nested_roles:
            raise TheoryEncodingError(
                f"Relation {component.id!r} role {link.role.qualified_name} cannot "
                f"contain nested {_component_type(target)} component {target.id!r}"
            )
    return signature


def _validate_collection(
    component: CollectionComponent, profile: EncodingProfile
) -> CollectionRule:
    rules = {item.collection_kind: item for item in profile.collection_rules}
    rule = rules.get(component.collection_kind)
    if rule is None:
        raise TheoryEncodingError(
            f"Collection {component.id!r} has no rule for {component.collection_kind.qualified_name}"
        )
    if component.semantic_force not in rule.allowed_semantic_forces:
        raise TheoryEncodingError(
            f"Collection {component.id!r} has incompatible semantic force "
            f"{component.semantic_force.qualified_name}"
        )
    if len(component.members) < rule.minimum_members:
        raise TheoryEncodingError(
            f"Collection {component.id!r} requires at least {rule.minimum_members} members"
        )
    if len({member.component_ref for member in component.members}) != len(
        component.members
    ):
        raise TheoryEncodingError(
            f"Collection {component.id!r} cannot repeat the same component reference"
        )
    if (rule.ordering == "required") != component.ordered:
        raise TheoryEncodingError(
            f"Collection {component.id!r} ordering must be {rule.ordering}"
        )
    minimum = component.minimum_satisfied
    if rule.cardinality == "forbidden" and minimum is not None:
        raise TheoryEncodingError(
            f"Collection {component.id!r} cannot imply truth cardinality"
        )
    if rule.cardinality == "one_or_more" and minimum != 1:
        raise TheoryEncodingError(
            f"Collection {component.id!r} must require one or more members"
        )
    if rule.cardinality == "all" and minimum != len(component.members):
        raise TheoryEncodingError(
            f"Collection {component.id!r} must require every member"
        )
    if rule.cardinality == "threshold" and (
        minimum is None or minimum <= 1 or minimum >= len(component.members)
    ):
        raise TheoryEncodingError(
            f"Collection {component.id!r} requires a nontrivial explicit threshold"
        )
    return rule


def _validate_expression(
    component: ExpressionComponent, profile: EncodingProfile
) -> OperatorRule:
    rules = {item.operator: item for item in profile.operator_rules}
    rule = rules.get(component.operator)
    if rule is None:
        raise TheoryEncodingError(
            f"Expression {component.id!r} has no operator rule for {component.operator.qualified_name}"
        )
    if len(component.operands) < rule.minimum_operands:
        raise TheoryEncodingError(
            f"Expression {component.id!r} requires at least {rule.minimum_operands} operands"
        )
    unexpected = [
        link.role.qualified_name
        for link in component.operands
        if link.role not in rule.allowed_operand_roles
    ]
    if unexpected:
        raise TheoryEncodingError(
            f"Expression {component.id!r} has unsupported operand roles: {unexpected}"
        )
    if not rule.commutative:
        orders = [operand.order for operand in component.operands]
        if any(order is None for order in orders) or sorted(
            order for order in orders if order is not None
        ) != list(range(1, len(component.operands) + 1)):
            raise TheoryEncodingError(
                f"Noncommutative expression {component.id!r} requires consecutive operand order"
            )
    return rule


def _validate_qualifier(
    component: QualifierComponent,
    by_id: dict[str, TheoryComponent],
    profile: EncodingProfile,
) -> None:
    rules = {item.qualifier_kind: item for item in profile.qualifier_rules}
    rule = rules.get(component.qualifier_kind)
    if rule is None:
        raise TheoryEncodingError(
            f"Qualifier {component.id!r} has no rule for {component.qualifier_kind.qualified_name}"
        )
    if component.effect not in rule.allowed_effects:
        raise TheoryEncodingError(
            f"Qualifier {component.id!r} effect {component.effect.qualified_name} is not allowed"
        )
    target_type = _component_type(by_id[component.target_ref])
    if target_type not in rule.allowed_target_types:
        raise TheoryEncodingError(
            f"Qualifier {component.id!r} cannot target {target_type} components"
        )
    for field_name, requirement in (
        ("source_ref", rule.source),
        ("condition_ref", rule.condition),
    ):
        present = getattr(component, field_name) is not None
        if requirement == "required" and not present:
            raise TheoryEncodingError(
                f"Qualifier {component.id!r} requires {field_name}"
            )
        if requirement == "forbidden" and present:
            raise TheoryEncodingError(
                f"Qualifier {component.id!r} forbids {field_name}"
            )


def normalize_proposition(
    proposition: Proposition, profile: EncodingProfile
) -> NormalizedProposition:
    """Validate and fingerprint one proposition without using prose or labels."""

    _require_no_unresolved_terms(proposition, profile)
    by_id = {component.id: component for component in proposition.components}
    memo: dict[str, dict[str, object]] = {}

    def normalize(component_id: str) -> dict[str, object]:
        if component_id in memo:
            return memo[component_id]
        component = by_id[component_id]
        if isinstance(component, ReferenceComponent):
            result: dict[str, object] = {
                "type": "reference",
                "referent_kind": component.referent_kind,
                "referent": component.referent_ref,
            }
        elif isinstance(component, RelationComponent):
            signature = _validate_relation(component, by_id, profile)
            role_rank = {
                role: index
                for index, role in enumerate(
                    [*signature.required_roles, *signature.optional_roles]
                )
            }
            participant_rows = [
                (
                    link.order if link.order is not None else 10_000,
                    role_rank[link.role],
                    {
                        "role": link.role.qualified_name,
                        "value": normalize(link.component_ref),
                    },
                )
                for link in component.participants
            ]
            participant_rows.sort(
                key=lambda item: (item[0], item[1], _canonical_json(item[2]["value"]))
            )
            participants = [item[2] for item in participant_rows]
            result = {
                "type": "relation",
                "predicate": _term(component.predicate),
                "family": _term(component.relation_family),
                "temporal_form": _term(component.temporal_form),
                "polarity": _term(component.polarity),
                "modality": _term(component.modality),
                "participants": participants,
            }
        elif isinstance(component, CollectionComponent):
            _validate_collection(component, profile)
            members = [
                {
                    "role": link.role.qualified_name,
                    "value": normalize(link.component_ref),
                }
                for link in component.members
            ]
            if not component.ordered:
                members.sort(key=_canonical_json)
            result = {
                "type": "collection",
                "kind": _term(component.collection_kind),
                "force": _term(component.semantic_force),
                "ordered": component.ordered,
                "minimum_satisfied": component.minimum_satisfied,
                "members": members,
            }
        elif isinstance(component, ExpressionComponent):
            rule = _validate_expression(component, profile)
            operand_rows = [
                (
                    link.order if link.order is not None else 10_000,
                    {
                        "role": link.role.qualified_name,
                        "value": normalize(link.component_ref),
                    },
                )
                for link in component.operands
            ]
            operands = [
                {
                    "role": item[1]["role"],
                    "value": item[1]["value"],
                }
                for item in operand_rows
            ]
            if rule.commutative:
                operands.sort(key=_canonical_json)
            else:
                operands = [
                    item[1] for item in sorted(operand_rows, key=lambda item: item[0])
                ]
            result = {
                "type": "expression",
                "operator": _term(component.operator),
                "operands": operands,
                "result": normalize(component.result_ref),
                "formalism_ref": component.formalism_ref,
            }
        elif isinstance(component, QualifierComponent):
            _validate_qualifier(component, by_id, profile)
            result = {
                "type": "qualifier",
                "kind": _term(component.qualifier_kind),
                "effect": _term(component.effect),
                "target": normalize(component.target_ref),
                "source": normalize(component.source_ref)
                if component.source_ref
                else None,
                "condition": (
                    normalize(component.condition_ref)
                    if component.condition_ref
                    else None
                ),
            }
        else:  # pragma: no cover - discriminated union is exhaustive
            raise AssertionError(f"Unsupported component: {type(component).__name__}")
        memo[component_id] = result
        return result

    semantic_tree = {
        "epistemic_status": proposition.epistemic_status.qualified_name,
        "scope_refs": sorted(proposition.scope_refs),
        "root": normalize(proposition.root_component_ref),
    }
    return NormalizedProposition(
        proposition_id=proposition.id,
        semantic_tree=semantic_tree,
        semantic_sha256=_sha256(semantic_tree),
    )


def normalize_theory_version(
    version: TheoryVersion, profile: EncodingProfile
) -> NormalizedTheoryVersion:
    propositions = [
        normalize_proposition(item, profile) for item in version.propositions
    ]
    version_semantics = sorted(
        (item.semantic_tree for item in propositions), key=_canonical_json
    )
    return NormalizedTheoryVersion(
        theory_version_id=version.id,
        propositions=propositions,
        semantic_sha256=_sha256(version_semantics),
    )
