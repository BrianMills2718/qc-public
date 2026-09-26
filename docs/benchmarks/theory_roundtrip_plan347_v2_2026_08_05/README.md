# Plan #347 Theory Round-Trip Readout

## Decision

**Revise the encoding contract before reviewer reconstruction or a second
theory fixture.** Both independent encoders failed the frozen semantic gate.
Under the pre-registered rule, reviewer calls did not run and the result cannot
be reported as a partial pass.

This is a bounded failure of encoding invariance over P1, P3, P5, and P6. It is
not evidence that proposition-centered representation is impossible or that the
underlying qualitative theory is wrong.

The frozen target was the adopted grounded-theory representation at commit
`edc12208`. This result does not evaluate the later disposable neutral-core
prototype introduced by commit `2a074cbc`.

## Execution

| Role | Model | Result | Observed usage |
|---|---|---|---|
| Encoder A | `codex/gpt-5.6-terra` | Failed semantic gate | 18,399 tokens |
| Encoder B | `codex/gpt-5.6-luna` | Failed semantic gate | 16,835 tokens |
| Reviewer A | Not run | Blocked by encoder gate | 0 calls |
| Reviewer B | Not run | Blocked by encoder gate | 0 calls |

Both completed calls were `subscription_included` with observed marginal cost
`$0.00`. The result package retains exact prompts, structured outputs, trace
IDs, token accounting, and reproducible deterministic scores.

## What the failures mean

### P1 — core distinction survived, normalization did not

Both encoders classified P1 as constitutive and disallowed causal projection.
They nevertheless encoded its record contents as a configuration, omitted the
required evaluative-function role, and used a descriptive-bundle configuration
where the adopted root proposition has no material group. Encoder A also marked
the proposition necessary. The representation therefore did not round-trip as
the required role-labeled n-ary proposition.

### P3 — neither encoder represented actual movement

Encoder A retained an ordered temporal label; Encoder B retained possible
movement language. Neither created a sequence with an origin, later
destinations, and a minimum of two states. Both treated practical supports as a
static bundle and encoded the non-progression boundary as insufficiency rather
than a block on inevitable progression. The most important P3 structure was
therefore absent.

### P5 — the two encoders failed in different ways

Encoder A produced a nested deliberative relation but causalized both the root
and nested relation, changed the temporal form to atemporal, and allowed causal
projection. Encoder B retained noncausal language but removed the nested
deliberative mechanism entirely and represented the proposition as atemporal
functional enablement. This is the clearest encoding-invariance failure.

### P6 — boundary survived, bundle semantics did not

Both encoders retained functional enablement, possible modality, and the
explicit statement that access alone is insufficient. Both nevertheless used
`conjunction`/`all_of` for the access attributes rather than a descriptive
bundle with no truth-cardinality, and neither preserved the separate circulation
process role. The exact failure predicted by external review therefore occurred.

## Class-level diagnosis

The typed carrier can store the intended structures, but the encoding method is
under-specified. Independent encoders lack a normative decision procedure for:

- relation-type precedence, especially processual versus functional and causal;
- when a list is a descriptive bundle rather than a conjunction;
- when movement requires a first-class sequence rather than a process label;
- when a process must be reified as a nested relation; and
- which predicate-specific roles are required rather than optional paraphrases.

The next correction should be a compact, general encoding manual and deterministic
normalizer—not proposition-specific prompt hints or another ontology expansion.
A fresh protocol must then test the revised method. The current v2 result remains
failed and must not be relabeled after that revision.

## Reproduction

```bash
PYTHONPATH=$PWD .venv/bin/python \
  scripts/run_theory_roundtrip_evaluation.py verify \
  --artifact-dir docs/benchmarks/theory_roundtrip_plan347_v2_2026_08_05
```

Expected result:

```json
{
  "decision": "revise_representation",
  "passed": false
}
```
