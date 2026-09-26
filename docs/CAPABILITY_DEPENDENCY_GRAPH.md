# Capability Dependency Graph

**Status:** Active planning artifact
**Last updated:** 2026-09-06

This graph defines the capability order for `qualitative_coding`, its
grounded-research path, and the future `mixed_methods_workbench` seam with
`process_tracing`.

It is not a replacement for `docs/PROJECT_THEORY_AND_GOALS.md` or
`docs/EVALUATION_HARNESS.md`. Those remain canonical for claim discipline,
architectural invariants, and evaluation metrics. This document answers a
different operational question: **what has to exist, in what order, with what
success criteria, before a later capability is allowed to become central?**

**Declared finish line:** this repository is finished as a *grounded-theory
tool*. Capability work that does not move a researcher's own GT run closer to
the theory objects the demonstration already shows is not on the critical path.

## What exists today

This section is the plain inventory: what a researcher can actually do right
now. The dependency table below answers the different question of build order.
Everything here was verified against the code on 2026-09-06.

### Two analysis pipelines

`Methodology` has three values, but `thematic_analysis` and `default` build the
same pipeline, so there are two (`qc_clean/core/pipeline/pipeline_factory.py`):

| | Grounded theory | Thematic / default |
|---|---|---|
| 1 | Ingest | Ingest |
| 2 | Constant comparison → codebook, applications, memos | Thematic coding → codebook, applications |
| 3 | Axial coding → code relationships, memos | Perspective analysis |
| 4 | Selective coding → core categories, memos | Relationship analysis |
| 5 | Theory integration → theoretical model, memos | Synthesis |
| 6 | Cross-interview (only when the corpus has >1 document) | Cross-interview (same condition) |
| 7 | Abductive candidates — opt-in, `--abductive` | Abductive candidates — opt-in |
| 8 | Negative-case analysis (deliberately last) | Negative-case analysis (deliberately last) |

Any coding stage can pause for human review (`--review`). A third
**incremental** pipeline re-codes newly added documents against the existing
codebook, with context-rebuild stages so prior coding carries forward.

Known limit, self-documented in `pipeline_factory.py`: negative-case analysis
covers the codebook and cross-interview claims. It **does not yet challenge**
synthesis, perspective, entity, or GT outputs (`INV-6` is PARTIAL).

### The researcher command surface

`qc_cli.py` exposes 89 top-level subcommands, but only five are the product
(`analyze`, `status`, `server`, `project`, `review`). The remaining ~84 are
per-evaluation research tooling (`validate-*`, `*-preflight`, `run-d7-*`,
`xai-fungi-*`, `inv7-*`, `sanitize-*`, `adjudication-*`). The actual workflow is
the 24 subcommands under `project`:

| Group | Commands | What a researcher gets |
|---|---|---|
| Set up | `create`, `goal`, `scope` | A study with a durable typed analytic goal and declared corpus scope |
| Grow the corpus | `add-docs`, `recode`, `recode-policy` | Add documents mid-study and incrementally code them against the existing codebook |
| Analyse | `run` | The pipeline. `--exhaustive` codes every segment for a real coverage denominator; also `--narrow-evidence`, `--review`, `--abductive`, `--resume-failed`, `--max-budget` |
| Human coding | `manual-code` | A source-verified human coding decision, kept distinguishable from model output |
| Calibration | `calibration-freeze`, `calibration-blind-code`, `calibration-assisted-review`, `calibration-readout` | A four-step human-vs-model protocol producing **separate** blind-fidelity and assisted-review readouts |
| Agreement | `irr`, `stability` | Inter-rater reliability; multi-run codebook stability |
| Inspect | `codebook`, `claims`, `claim-relationships`, `patterns`, `abductive`, `evidence`, `show`, `list` | The codebook, the scoped claim ledger, cross-document patterns, candidate explanations, profiled dual-layer evidence |
| Hand off | `adjudication-sample`, `export` | An unlabeled adjudication package; `json` / `csv` / `markdown` / `qdpx` (real REFI-QDA) with audit manifest, audit log, SQLite mirror, and publish preflight |

### What a completed project holds

