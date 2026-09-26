# Neutral Theory Encoding Guide

**Status:** Disposable evaluation guide. This is not an adopted ontology or a
replacement for reviewed theory prose.

## Purpose

Encode the material meaning of a reviewed theory statement into five structural
constructors—`Reference`, `Relation`, `Collection`, `Qualifier`, and
`Expression`—plus an explicit semantic vocabulary. The constructors alone do
not determine meaning. The model-facing `core` probe therefore enforces a
machine-readable registry of predicate roles and cardinality, participant node
types, relation families, temporal forms, collection force, qualifier targets,
and non-distributive defaults. The prose remains authoritative. The encoding
succeeds only when another reader can recover the same material distinctions
without silently strengthening or weakening the claim.

## Decision procedure

1. Split the statement into independently meaningful assertions, boundaries,
   and formal operations. Create one proposition per assertion that could be
   supported, challenged, revised, or scoped independently.
2. Identify stable concepts before assigning proposition-relative roles. A
   concept may be a condition in one proposition and an outcome in another.
   Reuse supplied concept identities exactly. Add a concept only when a
   separate meaning-bearing concept is explicit in the source and absent from
   the supplied inventory; never rename, merge, or split a supplied concept.
3. Choose the root component from the statement's principal assertion:
   relation, collection, expression, qualifier, or reference. Do not force a
   relation root.
   Every component in that proposition must belong to the same connected
   component graph as the root when link direction is ignored. An inbound
   qualifier therefore remains connected to the relation it targets, while an
   unused reference or detached subgraph is invalid.
4. Represent every meaning-bearing participant with a stable reference. Put
   roles on links, not on concepts. Use role names that state the participant's
   function in this exact component.
5. Reify a relation whenever another relation or qualifier targets it, it plays
   a mechanism or process role, or flattening it would create a direct effect
   the prose does not claim.
6. Add scope, exception, moderation, insufficiency, or boundary meaning as a
   qualifier targeting the exact affected component. Do not leave a material
   boundary only in a label.
7. Use an expression only when the source states a formal operation such as
   multiplication, summation, comparison, or another declared operator.
8. Finish with a loss check: every material meaning unit must be represented or
   the encoding must be rejected. Labels may clarify structure but may not
   repair missing structure.
9. A proposition reference must declare whether it denotes the claim, the
   process asserted by the claim, or the asserted configuration. It must resolve
   within the same immutable theory version. Never use a claim reference as if
   it were automatically the process the claim describes.

## Relation discipline

- `constitutes` or `defines` states what something is or consists of. It is not
  a causal arrow.
- `causes` requires an explicitly causal source claim. Temporal order,
  association, enablement, interpretation, and constitution do not imply it.
- `enables` means makes possible; it does not mean increases probability unless
  the source says so.
- `influences` or `contributes_to` preserves a directional source claim without
  inventing necessity, sufficiency, mediation, or causal identification.
- A process named between a condition and response is a component in its own
  right when the source makes it explanatory. Do not collapse it into a direct
  condition-to-response edge.
- Namespace predicate and role terms. Deterministic code builds the vocabulary
  inventory from those terms. The same predicate must use materially
  consistent role meanings throughout one theory version.

Use the following canonical predicate and role signatures when they fit. Do
not invent a synonym or alternate namespace for an available term. Encode
these canonical terms in the `core` namespace. The model-facing probe enforces
their role cardinality, participant kinds, compatible relation families and
temporal forms, and a default prohibition on distribution over collection
members. A domain-specific predicate is allowed in the generic research IR only
when none of these preserves the source meaning; it is outside the bounded
`core` compiler probe until separately registered.

| Predicate | Required roles | Meaning |
| --- | --- | --- |
| `constitutes` | `constituent`, `constituted` | The first is part of what the second consists of. |
| `defines` | `definiens`, `defined` | The first supplies the stated definition of the second. |
| `causes` | `cause`, `effect` | The source explicitly makes a causal claim. |
| `influences` | `source`, `target` | The source states directional influence without stronger force. |
| `contributes_to` | `contributor`, `outcome` | One participant helps produce or shape another without sufficiency. |
| `enables` | `enabler`, `enabled` | The first makes the second possible. |
| `characterizes` | `subject`, `property` | The property descriptively characterizes the subject. |
| `occurs_in` | `process`, `episode` | With negative polarity, the process explicitly does not occur in the scoped episode. |
| `interacts_with` | repeated `participant` roles | The participants dynamically interact without an imposed order. |
| `precedes` | `earlier`, `later` | The source asserts temporal order only. |
| `feeds_back_to` | `later_process`, `earlier_process` | A later process changes a prior or recurring process. |
| `promotes` | `influence`, `process` | The first promotes the second. |
| `inhibits` | `influence`, `process` | The first inhibits the second. |

