# Neutral Theory Encoding Decision Guide

**Status:** Disposable v2 evaluation guide. It is not an adopted schema,
ontology, migration contract, or claim that theory interpretation is automatic.

This guide tells an encoder how to turn a bounded scholarly claim into the five
neutral component variants: `Reference`, `Relation`, `Collection`, `Qualifier`,
and `Expression`. The source's authoritative wording remains part of the
proposition. Structure makes its decisive distinctions inspectable; it does not
replace scholarly judgment.

## Fail-loud workflow

1. Divide the source into independently meaningful claims. Keep a tightly
   coupled set together only when separating it would destroy mechanism,
   configuration, or formal composition.
2. Identify stable referents without assigning them permanent participant
   roles. Roles belong on links in the claim where they are used.
3. Select the root relation, collection, qualifier, or expression using the
   rules below. Do not start from a preferred graph shape.
4. Reify nested relations, ordered processes, groups, expressions, and material
   boundaries before adding explanatory labels.
5. Check every predicate against its declared role signature and every
   collection/operator/qualifier against its profile rule.
6. Run deterministic normalization. If a material choice remains unresolved or
   no rule accepts it, stop and report the missing distinction. Never hide it in
   `label`, `notation`, authoritative prose, or a newly invented property.

Labels are descriptive, never operative. The normalizer deliberately does not
read them or the authoritative statement.

## Relation-family precedence

Use the first applicable family in this decision sequence. “Precedence” means
classification discipline, not that one family is stronger than another.

1. **Constitutive:** the claim defines, composes, classifies, or makes something
   count as the phenomenon. Diagnostic: removing the source arrangement changes
   what the target *is*, not merely whether it occurs. Constitution is not
   causation.
2. **Processual:** the claim's decisive meaning is an ordered transition,
   trajectory, feedback process, or state change. Reify the states/transitions;
   a temporal label on a static relation is insufficient.
3. **Causal:** the source explicitly says a condition produces, changes,
   increases, decreases, or prevents an outcome. Temporal order, usefulness,
   possibility, and association alone do not license this family.
4. **Functional enablement:** something makes an activity or outcome possible,
   workable, accessible, or easier without asserting that it produces the
   outcome. Preserve explicit insufficiency boundaries.
5. **Associational:** the source asserts co-variation, linkage, correspondence,
   or patterned co-occurrence without one of the meanings above.

If one relation participates in another, classify each separately. A causal
nested mechanism does not automatically make the root causal; a processual root
does not erase a constitutive participant.

## Grouping force

Lists are not conjunctions by default.

| Source meaning | Collection rule | Cardinality |
| --- | --- | --- |
| Items jointly describe one scope, context, or outcome without a truth rule | `descriptive_bundle` | None; `minimum_satisfied` forbidden |
| One or more members may satisfy the stated alternative | `alternative` / `any_of` | Exactly `1` unless the source states another threshold |
| Every member is explicitly jointly required | `conjunction` / `all_of` | Equal to member count |
| A stated intermediate threshold applies | `threshold` | Explicit value strictly between one and all |
| Members occur in a claimed order | `sequence` | Order required; truth cardinality is separate and normally absent |
| Relations jointly describe one system without distributive inference | `relation_set` | None |

Words such as “including,” commas, bullets, or several examples do not establish
conjunction. Use conjunction only when the source commits to joint necessity or
sufficiency. A descriptive bundle licenses set-level description, not one claim
per member and not a Cartesian product across two bundles.

## Sequence and transition reification

Use an ordered collection only when order is material. A sequence must identify
at least two distinct states or steps and assign consecutive order. When the
source asserts movement, encode transition relations between the relevant
states; do not represent movement using only a process label or an unordered
list. Cycles use an ordered collection of transition relations whose final
transition returns to the starting referent. A theory may describe feedback by
semantic relations even though component-containment cycles remain invalid.

Do not infer inevitable progression. Possible or partial movement needs its
modality and a qualifier blocking an inevitability or sufficiency reading when
the source states that boundary.

