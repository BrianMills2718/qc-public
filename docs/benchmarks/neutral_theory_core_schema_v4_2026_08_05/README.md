# Model-facing core theory schema v4

**Status:** The frozen v4 development canary failed before scoring; no held-out
case is authorized.

## Decision and claim

This is one exploratory development canary for the corrected shallow theory
extraction boundary. It asks whether the recursively typed
`CoreTheoryExtractionIR` can elicit canonical core predicate and relation-role
terms, compile the disclosed source without repair, pass the exact semantic
contract, and reject a known semantic corruption.

The prior v3 canary is the baseline failure: its second no-retry call emitted
redundant `core_*` terms inside the `core` namespace. The v4 response schema
must expose finite canonical enums and reject that preserved prior output during
provider-free preflight.

One Terra call is permitted, with no retry and a maximum budget of $0.50. The
source remains the disclosed Protection Motivation Theory development control;
no held-out theory has been selected. A pass requests independent execution-
based sign-off before even designing the held-out case. A failure returns to
schema revision and blocks held-out work.

This probe cannot establish representative theory coverage, compiler
generality, adoption or migration readiness, researcher utility, or
quantitative-method readiness.

## Result

The one permitted Terra call returned canonical predicate and role vocabulary,
so the v4 enum boundary removed the prior `core_*` failure. Structured parsing
then rejected an internally inconsistent collection: it declared
`ordered=false` while assigning integer order to its members. The response
schema exposed those fields independently even though Pydantic enforced their
relationship only after generation. The frozen result is therefore
`revise_before_heldout`; no retry or independent sign-off occurred.

The post-canary correction replaces that ambiguous model-facing collection
with two explicit recursive variants. Unordered collection members cannot
carry order; ordered collection members must carry positive order and the
existing validator requires a consecutive sequence. Both still compile through
the generic deterministic compiler. Provider-free tests cover the schema and
an ordered compilation path. This correction is not a v4 pass and is not new
authentic model evidence.

## Frozen artifacts

`response_schema.json` records the exact model-facing JSON Schema.
`development_protocol.json` binds the implementation, harness, carrier, guide,
rendered prompt, response schema, source, prior failed result, model, budget,
trace, controls, and decision rules. The run retains the rendered prompt,
parsed IR or terminal error, compiled carrier, full receipt, semantic and
corruption scores, and replayable decision.

## Reproduction

```bash
PYTHONPATH=$PWD /home/brian/code/qualitative_coding/.venv/bin/python \
  scripts/run_theory_core_schema_canary.py verify \
  --artifact-dir \
  docs/benchmarks/neutral_theory_core_schema_v4_2026_08_05
```
