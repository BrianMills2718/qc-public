# Neutral Theory Semantic Contract v11

This disclosed canary follows the immutable v8-v10 provider-contract failures.
V11 adds explicit JSON types to every custom predicate `const` and enum leaf
and freezes the exact schema produced by the Codex transport.

The complete provider-free gate requires an object root, valid nested `anyOf`
branches, no unsupported composition keywords, closed objects with every
property required, nullable optional values, and an explicit type beside every
`const` and enum. The semantic controls separately accept harmless component
IDs/order and unordered `assertoric_all` member order while rejecting a
material non-occurrence polarity change.

The protocol permits one disclosed Terra-medium call, zero retries, a maximum
budget of USD 0.50, and no held-out execution. Passing requests independent
sign-off only; it does not prove representative theory coverage, compiler
generality, adoption readiness, researcher utility, or quantitative-method
readiness.

## Result

V11 passed the provider boundary and completed one structured Terra-medium
generation. The response preserved the positive compliance state, explicit
negative `occurs_in` for reflective learning in the same episode, directional
configuration contribution, `asserted_configuration` denotation, and the same
theory-version pin. The receipt records 22,790 tokens and
subscription-included cost.

The frozen scorer nevertheless returned `revise_before_heldout` because it
required the hand-authored proposition key `scoped_states`; the model used
`asserted_configuration_in_bounded_episode` and referenced that key
consistently. This is a semantic-equivalence gap in the oracle: component IDs
were declared harmless, but proposition IDs were not normalized. The frozen
result remains unchanged. No retry or held-out execution occurred.

The hash-bound `posthoc_corrected_score.json` applies the identifier-neutral
oracle to the saved compiled output without another model call. It passes the
saved output and the expanded proposition/component-ID equivalence control,
while still rejecting the registered polarity corruption. This is post-hoc
diagnostic evidence, not a preregistered v11 pass.

The subsequent [independent sign-off](INDEPENDENT_SIGNOFF.md) permits design
only of one genuinely fresh held-out evaluation. Its adversarial review found
that the current oracle does not reject a wrong contribution outcome or
negative contribution polarity, so the held-out design must preregister those
and the other listed corruption controls. The sign-off does not authorize
held-out execution, adoption, migration, schema generalization, or
reclassification of the post-hoc score as a preregistered pass.

```bash
PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v11_canary.py preflight \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v11_2026_08_05

PYTHONPATH=. .venv/bin/python \
  scripts/run_theory_semantic_contract_v11_canary.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_semantic_contract_v11_2026_08_05
```
