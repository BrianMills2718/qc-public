# Neutral Theory Semantic Contract v10

This disclosed canary is the first attempt authorized to count as a semantic
observation. V8 and v9 are immutable provider-contract failures: neither
reached model generation. V10 renders each predicate variant as a complete
closed `CoreExtractedRelation` object while deriving its fields from the shared
base schema and executable predicate registry.

Provider preflight freezes the exact Codex transport schema and recursively
requires every object to set `additionalProperties: false` and require exactly
its declared properties. It also rejects residual `oneOf`, `allOf`,
`prefixItems`, and conditional/negative composition keywords.

The protocol permits one disclosed-source call, no retry, and no held-out
execution. A pass would request independent sign-off; it would not establish
representative coverage, compiler generality, adoption readiness, researcher
utility, or quantitative-method readiness.

## Result

The one no-retry v10 call again failed before model generation or semantic
scoring. Complete closed branches satisfied the prior provider condition, but
the provider additionally requires an explicit JSON type on a schema narrowed
with `const`; the predicate branches used `const` alone. No model result,
retry, sign-off, or held-out execution occurred.

Any successor must add explicit string types to predicate and relation-family
constraints, explicit string-or-null types to nullable enum constraints, and a
recursive provider preflight for untyped `const`/`enum` leaves before freezing
another protocol.

```bash
PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v10_canary.py preflight \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v10_2026_08_05

PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v10_canary.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v10_2026_08_05
```
