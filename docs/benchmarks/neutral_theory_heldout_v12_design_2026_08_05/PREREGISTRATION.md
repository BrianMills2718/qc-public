# Preregistration: Neutral Theory Held-Out v12

Status: **design only; case unselected; execution unauthorized**  
Stage: exploratory one-case capability probe  
Design date: 2026-08-05 (America/Los_Angeles)

## Decision and falsifiable claim

```text
claim:
  At the frozen v12 boundary, one zero-retry encoding of one genuinely unseen
  eligible theory source can parse without repair, compile deterministically,
  preserve every independently preregistered material semantic obligation,
  avoid unsupported material assertions, and reject every registered semantic
  corruption while accepting only registered representational invariances.

decision:
  If and only if every validity and semantic gate passes, request independent
  sign-off on whether the result warrants designing a small multi-case pilot.
  Otherwise revise or stop the representation/evaluator without rerunning this
  case.

unit of analysis:
  One theory source package selected after the design, evaluator, prompt, and
  transport contract are frozen.

population and intended users:
  The eligible remainder of the expert-reviewed OBMS 76-theory corpus, used as
  a bounded source pool for a semantic extraction probe. The intended user is
  an SQA researcher inspecting a loss-aware theory representation. OBMS is a
  source and prior encoding, not an interoperability target or ground truth.

baseline:
  No comparative baseline. The frozen v11 disclosed development control is the
  build-adequacy/positive control; empty, malformed, and semantically corrupted
  carriers are known-bad controls.

minimum useful quality:
  All gates are binary and conjunctive. One missed obligation, unsupported
  assertion, accepted corruption, rejected invariance, custody defect, repair,
  retry, or incomplete trace fails the case.

continue / revise / stop:
  Continue only to independent sign-off for multi-case PILOT DESIGN.
  Revise on a valid execution with any semantic failure; burn the case.
  Stop before execution if the selected case is not expressible in the frozen
  core profile or its gold contract is ambiguous or vacuous.

non-claims:
  Representative coverage; general compiler validity; superiority over OBMS or
  another representation; adoption or migration readiness; researcher utility;
  extraction from arbitrary papers; quantitative/SEM readiness; methodological
  validity; or a preregistered pass for v11.
```

Empirical evaluation is warranted because the remaining uncertainty is whether
the corrected model-facing boundary generalizes to one source it did not shape.
This is not a candidate comparison: implementing a second representation would
not isolate the uncertainty and would not change the immediate decision.

## System under test and frozen baseline contract

Before selection, the executor must freeze and hash:

- repository commit and clean Git status;
- `CoreTheoryExtractionIR`, deterministic compiler, neutral carrier, encoding
  guide, case-neutral evaluator, prompt renderer, response schemas, and harness;
- provider/model identifier, reasoning level, maximum calls, retries, and spend;
- the v11 positive-control input/result and every registered corruption and
  invariance transform; and
- this preregistration, `design_protocol.json`, and
  `oracle_contract.schema.json`.

The encoder receives only the selected authoritative source, canonical concept
keys, source/theory identifiers, and the frozen encoding guide. It must **not**
receive the gold obligations, expected relations, required-meaning-unit hints,
OBMS triples, selector notes, evaluator rubric, or corruption definitions.
This removes the answer-bearing guidance present in the disclosed v11 control.

The current `core` registry is the capability boundary. If faithful encoding
requires an unregistered predicate, role, component type, or semantic force,
the selector marks the case `ineligible_after_selection`; no model call occurs
and the design must be reconsidered. The registry may not be expanded after
seeing the case.

## Case population, selection, and leakage control

### Source population

The selector starts from a pinned byte-for-byte snapshot of the 76-theory OBMS
index, finalized diagram/data artifact, relationship guide, and the primary
publication. Eligibility requires:

1. the normalized theory title and source bytes do not appear in tracked repo
   history, prior benchmark packages, prompts, or `llm_client` traces;
2. the case is not Theory of Planned Behaviour, Change Theory, Social Cognitive
   Theory, Diffusion of Innovations, Protection Motivation Theory, Multiple
   Streams, Sensemaking, the SQA Open Science fixture, or any synthetic semantic
   control;
3. the source states at least two independently reviewable propositions;
4. at least one proposition contains a directional, causal, functional,
   temporal, feedback, constitutive, descriptive, or scoped relation supported
   by the frozen core registry;
5. another proposition materially refers to a prior proposition, asserted
   process, or asserted configuration, so outcome/reference role and linkage
   are testable; and
6. two independent annotators can produce a non-vacuous gold contract without
   unresolved source/OBMS disagreement.

This purposefully enriches for the failure classes under test and is not a
representative sample of the 76 theories. If fewer than ten eligible theories
remain, selection is invalid and the case is not chosen.

