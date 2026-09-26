# Neutral Theory Semantic Contract v9

This disclosed development canary is the provider-compatible successor to the
immutable v8 failure. V8 never reached model generation: the provider rejected
its custom `oneOf` composition. V9 retains predicate-specific family,
temporal, polarity, modality, and total-cardinality constraints using nested
`anyOf`, while runtime validation remains authoritative for participant roles
and node kinds.

Before execution, the harness freezes both the ordinary Pydantic JSON Schema
and the exact strict schema produced by the Codex transport. Provider preflight
requires an object root and rejects residual `oneOf`, `allOf`, `prefixItems`,
and conditional/negative composition keywords.

The protocol permits one disclosed-source call, no retries, and no held-out
execution. Passing would justify independent review only; it would not prove
representative coverage, compiler generality, adoption readiness, researcher
utility, or quantitative-method readiness.

```bash
PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v9_canary.py preflight \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v9_2026_08_05

PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v9_canary.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v9_2026_08_05
```

## Result

The one no-retry v9 call also failed before model generation or semantic
scoring. Replacing residual `oneOf` succeeded, but the provider requires every
object-valued `anyOf` branch to declare `additionalProperties: false`; the
predicate constraint branches inherited that object boundary from their
surrounding relation schema instead of repeating it. No model result, retry,
sign-off, or held-out execution occurred.

The next candidate correction is concrete: render every predicate branch as a
complete closed relation object, while deriving all fields from the same base
relation schema and executable predicate registry. Another call requires
separate authorization and a newly frozen protocol.
