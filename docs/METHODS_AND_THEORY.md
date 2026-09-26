# Methods and Theory

**Status:** Canonical methodological and theory-representation boundary
**Updated:** 2026-09-06

## Purpose

Super Qualitative Analysis supports several analytical modes without treating
them as interchangeable. This document defines how qualitative coding,
grounded theory, theory representation, theory appraisal, process tracing, and
candidate quantitative models fit together.

Reviewed research questions, corpus boundaries, analytic configuration, and
researcher decisions govern an analysis. Method labels must correspond to
actual analytic operations, not merely different prompts or report headings.

## Common evidence substrate

Every mode begins with a shared substrate:

- immutable document and source-unit identity;
- exact source locations and hashes;
- full-context passages;
- typed analytic objects and derivation links;
- declared corpus and case boundaries;
- a configured research goal and intended use;
- model, prompt, and thinking configuration where relevant;
- researcher review and revision state.

Language models make semantic judgments. Deterministic software validates
structure, preserves identity and lineage, performs accounting, and renders
views. Counts orient the researcher but do not substitute for interpretation.

## Qualitative coding

### Open coding

Open coding develops concepts from the source material. It can supply the
initial incidents and concepts for grounded-theory development, but open coding
alone is not grounded theory.

### Closed coding

Closed coding applies a predefined codebook or theory-informed framework. It is
appropriate for deductive qualitative analysis, operationalization checks, and
some forms of theory testing. A closed codebook does not by itself validate the
theory from which it was derived.

### Mixed or hybrid coding

Hybrid analysis begins with a declared framework while permitting new concepts,
properties, exceptions, and relationships to emerge. The system must preserve
which objects came from the prior frame and which arose from the corpus.

### Qualitative content analysis and thematic analysis

These modes can describe meanings, prevalence within the examined corpus,
cross-case variation, and relationships among concepts. Quantifiers such as
“common” or “rare” require an explicit corpus basis. Code frequency is not
automatically theoretical importance, participant prevalence, or causal
strength.

For CLI project runs, an explicit `--verify-synthesis-entailment` option can
check each generated synthesis finding and cross-cutting pattern against only
its selected exact source applications before promoting the synthesis. It
requires a separate verifier model, a justification, a per-call budget, and an
output-token cap. The verifier classifies; it cannot rewrite a claim or switch
to other evidence. A complete verdict with partial, unsupported, ambiguous,
or non-atomic clauses can trigger one generator correction using the exact
selected passages and the verifier's reasons. A second independent check must
support every replacement clause and its selected evidence before promotion.
Missing or malformed verdicts, an invalid replacement, or a second rejection
fail the stage. The option is disabled by default. The generator correction
and both independent checks use the same trace ID with distinct tasks; they
consume the run's admitted budget.
Passing this gate is a bounded source-support check, not proof of research
validity or a substitute for review of the full corpus and claim limits.

## Grounded-theory development

Grounded theory develops an explanatory account through iterative comparison,
not simply through a hierarchy of themes. The implemented fixed-corpus mode
uses:

1. source incidents;
2. constant comparison among incidents, codes, cases, and categories;
3. categories with definitions, properties, dimensions, and variation;
4. theoretical memos recording emerging explanations and doubts;
5. an integrating core process or explanatory account;
6. scoped propositions relating conditions, actions, mechanisms, strategies,
   and consequences;
7. negative or deviant cases;
8. revision events;
9. category-adequacy and next-data questions.

### Appraising the candidate theory

The system makes the following questions operational through inspectable
evidence and explicit researcher judgment:

- **Fit:** Which incidents and cases instantiate, qualify, challenge, or fail
  to address each proposition or component?
- **Explanatory contribution:** Does the account specify a process,
  relationship, condition, or mechanism rather than merely list topics?
- **Variation:** What case configurations, boundaries, and negative cases alter
  the account?
- **Adequacy:** Are categories, properties, and relationships developed enough
  for the fixed corpus, and what important gaps remain?
- **Modifiability:** Can propositions be retained, narrowed, split, merged,
  replaced, suspended, or branched without erasing their prior evidence?

