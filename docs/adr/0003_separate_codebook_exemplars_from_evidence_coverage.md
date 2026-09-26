# ADR 0003: Separate Codebook Exemplars From Evidence Coverage

## Status

Accepted on 2026-07-22.

## Context

The default thematic path asks one structured call to discover a codebook and
return normally two `example_quotes` per code. Exact matching turns those
examples into `code_applications`. On the 25-interview Open Science comparator,
this produced 20 grounded applications against 758 independently authored
human applications. Plans #278-#279 rejected a lexical selector after
opportunity-denominator controls, and Plans #280-#281 closed a five-quote
variant after its grounding-acceptance confirmation gate failed.

The current opt-in `--exhaustive` path is not just a larger quote request. It
asks one structured call to discover the codebook and decide all 647 segments.
Its prompt is 177,057 `o200k_base` tokens on the frozen source state before
structured-output overhead, and its empty-codebook/empty-decision lower-bound
response is 5,847 tokens. More importantly, the response schema describes
exactly-once coverage but runtime does not enforce it: duplicates collapse in a
dictionary, extra indexes are ignored, unknown code IDs are filtered, and
missing decisions become warnings. There is no stage checkpoint inside the
all-or-nothing call.

The fixed-codebook D3 runner proves useful orchestration patterns—hash-bound
inputs, checkpoints, batching, exact decision-set validation, budget controls,
and resume—but its domain contract is one speaker-specific label per segment
over a public comparator. Generic thematic coding is multi-label, permits
`no_code`, discovers its own codebook, and must not depend on a gold package.

## Decision

Separate the responsibilities logically and operationally:

1. **Codebook discovery** produces a frozen, hash-bound codebook and grounded
   exemplars. Exemplars explain codes; they are not a corpus-coverage
   denominator.
2. **Coverage application** consumes that immutable codebook and the canonical
   segment universe in bounded, checkpointed batches. It returns exactly one
   decision per supplied segment, where a decision contains zero or more exact
   code IDs.
3. The application boundary fails closed on duplicate, missing, extra, or
   unknown segment/code IDs. A completed exhaustive state may contain only
   `coded` or `no_code`; `not_examined` is honest partial-run state and cannot
   be presented as exhaustive completion.
4. Applications anchor deterministically to the exact source segment. The
   model selects code IDs; it does not regenerate quote text or offsets.
5. Downstream stages receive one stable codebook plus the completed application
   set. Incomplete batch checkpoints are resumable execution state, not
   publishable analytic completion.
6. Retain one meaningful user policy: fast exemplar-oriented analysis versus
   coverage-oriented `--exhaustive` analysis. Quote cap and batch size are not
   user-facing analytic policies. Batch size remains a bounded internal
   parameter selected by preflight and operational evidence.
7. Keep the fast default and current implementation unchanged until the new
   coverage path passes a separately registered real-corpus validation and
   transfer/default evidence gates.

## Invariants, Policy, And Empirical Parameters

**Invariants**

- accepted evidence exactly matches loaded source text and hashes;
- exhaustive completion has exactly one explicit decision for every canonical
  segment;
- the application pass cannot mutate the frozen codebook;
- human comparison material is absent until model outputs are frozen.

**Architecture**

- discovery/exemplars and corpus-wide application are separate responsibilities;
- checkpoints and completeness validation live at the application boundary.

**Product policy**

- `fast`: lower-cost codebook discovery with illustrative evidence;
- `coverage`: higher-cost examined-and-judged segment application.

**Empirical parameters**

- application batch size, concurrency, model/provider route, prompt wording,
  budget, latency, and whether coverage should ever become the default.

## Borrow Versus Build

Borrow:

- canonical segmentation, codebook adapters, source anchoring, claims, pipeline
  context, stage persistence, and downstream stage contracts;
- the fixed-codebook runner's checkpoint metadata, exact decision-set
  validation, no-overwrite, budget, trace, and resume patterns;
- the Open Science source/gold separation and exact-region comparison
  instrument.

Build narrowly:

- a generic multi-label thematic application response and validator;
- a checkpointed batch orchestrator bound to project, corpus, segment-set,
  codebook, model, prompt, and batch hashes;
- atomic promotion from partial checkpoint to completed `ProjectState`.

Do not directly import the D3 runner's speaker roles, one-label constraint,
gold-package dependency, prompt profiles, baseline packages, or retry policy
into the generic pipeline.

## Alternatives Considered

### Tune another example-quote cap

Rejected. Plan #281 failed its frozen confirmation gate, and example count is
not the coverage responsibility.

### Retain the one-call exhaustive path unchanged

Rejected as the target architecture. It couples codebook formation to 647
decisions, has no intra-stage resume, and does not enforce the exact response
cardinality its schema describes. Nominal context fit would not repair those
failures.

### Reuse the fixed-codebook D3 runner directly

Rejected. Its orchestration patterns transfer, but its one-label,
speaker-specific, comparator/gold-bound semantics do not.

### Make exhaustive mode the default now

Rejected. The architecture has no qualifying real-corpus run, stable internal
parameters, transfer evidence, or cost/latency policy.

## Consequences

Positive:

- codebook explanation and evidence coverage become honest, independently
  inspectable contracts;
- exact completion can be enforced and resumed;
- source anchoring no longer depends on generated quote text;
- the product exposes a meaningful speed/coverage choice instead of an
  implementation knob.

Negative:

- coverage mode requires additional calls, tokens, latency, checkpoint state,
  and failure handling;
- a frozen discovery error can propagate across all application batches;
- batch boundaries may create context loss and require operational study;
- the current `--exhaustive` implementation remains only structural substrate
  until replaced and live-validated.

## Supersession Conditions

Revisit the physical two-pass implementation if a future structured-output
mechanism can stream, validate, and checkpoint segment decisions while keeping
the codebook immutable and enforcing every invariant above. Revisit the
fast/coverage product policy only after transferred operational and reviewer
evidence supports a simpler default.

## Non-Decisions

This ADR does not choose a model, provider, prompt, batch size, concurrency,
budget above a safety ceiling, default promotion, quality threshold, XAI-FUNGI
mapping, publication action, or methodological-validity claim.

