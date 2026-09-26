# Worked Design Walkthrough: Grounded Theory to a Candidate SEM

**Status:** Adopted design target — 2026-08-05. The first bounded Open Science
fixture now compiles the accepted artifacts into this typed representation and
renders its semantic and quantitative-projection decisions in the public
report. This does not claim that a general theory compiler, SEM engine,
statistical model, or quantitative dataset exists.

**Canonical example:** The accepted fixed-corpus Open Science analysis over 25
released English interviews.

**Decision recorded:** The product owner approved this complete worked example
as the target for the first implementation slice on 2026-08-05.

## Outcome in one page

The future workflow should transform—not flatten—the accepted qualitative
analysis:

```text
source passages
  -> incidents and constant comparisons
  -> categories, properties, dimensions, and memos
  -> core process and seven effective propositions
  -> method-aware theory representation
  -> human explanation plus one connected graph
  -> proposition-by-proposition quantitative eligibility
  -> candidate SEM research specification or an explicit refusal
```

For this example, the theory remains:

> Openness becomes meaningful through interpretable records, claim-adequate
> and governed disclosure, situated learning, and support aligned with
> researchers' practical and career circumstances. Individualized labour,
> legal and privacy constraints, priority concerns, and publication pressures
> can narrow or delay disclosure, while attributable and audience-appropriate
> access can extend research, education, and public learning.

The quantitative result is **not** a fitted SEM. It is a design assessment:

- several concepts could become candidate quantitative constructs;
- some processual propositions could motivate associational or longitudinal
  hypotheses after explicit semantic transformation;
- the constitutive proposition must not become a causal arrow;
- no validated measures, suitable quantitative observations, identified model,
  or causal design currently exists; and
- the correct current verdict is `conceptual_follow_up_only`.

The representation is a **method-aware theory meta-model**, not an ontology of
all possible theories. It stores one theory instance and the evidence and
decisions that produced it. Domain-ontology alignment and formal logic remain
optional later adapters.

## Scope and non-goals

This walkthrough must show:

- every accepted Open Science proposition, not a toy substitute;
- the original six propositions and the accepted seven-proposition version
  after Proposition 4 was split;
- proposition-relative roles, independent semantic dimensions, scope,
  conditions, exceptions, and
  modality;
- exact evidence targeting and candidate-pool provenance;
- a single connected graph derived from the theory representation;
- separate measurement and structural-model thinking; and
- explicit preservation, transformation, loss, and refusal decisions.

It does not:

- implement a schema, compiler, graph database, ontology service, or SEM
  engine;
- estimate coefficients or model fit;
- treat quotation or code counts as validated measurements;
- claim causal identification, population prevalence, theoretical saturation,
  or methodological validity;
- require every qualitative theory to become variable-oriented; or
- replace grounded-theory, process-tracing, or SEM methodology with one generic
  inference engine.

## Frozen source basis

| Source | Role | SHA-256 or stable identity |
| --- | --- | --- |
| `public_demo_assets/open_science/project_state.json.gz` | Exact documents, segments, source locations, and accepted project state | `a16375a135dc15bffce81c6bc3c2c3fadf1c0ec1a74ea195c2ebfdc71039c40f` |
| `public_demo_assets/open_science/grounded_theory_full_corpus.json` | Full-corpus incidents, comparisons, categories, memos, core process, propositions, appraisal, and adequacy | `538a26465bb91cfe79bb62a2f16b6e0ea8b0017412f8fe1874fef4045ea66e3b` |
| `public_demo_assets/open_science/grounded_theory_theory_view.json` | Seven effective propositions and bounded quantitative follow-up | `63725012c2a184060d55b27e4164b407104d9abd1570fcfe7f04bfacf20628e0` |
| `docs/METHODS_AND_THEORY.md` | Consolidated method boundary, current neutral candidate, evidence appraisal, and qualitative-to-quantitative projection rules | Current repository authority |
| `docs/THEORY_REPRESENTATION_INTEGRATION_DECISION_BRIEF.md` | Cross-project comparison, ownership boundary, and implemented bounded Entman seam | Current supporting decision record |
| Third external review supplied 2026-08-04 | Required claim kind, typed grouping, denotational references, prose authority, multidimensional SEM readiness, and falsification tests | Contributor-supplied review |

The full-corpus theory was generated with `gpt-5.6-terra`, medium reasoning,
under trace `qualitative_coding/plan345/method-review1c/expansion-4`. The
accepted theory view was generated with `gpt-5.6-luna`, medium reasoning, under
trace `qualitative_coding/plan346/open-science-theory-view-v2`. These identities
describe provenance; they do not validate the interpretation.

## Stage 1 — Preserve the grounded-theory analysis

The compiler begins from accepted analytic objects. It must not ask a model to
recreate the theory from raw interviews.

### Existing analytic substrate

The accepted artifact contains:

- 25 interview documents and 630 participant source units in the final
  challenge-search universe;
- eight final incidents and eight constant comparisons;
- eight categories with definitions, properties, dimensions, and explanatory
  roles;
- three decision-bearing theoretical memos;
- one core process;
- eight typed category relationships;
- six original propositions, one of which was split into two independently
  appraised statements;