### Independent selection and custody

After the code/design freeze, a selector who did not implement the carrier,
compiler, prompt, or evaluator:

1. builds and hashes the sorted eligible manifest;
2. generates a fresh 32-byte random seed and records its SHA-256 commitment;
3. selects `sha256(seed || manifest_sha256) mod eligible_count`;
4. records the seed, selected index, manifest hash, source hashes, exclusions,
   and leakage-search evidence in `selection_receipt.json`; and
5. withholds the selected source and all case-specific artifacts from the
   implementation agent until the execution package is frozen.

The selector and gold annotators must not send the case through an LLM. The
executor may see the source only at the execution boundary and may not change
code, prompt, schema, oracle, thresholds, or controls afterward.

### Gold annotation

Two independent annotators read the authoritative source and OBMS artifact,
then separately instantiate `oracle_contract.schema.json`. They reconcile only
after both drafts are saved. Every final obligation must cite exact source
spans and state whether OBMS agrees, adds an interpretation, or conflicts.
Unresolved material disagreement invalidates the case before any model call.

The final gold contract uses semantic keys, not generated proposition or
component IDs. Proposition order is non-semantic unless the source explicitly
asserts order. OBMS is corroborating expert-reviewed prior work, not ground
truth; source text wins only when the adjudication records why.

## Failure-mode taxonomy

| Class | Expected prevalence | Severity | Exposure/control |
| --- | --- | --- | --- |
| Identifier/order overfitting | Common serialization variation | High false failure | Rename all graph IDs; reorder propositions with references rebound; reorder unordered members. All must pass. |
| Outcome/reference-role swap | Plausible structural error | Critical | Swap contributor/outcome or equivalent case roles. Must fail. |
| Polarity/family strengthening | Plausible semantic drift | Critical | Flip polarity or strengthen/weaken relation family. Must fail. |
| Broken cross-reference | Plausible graph error | Critical | Point at the wrong proposition, denotation, or version. Must fail. |
| Lost grouping/scope/order | Case-dependent | Critical | Mutate the selected collection, qualifier, or temporal obligation. Must fail when present. |
| Missing material assertion | Plausible omission | Critical | Drop each obligation individually. Every mutation must fail. |
| Unsupported added assertion | Plausible hallucination | Critical | Add one material relation absent from gold. Must fail. |
| Core-profile mismatch | Unknown until selection | Invalid run | Selector marks case ineligible; no call. |

No aggregate score may average away a critical failure.

## Oracle and judgment contract

The primary oracle is a case-neutral evaluator consuming the independently
authored gold contract. It compares semantic signatures and referential
closure, never literal generated IDs or proposition array positions.

| Construct | Method | Scale | Threshold | Uncertainty | Failure action |
| --- | --- | --- | --- | --- | --- |
| Material semantic fidelity | All gold relations, collections, qualifiers, expressions, and cross-references match by semantic keys, roles, force, polarity, modality, scope, and version pin. | Binary plus per-obligation rows | 100% obligations pass | One-case probe; report every row, no CI | Revise; burn case |
| Unsupported assertion avoidance | Compare every material generated signature against gold or an explicitly allowed equivalent. | Count | 0 unsupported assertions | One case | Revise; burn case |
| Referential integrity | Resolve every graph and proposition reference after arbitrary ID renaming/order changes. | Binary | Pass | Deterministic | Invalidate semantic pass |
| Invariance acceptance | Apply every registered harmless transform. | Binary per transform | All pass | Deterministic | Fix evaluator before any case selection, or invalidate run |
| Corruption rejection | Apply every registered material mutation, including outcome/role, polarity/family, and cross-reference controls. | Binary per mutation | All rejected for declared reason | Deterministic | Fix evaluator before selection, or revise after execution |
| Transport validity | Strict provider schema, parse without repair, deterministic compile/replay, complete trace and receipt. | Binary | All pass | Deterministic | Invalid run; no quality score |

The evaluator must prove, on the v11 positive fixture before selection, that it:

- accepts consistent proposition/component renaming;
- accepts proposition reordering only when all references remain bound;
- accepts unordered collection-member reordering;
- rejects contributor/outcome role swaps;
- rejects contribution polarity and relation-family mutations;
- rejects wrong proposition target, denotation, and version pins;
- rejects every single-obligation deletion; and
- rejects an unsupported extra material relation.

A human adjudication is allowed only for an equivalence class explicitly
unresolved by the case-neutral evaluator. It cannot convert a deterministic
failure into a pass. Any such adjudication makes the outcome `revise` and may
inform a new development fixture, never a rescore of this case.

## Execution and full-trace contract

Execution is not authorized by this design. If later authorized, the matrix is:

