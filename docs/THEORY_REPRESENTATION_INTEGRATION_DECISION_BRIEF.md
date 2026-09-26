# Theory-Representation Integration Decision Brief

**Status:** completed architectural comparison plus approved bounded Entman seam;
the neutral contract remains an unadopted candidate.
**Date:** 2026-08-06
**QC baseline:** `main@ab85152071c3a00800c53833e1c4efbf5f792a79`
**Decision boundary:** This work does not adopt a schema, migrate QC data,
merge repositories, generalize source custody, or resume the paused held-out
evaluation.

## Decision

Use a layered architecture rather than merge the existing models:

```text
academic source
  -> Theory Forge source-bound claim export + extraction record
  -> neutral semantic theory contract
  -> QC evidence, interpretation, revision, and researcher-workflow overlay
  -> QC prose, proposition cards, and reified n-ary graph views
```

Theory Forge extracts and operationalizes a published theory and owns its
source-bound claim exports. The neutral contract carries reviewed semantic
structure without absorbing restricted source bytes. QC evaluates and develops
that theory against qualitative evidence. Data Contracts supplies generic
boundary infrastructure only.

## Verified artifact inventory

| Surface | Verified artifact | Real version and status |
| --- | --- | --- |
| QC neutral candidate | `qc_clean/core/theory_model_prototype.py` | Experimental five-constructor carrier; no adopted schema version. |
| QC extraction seam | `qc_clean/core/theory_extraction_ir.py` | Experimental IR and deterministic compiler probe; not a general extractor claim. |
| QC grounded-theory package | `qc_clean/core/grounded_theory_development.py` | QC-specific development/read schemas support versions 1–3. The fixture-bound theory model/view is version 1. |
| QC numbered theory artifacts | `docs/benchmarks/neutral_theory_*` | Evaluation/protocol iterations, not architecture versions. The held-out v12 design is paused. |
| Theory Forge operational schema | `theory-forge@0fbb9df:src/theory_forge/schemas/meta_schema_v14.json` | Real current operational schema, version 14.0. |
| Theory Forge reliability extension | `theory-forge@0fbb9df:src/theory_forge/schemas/meta_schema_v15.json` | Real version 15.0 schema; adds typed algorithm/reliability fields. Current extraction/CLI authority still names v14. |
| Theory Forge source-bound seam | `theory-forge@0fbb9df:docs/fixtures/f1/theory_operationalization_v1.json` | Strict Entman operationalization export with exact claim-window hashes. It is not a generic extraction IR and does not make restricted passage bytes portable. |
| Theory Forge v16 | Full reachable remote history and branch tips inspected | No v16 schema or extractor artifact exists. |
| SB Ontologies local schema | `sb_ontologies/meta_schema_8.json` | Real v8.0 local schema. `meta_schema_7.json` is empty. |
| SB v10/v13 names | `origin/trip-backup-20260224_145348` extractor files | Extractor labels only; the local v13 schema referenced by those scripts is absent. No SB v14–v16 artifact exists. |
| OBMS | Hale et al. 2020 and its theory database | External prior art: expert-reviewed construct–relationship–construct triples, not the shared contract. |
| Data Contracts | `data-contracts@d845be0` | Package 0.1.0 generic boundary infrastructure, not a theory schema. |

### Important repository distinction

`sb_ontologies` and the Project Meta-registered `theory-forge` repository are
distinct. Do not treat SB v8 and Theory Forge v14/v15 as one uninterrupted
schema lineage. QC's earlier bakeoff statement that v14/v15 could not be found
was accurate for the SB checkout it inspected, but incomplete once the current
separate Theory Forge repository is considered.

Theory Forge is present on GitHub at `BrianMills2718/theory-forge`; remote
`main` currently resolves to the inspected commit `0fbb9df4`. Project Meta's
configured local path `/home/brian/projects/theory-forge` is presently absent,
and its recorded canonical backup branch is no longer advertised by the
remote. That routing drift does not block read-only use of an exact pinned
export. It must be reconciled before any Theory Forge repository mutation.

## Field crosswalk