`ProjectState` (`qc_clean/schemas/domain.py`) carries 42 durable typed fields.
Beyond the obvious codebook and applications, it persists: `human_coding_decisions`,
`calibration_runs`, `irr_result`, `stability_result`, `memos`,
`evidence_collections`, `collection_memos`, `saved_evidence_queries`,
`observed_patterns`, `abductive_explanations`, `claims`, `claim_relationships`,
`review_decisions`, `codebook_history`, `pending_codebook_proposals`,
`codebook_seed_merge_reviews`, `grounding_issues`, and `data_warnings`.

### Browser surfaces

156 routes across four surfaces: the standalone corpus workspace
(`/workspace...`, the live entry point), the public demonstration
(`/public/...`, 44 routes, currently unpublished — see
`PUBLIC_DEMO_OPERATIONS.md`), review and approve (`/review/{id}`, with
calibration and abductive modes), and the evidence graph and guided walkthrough
(`/graph/{id}`). Many `/public` pages have JSON twins so every rendered claim is
machine-readable.

### The gap that defines the finish line

**The grounded-theory showcase is not what a researcher's own run produces.**

`qc_clean/core/grounded_theory_development.py` holds the propositions, evidence
appraisal, revision, theory report, and the P5 theory-testing loop. It is
imported by the public demo, the API server, and four one-off scripts. It is
imported by **zero pipeline stages** — verified:
`grep -rl grounded_theory_development qc_clean/core/pipeline/` returns nothing.

So `project run --methodology grounded_theory` gives a researcher open codes,
axial relationships, core categories, a theoretical model, and memos. It does
**not** give them typed propositions, proposition appraisal for fit and
counterevidence, category-adequacy questions, revision, or a source-linked
theory report. Those exist only as scripted output over the pinned Open Science
corpus, served to `/public`.

**Half of this closed on 2026-09-06.** `qc_cli.py project develop-theory
<project_id>` runs the grounded-theory method over whatever documents a project
holds, deriving the document set and order from `ProjectState` rather than the
five hardcoded Open Science interview ids. A verified run over six documents
returned 21 incidents, 6 comparisons, 6 categories, 2 memos, 4 relationships and
2 propositions, with propositions carrying both supporting and qualifying source
units, in a custody-validated package.

**Persistence closed the same day.** The 20 schema classes reachable from the
package now live in `qc_clean/schemas/grounded_theory.py`, `ProjectState` holds a
developed theory as a typed field, and `project run --methodology grounded_theory
--develop-theory` produces it. The stage is opt-in because it is one additional
model call over the whole corpus.

Two cheaper routes were rejected on evidence rather than preference. Mapping
categories onto the existing `CoreCategory` drops `dimensions`, and properties
and dimensions are different things in grounded theory — attributes versus the
ranges they vary along. Mapping propositions onto the `AnalyticClaim` ledger
would put `qualifying_source_unit_ids` into `contrary_anchors`, conflating
evidence that narrows a claim with evidence that challenges it, which this
repository's method discipline forbids.

**What still remains for T1** is the appraisal half of the success criterion:
proposition appraisal for fit and counterevidence, category-adequacy questions,
revision, and a source-linked theory report. Those objects have schemas
(`GroundedTheoryDevelopmentAppraisal`, `GroundedTheoryNarrativeReport`) but are
still produced only by the demo scripts, exactly as development itself was
before 2026-09-06.

### Process-tracing seam: half built

The QC↔PT integration has started and is real in one direction:

- **QC → PT is live.** `qc_clean/core/process_tracing_handoff.py` plus
  `qc_cli.py export-process-tracing-handoff` and
  `validate-process-tracing-handoff` export a strict typed handoff package from
  a real project, with tests.
- **PT → QC is a pinned replay, not consumption.** The P5 theory-test return and
  the Brumaire round trip load from
  `public_demo_assets/open_science/p5_theory_test_return_v1.json`, a
  sha256-locked fixture (`p5_theory_test_return_path` is a `Literal`). No
  `pt_export*` artifact exists anywhere in the repository.

Row `P5` below still reads "Planned/needed", and that remains correct: QC can
hand work to process tracing, but cannot yet consume a live process-tracing
result. Treat the Brumaire and P5 surfaces as faithful replays of one recorded
analysis, not as a running integration.

## Frame