| Stage | Calls | Input | Required output |
| --- | ---: | --- | --- |
| Provider-free preflight | 0 | Frozen v11 control and transforms | All build, positive, invariance, corruption, schema, and replay checks pass |
| Held-out encoder | 1 maximum | Source + canonical concepts + guide only | One structured IR; no repair |
| Deterministic evaluation | 0 | Saved raw/parsed output + independent gold | Obligation rows, unsupported assertions, control results, compile/replay result |
| Independent decision sign-off | 0 model calls in the run | Immutable package | Separate five-gate verdict before any consequential decision |

The held-out call uses `codex/gpt-5.6-terra`, medium reasoning, zero retries,
and a maximum marginal spend of USD 0.50 so v11 is the nearest operational
baseline. Any model substitution requires a new design freeze. `llm_client`
must retain the fully rendered prompt, schema, raw response, parsed response,
model/provider, trace/logical call IDs, token receipt, cost, timing, finish
reason, errors, and retry count. Tool calls are prohibited.

The intended trace ID is
`qualitative_coding/theory-semantic-contract-v12-heldout/encoder`. Duplicate
logical calls, missing terminal state, a retry, repair, or an unregistered call
invalidate the run.

## Preregistered readout and invalid-run rules

Primary outcome: `passed_all_semantic_and_validity_gates` (boolean).  
Secondary diagnostic output: per-obligation and per-control pass/fail rows,
unsupported assertion count, parse/compile/replay status, latency, tokens, and
cost. Secondary output cannot override the primary outcome.

Allowed outcomes:

- `continue_to_independent_signoff_for_pilot_design`: every gate passes;
- `revise_without_rerun`: provider execution is valid but any semantic or
  control gate fails;
- `invalid_no_semantic_conclusion`: readiness, custody, provider, trace,
  receipt, schema, parse, repair, or replay boundary fails; or
- `stop_representation_boundary`: the independently selected case is
  inexpressible or gold annotation remains materially ambiguous before call.

If the selected source reaches a rendered prompt or provider request, the case
is burned regardless of whether generation begins. It may become a development
fixture but can never be reused as held-out evidence. A pre-selection failure
does not burn a case because none exists. A post-selection failure before the
source is rendered may retain the case only if custody logs prove that no
implementation agent, prompt, trace, or provider saw it; reuse still requires
fresh independent approval.

No retry is permitted. No threshold, oracle, case, exclusion, transform, or
decision rule may change after selection. Post-run analyses must be labeled
exploratory and cannot change the frozen outcome.

## Artifact layout and reproduction

The future execution package must contain:

```text
README.md
PREREGISTRATION.md
design_protocol.json
oracle_contract.schema.json
freeze_manifest.json
eligible_manifest.json
selection_receipt.json
case_source.json
gold_annotator_a.json
gold_annotator_b.json
gold_contract.json
rendered_prompt.txt
provider_response_schema.json
raw_response.json
parsed_ir.json
compiled_theory.json
control_results.json
run_summary.json
INDEPENDENT_SIGNOFF.md
```

The freeze manifest must provide SHA-256 values for every pre-execution input
and the exact repository revision. A future verifier must reproduce the
compiled theory and every score from saved artifacts without an LLM call.

## Acceptance criteria and present evidence grade

| Criterion | Evidence class | Current grade | Required before execution | Producer / verification |
| --- | --- | --- | --- | --- |
| Build adequacy | Deterministic | Partial: v11 strict boundary exists | Case-neutral evaluator and frozen v12 harness green | Implementation agent; focused tests |
| Positive control | Deterministic | Pass on v11 fixture | Pass under generic oracle | Focused test command in freeze manifest |
| Negative/corruption controls | Deterministic | Partial: non-occurrence only | All taxonomy controls reject, including outcome/role, polarity/family, and linkage | Focused test command in freeze manifest |
| Representative execution | Empirical | Not applicable | One enriched case remains explicitly nonrepresentative | Readout disclosure |
| Fresh held-out execution | Empirical | Missing | One independently selected case, one call | Later separate authority |
| Leakage/custody | Provenance | Missing | Manifest, search evidence, selector receipt, source hashes | Independent selector |
| LLM trace | Runtime | Missing | Complete single-call zero-retry trace | `llm_client` observability + verifier |
| Cost/latency | Runtime | Missing | Exact receipt; <= USD 0.50 | Saved run summary |
| Artifact replay | Deterministic | Missing | Byte-bound provider-free reproduction | Future verify command |
| Decision sign-off | Independent | Missing | Five-gate review after execution | `eval-decision-signoff` |

The design is complete when these requirements are frozen and independently
reviewed. Execution remains blocked until the generic oracle/harness exists,
all provider-free controls pass, the design receives independent pre-execution
review, and the user separately authorizes selection and the one model call.

