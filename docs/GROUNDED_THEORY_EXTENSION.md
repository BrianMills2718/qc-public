# Evidence-Steppable Grounded Theory in Super Qualitative Analysis

**Status:** Adopted methodological direction implemented by completed Plan
#345. The public 25-interview demonstration now integrates the fixed-corpus
workflow described here; this is not a claim that the system performs full
grounded theory, has reached theoretical saturation, or produces validated
theories.

**Purpose:** Give a fresh agent or researcher one compact basis for discussing
how Super Qualitative Analysis (SQA) extended its grounded-theory-inspired
pipeline into a more methodologically explicit, inspectable theory-development
workflow and how that method should govern future changes.

The current relationship among coding, grounded theory, theory representation,
process tracing, and quantitative projection is owned by
[Methods and Theory](METHODS_AND_THEORY.md). Historical addenda and external
review briefs were retired from the active reading path after their durable
decisions were consolidated there.

## The idea in plain language

Grounded theory develops an explanatory account of a social process from data.
It does not stop at a list of topics. It asks what people are doing, under what
conditions, through what responses or mechanisms, with what consequences and
variations.

For example, a descriptive analysis might say that researchers mention
training, institutional support, workload, and sharing. A grounded-theory
analysis might propose: *when practical training and trusted local examples are
available, researchers can turn abstract support for openness into workable
practice; weak capacity, incentives, and risk constrain that process.* The
second statement is a candidate explanation. It must be traceable to evidence,
tested against cases that qualify or challenge it, and revised when it fails.

SQA's opportunity is not to declare a language-model-generated theory true. It
is to make the normal qualitative work of developing and challenging a theory
far more complete, legible, and source-auditable than a conventional manual
workflow can usually sustain across a large corpus.

## Methodological grounding

Across classical, Straussian, and constructivist grounded-theory traditions,
the details differ, but several practices recur:

- iterative coding and **constant comparison** of incidents, categories, and
  cases;
- development of categories, their properties and dimensions, and a central
  process or core category;
- analytic memoing that records comparisons, uncertainty, and revisions;
- deliberate attention to variation and disconfirming or negative cases;
- **theoretical sampling**: seeking further data because the emerging theory
  needs particular cases, conditions, or comparisons; and
- a theoretical account that is judged for fit, explanatory workability,
  relevance, and modifiability.