| Field | QC candidate / overlay | Theory Forge v14/v15 | SB v8 | OBMS | Recommended layer |
| --- | --- | --- | --- | --- | --- |
| Constructs | `Concept` plus QC categories | entities and properties | ontology terms/entities | constructs | neutral contract |
| Propositions | first-class, authoritative wording | natural-language mechanisms | axioms/rules/connections | implicit triples | neutral contract |
| Relations | reified and potentially n-ary | binary source/target relations | connections with domain/range | typed binary triples | neutral contract |
| Roles | explicit participant roles | source/target and entity lists | domain/range | source/relation/target | neutral contract |
| Collections | explicit order and semantic force | arrays and pipeline order | process/component grouping | limited formula grouping | neutral contract |
| Qualifiers | exact targeted component | mostly prose/uncertainty | modifiers | diagram conventions | neutral contract |
| Expressions | first-class expression component | formulas, algorithms, LaTex | notation and rules | formulas in some theories | neutral contract; execution profile elsewhere |
| Provenance | refs in core; detailed QC anchors | citation; F1 export has exact window identities and hashes but nonportable source bytes | citation/examples | theory sources/expert review | Theory Forge bindings; neutral refs; caller-supplied source resolution |
| Evidence | candidate pools, stances, challenge search | validation/running evidence | examples | author/expert feedback | QC overlay |
| Revisions | theory versions plus analytic revisions | instance version only | extends/overrides | revision history | immutable neutral versions; QC workflow |
| Validation | component/reference/graph checks | JSON Schema, compile checks | JSON Schema | expert review | each layer validates its own concerns |
| Projections | graphs and quantitative follow-up | codegen/runtime | reasoning-engine dispatch | diagrams/database | derived adapters and views |

## Conflicts versus separate layers

### Genuine conflicts

- A binary triple or source/target relation cannot be the only canonical form:
  it loses n-ary roles, scoped qualifiers, and relations about relations.
- Global `model_type` or `representation.primary` cannot define an entire
  theory that includes a graph, sequence, configuration, and formula.
- Open property bags and arbitrary predicates conflict with the fail-closed
  semantic signatures needed by a neutral contract.
- QC's Open Science grounded-theory fixture is method-specific and
  fixture-bound; it cannot be promoted wholesale into a general theory model.

### Separate layers, not conflicts

- Theory Forge extraction uncertainty and source-bound claim windows are
  producer records. They travel beside the neutral payload, not inside its
  semantic component graph.
- QC incidents, codes, memos, evidence assessments, and revision decisions are
  qualitative-analysis records.
- Algorithms, operations, and generated code are execution projections.
- SEM readiness is a downstream method-design assessment.
- Graphs are derived inspection views, not canonical semantic structure.
- Data Contracts owns transport/compatibility mechanics, not domain meaning.

## Ownership boundaries

| Owner | Owns | Does not own |
| --- | --- | --- |
| Theory Forge | paper ingestion, source spans, extraction records, terminology, candidate theory semantics, source-bound claim exports, extraction uncertainty, operationalization, executable profiles | QC adjudication, accepted qualitative evidence, researcher workflow |
| Neutral theory contract | theory/version identity, concepts, propositions, typed roles, `Reference`, `Relation`, `Collection`, `Qualifier`, and `Expression` | extraction process, method-specific evidence, codegen/runtime |
| QC | codes/categories, incidents, comparisons, evidence assessments, negative cases, memos, alternatives, revisions, method profiles, human review, theory views | generic semantic transport or Theory Forge's code compiler |
| Data Contracts | generic envelopes, compatibility, registration, schema/version identity, boundary validation | theory-domain classes or project-specific adapters |
| Adapters and views | The first QC-side seam consumes one pinned Theory Forge export; after the contract is proven and Theory Forge routing is repaired, Theory Forge owns its outbound adapter and QC owns its inbound overlay/view plus researcher-facing graph | a hidden second canonical semantic model |

Do not reuse `data_contracts.composition.SemanticContract` as this theory
contract; its composition meaning is unrelated and the name would confuse two
different domains.

## Recommended candidate design

The neutral contract should preserve a reviewed proposition without claiming
that its structure is a complete formal logic:

```text
TheoryVersion
  concepts[]
  propositions[]
    authoritative_statement
    root_component
    scope and provenance refs
    components[] = Reference | Relation | Collection | Qualifier | Expression
```

Use a small, fail-closed vocabulary registry for the first slice: each
predicate declares roles, allowed referent kinds, cardinality, permitted
collection/qualifier behavior, and refusal conditions. QC's source evidence,
interpretive stance, and revision history attach as an overlay rather than
being embedded in the neutral core.

The graph is a derived reified n-ary view. It should show proposition nodes and
role-labeled links, while the authoritative wording remains visible in the
inspector. Administrative containment must not be presented as substantive
theoretical connectedness.

### Source-binding and passage-resolution rule

The neutral theory payload carries opaque provenance references only. A
companion source-binding envelope retains the producer-owned fields needed to
resolve those references: theory claim ID, source artifact/version identity,
source SHA-256, page identity, normalized character window, normalized-page
hash, extracted-text hash, allowed use, and excluded inferences.

