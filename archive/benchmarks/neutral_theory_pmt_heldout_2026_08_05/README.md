# Neutral Theory PMT Held-Out Round-Trip

**Result:** The frozen run returned `consider_adoption`: two independent Terra
encoders produced structurally valid representations, and crossed Luna/Terra
reviewers answered every intact/control reconstruction question correctly.

**Decision:** Do not adopt or migrate the carrier yet. Independent sign-off
reproduced the pass but rejected an evaluation-backed adoption decision because
one deliberately selected case is not representative evidence of general
theory coverage and its deterministic expected contract is intentionally
minimal. The result establishes bounded feasibility, not generality.

**Next:** Keep the five-component carrier experimental and hand-model one
adversarial realist context-mechanism-outcome fixture with cross-level context,
rival mechanisms, alternative outcomes, and feedback. Use that fixture to
challenge the component set before another external review; do not start a
broad benchmark matrix or production migration.

## Reproduce

```bash
PYTHONPATH=$PWD .venv/bin/python scripts/run_neutral_theory_roundtrip.py verify \
  --artifact-dir docs/benchmarks/neutral_theory_pmt_heldout_2026_08_05 \
  --case docs/benchmarks/neutral_theory_pmt_heldout_2026_08_05/case.json
```

The run is bound to the carrier, guide, case, protocol, model choices, and
reasoning level recorded in `protocol.json`. The complete model outputs,
reviewer answers, call receipts, and decision are in `run_summary.json`.

## Independent sign-off

```text
EVAL-DECISION SIGN-OFF
decision: Provisionally adopt the disposable neutral five-component theory
  carrier as the next representation baseline and proceed to one hand-authored
  adversarial second fixture, while blocking production migration, general
  compiler claims, researcher-comprehension claims, and SEM-readiness claims.
eval: neutral_theory_pmt_heldout_2026_08_05 @ 9c4001fe
verdict: REJECTED
gate 1 validity: PASS — fresh Sensemaking run passed; 24 focused tests passed.
gate 2 representativeness: FAIL — one deliberately selected PMT case is not a
  representative set and its deterministic expected contract is empty.
gate 3 diagnosis: PASS — connectivity and overly syntactic oracle failures were
  corrected at their class mechanisms.
gate 4 generalization: PASS — fresh PMT held-out and Sensemaking regression
  executions both passed.
gate 5 decision: FAIL — evaluation-backed adoption cannot fire after gate 2.
required fix for an evaluation-backed generality claim: predeclare and run a
  representative theory/failure-class matrix with non-vacuous structural
  contracts. This is intentionally deferred because the current next step is a
  reversible adversarial design fixture, not a generality claim.
```