The workbench should not treat abductive reasoning or process tracing as the
next layer until the qualitative evidence substrate can support them. The core
dependency principle is:

```text
anchored qualitative evidence -> reviewed claims/patterns -> evaluation evidence
  -> optional abductive candidates -> process-tracing adapter
  -> mixed-methods synthesis
```

Abductive reasoning is downstream. It can be useful, but it should not become
product-central before the QC and grounded-research foundations are credible.

## Boundary Graph

```mermaid
flowchart TD
  subgraph QC["qualitative_coding"]
    Q0["Q0 Local corpus provenance + inventory"]
    Q1["Q1 Ingestion + ProjectState"]
    Q2["Q2 Span anchors + document hashes"]
    Q3["Q3 Segment universe + coverage denominator"]
    Q4["Q4 Code applications + codebook"]
    Q5["Q5 Claim ledger + scope contract"]
    Q6["Q6 Review/adjudication packets"]
    Q7["Q7 Evaluation evidence D1-D10"]
    Q8["Q8 QC evidence package"]
    Q9["Q9 Source-steppable visual analysis"]
    Q10["Q10 Researcher analysis workflow"]
    G1["G1 GT-inspired constant comparison"]
    G2["G2 Category diagnostics"]
    G3["G3 Theoretical sampling protocol/results"]
    G4["G4 D8 GT-fidelity evidence"]
    A1["A1 Observed patterns"]
    A2["A2 Provisional abductive candidates"]
    A3["A3 Candidate review"]
    A4["A4 QC-to-PT handoff fixture"]
  end

  subgraph PT["process_tracing"]
    P1["P1 Source packet / research design"]
    P2["P2 Rival hypotheses + predictions"]
    P3["P3 Diagnostic evidence testing"]
    P4["P4 Comparative support + sensitivity"]
    P5["P5 PT export"]
  end

  subgraph WB["mixed_methods_workbench"]
    W1["W1 Shared contracts"]
    W2["W2 QC adapter"]
    W3["W3 PT adapter"]
    W4["W4 Estimand-preserving synthesis"]
    W5["W5 Review/report shell"]
    W6["W6 Cross-case/statistical eligibility"]
  end

  Q0 --> Q1 --> Q2 --> Q3 --> Q4 --> Q5 --> Q6 --> Q7 --> Q8
  Q2 --> Q9
  Q4 --> Q9 --> Q10
  Q5 --> Q9
  Q6 --> Q10
  Q3 --> G1 --> G2 --> G3 --> G4
  Q5 --> A1 --> A2 --> A3 --> A4
  Q8 --> W1
  A4 --> W2
  P1 --> P2 --> P3 --> P4 --> P5 --> W3
  W1 --> W2 --> W4 --> W5
  W1 --> W3 --> W4
  W4 --> W6
```

## Capability Table