Canonical relation families are `constitutive`, `definitional`, `causal`,
`directional`, `functional`, `descriptive`, `temporal`, and `feedback`.
Canonical temporal forms are `atemporal`, `ordered`, `transition`, `cycle`, and
`feedback`. Canonical modalities are `possible`, `typical`, `necessary`,
`sufficient`, `obligatory`, and `prohibited`; omit modality when none is stated.

## Collection discipline

Choose collection force from source meaning, not visual convenience:

| Meaning | Encoding |
| --- | --- |
| Attributes jointly describe a phenomenon, without truth conditions | descriptive bundle; no minimum satisfied |
| Several positive or negative states are all asserted of the same scoped occurrence, without claiming sufficiency | assertoric conjunction; minimum equals member count |
| Members occur in an asserted order | sequence; ordered links; at least two members for movement |
| A path returns to an earlier state | cycle; ordered links |
| One or more alternatives may occur | inclusive alternative; minimum one |
| All members are explicitly jointly required | conjunction; minimum equals member count |
| Alternative configurations are each sufficient | alternative sufficient configurations; retain each configuration separately |
| Types are broader/narrower kinds | taxonomy; do not translate into temporal or causal order |

Canonical collection kinds are `descriptive_bundle`, `sequence`, `cycle`,
`inclusive_alternative`, `conjunction`, and `taxonomy`. Canonical semantic
forces are `descriptive_only`, `ordered_only`, `feedback_loop`,
`inclusive_one_or_more`, `assertoric_all`, `jointly_required`, and
`type_structure`.

A set-level relation does not distribute to every member pair unless the source
explicitly warrants that inference. A descriptive bundle is not a conjunction,
and an ordered list is not automatically an inevitable stage model.

## Negation and shared occurrence

- Encode scoped non-occurrence with negative `core:occurs_in` over explicit
  `process` and `episode` roles; do not replace “learning does not occur” with
  an untyped concept named `absence_of_learning` or a negative property.
- When prose asserts “surface compliance without learning,” represent a shared
  episode or pathway occurrence, a positive characterization by surface
  compliance, and negative `occurs_in` for learning in that episode. Group those two
  relations with `conjunction` plus `assertoric_all`.
- An assertoric conjunction states that all members apply in the declared
  occurrence. It does not state that the members are necessary or jointly
  sufficient for another outcome.

## Qualifier discipline

The bounded `core` profile registers context, scope, exception, moderator,
insufficiency, boundary, and pathway-status qualifiers. Each registered kind
has permitted effects and target component types; qualifiers requiring a source
must supply one. A qualifier cannot repair an otherwise semantically invalid
relation or collection.

## Scope, time, and modality

- Preserve actor, unit, level, population, setting, and period when they limit
  the claim.
- Distinguish an event, state, process, relation instance, proposition, and
  configuration through stable referents and role placement.
- Encode possible, typical, necessary, sufficient, obligatory, or prohibited
  force only when the source states it.
- For movement, identify at least an origin and destination. Represent optional
  stages, branches, recurrence, and non-progression explicitly when material.
- Cross-level claims must retain each level; never move an organizational claim
  to individuals or vice versa merely to obtain one graph.

## Refusal rules

Reject or mark the encoding unresolved when:

- a material distinction survives only in free-text labels;
- a predicate has no stable meaning or role interpretation;
- a constitutive, interpretive, or associational statement would become causal;
- grouping force, temporal order, scope, polarity, or modality is unknown but
  required to preserve the claim;
- a rich category is being treated as an operational quantitative variable; or
- faithful representation requires an undeclared sixth primitive component.

The encoder must not add facts, mechanisms, causal force, formal operations, or
scope that are absent from the authoritative source.
