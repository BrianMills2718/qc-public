# Disambiguated core theory schema v5

**Status:** The frozen v5 development canary passed and independent sign-off
licenses only the design of one genuinely fresh held-out evaluation.

## Decision and claim

This exploratory development canary isolates the collection-ordering correction
after v4. It asks whether the recursively typed core schema can elicit either a
valid ordered collection or a valid unordered collection, compile the disclosed
Protection Motivation Theory statement without repair, pass its exact semantic
contract, and reject a known semantic corruption.

The frozen v4 invalid result is the baseline. Provider-free preflight must bind
that failure, reject its inconsistent unordered-with-numbered-members shape for
the intended reason, expose disjoint ordering states in JSON Schema, compile a
canonical positive control, and reject the semantic corruption.

One Terra call is permitted, with zero retries and a maximum budget of $0.50.
No held-out theory has been selected. A pass requests independent execution-
based sign-off before held-out design; it does not itself authorize a held-out
case. A failure blocks held-out work and returns to boundary revision.

This probe cannot establish representative theory coverage, compiler
generality, adoption or migration readiness, researcher utility, or
quantitative-method readiness.

## Result and sign-off

The one permitted Terra call parsed without repair, used canonical terms and a
valid unordered conjunction, compiled deterministically, passed the exact
semantic contract, and caused the declared `inhibits`-to-`promotes` corruption
to fail. The receipt records one zero-retry subscription-included call with
19,292 total tokens. Saved-artifact verification replayed the same passing
decision.

A fresh adversarial verifier independently reran the preflight, 15 focused
tests, saved-result verification, regenerated protocol/schema comparison, and a
read-only trace query. Its [signed-off decision](SIGNOFF.md) permits only
designing a genuinely fresh held-out evaluation. Held-out execution,
representative coverage, compiler generality, adoption, and migration remain
unauthorized.

The protocol field `implementation_freeze_commit=e110e5d3...` identifies the
schema/compiler implementation checkpoint. The later `571b8d18...` commit is
the actual protocol freeze whose recorded hashes match the executed package.

## Evidence contract

The frozen response schema and protocol bind the implementation, harness,
carrier, guide, rendered prompt, disclosed source, prior failed result, model,
budget, trace, controls, and decision rules. The shared `llm_client` trace owns
the rendered messages, raw response, parsed response, timing, usage, and errors.
The local result retains the parsed IR or terminal error, compiled carrier,
receipt when returned, semantic and corruption scores, and replay decision.

## Reproduction

```bash
PYTHONPATH=$PWD /home/brian/code/qualitative_coding/.venv/bin/python \
  scripts/run_theory_core_schema_v5_canary.py verify \
  --artifact-dir \
  docs/benchmarks/neutral_theory_core_schema_v5_2026_08_05
```
