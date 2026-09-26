# Eval-decision sign-off

**Decision:** Treat neutral-core roundtrip v2 as invalid before semantic
scoring; do not continue to a pilot; infer that direct recursive
`TheoryVersion` generation is not yet usable and next test a shallow typed
IR/compiler.

**Eval:** commit `3dabd1a6abbd7503614f08a6cbf94f13ed92a48d`

**Verdict: REJECTED**

## Gates

1. **Validity — FAIL.** Focused execution returned `15 passed`; replay returned
   `invalid_before_scoring`. The actual LLM boundary never produced a valid
   positive-control execution, however, and custody was incomplete: shared
   observability showed six encoder calls, three validation-error terminals,
   and three concurrent peers without terminal records.
2. **Representativeness — FAIL.** Trace timestamps precede the claimed complete
   freeze sequence, multiple unamended executions were collapsed in the
   authored attempt record, and the amended prompt reused exposed heldouts.
3. **Diagnosis — FAIL.** Recursive graph bookkeeping is a plausible class-level
   hypothesis, but the package lacks raw structured outputs, receipts, or
   durable trace references sufficient to distinguish it from prompt, schema,
   harness, or model-specific causes.
4. **Generalization — FAIL.** The prompt was amended after observed failures and
   rerun on the same heldouts. No fresh same-class heldouts tested the fix.
5. **Decision — FAIL.** “Do not continue on this evidence” is the correct
   conservative disposition. The broader diagnosis and replacement-interface
   choice cannot be fired by this invalid, contaminated run.

## Required fixes

Preserve v2 only as an invalid and inconclusive semantic evaluation. Treat the
recursive-wire diagnosis and shallow-IR/compiler recommendation as unverified
hypotheses. A v3 run must freeze its complete protocol, harness, prompts, and
positive-control evidence before calls; use fresh heldouts and trace IDs;
retain every concurrent terminal state, raw or validated output/exception,
receipt, prompt hash, and execution revision; preregister retries; and replay
hashes, trace timestamps/counts, raw exception evidence, reviewer
non-execution, and fresh-heldout generalization.

Independent commands executed:

```bash
/home/brian/code/qualitative_coding/.venv/bin/python -m pytest -q \
  tests/test_neutral_theory_roundtrip_evaluation.py \
  tests/test_theory_encoding_prototype.py

PYTHONPATH=$PWD /home/brian/code/qualitative_coding/.venv/bin/python \
  scripts/run_neutral_theory_roundtrip_evaluation.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_roundtrip_v2_2026_08_05
```
