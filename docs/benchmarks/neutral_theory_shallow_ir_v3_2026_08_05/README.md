# Shallow theory extraction IR v3

**Status:** Development canary completed without authorization to select a
fresh held-out case. The compiler probe remains developmental.

## Claim and decision

**Claim:** A model can emit the shallow semantic IR without component IDs,
graph references, roots, or vocabulary bookkeeping, and deterministic code can
compile it into a valid neutral `TheoryVersion` while preserving a material
semantic distinction.

**Decision:** Select one fresh theory only if the disclosed development canary
parses without repair, compiles, passes its exact semantic contract, rejects a
known corruption, retains a complete receipt, and replays deterministically.

This is an exploratory feasibility probe over one interface, not a comparison
with the direct recursive encoder. It cannot establish representative theory
coverage, compiler generality, adoption, migration safety, researcher utility,
or quantitative-method readiness.

## Development canary

The disclosed positive control is a bounded Protection Motivation Theory
statement with one constitutive relation and one inhibiting relation. The
negative control changes `inhibits` to `promotes`; the semantic contract must
reject it. One Terra call is allowed, with no retry and a maximum per-call
budget of $0.50. Missing route, invalid structured output, compilation failure,
semantic failure, absent corruption sensitivity, or incomplete custody makes
the canary invalid and blocks held-out selection.

The frozen package must bind exact hashes for the harness, compiler, carrier,
guide, rendered prompt, and disclosed source. It retains the rendered prompt,
parsed IR or terminal exception, compiled carrier, trace ID, receipt, scoring,
cost, and replay decision.

Development attempt 1 compiled a faithful structure but the evaluator rejected
it for using the guide's correct `influence/process` roles rather than the
evaluator's generic `source/target` assumption, and for nesting two constituents
inside an explicit conjunction. The original prompt, result, receipt, and
protocol remain unchanged. Before any held-out selection, development protocol
v2 amends only the deterministic scorer to compare recursive referents and the
guide's canonical roles. It allows one final development call with no retry.

Development attempt 2 also compiled and preserved the intended recursive
meaning, but the extractor emitted redundant terms such as
`core_constitutes` and `core_influence` inside the already-`core` namespace.
Those terms violate the encoding guide's canonical vocabulary, so the frozen
scorer correctly returned `revise_before_heldout`. The exact prompt, parsed IR,
compiled carrier, receipt, and readout are retained in the v2 artifacts.

The resulting implementation revision adds a declarative core
predicate-to-role registry at the IR validation boundary. It rejects
noncanonical core predicates and role signatures before compilation while
leaving non-core namespaces open to domain-specific terms. This correction is
covered by provider-free regression tests; it does not retroactively turn the
failed frozen canary into a pass and does not authorize a held-out selection.

## Fresh held-out boundary

Only after a passing development canary and a new harness-freeze commit will a
fresh theory be selected. It must not appear in the repository's existing
theory fixtures or benchmark artifacts. It must expose at least one structure
beyond a simple binary relation—nested relation participation, exact
qualification, nontrivial grouping, formal expression, or cross-proposition
reference—and have a stable scholarly source.

The held-out run will use one encoder and one blind reviewer. It continues only
if the IR parses without repair, the compiler closes the graph, a frozen
source-specific semantic contract passes, a corruption fails, and the reviewer
recovers every material distinction from compiled structure without source
prose. Any correction after seeing that case requires a new untouched case.

No held-out result may drive even this narrow continue decision without an
independent execution-based eval-decision sign-off.

## Development reproduction

```bash
PYTHONPATH=$PWD /home/brian/code/qualitative_coding/.venv/bin/python \
  scripts/run_theory_shallow_ir_canary.py verify \
  --artifact-dir \
  docs/benchmarks/neutral_theory_shallow_ir_v3_2026_08_05
```
