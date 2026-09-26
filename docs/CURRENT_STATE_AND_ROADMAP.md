# Current State and Roadmap

**Status:** Canonical product status and execution direction
**Updated:** 2026-09-06
**Latest completed lane:** Plan #348 delivered the browser-only, persistent
workspace for user-owned qualitative corpora and its representative hosted
pilot.
**Declared finish line (owner decision, 2026-09-06):** this repository is
finished as a *grounded-theory tool*. The next lane is `T1` in the
[Capability Dependency Graph](CAPABILITY_DEPENDENCY_GRAPH.md): promote GT theory
development — propositions, appraisal, revision, theory report — out of the demo
scripts and into the pipeline, so a researcher's own corpus produces them.
No implementation plan is written for T1 yet.

**The current lane is not T1.** It is `NYC-QC-1`, on branch
`nyc-crz-six-hearing-qc`, and it is owned by `mixed_methods_workbench` rather
than by this repository. Brian approved Path A there on 2026-09-06
(`docs/runs/2026-09-06-state-assessment-and-next-agent-brief.md`), sequencing
`NYC-QC-1` → `NYC-INTEGRATE-1` → `NYC-MVP-REVIEW-1` ahead of that repo's
shared-action refactor. `NYC-QC-1` runs a bounded QC Describe over six frozen
hearing transcripts: it *uses* existing QC capability rather than building new
capability, so it does not compete with `T1` for the same work — but it is the
QC lane that is live right now, and `T1` should not start while it is open. Its
work graph is `docs/plans/5_nyc_crz_qc_work_graph.json`.


### Adopted finish execution direction (2026-09-10)

Brian approved the bounded finish route on 2026-09-10. Close `NYC-QC-1` first
with the authentic six-hearing run, human review, exact source/anchor custody,
and a real QC-to-Workbench producer contract. Then complete the Workbench-owned
`NYC-INTEGRATE-1` and `NYC-MVP-REVIEW-1` sequence before returning here for
`T1`. T1 is promotion, not reinvention: move the already demonstrated GT
appraisal, category-adequacy, revision, and source-linked theory report into
ordinary researcher-owned project execution. After that declared finish line,
strengthen INV-6 so negative cases can challenge higher-order GT/theory output.

Reliability work stays outcome-bound. Generic structured-output retry, attempt
custody, and cost accounting belong in `llm_client`; QC owns deterministic
domain contracts and source semantics rather than a second retry framework.
The approved additional model-spend envelope is $3 for the remaining NYC lane
and $3 for T1. Architecture cleanup, UI-template migration, and orchestration
replacement remain deferred unless authentic execution shows they block this
finish route.

Process-tracing integration is a later goal for this repository, but the seam is
already half-built and is owned by the workbench; see the capability graph. The standalone workspace
remains separate from the public demonstration
and from the eventual mixed-methods integration. It is distinct from the paused
theory-testing and neutral-theory evaluation lines: no new Process Tracing,
prediction, or v12 evaluation run is active.

This document answers three questions only: what exists, what the current
direction is, and what should happen next. Completed-plan detail belongs in the
[Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md).

## Product state

Super Qualitative Analysis is a working qualitative and mixed-methods research
prototype with a public, no-login demonstration. It can ingest source material,
run structured qualitative analyses, persist source-bound analytic objects,
and render an evidence-steppable researcher workflow.

### Implemented researcher capabilities

- Configurable research goal, questions, corpus scope, intended use,
  interpretive focus, outputs, and non-claims.
- Thematic, qualitative-content-analysis, open, mixed, and closed coding paths.
- Code hierarchy and code-by-document comparison with full-context passages and
  source-bound semantic emphasis.
- Findings decomposed into inspectable propositions with supporting,
  qualifying, challenging, and other-reviewed evidence accounting.
- Participant and case summaries, positions, cross-case patterns, concept
  boundaries, relationships, mechanisms, contradictions, and negative cases.
- Corpus-wide question answering constrained to accepted analysis and exact
  source passages.
- Readable report and paper surfaces generated from accepted analysis objects.
- Human review and revision, analytic memos, claim ledgers, source-cited
  exports, and process-tracing handoff objects.
- A standalone browser workspace where a researcher uploads their own documents,
  including TXT, Markdown, DOCX, text-based PDF, and RTF; starts analysis without
  a CLI; follows persisted stage progress from the initial preparing state;
  retries a failed run; and opens the completed evidence matrix and sourced
  write-up. It also offers quick (3-interview) and full (25-interview) Open
  Science sample-corpus presets from the bundled CC BY-SA 4.0 released source.