## Nested relations and mechanisms

Reify a relation as a participant when the source says that an activity,
decision, comparison, deliberation, or mechanism itself plays a role in a
larger claim. Typical signals include:

- an actor weighs considerations and that deliberation shapes a later choice;
- a transition is strengthened or restrained by a force;
- an expression result becomes an operand in a larger expression; or
- several directed relations jointly state a reciprocal system.

The containing predicate signature must explicitly permit a non-reference
component in that role. Otherwise normalization fails. Do not flatten a
relation-targeted qualifier into an edge to the relation's destination.

## Predicate roles

Every predicate has a declared signature outside the neutral core:

- allowed relation family or families;
- required and optional participant roles;
- roles that may repeat; and
- roles permitted to contain a nested component rather than a reference.

Required roles describe semantic positions, not preferred vocabulary. For a
directed influence relation they normally include `source` and `target`. A
coupling predicate may require an `actor` and repeatable `member` roles. A
constitutive predicate may require `constituting_arrangement`,
`constituted_phenomenon`, and `evaluative_function`. Missing a required role is
material loss and must not be repaired by expanding a participant label.

## Expressions

Use `Expression` whenever an operator changes the meaning: multiplication,
summation, subtraction, ratios, thresholds, logical operators, or a referenced
formal equation. Ordinary influence relations are not substitutes.

Each operator profile declares allowed operand roles, minimum operands, and
whether order is semantically irrelevant. A commutative operator is
canonicalized independent of operand order. A noncommutative operator requires
explicit consecutive operand order. The expression result is a stable
reference or another structured component and may participate in a larger
expression.

Notation is documentary. It cannot supply an operator or operands missing from
the structure.

## Qualifiers and boundaries

Encode a qualifier when scope, exception, moderation, insufficiency,
temporality, or non-causal/non-inevitable interpretation materially changes the
claim. Its rule declares allowed effects, target component types, and whether a
source or condition is required.

Target the structure actually qualified:

- a force acting on a transition targets the transition relation;
- a policy window bounding stream coupling targets the coupling relation;
- “access alone is insufficient” targets the enabling claim or access bundle;
- a scope condition targets the proposition's decisive component, not an
  arbitrary nearby referent.

## Deterministic normalization

`qc_clean/core/theory_encoding_prototype.py` validates the declared profile and
emits a canonical semantic tree and SHA-256 fingerprint. It:

- rejects undeclared predicates, operators, collections, qualifiers, and
  unresolved terms;
- enforces predicate families, required/repeatable roles, and allowed nested
  component roles;
- enforces collection order and cardinality without guessing from labels;
- enforces qualifier target/source/condition rules;
- canonicalizes unordered members and commutative operands; and
- removes component IDs, labels, notation, provenance, and authoritative prose
  from the semantic fingerprint.

It intentionally cannot determine whether an encoder's interpretation of the
source is correct. Source-specific gold rubrics and independent reconstruction
own that judgment. A normalizer pass means “internally explicit and consistent
with the declared encoding profile,” not “scholarly true.”

## Compact worked distinctions

| Bad encoding | Required correction |
| --- | --- |
| `driving forces -> unfreezing` | Qualifier from the force reference targeting the equilibrium-to-unfreezing transition relation. |
| Belief strength and evaluation each positively influence a belief | Multiply expression over the two factors; sum expression over belief contributions. |
| Access attributes encoded as `all_of` because they appear in one list | Descriptive bundle unless the source explicitly requires every attribute. |
| “Movement toward contribution” represented by one process relation | Ordered states/transitions, possible modality, and any non-inevitability boundary. |
| Actor and considerations merged into a long mechanism label | Nested deliberative relation with signature-required actor and considerations roles. |
| Three streams represented by three duplicated collections | Three distinct collections anchored to distinct stream identities, plus n-ary coupling and its temporal window qualifier. |

When none of the corrections fits without inventing a theory-specific field or
opaque escape hatch, the disposable carrier has failed the case.