Exact passage text is never copied into the neutral payload. QC may render a
passage only when a caller supplies the exact source bytes through a resolver
that verifies the artifact, page, window, and extracted-text hashes. Without
those bytes, QC must display the source locator and an explicit
`passage_unavailable` state rather than a hand-copied or unverified quotation.

## Versioning rule

Keep these identifiers independent:

- `theory-forge-extraction-ir/0.1.0`
- `neutral-theory-contract/0.1.0-candidate`
- `qc-theory-overlay/1`
- an adapter's explicit source-to-target version pair
- a theory instance/version, such as `framing-theory/1.0.0`
- a descriptive evaluation protocol ID and date

Evaluation labels such as `v12` must never imply a new architecture version.
Likewise, Theory Forge's v14/v15 operational schemas do not automatically
version the neutral contract.

## Approved bounded implementation slice

Use Theory Forge's existing Entman (1993) Framing Theory source-bound
operationalization export as a seam test, not a new evaluation or a new generic
Theory Forge IR:

1. Pin
   `docs/fixtures/f1/theory_operationalization_v1.json` at Theory Forge commit
   `0fbb9df4`.
2. Consume exactly two existing source-bound bindings:
   `entman-definition-selection-salience` and
   `entman-four-functions-and-optional-presence`.
3. In QC, deterministically adapt those bindings into the isolated neutral
   candidate plus a separate typed source-binding envelope.
4. Render proposition wording, participant roles, and the reified graph. Resolve
   the exact source passage only from separately supplied bytes that satisfy all
   recorded hashes; otherwise render `passage_unavailable` with the locator.

Pass only if source identity survives, the framing definition is not
causalized, an optional set of framing functions is not converted into a
necessary set, and QC can explain the proposition and its source without
project-specific fields or restricted passage text leaking into the neutral
payload. Focused tests must also reject a missing binding, altered source hash,
altered window/hash, and an attempt to satisfy both semantic requirements from
only one of the two claims.

This slice deliberately uses existing source-bound material and requires no
model call, data migration, held-out evaluation, schema adoption, or Theory
Forge mutation. The generic Theory Forge extraction IR and producer-side
neutral adapter remain later work, conditional on this seam proving useful.

### Implementation checkpoint

The approved slice is implemented without routing through the fixture-bound
`GroundedTheoryTheoryModelRead`:

- `qc_clean/core/theory_entman_seam.py` owns the exact adapter, separate typed
  source-binding envelope, default `passage_unavailable` projection, bounded
  hash-verifying passage resolver, and neutral graph projection.
- `qc_clean/core/fixtures/entman_theory_operationalization_v1.json` is the
  exact-byte Theory Forge artifact pinned above; its SHA-256 remains
  `460e4d6de1dedc2cfa5cff7262244a7d7e6b3a046f3b90fe9a6e7d78f00af3d9`.
- `/public/theory/entman` renders the two propositions, participant roles,
  possibility set, source state, and reified graph using QC presentation
  components. `/public/theory/entman/data` exposes the typed machine-readable
  projection.
- The four functions are represented as a `core:possibility_set` with
  `minimum_satisfied=None`. This records no minimum cardinality; it does not
  assert that an identified frame performs no functions.
- Focused tests reject missing bindings, changed source identity/hash/window,
  and attempts to reuse the definition binding for the functions claim. They
  also prove that the definition remains constitutive rather than causal and
  that restricted source fields do not enter the neutral payload.

## Unresolved decisions

1. Whether a proven neutral contract becomes a tiny dedicated package or
   initially remains a clearly isolated candidate module.
2. The minimum semantic-coverage/loss ledger needed beside authoritative prose.
3. The denotation of cross-proposition references: claim, asserted process,
   asserted configuration, or a specific component.
4. The promotion gate from candidate to adopted shared contract.
5. Whether the source-binding envelope should generalize beyond the exact
   Entman fields after the first seam succeeds.

## Sources

- QC candidate: `main@ab85152071c3a00800c53833e1c4efbf5f792a79`.
- Theory Forge GitHub remote `BrianMills2718/theory-forge` inspected at
  `main@0fbb9df4a972b9e1e22e131733b36d59004ddff6`.
- SB Ontologies inspected at `main@ec1aea3f199b4ca19615679c5428c9e603349129`.
- Data Contracts inspected at `master@d845be0c5813ab26e9bf2f1eaf4473a262ac541b`.
- Hale, J. et al. (2020), *An ontology-based modelling system (OBMS) for
  representing behaviour change theories applied to 76 theories*,
  https://pmc.ncbi.nlm.nih.gov/articles/PMC7653641/.