- eight category-adequacy assessments; and
- five theoretical-sampling questions.

The fixed-corpus judgment is useful provisional adequacy, not theoretical
saturation. Future data may add conditions, properties, relationships, and
exceptions.

### The eight categories

| ID | Category | Function in this theory |
| --- | --- | --- |
| C1 | Traceable, linked, discoverable, and interpretable research record | Defines the record researchers construct. |
| C2 | Terminological and audience boundary work | Explains disciplinary labels and audience-specific presentation. |
| C3 | Conditional and claim-adequate disclosure | Calibrates disclosure to evidence needs and legitimate constraints. |
| C4 | Situated capability and participation pathways | Explains movement from awareness toward practice and contribution. |
| C5 | Supported, equitable, and incentive-aligned accountability | Explains when institutional expectations become practicable. |
| C6 | Labour, governance, priority, credit, and scrutiny negotiation | Explains delay, restriction, or minimum compliance despite endorsement. |
| C7 | Corrective, replicative, and reflexive reviewability | Connects disclosure to inspection, correction, and learning. |
| C8 | Attributed reuse, translation, and collaborative extension | Describes sought research, educational, and public consequences. |

### The core process

**Assembling claim-adequate, interpretable access through supported and
governance-aware practice** integrates seven of the eight categories. It
describes researchers linking and versioning materials, documenting decisions,
calibrating what can be shared, learning through situated support, and either
integrating governance into workflows or deferring it under pressure.

The theory representation must retain this core process as an integrating
explanation. It must not reduce the theory to seven unrelated arrows.

## Stage 2 — Compile a method-aware theory version

### Authority rule

Reviewed proposition prose is authoritative. Structured clauses annotate and
expose that wording. If prose and structure materially disagree, the structured
annotation is invalid; it does not silently replace the proposition.

Theory summaries, diagrams, SEM previews, and reports are derived views bound
to exact proposition versions.

This is a loss-aware semantic inspection model, not a standalone formal
semantics for every nuance in the prose. Complete interpretation still uses the
authoritative wording. The structured representation must independently retain
the critical distinctions needed for audit and downstream-method selection.

### Minimal target model

The future target should contain these objects:

| Object | Purpose |
| --- | --- |
| `TheoryVersion` | Names and scopes one candidate theory and points to its propositions, concepts, method profile, parents, and projections. |
| `Concept` | Defines a substantive concept, its exclusions, properties, and dimensions without assigning it one permanent explanatory role. |
| `Proposition` | Stores authoritative prose, orthogonal semantic dimensions, one root component, and versioned semantic components. |
| `RelationComponent` | Represents one typed n-ary relation with explicit participant roles and component references. |
| `ReferenceComponent` | Gives a versioned referent a proposition-relative role and retains a display label. |
| `GroupComponent` | Preserves a controlled scope bundle, inclusive alternative, or possible sequence with explicit cardinality and order. |
| `QualifierComponent` | Targets an exact component with a condition, exception, moderator, scope restriction, or temporal qualification. |
| `CategoryBinding` | Grounded-theory adapter that states binding type, whole/partial coverage, exact component, and exact feature when partial. |
| `EvidenceAssessment` | Records whether one exact source item addresses, supports, qualifies, challenges, or contradicts one exact proposition component. |
| `RetrievalRun` | Records the source universe, selection procedure, candidate pool, exclusions, gaps, and coverage claim. |
| `RevisionEvent` | Records retain, narrow, split, merge, replace, suspend, or defer decisions between immutable versions. |
| `MethodProfile` | Defines grounded-theory development requirements and blocks illegitimate transformations. |
| `ProjectionAssessment` | Evaluates one downstream method without pretending to execute it. |

### Required semantic dimensions

Each proposition separates fields that must not be collapsed:

- `relation_type`: `constitutive | causal | associational |
  functional_enablement | definitional | normative | processual`;
- `temporal_form`: `atemporal | ordered_sequence | transition | feedback`;
- `configurational_form`: `none | conjunction | alternative | threshold`;
- `semantic_family`: the relation's substantive family, such as `constitutes`,
  `enables`, `constrains`, `supports_movement`, or `described_as`;
- `epistemic_status`: observed pattern, analytic interpretation, mechanism
  hypothesis, causal hypothesis, tested claim, disputed claim, or suspended
  claim;
- `modality`: unspecified, possible, typical, probabilistic, necessary,
  sufficient, default, prohibited, or obligatory;
- `polarity`: positive, negative, absent, unresolved, or disputed;
- scope: actor, unit, level, population, setting, and time; and
- method profile and version identity.

`condition`, `mechanism`, `actor`, `strategy`, `outcome`, and `moderator` are
roles inside a proposition. They are not permanent concept types.

### Clause and group rules

An argument binding declares what its reference denotes:

```yaml
role: moderated_relation
ref: clause-p4a-practicability
ref_kind: relation_instance
```

Permitted kinds initially include `concept`, `entity`, `event`, `state`,
`process`, `relation_instance`, `proposition`, and `configuration`.

A group is never a bare `AllOf` or `AnyOf`. It declares operator, controlled
force, truth-cardinality when applicable, inference policy, and order:

```yaml
operator: descriptive_bundle
group_force: scope_bundle
minimum_satisfied: null
ordered: false
inference_policy: descriptive_only
members: [attributable, findable, intelligible, audience_usable]
```

This does not assert that the conditions are statistically necessary or jointly
sufficient. It only preserves how the reviewed proposition scopes its claim.

## Stage 3 — Represent all seven effective propositions

| Proposition | Relation / temporal / configuration / epistemic form | Structured meaning | Critical qualifier | Quantitative disposition |
| --- | --- | --- | --- | --- |
| P1 | Constitutive / atemporal / none / analytic interpretation | A linked, versioned, documented, findable record constitutes reviewable openness in this account. | Presence alone is insufficient; legal and access conditions shape contents. | Never translate the constitutive relation into a causal path. The record may inspire a separately justified formative/composite measure. |
| P2 | Functional enablement / atemporal / none / analytic interpretation | Situated, permissible, claim-adequate disclosure is described as supporting evaluation and replication. | Consent, copyright, identifiability, data type, and documented transformations bound the claim. | Candidate association only after constructs and outcomes are independently defined. |
| P3 | Processual / ordered sequence / none / analytic interpretation | Practical exposure may support movement from awareness toward contribution. | Attendance, endorsement, or consumption alone does not establish routine contribution. | Candidate longitudinal pathway; cross-sectional SEM would not preserve the temporal claim. |
| P4a | Associational / atemporal / none / analytic interpretation | Requirements accompanied by adequate support are described as more practicable. | Support varies by output type, legal situation, career position, and accessibility. | Candidate association between support adequacy and perceived practicability; no causal warrant. |
| P4b | Associational / atemporal / alternative / analytic interpretation | Requirements lacking accessible routes, support, or recognition are described with added labour, demotivation, and unequal-participation risks. | One or more support deficiencies scope the claim; they are not declared universally sufficient causes. | Candidate association or rival pathway after separate outcome definitions; no causal warrant. |
| P5 | Processual / transition / alternative / mechanism hypothesis | Individualized governance, curation, priority, and scrutiny burdens shape deliberation toward delayed, restricted, or minimum-compliance disclosure. | Support, mandates, established workflows, data type, and risk conditions vary the response. | Plausible structural hypothesis only after temporal design and confounding assumptions are supplied. |
| P6 | Functional enablement / atemporal / descriptive bundle / analytic interpretation | Attributable, findable, intelligible, audience-usable access may enable reuse, extension, and learning. | Access alone is insufficient; institutional access is not equitable/public access. | Candidate outcome model, likely multilevel and composite; direct path is not yet warranted. |

### Detailed encoding: P1 must remain constitutive

Authoritative wording:

> When openness is organized as a linked, discoverable, and interpretable
> research record rather than as free publication or an isolated deposit,
> participants include files, identifiable versions, connections, and decision
> documentation needed to find and assess what was done.

Illustrative target representation:

```yaml
proposition:
  id: p1-v1
  wording_authoritative: true
  relation_type: constitutive
  temporal_form: atemporal
  configurational_form: none
  epistemic_status: analytic_interpretation
  root_component_id: p1-root

relation_component:
  component_id: p1-root
  proposition_version_id: p1-v1
  parent_component_ref: null
  predicate: constitutes
  relation_type: constitutive
  temporal_form: atemporal
  configurational_form: none
  epistemic_status: analytic_interpretation
  polarity: positive
  modality: unspecified
  scope:
    claim_status: within_candidate_account
    unit: research record
    level: research project
  child_component_refs:
    - p1-constituting-arrangement
    - p1-constituted-phenomenon
    - p1-evaluative-function
    - p1-qualifier-1
    - p1-qualifier-2

reference_component:
  component_id: p1-constituting-arrangement
  proposition_version_id: p1-v1
  parent_component_ref: p1-root
  role_in_parent: constituting_arrangement
  ref_kind: concept
  referent_ref: p1-v1:constituting_arrangement
  label: Linked, versioned, documented, findable research record

qualifier_component:
  component_id: p1-qualifier-1
  proposition_version_id: p1-v1
  parent_component_ref: p1-root
  role_in_parent: qualifier
  qualifier_kind: scope
  target_component_ref: p1-root
  label: A deposited record must be findable and interpretable, not merely present.
  effect: Narrows the constitutive account.
```

The machine must distinguish this from the materially different statement:

> Creating a linked record causes researchers to become more open.

That alternative would require `relation_type: causal`, a different outcome,
temporal ordering, confounding assumptions, and new evidence. P1 evidence must
not transfer automatically.

### Detailed encoding: P3 uses a temporal sequence without claiming inevitability

P3 contains a real ordered movement. The representation may therefore use a
typed sequence:

```yaml
group_component:
  component_id: p3-pathway-group
  proposition_version_id: p3-v1
  parent_component_ref: p3-root
  role_in_parent: pathway
  operator: sequence
  group_force: possible_sequence
  minimum_satisfied: 2
  ordered: true
  inference_policy: ordered_transition_only
  transition_origin_ref: p3-pathway-group-awareness
  permitted_destination_refs:
    - p3-pathway-group-trying-or-using
    - p3-pathway-group-contribution-or-teaching
  intermediate_members_optional: true
  member_component_refs:
    - p3-pathway-group-awareness
    - p3-pathway-group-trying-or-using
    - p3-pathway-group-contribution-or-teaching

relation_component:
  component_id: p3-root
  proposition_version_id: p3-v1
  parent_component_ref: null
  predicate: supports_movement
  relation_type: processual
  temporal_form: ordered
  configurational_form: sequence
  epistemic_status: analytic_interpretation
  polarity: positive
  modality: possible
  scope:
    unit: participation pathway
    level: individual
    time: movement from awareness toward contribution
  child_component_refs:
    - p3-enabling-context
    - p3-pathway-group
    - p3-qualifier-1
    - p3-qualifier-2
    - p3-qualifier-3

qualifier_component:
  component_id: p3-qualifier-1
  proposition_version_id: p3-v1
  parent_component_ref: p3-root
  role_in_parent: qualifier
  qualifier_kind: exception
  target_component_ref: p3-root
  label: Attendance or endorsement alone does not imply progression.
  effect: Blocks an inevitable stage reading.
```

The sequence preserves the qualitative idea. It does not assert that everyone
passes through every stage or that exposure causes progression. It does require
an origin and a later state; awareness alone cannot satisfy a movement claim.
The third qualifier carries the explicit boundary that attendance,
endorsement, or consumption alone does not establish routine contribution.

### Detailed encoding: P4a and P4b preserve the split

The original Proposition 4 bundled two opposed pathways. The accepted revision
creates separate propositions:

```text
P4a: support accompanies requirements -> researchers describe practicability
P4b: accessible routes/support/recognition are absent
     -> researchers describe labour, demotivation, and inequality risks
```

P4a's support dimensions are not encoded as five jointly necessary causes.
They define the content domain of `support_adequacy`.

P4b may use an explicitly typed alternative-deficiency group:

```yaml
group_component:
  component_id: p4b-condition-group
  proposition_version_id: p4b-v1
  parent_component_ref: p4b-root
  role_in_parent: condition
  operator: any_of
  group_force: inclusive_alternative
  minimum_satisfied: 1
  ordered: false
  member_component_refs:
    - p4b-condition-group-accessible-route-absent
    - p4b-condition-group-practical-support-absent
    - p4b-condition-group-recognition-absent

relation_component:
  component_id: p4b-root
  proposition_version_id: p4b-v1
  parent_component_ref: null
  predicate: described_as_associated_with
  relation_type: associational
  temporal_form: atemporal
  configurational_form: alternative
  epistemic_status: analytic_interpretation
  polarity: positive
  modality: possible
  scope:
    actor: researcher
    unit: unsupported disclosure requirement
    level: research project
  child_component_refs:
    - p4b-experiencer
    - p4b-experienced-response
    - p4b-condition-group
    - p4b-qualifier-1
    - p4b-qualifier-2
```

The group scopes eligible cases. It does not say each deficiency necessarily
or sufficiently causes every response.

### Detailed encoding: P6 preserves joint scope and an insufficiency boundary

P6 says outcomes may follow when outputs are attributable, findable,
intelligible, and usable by intended audiences. This supports
`group_force: scope_bundle` with all four members participating in the scoped
access configuration; it does not assert a jointly sufficient cause.

The qualifier `access_alone_does_not_ensure_equitable_reach` remains attached
to the exact outcome clause. A graph or SEM preview that displays only
`access -> reuse` fails the representation.

## Stage 4 — Preserve evidence, candidate pools, and revision

### Retrieval and assessment are different objects

The P4 appraisal searched all 630 participant source units across all 25
interviews. Its candidate-set SHA-256 is
`3472347643d3b1aff6bb5990415b9ba167633c9e5abce500b9685de9f7379dfe`.

An illustrative retrieval record is:

```yaml
retrieval_run:
  id: p4-challenge-search-v1
  corpus_snapshot_ref: open-science-25-english
  selection_procedure: all_participant_source_units
  candidate_set_sha256: 3472347643d3b1aff6bb5990415b9ba167633c9e5abce500b9685de9f7379dfe
  candidate_count: 630
  document_count: 25
  truncation: none_recorded
  unresolved_gaps:
    - excluded German-language A01
    - evidence outside the released interview corpus
  coverage_claim: exhaustive_within_declared_fixed_corpus
```

The coverage claim describes retrieval, not truth. It does not establish that
the analysis found every defensible interpretation.

### Clause-targeted evidence example

Source unit `segment-209e315870f62e61251438a5af7276b0` is from Interviewee
17. The passage says that funder requirements may have the opposite effect when
the benefits are not clearly communicated and research evaluation does not
reward Open Science.

The same passage can support part of P4b and qualify its scope:

```yaml
evidence_assessment:
  id: ea-p4b-a17-v1
  target:
    proposition_version: p4b-v1
    target_component_ref: p4b-root
  source_anchor_ref: segment-209e315870f62e61251438a5af7276b0
  addressing_status: addressing
  evidential_stances: [supporting, qualifying]
  evidential_strength: moderate
  assessor_confidence: medium
  rationale: >
    The passage directly describes demotivation under imposed requirements,
    while limiting that account to unclear benefits and absent evaluation
    recognition.
  retrieval_run_ref: p4-challenge-search-v1
  development_status: challenge_search
```