Fixed-corpus adequacy is not theoretical saturation. True theoretical sampling
requires collecting or selecting new data in response to the emerging theory.

## Neutral theory candidate

The current experimental representation is a **loss-aware inspection model**.
Reviewed proposition prose remains authoritative. The structured form exposes
material distinctions, supports validation and navigation, and enables
controlled method projections; it does not claim complete formal semantics.

### Structural constructors

The candidate uses five recursive constructors:

1. **Reference** — a versioned reference to a concept, entity, state, event,
   process, relation, proposition, or configuration.
2. **Relation** — a reified, typed, role-labeled n-ary relation.
3. **Collection** — a controlled grouping such as a descriptive bundle,
   assertoric conjunction, possibility set, alternative configurations, or
   ordered sequence.
4. **Qualifier** — a condition, exception, moderator, scope restriction,
   insufficiency boundary, polarity, or temporal qualification attached to an
   exact component.
5. **Semantic term** — a namespaced term whose executable registry supplies its
   normative meaning and constraints.

These are structural constructors plus an explicit semantic vocabulary—not a
universal ontology in five object types.

### Required semantic controls

The executable vocabulary constrains:

- relation type;
- required and optional roles;
- allowed participant kinds and cardinalities;
- temporal form;
- configurational force;
- modality and polarity;
- scope and analytical level;
- distributive versus set-level meaning;
- qualifier targets;
- whether a proposition reference denotes a claim, asserted process, or
  asserted configuration;
- transformations that must be refused.

Unknown predicates, roles, qualifier kinds, or collection forces fail closed
within a bounded adapter. The compiler must not invent semantic choices absent
from its input representation.

### Theory objects and layers

The architecture keeps these layers distinct:

- **Domain concepts:** substantive categories, properties, entities, and
  definitions.
- **Theory version:** a named, scoped, immutable candidate explanation.
- **Propositions:** reviewed statements with recursive semantic components.
- **Evidence assessments:** component-targeted judgments about how a source
  item bears on the proposition.
- **Revision lineage:** retained, narrowed, split, merged, replaced, suspended,
  or alternative theory versions and components.
- **Method profile:** rules governing legitimate claims, appraisal, and
  projection for a named method.
- **Derived views:** prose summaries, proposition cards, reified graphs,
  evidence tables, and candidate downstream designs.

The graph is a derived inspection view. It should display proposition nodes or
hyperedges with role-labeled participants, not collapse a proposition into a
generic arrow or force every category into one connected component.

## Evidence assessments

Evidence assessment separates:

- whether an item was retrieved;
- whether it addresses the target;
- whether it supports, qualifies, challenges, contradicts, or is unresolved;
- which proposition version and exact component it targets;
- its analytic function, such as category construction, illustration,
  boundary, negative case, or rival discrimination;
- assessor identity, rationale, confidence, and development phase.

A passage can support one clause and qualify or challenge another. “Not
retrieved” is not “other reviewed,” and “no contradiction found” is not proof
that none exists. Candidate-pool provenance remains visible.

## From qualitative theory to theory testing

Theory testing is not one method and SEM is not the inevitable endpoint. The
system should first classify the proposition and choose a method that preserves
its meaning.

### Method-selection questions

1. Is the claim constitutive, interpretive, associational, causal,
   configurational, temporal, processual, normative, or mixed?
2. What is the unit, level, population, setting, and time scope?
3. What observations would support, qualify, or discriminate the claim from a
   rival?
4. Does the claim concern within-case sequence, cross-case variation,
   configurations, a network, or variables?
5. What new evidence and assumptions would the proposed test introduce?
6. What meaning would be lost in the projection?

### Process tracing

Process tracing is appropriate when the question concerns a bounded outcome,
temporal sequence, mechanism, rival explanation, and diagnostic observations
within a case. QC can supply candidate propositions, evidence, alternatives,
scope, and gaps. The process-tracing engine owns likelihood appraisal and
comparative support.