| ID | Capability | Owner | Depends on | Current status | Success criteria | Verification / artifact | Claim licensed when passing |
|---|---|---|---|---|---|---|---|
| Q0 | Corpus provenance manifest | QC | none | Partial: public-source records exist; no ignored local corpus is assumed | A selected corpus has source, rights, scope, hashes, and handling restrictions recorded without exposing restricted contents. | Public run/benchmark records and a future corpus manifest | Inputs can be handled deliberately; this does not make them sanitized, publishable, representative, or valid. |
| Q1 | Ingestion + `ProjectState` | QC | Q0 for shareable/evidence corpora; none for local synthetic smoke | Implemented | Supported file types load into one typed state; failures are explicit. | deterministic tests; `project run` smoke/e2e | Software can ingest and persist project state. |
| Q2 | Span anchors + document hashes | QC | Q1 | Mostly met | Evidence quotes resolve to document ID, char offsets, and hash; unresolvable/ambiguous quotes are dropped or warned. | `make bench` D1; `verify_grounding` | Evidence is inspectable and anchored, not methodologically validated. |
| Q3 | Segment universe + coverage denominator | QC | Q1, Q2 | Met in exhaustive mode; partial by default | Every segment has a stable ID and offsets; exhaustive mode records `coded` / `no_code` / `not_examined`. | `make bench` D2; `project run --exhaustive` | Coverage denominator exists; not code validity. |
| Q4 | Code applications + codebook | QC | Q2, Q3 | Implemented | Codes and applications preserve provenance, anchors where available, and codebook version. | unit/e2e tests; exports | Software coding workflow exists; not application correctness. |
| Q5 | Claim ledger + corpus scope | QC | Q2, Q4 | Mostly met object layer | Every substantive assertion can be represented as a typed claim with scope, support status, anchors, contrary anchors, and review state. | `project claims`; API/MCP; `make bench` claim-anchor coverage | Claims are inspectable and scoped; not true or human-retained. |
| Q6 | Review/adjudication packets | QC | Q4, Q5 | Partial | Codes, applications, claims, relationships, negative cases, and abductive candidates can be sampled/reviewed through typed packets and decisions. | adjudication sample/protocol/response preflight commands | Review workflow exists; not expert validity until populated. |
| Q7 | Evaluation evidence D1-D10 | QC | Q2-Q6 | Phase 0 substrate built; populated evidence mostly missing | D3/D4/D6/D7/D8/D9/calibration protocols are frozen, populated, preflighted, scored, and caveated. | `docs/EVALUATION_HARNESS.md`; `make bench`; benchmark artifacts | Per-dimension evidence only, never blanket SOTA. |
| Q8 | Trusted QC evidence package | QC | Q5-Q7 | Partial | Export contains scope, claims, anchors, caveats, hashes, review state, and benchmark/evaluation references. | export manifest + publish preflight + scorecard package | Package can support downstream review; not causal proof. |
| Q9 | Source-steppable visual analysis | QC | Q2, Q4, Q5 | Implemented; Plan #333 complete | A researcher can compare direct code counts across documents, distinguish segment-derived co-occurrence from asserted relationships, and follow direct coded events in exact source-character order under explicit units/denominators, then step each aggregate/event down to verified or honestly unanchored source records; corrupt references fail loudly. | typed matrix/relationship/sequence projectors and APIs; retained browser flow; persisted reviewer-demo observation; signed-off participant-focus Open Science comparison on the existing route | Bounded visual-analysis software workflow exists; not code correctness, prevalence, elapsed time, usability, or validity. |
| Q10 | Researcher analysis workflow | QC | Q6, Q9 | Implemented; Plan #333 complete | A selected theme connects through typed identity joins to evidence and existing analytic artifacts, a deterministic attention queue reaches exact review targets, retained evidence/memos preserve provenance, saved Boolean/proximity queries rerun over compatible canonical segments, model-layer direct-code prevalence compares explicitly configured unique subjects without inferred identity, and one source's coded events can be followed in exact source order. | implemented theme/attention, collection, saved-query, case/attribute, source-sequence, walkthrough, and write-up API/browser flows; signed-off real run-and-compare walkthrough; canonical `2 / 2` versus `1 / 2` comparison; Avery three-event sequence; repository and desktop/mobile browser gates | Bounded researcher navigation/workflow exists; human-prevalence, workflow-superiority, population, elapsed-time, or methodological-validity claims remain unavailable. |
| Q11 | Standalone corpus workspace | QC | Q1, Q9, Q10 | Implemented | A researcher uploads their own TXT/MD/DOCX/PDF/RTF documents or picks a bundled sample, starts analysis without a CLI, follows persisted stage progress, retries a failed run, and opens the evidence matrix and sourced write-up. | Plan #348; hosted 25-document, 534,400-character Open Science pilot completing all seven stages | Browser-driven analysis workflow exists; not usability or methodological validity. |
| Q12 | Human-model calibration, IRR, and stability | QC | Q4, Q6 | Implemented | A frozen calibration packet can be coded blind and then assisted, yielding separate blind-fidelity and assisted-review readouts; inter-rater reliability and multi-run codebook stability are computed and persisted. | `project calibration-*`, `project irr`, `project stability`; persisted `calibration_runs`, `irr_result`, `stability_result` | Agreement and calibration measurement exists for the evaluated scope; not expert validity. |
| T1 | **GT theory development for a researcher's own corpus** | QC | G1, G2 | **Partial — development runs on any corpus, persists on `ProjectState`, and is produced by `project run --develop-theory` (2026-09-06); appraisal, revision and the theory report remain demo-only** | A researcher's own GT run produces typed propositions, appraisal for fit and counterevidence, category-adequacy questions, revision, and a source-linked theory report — not only open codes, axial relationships, core categories, and a theoretical model. | `grounded_theory_development.py` is imported by **zero** pipeline stages; reachable only from the demo, the API, and one-off scripts over the pinned corpus | Nothing yet for a user's own corpus. Closing this finishes the repository. |
| G1 | GT-inspired constant comparison on canonical segments | QC | Q3, Q4 | Implemented | GT path consumes canonical segments and preserves one denominator. | GT tests; segment compatibility tests | GT-inspired coding substrate exists. |
| G2 | Category diagnostics | QC | G1 | Partial | Category property/dimension/application/document support is reported separately from codebook stability. | saturation diagnostics; `make bench` | Diagnostic guidance exists; not saturation proof. |
| G3 | Theoretical sampling protocol/results | QC | G2 | Protocol/package substrate built; populated execution missing | Protocol, candidate package, selected result, and preflight are run on real or shareable data. | theoretical-sampling validate/export/preflight commands | Sampling workflow evidence, not adequacy by itself. |
| G4 | D8 GT-fidelity evidence | QC | G1-G3, Q7 | Protocol substrate only | Expert rubric outcomes under a pre-registered protocol pass the stated criteria. | D8 protocol/result/preflight/scorecard package | Stronger GT-fidelity claim for the evaluated scope. |
| A1 | Observed patterns | QC | Q4, Q5 | Implemented | Cross-document/pattern outputs are first-class descriptive records with anchors where available. | `project patterns`; API/Markdown | Descriptive pattern accounting only. |
| A2 | Provisional abductive candidates | QC | A1, Q5 | Implemented opt-in | Candidates retain source pattern IDs, rivals, implications, evidence gaps, confidence caveats. | `project run --abductive`; candidate read surfaces | Hypothesis-generation surface only. |
| A3 | Candidate review | QC | A2, Q6 | First slice implemented | Candidates can be listed, approved to `needs_evidence_review`, rejected, or modified in bounded fields. | review API/CLI tests | Governed candidate review, not causal validation. |
| A4 | QC-to-PT handoff fixture | QC | A1-A3, Q5 | Accepted as QC-side fixture | Strict schema exports scope, documents, patterns, candidates, claims, anchors, caveats; rejects PT inference fields. | `make validate-process-tracing-handoff`; consumer review 2026-06-25 | Acceptable adapter input; not runnable PT analysis. |
| P1 | Source packet / research design | PT | external research design, optional Q8/A4 context | Implemented in PT | Research question, focal window, outcome, source candidates, gaps, and pre-specified tests are explicit. | PT source-packet validation | Runnable PT scope exists. |
| P2 | Rival hypotheses + predictions | PT | P1 | Implemented | Mutually discriminating hypotheses and observable predictions are generated/reviewed. | PT pipeline/tests/live runs | Hypothesis space exists, not support result. |
| P3 | Diagnostic evidence testing | PT | P1, P2 | Implemented | Evidence-by-hypothesis likelihood vectors are coherent and validated. | PT pass 3 validation; live run | Diagnostic matrix exists. |
| P4 | Comparative support + sensitivity | PT | P3 | Implemented | Deterministic update, sensitivity, robustness, and caveats are emitted without conflating support with probability of truth. | PT result/report/audit | Comparative within-case support. |
| P5 | PT export | PT | P4 | Planned/needed | Versioned export exposes source scope, hypotheses, comparative support, absence findings, verdicts, and metadata without raw internals. | future `pt_export_v1.json` | PT results can be consumed by workbench. |
| W1 | Shared contracts | Workbench | Q8/A4, P1/P5 stubs | Planning scaffold | Pydantic-style contracts cover source scope, anchors, evidence records, assertions, patterns, hypotheses, and estimands. | `mixed_methods_workbench/contracts/shared_contracts.md`; future tests | Contract readiness only. |
| W2 | QC adapter | Workbench | Q8 or A4, W1 | Planned | QC artifacts map without lossy anchors/caveats and without importing PT internals into QC. | fixture-backed adapter tests | QC evidence can enter workbench. |
| W3 | PT adapter | Workbench | P5, W1 | Planned | PT export maps without flattening comparative support into generic confidence. | fixture-backed adapter tests | PT results can enter workbench. |
| W4 | Estimand-preserving synthesis | Workbench | W2, W3 | Planned | Synthesis shows qualitative support, PT comparative support, and future causal effects as distinct estimands. | review payload tests; concern checks | Mixed-methods synthesis surface exists. |
| W5 | Review/report shell | Workbench | W4 | Planned | User can trace from question -> evidence -> claim/pattern -> hypothesis -> report with caveats visible. | UI/API snapshot or demo fixture | Reviewer workflow exists. |
| W6 | Cross-case/statistical eligibility | Workbench | W4, future data | Dependency subplan | Eligibility criteria decide when QCA/CausalQueries/statistical adapters are appropriate. | future protocol + adapter tests | Cross-case bridge readiness, not effect evidence. |