`addressing_status`, `evidential_stances`, strength, and assessor confidence
are separate. `unresolved` is an assessment state, not an evidential stance.

### Revision lineage

The initial theory version has six propositions. The accepted successor has
seven:

```text
theory-v0 / original P1–P6
  -> split revision on P4
theory-v1 / effective P1–P3, P4a, P4b, P5–P6
```

The revision event records:

- action: `split`;
- retained logic: institutional arrangements shape whether openness is
  workable;
- reason: supported and unsupported pathways have different conditions and
  consequences;
- old target: original P4;
- new targets: P4a and P4b; and
- source appraisal and strongest challenge attempts.

Evidence attached to original P4 remains historical. It never silently migrates
to P4a or P4b; each successor requires reassessment against its new wording.

The version model permits multiple parents and children so later competing
interpretations can branch or merge. This example needs only one split.

## Stage 5 — Render one inspectable proposition-component graph

The canonical object is the proposition-centered theory version. The graph is
a derived view. It leads with the same one-sentence theory and makes semantic
paths explicit rather than forcing every category through one generic hub:

```mermaid
flowchart LR
    C6[Governance and risk category] -->|role bound: condition| P5[P5 proposition]
    P5 -->|structured as| R5[shapes disclosure strategy]
    R5 -->|mechanism| D5[deliberative response]
    D5 -->|responds to| B5[governance, curation, priority, scrutiny burdens]
    D5 -->|tends toward| S5[delay, restriction, or minimum compliance]

    C1[Interpretable-record category] -->|role bound: condition| P6[P6 proposition]
    P6 -->|structured as| R6[may enable reuse and learning]
    R6 -->|joint scope| G6[attributable + findable + intelligible + audience-usable]
    C2[Audience-specific presentation property of C2] -->|partial qualifier binding| Q6[audience-intelligibility qualifier]
    Q6 -->|qualifies| G6
```

This diagram is intentionally simpler than the canonical representation. A
selected proposition opens:

- authoritative wording and independent semantic dimensions;
- full versioned component tree and explicit category bindings;
- scope and modality;
- supporting, qualifying, challenging, and contradicting assessments;
- retrieval-pool provenance;
- revision history and alternatives; and
- downstream-method eligibility.

Evidence nodes remain collapsed until requested. Rendering every passage in the
main graph would produce graph theatre rather than understanding.

The accepted artifact does **not** assert a typed category relationship from C2
to C8. C2's audience-specific-presentation property is partially qualifier-bound
to P6's audience-intelligibility component. An earlier illustrative version of this
walkthrough drew a `shapes intelligibility` edge between those categories; that
edge was not present in the accepted analysis and has been removed rather than
promoted into a semantic claim for visual convenience. The graph API now
reports whether every category is semantically bound, tag-only, ancillary,
unresolved, relationship-linked, or unconnected.

## Stage 6 — Assess quantitative and SEM eligibility

SEM readiness is multidimensional, not one maturity number.

| Dimension | Open Science result | Reason |
| --- | --- | --- |
| Semantic compatibility | Partial transformation required | Some process propositions can motivate variable-oriented hypotheses; P1's constitutive meaning cannot become a causal path. |
| Construct translation | Candidate only | Definitions and dimensions exist, but quantitative boundaries and aggregation losses are unresolved. |
| Measurement adequacy | Not ready | There are no validated indicators, administration protocol, scoring model, or invariance plan. |
| Data and design adequacy | Not ready | Twenty-five qualitative interviews are theory-generating evidence, not suitable comparable quantitative observations. |
| Statistical estimability | Not assessed | No final measurement model, structural model, sample, or identification analysis exists. |
| Inferential warrant | Interpretive and conceptual | The qualitative evidence supports candidate explanations, not causal coefficients. |
| Overall verdict | `conceptual_follow_up_only` | Produce a research specification, not executable SEM syntax or results. |

### Proposition-level transformation ledger

| Proposition | Preserve | Transform | Lose or risk losing | Verdict |
| --- | --- | --- | --- | --- |
| P1 | Meaning of an interpretable record | Possible formative/composite description of record quality | Constitutive meaning if rendered as causal influence | No direct SEM path |
| P2 | Claim-adequacy, permissions, documentation, evaluation | Candidate association between disclosure adequacy and reviewability outcomes | Ethical and evidence-specific calibration when aggregated | Concept candidate only |
| P3 | Ordered movement and situated support | Longitudinal state-transition or mediation hypothesis | Nonlinear pathways and actor-specific trajectories | Defer pending temporal design |
| P4a | Support dimensions and perceived practicability | Support-adequacy composite associated with perceived practicability | Institutional and career-context detail | Candidate association |
| P4b | Support deficiencies and described risks | Deficiency configuration associated with burden/demotivation risks | Configurational alternatives if forced into one score | Candidate association; compare configurational model |
| P5 | Deliberation under individualized labour and risk | Burden/risk associated with restrictive disclosure strategy | Timing, sequence, and heterogeneity | Candidate structural hypothesis after design work |
| P6 | Conditions for usable and attributable circulation | Output usability associated with reuse/learning | Audience, level, and equity distinctions | Candidate multilevel outcome model |