Classical grounded theory's familiar quality criteria are **fit, workability,
relevance, and modifiability**. Later traditions use related criteria such as
credibility, resonance, originality, and usefulness. They are not a single
numeric score or a universal checklist. They are disciplined questions a
researcher must answer with a transparent analytic trail. See the methodological
review [The pursuit of quality in grounded theory](https://doi.org/10.1080/14780887.2020.1780357),
the discussion of [saturation and theoretical sampling](https://nsuworks.nova.edu/tqr/vol23/iss1/18/),
and the [Grounded Theory Review account of coding and theoretical saturation](https://groundedtheoryreview.org/index.php/gtr/article/view/63?articlesBySameAuthorPage=3).

SQA should support those questions without pretending that a count, a prompt,
or an LLM judgment settles them.

## Implemented rapid vertical

Plan #345 first proved the integrated path on released Open Science interviews
A03, A04, A11, A19, and A20, then extended the same path across all 25 released
English interviews. The public flow now connects source incidents, constant
comparisons, categories with properties and dimensions, theoretical memos, a
core process, candidate propositions, appraisal and revision, fixed-corpus
adequacy, theoretical-sampling questions, and a readable report. See
[`plans/ACTIVE_SPRINT.md`](plans/ACTIVE_SPRINT.md) for the completed checkpoints
and exact evidence. No product increment is currently active.

## What SQA should produce

The final product is a **candidate explanatory theory** with five connected
objects:

1. **Core category / central process** — the main process the theory explains.
2. **Theoretical categories** — concepts with definitions, properties,
   dimensions, and distinct roles in the explanation.
3. **Typed relationships** — for example: condition, enables, constrains,
   response, consequence, feedback, or variation.
4. **Propositions** — compact, scoped statements connecting categories, such
   as “X enables Y when Z.”
5. **Analytic memos and unresolved gaps** — the comparisons that shaped the
   theory, competing interpretations, uncertainty, and the next data most
   likely to develop or challenge it.

Every object must step down to exact source passages. Evidence is not merely a
few illustrative quotations: each proposition or relationship has a declared
candidate evidence pool and every candidate is semantically classified as
direct support, qualification, contradiction, or not addressing that precise
claim. The model supplies this semantic classification; deterministic code only
preserves the source identity, validates the structure, calculates accounting,
and renders it.

## A theory-quality audit

Instead of a black-box confidence number, SQA should render five separate,
reviewable quality questions.

### 1. Fit: does this theory match the evidence?

For each category, relationship, and proposition, SQA should show:

- the complete candidate pool and how it was retrieved;
- direct supporting, qualifying, contradictory, and non-addressing passages;
- their document/case distribution;
- selected full-context exemplars; and
- links to all source material behind the classifications.

The question is not “how many quotations agree?” Repeated similar quotations
are weaker than diverse evidence across cases and conditions. The reviewer
should be able to see whether the proposed concept genuinely fits participants'
accounts or is being forced over them.

### 2. Workability: does it explain a process rather than list themes?

Each proposition should be assessed against a simple explanatory grammar:

> **Conditions** → **actor response/process** → **consequence**, with stated
> scope and alternatives where applicable.

A proposition that only says “training, workload, and support matter” is
descriptive. One that states how training changes what actors can do, under
which conditions, and what follows is explanatory. SQA should flag propositions
that lack a relationship, a process, a condition, or a consequence; it should
not silently invent missing links.

### 3. Variation: where does the theory hold, change, or fail?

For each proposition, SQA should show the contexts and participant positions
in which it is supported, qualified, or contradicted. The UI should make it
easy to ask:

- Which interviewees or case profiles take a different position?
- What conditions distinguish supportive from contradictory cases?
- Does a category have different dimensions across roles, settings, stages, or
  resource conditions?
- Are apparent exceptions evidence against the theory, or do they reveal a
  missing condition or a different pathway?

This is stronger than treating “negative cases” as a separate appendix. A
counterexample belongs beside the relationship it challenges.

### 4. Saturation: what still becomes new as data accumulate?

SQA should track novelty **by category**, not simply whether the codebook looks
stable. Given a real ordering of data collection or analysis, each new case is
checked for whether it adds a material:

- category;
- property or dimension;
- condition;
- relationship;
- consequence; or
- counterexample/variation.

The result is an auditable novelty timeline per category and proposition. A
category may be provisionally adequate for the available corpus when later,
relevant cases add no material novelty. It is not methodologically saturated
merely because the corpus ended or the model repeated itself.

For a fixed, completed corpus, SQA can only say: “No further material novelty
was observed in this corpus under this processing order.” It cannot claim full
theoretical saturation, because genuine grounded theory uses theoretical
sampling to collect data selected to develop weak or uncertain categories.

### 5. Modifiability: does contrary evidence revise the theory?

The theory must be versioned. When a contradictory or qualifying case appears,
SQA records one of four explicit outcomes:

- retain the claim, with the reason the evidence does not bear on it;
- narrow its stated scope;
- split a category or relationship into distinct variants; or
- reject/replace it.

An analytic memo ties the revision to exact evidence and identifies what remains
uncertain. This makes revision a visible part of the method rather than a hidden
prompt rerun.

## The proposed SQA workflow

```text
Source corpus
  → open/constant-comparison coding
  → categories with properties and dimensions
  → candidate relationships and core process
  → candidate theory
  → theory-quality audit (fit, workability, variation)
  → novelty and adequacy analysis
  → theory revisions + targeted next-data questions
  → evidence-steppable report
```

If the researcher can collect more data, the last step produces a **theoretical
sampling brief**: which unresolved category, comparison, or counterexample
matters; what kind of next case/data would be informative; and what observation
would develop or weaken the candidate theory. Newly collected data then enter
the same audit and revision cycle.

If the corpus is closed, the workflow stops after the evidence-steppable report
and labels its gaps honestly. It does not simulate sampling by treating unused
documents or fabricated cases as new evidence.

## Relationship to the process-tracing system

The sibling `process_tracing` repository is not another grounded-theory stage.
It answers a different question:

- **SQA / grounded theory:** What explanatory process and categories emerge
  from qualitative data, how well do they fit those data, where do they vary,
  and what should change or be sampled next?
- **Process tracing:** Given explicit rival causal explanations for a bounded
  outcome, which explanation receives greater *comparative support* from
  diagnostic within-case evidence, which mechanism links are observed or
  unresolved, and what evidence would best discriminate the rivals next?

The systems therefore form a useful sequence without collapsing their methods:

```text
SQA coding and comparison
  → candidate grounded theory
  → theory-quality audit
  → selected candidate explanation + genuine rivals
  → process-tracing research design and source packet
  → diagnostic evidence tests + audited temporal mechanism
  → comparative support, claim limits, and evidence-acquisition agenda
  → new evidence/data returned to SQA for comparison and theory revision
```

### What SQA contributes

SQA owns the broad qualitative evidence layer: corpus scope, source-anchored
passages, codes and categories, participant/case variation, descriptive
patterns, candidate explanations, rival suggestions, observable implications,
and evidence gaps. It already has a strict
`qualitative_coding.process_tracing_handoff` version-1 package containing
document hashes, observed patterns, provisional abductive candidates, analytic
claims, exact anchors, scope, provenance, and caveats.

That package is an **adapter input**, not a runnable process-tracing analysis.
A candidate grounded theory is often a conjunctural process containing several
factors. Process tracing cannot simply reinterpret each category as a competing
hypothesis. Its hypothesis partition requires comparable-grain, mutually
exclusive whole explanations, explicit opposed predictions, and a residual
“none of the specified explanations” alternative. Constructing that partition
is a new semantic and methodological step.

### What process tracing contributes

The process-tracing engine owns the causal-testing layer:

- a research question pinned to one outcome and case boundary;
- an explicit inference design and source packet;
- rival whole-story hypotheses and discriminating predictions;
- evidence-by-hypothesis diagnostic testing;
- dependence controls so repeated or derivative evidence is not double-counted;
- independent review of claimed discriminators;
- a forward temporal mechanism DAG whose stages and edges are separately
  source-grounded and independently audited;
- restrained **comparative support** among the declared rivals; and
- unresolved predictions and mechanism gaps converted into an evidence-
  acquisition agenda.

Comparative support is an intra-case ranking conditional on the rival set,
source packet, and inference design. It is not a probability that a theory is
true, an SEM coefficient, or another name for SQA confidence. The mixed-methods
surface must display these quantities separately.

### The anti-circularity requirement

The largest methodological risk at this seam is using the same evidence twice:
first to generate a candidate theory, then again as if it independently
confirmed that theory. The process-tracing architecture explicitly records
which corpus material was exposed during hypothesis formulation and prevents
that same material from receiving ordinary confirmatory weight in the later
comparative update.

Accordingly, an SQA-to-process-tracing handoff must preserve:

- every source item used to generate or materially refine the candidate theory;
- which categories, propositions, and rivals each item influenced;
- any evidence reserved from theory generation for later evaluation; and
- whether the intended design is theory-first, discovery/evaluation split, or
  explicitly exploratory full-corpus exposure.

If all available interviews generated the theory, process tracing can still
audit whether the mechanism and rival predictions are expressed coherently and
identify the evidence needed next. It must not present the same-corpus result as
independent causal confirmation. The strongest next step is then genuinely new
or held-out evidence selected to discriminate the rivals or develop an
unresolved mechanism link.

### The feedback loop to grounded theory

Process tracing can sharpen the grounded-theory audit without replacing it.
Its output can identify:

- a relationship that appears descriptive but lacks an observed causal bridge;
- two candidate explanations that make the same predictions and therefore need
  sharper conceptual separation;
- a claimed mechanism supported only by dependent repetitions of one source;
- a rival explanation that accounts for an apparent negative case; or
- the precise next observation that would distinguish pathways.

Those results return to SQA as theory-revision and theoretical-sampling inputs.
They may narrow, split, or reject a proposition; add a rival pathway; or target
the next participant, setting, document, or observation. They do not overwrite
the qualitative record or convert comparative support into a generic theory-
quality score.

### Current integration boundary

The repositories deliberately remain separate. `qualitative_coding` owns and
exports qualitative objects; `process_tracing` owns causal inference and its
versioned export. A future `mixed_methods_workbench` owns the user experience,
research-design overlay, and adapters between those contracts. QC must not
import process-tracing schemas or manufacture likelihoods, posteriors, or
comparative-support fields. Process tracing must not rebuild codebooks, QDA
review, or qualitative coding.

The existing QC handoff has been accepted as a fixture/adapter input, but a
runnable QC-to-PT workflow still needs the workbench-owned research question,
case boundary, source packet, inference design, and hypothesis-partition step.
This is an architectural boundary and a methodological safeguard, not missing
JSON plumbing.

## Division of labor

SQA should use each component for the work it is suited to do:

| Component | Responsibility |
| --- | --- |
| LLM | Semantic coding, category and relationship proposals, passage-level support/qualification/contradiction judgments, memo drafting, and theory revision proposals. |
| Deterministic software | Exact source anchoring, typed schemas, structural validation, candidate-pool accounting, version lineage, novelty accounting, and UI/export rendering. |
| Researcher | Chooses the research question and methodological stance; may inspect, revise, accept, reject, or use the candidate theory. Human intervention is available, not a prerequisite for the system to produce an inspectable result. |

No lexical/string heuristic should decide whether a passage semantically
supports a theory. Text matching is appropriate for locating or validating an
already selected source span, never for making the analytic judgment.

## What this is not

- **Not full grounded theory by default.** Without genuine theoretical sampling,
  rich analytic memoing, reflexive treatment appropriate to the chosen GT
  tradition, and demonstrated category-level saturation, the correct label is
  “grounded-theory-inspired candidate theory.”
- **Not a statistical structural equation model (SEM).** SQA produces a
  qualitative explanatory model, not coefficients, causal identification, or
  model-fit statistics. A later mixed-methods project may translate mature
  categories and propositions into constructs, measures, and an SEM or another
  quantitative test.
- **Not proof of truth or causality.** Source-grounded evidence can support an
  interpretation while still being incomplete, biased, or wrong.
- **Not a replacement for methodological pluralism.** A codebook-oriented,
  audit-heavy system fits some GT and thematic traditions better than reflexive
  or strongly constructivist approaches.

## Smallest implementation slice

The public Open Science example already has a candidate-theory package. The
smallest useful next slice is therefore not another generic pipeline or graph.
It is a **Theory Quality Audit** projected from that package:

1. Attach a typed audit record to every proposition and relationship.
2. Reuse the existing evidence pools to show supporting, qualifying,
   contradictory, and other-reviewed passages with exact anchors.
3. Add process-completeness flags (condition, response, consequence, scope) as
   explicit model judgments with reasons.
4. Show variation by existing case profile/participant position where source
   evidence supports it.
5. Show category-level novelty only when a real analysis sequence is available;
   otherwise label it unavailable rather than manufacture saturation.
6. Record every proposal/revision in a memo and theory-version history.

This is a meaningful vertical slice because a visitor can inspect not just a
theory, but why it fits, where it fails, and what would change it.

The process-tracing bridge should follow, not enlarge, that first slice. Its
smallest later demonstration is one selected candidate proposition transformed
into a reviewable process-tracing intake showing: the outcome to explain, the
candidate whole-story hypothesis, at least one genuine rival, opposed
predictions, formulation-evidence exposure, source scope, and the next evidence
needed. It need not run Bayesian updating or a complete PT pipeline to prove
that the methodological seam is coherent.

## Acceptance criteria for that slice

- Every displayed category, relationship, and proposition links to exact source
  evidence.
- Every semantic evidence disposition is made by the model through a typed
  schema and is visible with its complete candidate-pool denominator.
- Counterexamples appear with the specific proposition/relationship they
  qualify or challenge.
- The UI distinguishes implemented evidence accounting from unobserved claims
  about saturation or validity.
- The system never reports a composite “theory quality score” as a substitute
  for the separate audit dimensions.
- The source package can be reloaded and the same audit objects rendered without
  a new model call.

## Questions for a fresh-agent review

1. Does this proposal faithfully separate classic/Straussian/constructivist GT
   rather than blending incompatible quality criteria?
2. Are the proposed audit objects sufficient to assess fit, workability,
   variation, saturation, and modifiability without false precision?
3. Which parts of the existing data model and public package can be reused, and
   where is a genuinely new semantic producer required?
4. What is the thinnest end-to-end implementation that visibly improves the
   candidate-theory page without turning this into a months-long platform
   project?
5. Which claims must remain unavailable for a fixed corpus, even after the
   audit is implemented?
6. Does the proposed SQA-to-process-tracing seam prevent same-corpus theory
   generation from masquerading as independent confirmation?
7. Can one candidate theory be transformed into comparable rival whole-story
   hypotheses without losing its conjunctural or conditional structure?

## Cross-repository authorities reviewed

This proposal treats the following as the current authority chain for the
process-tracing boundary:

- `~/projects/process_tracing/CLAUDE.md` — repository ownership, estimand
  boundaries, and workbench/export rules;
- `~/projects/process_tracing/docs/INITIATIVE_ROADMAP.md` — current outcomes,
  capability ownership, and mixed-method sequencing;
- `~/projects/process_tracing/docs/ARCHITECTURE.md` — implemented component and
  boundary architecture;
- `~/projects/process_tracing/docs/WHITEPAPER_optimal_automated_process_tracing.md`
  — methodological design for rival partitions, diagnostic testing,
  dependence, mechanisms, and comparative support; and
- `qc_clean/core/process_tracing_handoff.py` in this repository — the existing
  strict QC-side version-1 handoff contract.
