# Neutral Theory Semantic Contract v8

This disclosed development canary tests one narrow question: can the v8
model-facing extraction contract preserve a positive scoped state, explicit
scoped non-occurrence via negative `core:occurs_in`, and a same-version
proposition reference without repair?

The provider-free controls also establish the scorer's semantic-equivalence
boundary. Component IDs, component serialization order, and member order in an
unordered `assertoric_all` collection are harmless; changing negative
`occurs_in` to positive is material and must fail.

The protocol permits exactly one call, no retry, with a maximum budget of
USD 0.50. This is a disclosed synthetic development case. It is not held-out
evidence and cannot establish representative theory coverage, compiler
generality, adoption readiness, researcher utility, or quantitative-method
readiness.

## Result

The single no-retry call failed at the provider schema boundary before model
generation or semantic scoring. The Codex Responses route rejected the
response schema because it contained `oneOf`. No receipt-bearing model result,
retry, sign-off, or held-out execution occurred. The saved run summary and
prompt preserve the exact failure. The next correction must express the
provably disjoint predicate variants with provider-supported schema constructs
and preflight the exact provider projection before another separately frozen
call.

```bash
PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v8_canary.py preflight \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v8_2026_08_05

PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v8_canary.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v8_2026_08_05
```