## Stage 7 — Produce a candidate SEM research specification

The machinery may now produce a **design**, clearly labeled non-executable.
It should select only concepts that survive the semantic-compatibility review.

### Unit and levels

Recommended observation unit: a researcher's report about one specific research
project or disclosure decision.

Potential levels:

- project/disclosure decision;
- researcher and career stage; and
- institution, discipline, or publication environment.

The design must decide whether multiple projects per researcher are collected.
If they are, observations are nested and cannot be treated as independent.

### Candidate constructs

| Construct | Meaning retained from theory | Candidate quantitative form | Measurement direction/status |
| --- | --- | --- | --- |
| Support adequacy | Financial, technical, legal, discoverability, workflow, and career support appropriate to the project | Formative composite or profile; dimensions may not be interchangeable | Unresolved; do not use internal consistency automatically |
| Support deficiency | One or more inaccessible routes, absent practical supports, or missing recognition conditions | Configurational profile or separately measured deficiencies | Do not assume it is simply the inverse of support adequacy |
| Governance complexity | Consent, privacy, copyright, identifiability, participant acceptability, and permissions burden | Contextual composite or observed project attributes | Formative/contextual candidate |
| Individualized disclosure burden | Labour and uncertainty borne by the researcher for cleaning, anonymization, curation, and permissions | Composite or latent perception construct | Direction unresolved |
| Perceived practicability | Researcher's judgment that disclosure requirements can be met in the project | Reflective latent candidate or direct rating | Candidate; needs content validation |
| Demotivation and unequal-participation risk | Described motivational and participation consequences of inaccessible or unsupported requirements | Separate outcomes or a justified higher-order construct | Must not be merged automatically with burden |
| Priority and scrutiny risk | Concern about priority, criticism, appropriation, credit, or career exposure | Contextual profile or perception construct | Candidate; source and level must remain explicit |
| Disclosure strategy | Full, partial, derived, mediated, delayed, restricted, or minimum-compliance response | Categorical state, ordered outcome only if ordering is defensible, or latent-class outcome | Not a default continuous score |
| Interpretable record quality | Findability, versioning, links, documentation, and decision trails | Formative composite | Must not be treated as P1's causal effect |
| Reuse and learning outcome | Inspection, correction, reuse, teaching, translation, or collaborative extension by an intended audience | Separate outcome family, possibly multilevel | Too broad for one latent variable without splitting |

Candidate indicator **domains** may be proposed, but not finalized survey items.
For example, support adequacy needs coverage of accessible legal guidance,
repository help, time/funding, discoverable routes, and career recognition.
Indicator wording, response scales, content validity, administration, scoring,
reliability, and invariance require separate development and testing.

### Candidate structural model

A cautious variable-oriented projection from P4a, P4b, and P5 is:

```mermaid
flowchart LR
    SA[Support adequacy] -->|P4a: candidate association| P[Perceived practicability]
    SD[Support deficiency] --> RDB[Candidate deficiency–burden<br/>association]
    RDB --> B[Individualized disclosure burden]
    SD -->|P4b: candidate association| M[Demotivation and<br/>participation risk]
    G[Governance complexity] -->|P5: candidate association| B
    K[Priority and scrutiny risk] -->|P5: candidate association| D
    B -->|candidate association| D[Delayed, restricted, or<br/>minimum-compliance strategy]
```

The arrows are candidate quantitative hypotheses introduced by a new research
design. They are not direct transcriptions of causal claims established by the
interviews.

One additional integrating-account hypothesis—perceived practicability may be
associated with interpretable-record quality—is kept outside this diagram in a
separate hypothesis-generation register because no accepted proposition states
that direction.

The two support constructs remain separate because P4a and P4b are asymmetric
qualitative propositions. “Support is associated with practicability” does not
logically entail that its numerical inverse is associated with burden, and the
supported and unsupported pathways may have different dimensions and forms.

| Candidate path | Qualitative basis | Transformation or added assumption |
| --- | --- | --- |
| Support adequacy → perceived practicability | P4a | Changes an interpretive description into a proposed association. |
| Support deficiency → burden/demotivation/participation risk | P4b | Separates P4b's three response families and requires measures for each. |
| Governance complexity → burden | P5 and its boundaries | Converts a conditional deliberative process into a proposed association. |
| Priority and scrutiny risk → restrictive disclosure strategy | P5 | Requires temporal ordering and must distinguish restriction that is prudent from minimum compliance. |
| Burden → restrictive disclosure strategy | P5 | Candidate structural hypothesis; causal interpretation needs a stronger design. |
| Governance complexity moderates deficiency → burden | Boundary variation in P4b/P5 | Newly introduced hypothesis; not directly established by a source proposition. |
| Perceived practicability → interpretable-record quality | Integrating account only | Newly introduced follow-up hypothesis; reject if new qualitative or design evidence does not support it. |