## Recommended Build Order

1. **T1 — promote GT theory development into the pipeline. This is the
   finish line.** Everything the public demonstration shows for grounded theory
   — propositions, appraisal for fit and counterevidence, category-adequacy
   questions, revision, the source-linked theory report — is produced by
   one-off scripts over the pinned Open Science corpus and is unreachable from
   `project run --methodology grounded_theory`. Until a researcher's own corpus
   yields those objects, the repository demonstrates grounded theory rather
   than doing it. Nothing else below competes with this for priority.
2. **INV-6 completion:** extend negative-case analysis to challenge synthesis,
   perspective, entity, and GT outputs, not only the codebook and
   cross-interview claims. Disconfirmation that cannot reach the theory layer
   undercuts T1's credibility once T1 lands.
3. **QC evidence foundation:** continue Q6-Q8 only when a review/evidence claim
   selects that lane; do not confuse feature execution with methodological
   validation.
4. **Grounded-research legitimacy:** G2-G4 only if the project wants stronger
   grounded-theory claims than "GT-inspired." G3 and G4 have protocol substrate
   but no populated execution.
5. **Abductive reasoning:** A1-A4 stays optional and downstream. Do not let it
   become the main proof layer.
6. **Workbench adapter:** W1-W3 after Q8/A4 and a real PT export exist. Note
   that QC→PT already works (A4) while PT→QC is a pinned fixture replay; P5 is
   the missing half, and it is owned by `process_tracing`, not by this
   repository.