- A completed hosted representative pilot over 25 Open Science interviews
  (534,400 source characters): seven persisted stages, 16 codes, 614 verified
  evidence applications, 913 claims, an evidence matrix with source step-down,
  and a sourced write-up. The authentic project and its call trace remain on the
  Mac mini deployment described in Public Demo Operations.

### Grounded-theory and theory capabilities

The 25 released English Open Science interviews demonstrate a fixed-corpus
grounded-theory workflow:

- incidents and constant comparisons;
- categories with properties and dimensions;
- theoretical memos and an integrating core account;
- typed propositions, alternatives, and evidence challenges;
- proposition appraisal for fit, explanatory contribution, variation,
  counterevidence, and revision;
- category-adequacy and next-data questions without equating corpus exhaustion
  with saturation;
- a source-linked theory report and reified theory graph;
- candidate process-tracing and quantitative projections with explicit refusal
  boundaries.
- a P5 theory-testing comparison that turns one accepted proposition into
  competing within-case process-tracing and longitudinal multilevel designs,
  including new-data requirements, observable implications, rivals,
  assumptions, and a reasoned method recommendation.
- a P5 source-fitness readout that exposes two partial retrospective
  disclosure-decision narratives and one contrasting case with exact interview
  passages, permits an exploratory within-corpus process appraisal, and
  explicitly refuses an independent Process Tracing claim from the same corpus.
- a hash-bound return from one new-source Process Tracing case test of P5. The
  case documents relevant burdens, response options, and controlled access but
  cannot distinguish P5 from an established routine; QC therefore retains P5
  as unconfirmed. One unsupported chronology statement separately blocks the
  Process Tracing conclusion from publication until repaired.

The neutral theory carrier is an **experimental candidate**, not an adopted
cross-project standard. It uses five structural constructors plus an executable
semantic vocabulary. Hand-authored and bounded source-to-QC fixtures show that
it can preserve several materially different theory structures, but they do not
establish universal theory coverage.

### Theory Forge / Entman seam

The bounded Entman seam consumes two exact, source-bound claims from a pinned
Theory Forge artifact and maps them deterministically into the isolated neutral
candidate. The public example preserves:

- framing as a constitutive definition rather than a causal claim;
- selection and salience as part of that definition;
- four possible framing functions with no invented minimum cardinality;
- a separate source-binding envelope;
- `passage_unavailable` unless separately supplied source bytes match every
  recorded hash.

It is visible at:

- `/public/theory/entman`
- `/public/theory/entman/deductive-example`

This is one successful seam and one real deductive-coding example. It is not a
general Theory Forge adapter or adoption of the neutral carrier.

### Brumaire theory-testing round trip

A second bounded example carries three theory lenses for the 18 Brumaire coup
through the current accepted Process Tracing result and back to an honest QC
no-verdict view. The replay verifies the exact pre-evidence theory hash,
preserves the three rival identities, keeps method-owned judgments outside the
neutral theory payload, and shows:

- each rival as a reified condition–mechanism–outcome proposition;
- the source and mechanism scope of the historical test;
- an accepted mechanism trace over 82 evidence items and 115 reviewed claims;
- why all 82 final evidence items are post-selection for the refined rivals;
- zero comparative-support rows, zero verdicts, and no adopted theory revision;
- the records most likely to discriminate the remaining rivals.

It is visible locally at `/public/theory/brumaire-roundtrip`, with a typed return
at `/public/theory/brumaire-roundtrip/data`. This is a hash-bound replay of the
current accepted analysis and stable PT export, not proof that PT consumed the
neutral carrier during the original run, a new inference result, or a generic
cross-method adapter.

## Capability boundary

The current capability claim is architectural and methodological:

> Within the demonstrated text-interview workflow, SQA integrates unusually
> broad qualitative-analysis capabilities with source-steppable evidence,
> explicit method and scope, theory development, challenge search, revision,
> and researcher-facing reports and graphs.

Here, SOTA/SOTA+ refers to capability and methodological coverage relative to
current tools and documented practice. It does not independently assert
empirical superiority.

The current system does **not** yet provide:

- a general compiler from arbitrary theory prose or papers;
- an adopted cross-project theory ontology;
- a fitted or validated SEM;
- automatic causal identification;
- a universal theory-testing engine;
- one representation appropriate for every qualitative or quantitative method.