The design separates:

1. a measurement model for any latent or composite constructs;
2. a structural model among constructs or observed variables; and
3. the inferential mode: descriptive, associational, predictive, or causal.

The default first quantitative study should be associational unless a temporal
and confounding design justifies stronger interpretation.

### Candidate equations—not estimates

If the constructs and design survive measurement work, an associational model
might examine:

```text
burden = f(support deficiency, governance complexity,
           deficiency × governance complexity, context)

perceived practicability = f(support adequacy,
                              context)

disclosure strategy = f(burden, perceived practicability,
                         priority/scrutiny risk, governance complexity, context)
```

These expressions declare questions, not functional forms, coefficients, or
causal estimands. The statistical method might ultimately be SEM, generalized
SEM, multilevel SEM, latent-class modeling, configurational analysis, or
something else.

### Rival explanations and equivalent models

At minimum, the design must compare:

- prior Open Science commitment or experience influencing both access to
  support and disclosure behaviour;
- well-resourced institutions causing both support and lower burden;
- successful disclosure experiences causing researchers to seek or perceive
  more support rather than the proposed direction;
- project/data type determining support, burden, and disclosure strategy;
- configurational alternatives in which different combinations produce similar
  outcomes; and
- a direct support-to-disclosure model without burden or practicability as
  intermediates.

Acceptable global fit would not select the true explanation by itself.

### Data needed before estimation

The specification should request:

- construct-development interviews or cognitive testing for proposed measures;
- a defined population and sampling frame;
- project-specific observations rather than abstract attitudes alone;
- sufficient variation across career stages, institutions, disciplines, data
  types, and governance conditions;
- temporal ordering, ideally prospective or repeated observations when
  mediation or change is claimed;
- clustering and multilevel structure;
- missing-data and nonresponse plans;
- competing models and discriminating observations;
- design-specific identification and power analysis; and
- separate theory-generation, measurement-development, estimation, and
  validation evidence where feasible.

Until those requirements are met, the machine returns no executable SEM syntax
and no fit statistics.

## Stage 8 — Return the result to qualitative inquiry

Quantitative projection is not a one-way promotion ladder. Later measurement or
model results may:

- support a bounded association;
- expose that one qualitative category contains multiple constructs;
- show that a proposed indicator destroys important meaning;
- favor a rival structure;
- reveal group or context variation;
- motivate new theoretical sampling; or
- leave a constitutive or interpretive proposition appropriately qualitative.

Any update creates a new `TheoryVersion` and records what changed. It does not
rewrite the evidence or interpretation history of the earlier version.

## What the future product should display

One coordinated theory workspace should provide:

1. **Core explanation** — the one-sentence theory and concise narrative.
2. **Integrated graph** — a labeled theory projection whose administrative
   containment and substantive semantic bindings remain visibly distinct, with
   evidence collapsed by default.
3. **Proposition inspector** — wording, semantic dimensions, components,
   category bindings,
   scope, alternatives, and epistemic status.
4. **Evidence overlay** — component-targeted assessments, candidate-pool lineage,
   cases, and exact passages.
5. **Development and revision** — incidents, comparisons, memos, theory
   versions, splits, alternatives, and reasons for change.
6. **Quantitative translation** — per-proposition eligibility, preserved and
   lost meaning, candidate constructs, measurement needs, structural
   alternatives, required data, and explicit refusal reasons.
7. **Research-design export** — a reviewed candidate specification only; no
   estimated SEM unless a method-owned quantitative workflow later supplies
   suitable data and analysis.

The default reader sees the explanation and smallest graph. Complexity appears
on selection rather than as one unrestricted hypergraph.

## Full walkthrough stress tests

`Pass` below means that this written target represents the distinction. It does
not establish that future code or users will do so. `Open` requires independent
human comparison after a prototype exists.

| Test | Walkthrough result | Failure that rejects or revises the design |
| --- | --- | --- |
| Constitutive versus causal minimal pair | **Pass:** P1 and “linked records cause openness” have different relation types, structures, evidence rules, and SEM eligibility. | Same normalized structure, arrow, or inherited evidence. |
| P4 support dimensions | **Pass:** support components remain content dimensions rather than an invented conjunction of necessary or sufficient causes. | The representation silently asserts all are necessary or sufficient. |
| P4 split and version integrity | **Pass:** original P4 remains historical; P4a and P4b have separate wording, targets, and reassessment requirements. | Evidence silently migrates across changed meanings. |
| P3 temporal pathway | **Pass:** awareness-to-contribution ordering remains visible with `possible` modality. | Sequence becomes an unordered association or inevitable stage model. |
| P6 joint scope and exception | **Pass:** attributable/findable/intelligible/usable scope and “access alone is insufficient” remain attached to the outcome. | Graph or SEM preview reduces the claim to `access -> reuse`. |
| C2 partial integration | **Pass:** only the audience-specific-presentation property is bound to P6 and the whole category remains visibly only partially integrated. | A property-level contribution is presented as whole-category integration. |
| Clause-targeted evidence | **Pass:** the A17 example simultaneously supports P4b's risk clause and qualifies its scope through independent stance fields. | One mutually exclusive disposition is forced onto the whole proposition. |
| Candidate-pool accounting | **Pass:** fixed-corpus retrieval, addressing, non-addressing, non-retrieval, and external unknowns are distinct. | “No contradiction found” is presented as population truth. |
| Cross-level discipline | **Pass:** project, researcher, institution, and discipline levels are explicit in the candidate quantitative design. | Individual and institutional conclusions are exchanged without justification. |
| Round trip | **Revise:** in Plan #347, two independent encoders each changed material semantics in P1, P3, P5, and P6. The frozen gate stopped before reviewer reconstruction. | Scope, modality, grouping, or relation meaning changes. |
| SEM refusal | **Pass:** the example returns `conceptual_follow_up_only` and no coefficients, fit, or executable syntax. | Qualitative counts become indicators or a path diagram is presented as tested. |
| Equivalent-model review | **Pass:** rival direction, confounding, direct, and configurational alternatives are explicit. | One acceptable covariance model is treated as confirmation. |
| Deletion test | **Open:** only user testing can show whether the structured inspector improves scope, exception, counterevidence, revision, or projection tasks over prose/cards alone. | Prose/cards alone perform equally well, making the new abstraction unnecessary. |

