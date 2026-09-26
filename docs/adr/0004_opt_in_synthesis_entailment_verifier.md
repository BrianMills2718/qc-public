# ADR 0004: Opt-In Synthesis Entailment Verifier

## Status

Accepted on 2026-07-24.

## Context

The synthesis stage already validates source custody and statement-support
identity, but it currently promotes the first model's `AnalysisSynthesis`
candidate immediately. Plans #321–#326 established a separate verifier
contract: exact selected applications form a digest-bound packet; a second
structured model may classify but never rewrite; only a complete `supported`
clause with contributing selected evidence may pass publication.

The verifier passed four visible controls and five independently reviewed,
document-disjoint held-out controls. This is bounded same-class evidence, not
production readiness or a default-promotion result.

## Decision

Add the verifier only as an **opt-in internal pipeline capability**. The default
synthesis path, CLI, API, project schema, and default model remain unchanged in
the first implementation slice.

The eventual opt-in `PipelineContext` configuration is a nested,
`extra="forbid"` `synthesis_entailment_verifier:
SynthesisEntailmentVerifierConfig`:

- `enabled`, defaulting to `false`;
- an explicit verifier `model_name` and `model_justification`;
- an explicit positive per-call `max_budget` no greater than the current
  pipeline call cap;
- an explicit positive `max_output_tokens`;
- `timeout_seconds`, defaulting to 180 seconds; and
- no retry setting: verifier retries are always zero.

When enabled, `SynthesisStage` performs this sequence:

```text
candidate synthesis call
  -> deterministic custody/publication validation
  -> immutable entailment request + digest
  -> separate verifier call
  -> identity + semantic eligibility validation
  -> atomic synthesis/claim/memo promotion
```

The verifier call uses the same pipeline trace ID to preserve one run-level
audit trail, and task `<task_prefix>.synthesis_entailment` to distinguish it
from `<task_prefix>.synthesis`. It uses the verifier configuration's model,
budget, timeout, output cap, and fixed zero-retry policy; it never silently
falls back to the synthesis model or global retry defaults.

Any unavailable, malformed, digest-mismatched, incomplete, unsupported,
partial, ambiguous, or non-atomic verifier result raises before promotion. The
candidate and raw verifier response remain transient/observability data; no
partial synthesis, claim, memo, repair, split, merge, replay, or fallback is
persisted. `AnalysisPipeline` records the existing failed phase result, while
the input `ProjectState` remains unmodified by the synthesis stage.

Existing explicit failed-run resume remains unchanged: after a synthesis-stage
failure it resumes from the already completed relationship stage and produces a
new synthesis candidate/verifier attempt. The verifier itself has no hidden
retry or replay path.

## Alternatives Considered

### Make verification the default

Rejected. The evidence is bounded, runtime cost/latency and failure behavior
have not yet been observed on an integrated synthesis path, and default
promotion needs a later canary and review.

### Reuse the synthesis model and its call options

Rejected. That would make the semantic check inseparable from generation and
could inherit the current default retry, output, and budget behavior.

### Store verifier verdicts in `ProjectState`

Rejected for the first slice. The verdict is a gate, not an analytic artifact;
durable storage needs a separate retention/review contract. Existing shared
client traces and failed-phase errors provide the required bounded observability.

### Repair or split a rejected candidate in the verifier path

Rejected. The verifier has classification authority only. A new synthesis run
or a later explicit review workflow owns any corrective action.

## Consequences

The first implementation is an internal, provider-free opt-in seam with a
two-call execution path only when explicitly enabled. It adds a second
per-call cost and latency but makes semantic failure fail before mutation.

The immediate successor implements the typed configuration, dedicated prompt,
task/options resolver, and atomic stage sequence with provider-free fixtures.
A later separately registered opt-in canary must preflight actual call count,
tokens, cost, and latency before any CLI/API exposure or default-change review.

## Non-Decisions

This ADR does not select a permanent verifier model/provider, expose CLI or API
flags, persist verdict history, split clauses, repair candidates, set a default,
or claim broad semantic accuracy or methodological validity.