6. **Mixed-methods synthesis:** W4-W6 after adapter tests prove no estimand
   flattening or anchor loss.

## Success-Criteria Policy

Every capability needs two kinds of success criteria:

- **Software success:** the feature exists, is typed, is tested, is agent-drivable,
  and fails loudly.
- **Methodological success:** the feature has frozen inputs, protocols, reviewer
  or benchmark evidence, confidence intervals where relevant, and claim-discipline
  caveats.

Do not promote a capability from "implemented" to "validated" unless the second
bar is met.

## Skill Integration Recommendation

This capability graph methodology should be integrated into `design-plan`, but
as a **reference protocol**, not by bloating the main `SKILL.md`.

Recommended change:

1. Add a `references/capability-dependency-graph.md` file to the `design-plan`
   skill.
2. In the main `design-plan` skill, trigger that reference when a user asks for
   a roadmap, ecosystem plan, multi-repo architecture, product capability order,
   or "what should we build first?"
3. Require the graph for any plan that crosses more than one repo, more than one
   method engine, or more than one evaluation claim.

The reference should require this template:

| Field | Meaning |
|---|---|
| Capability ID | Stable short ID, e.g. `Q5`, `P3`, `W2`. |
| Capability | User-visible or system-level capability. |
| Owner | Repo or subsystem that owns it. |
| Depends on | Capability IDs that must be true first. |
| Current status | Planned, partial, implemented, validated, blocked. |
| Success criteria | Concrete pass/fail or exploratory readout. |
| Verification artifact | Test, command, benchmark, fixture, protocol, or review. |
| Claim licensed | What can be truthfully said after it passes. |

The important addition to `design-plan` is not the table itself; it is the rule:
**later capabilities cannot become central until their dependency capabilities
license the claims they rely on.**

For this project, that rule means abductive reasoning and mixed-methods
synthesis stay downstream of the QC/grounded-research foundations.