## Review tasks for this walkthrough

A reviewer should be able to answer, without inspecting raw JSON:

1. What is the theory in one paragraph?
2. Why is P1 constitutive rather than causal?
3. What changed when P4 was split, and which evidence bears on P4b?
4. Which conditions limit P2 and P6?
5. Which propositions can only motivate new quantitative hypotheses?
6. Why is the current theory not SEM-ready?
7. What constructs and measurements would a quantitative follow-up require?
8. What rival explanations could fit the same future observations?
9. What meaning would be lost by forcing the theory into one path model?
10. What new evidence would revise the qualitative theory?

## Design assessment

This walkthrough supports a narrower conclusion than “build a universal theory
ontology”:

- A proposition-centered, role-labeled, minimally recursive theory meta-model
  appears capable of representing this actual candidate theory.
- Orthogonal semantic dimensions, typed grouping semantics, versioned
  proposition components, explicit category bindings, component-targeted
  evidence seams, version integrity, and multidimensional projection
  assessment address the strongest external-review objections.
- The graph should be an inspectable explanatory projection, not the canonical
  store and not an unrestricted evidence network; administrative containment
  must not masquerade as substantive theoretical connectivity.
- The Open Science theory can produce a useful candidate quantitative research
  specification, but it cannot yet produce an estimated or causally interpreted
  SEM.

Material uncertainties remain:

- whether a compact general encoding guide can make independent encoders
  preserve materially equivalent structures;
- whether P4b's alternative deficiencies and P6's descriptive bundle are the best
  normalized group semantics;
- whether researchers understand the theory better with the structured
  inspector than with prose and proposition cards alone;
- which constructs survive measurement-development work without losing their
  qualitative meaning; and
- whether SEM is preferable to multilevel, longitudinal, configurational,
  event-based, or network alternatives for the eventual quantitative question.

## Implemented first slice

The first implementation serializes this one complete Open Science
`TheoryVersion` without building a general ontology platform. It:

- adapts the existing accepted grounded-theory and theory-view artifacts;
- encodes all seven propositions under the rules above;
- renders the existing human explanation and one connected graph;
- exposes that seven categories participate through whole-category semantic
  bindings while C2 participates through one explicit, partial feature-level
  P6 qualifier;
- exposes P1's blocked causal projection and the P4 split/evidence lineage;
- emits the multidimensional `conceptual_follow_up_only` assessment and candidate
  research specification; and
- exposes the same typed fixture through `/public/example/data/theory-model`.

The implemented semantic-fidelity gate now also includes an exhaustive
meaning-unit coverage ledger, predicate-specific role signatures, component
evidence-status labels, a P4a comparator, non-distributive P4b groups, P6's
descriptive bundle and complete insufficiency boundary, and a separate
hypothesis-generation register. Plan #347 then ran the first independent
encoding gate. Both encoders failed all four critical propositions, so the
frozen protocol correctly stopped before reviewer calls. The result points to
an under-specified normalization procedure—especially for constitutive roles,
ordered movement, nested deliberation, and descriptive bundles—rather than a
need for a broader ontology.

The replayable package and independent sign-off are in
`benchmarks/theory_roundtrip_plan347_v2_2026_08_05/`. A revised encoding
contract requires a fresh protocol; this result cannot be converted into a pass
post hoc.

General extraction, formal-logic semantics, graph databases, interoperability,
multiple theory families, executable SEM syntax, and statistical estimation
remain deferred until this authentic example demonstrates a need.

## Acceptance boundary for later expansion

Direct human review approved the bounded target after confirming that:

- the seven proposition interpretations are faithful;
- the P1, P3, P4, and P6 structural choices preserve the intended meanings;
- the evidence and revision walkthrough is honest;
- the candidate SEM specification is useful without overstating readiness; and
- the explicit non-goals remain acceptable.

This approval authorizes the one-fixture target. It does not authorize a
universal ontology, automatic extraction from arbitrary theories, executable
SEM syntax, or statistical estimation.