## Current direction

The strategic trajectory is:

```text
qualitative evidence
  -> coding and descriptive analysis
  -> grounded theory or theory-informed propositions
  -> explicit theory representation
  -> evidence appraisal and revision
  -> method selection and theory-testing design
  -> later prediction or intervention analysis when warranted
```

This is the demonstrated explanation-testing route, not a mandatory product
pipeline or build order. The broader system may begin from evidence, an
existing theory, literature, measurements, or a policy decision, and may use
different method combinations.

The first executable theory-testing handoff now exists:

> Starting from frozen P5, Process Tracing tested a named case against newly
> admitted evidence and returned a method-owned, publication-aware appraisal to
> the original theory view.

The result is informative rather than artificially decisive: it retains P5 as
an unconfirmed candidate and identifies the contemporaneous decision evidence
needed to distinguish it from an established-routine rival. This closes the
first real evidence-to-theory loop without pretending that a blocked or
indeterminate method result validates the theory.

## Near-term sequence

1. **Canonical documentation — complete.** Direction, status, methods,
   operations, and history now have distinct owners; superseded review and plan
   narratives have been removed from the active reading path.
2. **P5 theory-testing vertical — implemented.** The report now compares a
   within-case process-tracing design with a longitudinal multilevel
   variable-oriented design and recommends the former as the first test of the
   proposed deliberative mechanism.
3. **P5 source fitness — implemented.** The public theory report now shows what
   the current interviews can support, three exact source-linked candidate or
   contrasting narratives, and the evidence-acquisition agenda required before
   an authentic Process Tracing test.
4. **Cross-view semantic continuity — implemented.** The public report now
   carries `P5 / p5-v1` through a single visible thread spanning authoritative
   proposition prose, a focusable graph node, the evidence appraisal, and the
   method-comparison/source-fitness research design.
5. **Horizontal analytical depth — implemented for P5.** A typed comparison
   matrix now places A18, A23, and the A21 contrast side by side across
   conditions, reported process, reported outcome, comparative role, and the
   evidence still needed for Process Tracing.
6. **New-case theory test and return — implemented.** A named PsychosisBank /
   TalkBank case uses new source evidence to test frozen `P5 / p5-v1`, returns
   an indeterminate method-owned appraisal, and visibly preserves the resulting
   `retain_unconfirmed` theory state and publication block in the QC report.
   A separate DeepSeek model reviewed the frozen case packet and agreed that
   the missing contemporaneous decision trail warrants that limit. Its packet-only
   review, model identity, and caveat appear on the same report page; it did not
   independently retrieve the source documents.
7. **Brumaire theory-to-method replay — implemented locally.** The public QC
   surface shows the supplied theory lenses, the current accepted Process Tracing
   analysis, and its honest no-verdict return: all final evidence is post-selection,
   so no rival ranking or theory revision is presented.
8. **Standalone corpus workspace — representative hosted pilot complete.** A
   browser-started 25-document, 534,400-character Open Science run completed all
   seven stages at the Mac mini share URL. The deployed workflow uses bounded
   document/code-stratified evidence, concurrency three where calls are
   independent, restart-persistent projects and checkpoints, exact source
   anchors, browser retry, an evidence matrix, and a sourced write-up. The
   durable project trace records 157 successful provider calls across all
   attempts, 1,938,011 tokens, and $0.184964. Technical cold-path operation is
   verified; first-visit comprehension by an unfamiliar researcher is now
   observed across four live surfaces (see Current constraints and blockers,
   and the [UI Surface Lineage Gallery](UI_SURFACE_LINEAGE.md)).
9. **Superseded 2026-09-06.** This step previously deferred QC's direction to a
   cross-project architecture stress-test selection. The owner has since
   declared the finish line directly: complete QC as a grounded-theory tool
   (`T1`). QC no longer waits on the methods-atlas comparison to choose its next
   lane.

10. **Finish grounded theory — the completion goal, not the current lane.** `project run --methodology
    grounded_theory` produces open codes, axial relationships, core categories,
    a theoretical model, and memos. It does not produce the propositions,
    appraisal, category-adequacy questions, revision, or source-linked theory
    report that `/public` displays, because
    `qc_clean/core/grounded_theory_development.py` is imported by zero pipeline
    stages. Promoting that layer into the pipeline is the remaining work. See
    `T1` in the [Capability Dependency Graph](CAPABILITY_DEPENDENCY_GRAPH.md).