**Independence condition (owner decision, 2026-09-25).** A process-tracing test
of a QC-developed theory must draw on case evidence that the theory was not
built from: decision records, timelines, correspondence, or other contemporaneous
material for the one case under test. Testing a theory against the same
interviews that produced it is circular and is not a test. The six
method-selection questions above are the gate, answered by a person for a named
case; there is no automatic theory-to-test pipeline step, and none will be
built. The Open Science / P5 example illustrates the boundary: the interviews
motivate a process-tracing design but do not complete it, because the case's
own decision record was not available. Recorded alongside portfolio decision
0017 (two tools, one gated handoff).

### Configurational and comparative methods

Conjunctural conditions, equifinality, thresholds, typologies, and categorical
strategies may be better served by configurational analysis, comparative case
analysis, sequence analysis, event-history methods, or discrete-choice models
than by SEM.

### Quantitative and SEM projection

A qualitative proposition may motivate a quantitative research design only
after separate decisions about:

- semantic compatibility with variable-oriented modeling;
- construct definition, unit, level, and aggregation loss;
- reflective, formative, composite, observed, categorical, event, duration,
  contextual, or network operationalization;
- indicators and measurement validity;
- sampling, timing, nesting, and missingness;
- structural alternatives and equivalent models;
- identification, estimability, and statistical power;
- descriptive, associational, predictive, or causal inferential warrant.

Qualitative code or quotation counts are not automatically validated indicators
or observations. A fitted SEM is a later study, not a transformation of the
interview corpus.

### Projection verdicts

A method projection should produce a reasoned verdict identifying introduced
assumptions, lost meaning, required new data, alternatives, and refusal reasons.

**Implemented today: one verdict.** `GroundedTheoryQuantitativeFollowUp.verdict`
is typed `Literal["conceptual_follow_up_only"]`
(`qc_clean/core/grounded_theory_development.py:667,1296`), so that is the only
value the system can currently emit.

The remaining verdicts below are the intended design space, **not implemented**.
None of them appears anywhere in the code, tests, or fixtures, and the current
type makes them un-emittable. Widening the `Literal` is a prerequisite for any
of them:

- `process_tracing_candidate`;
- `configurational_analysis_preferred`;
- `quantitative_projection_non_sem`;
- `sem_concept_ready`;
- `sem_measurement_ready`;
- `sem_estimation_ready`;
- `non_quantitative_projection_recommended`.

The implemented P5 example compares two authentic testing directions. A
within-case process-tracing design targets the proposed burden/risk →
deliberation → disclosure-strategy pathway. A longitudinal multilevel design
targets patterned project-level differences and could support mediation or SEM
only after measurement development. The system recommends process tracing
first because P5's distinctive contribution is its decision process; the
existing interviews motivate both designs but complete neither test.

## Current adoption boundary

Adopted in QC:

- source-bound qualitative objects and evidence step-down;
- the Open Science fixed-corpus grounded-theory workflow and public theory view;
- component-aware theory appraisal and revision for that fixture;
- the bounded Entman source-binding and deductive-coding examples.
- the QC-to-PT handoff as a typed, gated export (A4); **not** as an automatic
  pipeline step, and only with independent case evidence (see Process tracing).

Still experimental:

- the neutral cross-project carrier;
- generic source-to-theory compilation;
- cross-project schema adoption;
- generalized method projection;
- executable quantitative model generation.

Numbered evaluation artifacts such as `v11` or the paused `v12` are protocol
versions, not architecture versions. A shared architecture version must use a
separate semantic identifier such as `neutral-theory-contract/0.1.0-candidate`.

## Worked examples and evidence

- [Grounded Theory to Candidate SEM Worked Walkthrough](THEORY_TO_SEM_WORKED_WALKTHROUGH.md)
- [Theory Representation Integration Decision Brief](THEORY_REPRESENTATION_INTEGRATION_DECISION_BRIEF.md)
- [Evidence-Steppable Grounded Theory](GROUNDED_THEORY_EXTENSION.md)
- [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md)

These documents provide detail and historical reasoning. They do not override
this document's current methodological and adoption boundary.