## Explicit pauses

- The numbered neutral-theory held-out evaluation line, including the proposed
  `v12` protocol, remains paused. No case should be selected and no model call
  should be made without a new user decision.
- No generic neutral-contract adoption or migration is authorized.
- No prediction, intervention, simulation, or decision-analysis integration is
  selected until the cross-project stress-test comparison lands.
- No Theory Forge repository mutation is part of the QC lane.
- Production hardening, generalized custody infrastructure, broad security or
  privacy work, and exhaustive edge-case programs are not current priorities.

## Current constraints and blockers

There is no known technical blocker to sharing the completed standalone
workspace pilot or reviewing the completed P5 loop. The P5 loop's remaining
comprehension and evidence gaps are recorded but do not select the next
architecture increment. The active cross-project uncertainty is which method
vertical provides the most decisive new stress on the general system; the
atlas/dashboard lane owns that comparison.

**First-visit comprehension observation — complete for four live surfaces
(2026-08-18), all named gaps closed as of 2026-08-19.** Four independent
unfamiliar-reviewer passes (Workspace, Public demonstration, the Open Science
run-and-compare route, and the Review & approve surface) replaced the earlier
function-only automated coverage. Full findings, per-surface capability
inventory, confirmed defects, and the best-of-all-worlds composition are
recorded in [UI Surface Lineage Gallery](UI_SURFACE_LINEAGE.md). Headline
results:

- The standalone workspace's guided-tour chassis is the strongest onboarding
  shape of the four and remains the primary entry point; it has two
  confirmed tour defects (see the gallery) but no comprehension-blocking gap.
- **Resolved 2026-08-19.** The public demonstration's manuscript/comparison
  content and the Review & approve surface's calibration/abductive-hypothesis
  content are now both exposed from the standalone workspace: two new tabs
  (Manuscript/Paper, Human Comparison) render the precomputed manuscript and
  human-vs-system comparison directly on `/graph/{project_id}`, and two more
  tabs (Calibration, Abductive Candidates) deep-link into the existing
  `/review/{project_id}` review workspace. Neither required new model spend.
- **Resolved 2026-08-19.** The Open Science run-and-compare route
  (`/demo/open-science`) is fixed, integrated, and has completed a real run
  end to end (12 codes, 67 source applications, $0.0168). See
  [Public Demo Operations](PUBLIC_DEMO_OPERATIONS.md) and
  [UI Surface Lineage Gallery](UI_SURFACE_LINEAGE.md) for the exact
  deployment revision and remaining minor notes (stochastic model-output
  flakiness observed on some runs; `gpt-5.6-luna` is not currently a viable
  default due to an OpenRouter parameter-routing gap, unrelated to credits).

## Stable review paths

**Reachability, verified 2026-09-06.** The standalone workspace on funnel port
`8444` is live. The public demonstration is **unpublished**: funnel port `8443`
now proxies to an unrelated service, so the `/public/*` paths below are served
only by the `qc-public-demo` container on the host loopback (`127.0.0.1:8014`,
healthy), not from any public URL. See
[Public Demo Operations](PUBLIC_DEMO_OPERATIONS.md).

Public demonstration paths (currently host-local only):

- Public landing page: `/public`
- Completed Open Science analysis: `/public/example`
- Open Science theory: `/public/example/theory`
- Open Science theory report: `/public/example/theory/report`
- Entman source-bound theory seam: `/public/theory/entman`
- Entman deductive-coding example: `/public/theory/entman/deductive-example`
- Brumaire theory-test round trip: `/public/theory/brumaire-roundtrip`
- Standalone corpus workspace:
  <https://brian-mac-mini.tail9c321e.ts.net:8444/workspace>
- Standalone workspace completed-analysis walkthrough (guided tour across all
  tabs): `/graph/{project_id}?view=walkthrough`
- Standalone workspace review and approval surface: `/review/{project_id}`
- Open Science run-and-compare route (fixed and verified 2026-08-19; see
  [UI Surface Lineage Gallery](UI_SURFACE_LINEAGE.md)): `/demo/open-science`
- Reviewer-workspace calibration and abductive-hypothesis review, reachable
  from the primary workspace tabs as of 2026-08-19:
  `/review/{project_id}?mode=calibration`,
  `/review/{project_id}?mode=abductive_candidates`

Deployment and rollback procedures are in
[Public Demo Operations](PUBLIC_DEMO_OPERATIONS.md).
