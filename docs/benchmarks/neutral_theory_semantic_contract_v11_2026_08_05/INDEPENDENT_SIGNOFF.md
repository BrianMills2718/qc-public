# Independent evaluation-decision sign-off

Date: 2026-08-05 (America/Los_Angeles)  
Decision under review: permit **design only** of one genuinely fresh held-out
evaluation for the qualitative-coding theory semantic contract.

Verdict: **SIGNED-OFF**  
Reviewer: independent Codex / GPT-5 subagent that did not run the evaluation loop

## Artifacts reviewed

- Repository `/home/brian/code/qualitative_coding` at canonical commit
  `331015f24c6ebc1ac1264ed1c8eea769d34e07a4`
- Saved execution revision `077a17a5163555469b5d195f878b7fc7cc907ff2`
- Every file in this v11 evidence package
- `scripts/theory_semantic_contract_oracle.py`
- `scripts/run_theory_semantic_contract_v11_canary.py`
- `tests/test_theory_semantic_contract_oracle.py`
- `tests/test_theory_semantic_contract_v11_canary.py`
- `qc_clean/core/theory_extraction_ir.py`
- Hash-bound `qc_clean/core/theory_model_prototype.py` and
  `docs/THEORY_ENCODING_GUIDE.md`

All reviewed working bytes matched commit `331015f2`; the worktree and index
were clean.

## Independent checks run

The reviewer independently checked Git state and revision, committed-tree
membership, SHA-256 bindings, and an exact diff against `331015f2`. Protocol
hashes matched the harness, compiler, carrier, guide, prompt, both schemas, and
prior-v10 inputs.

Read-only queries of `llm_observability.db` found exactly one row for the v11
trace and logical call ID: model `codex/gpt-5.6-terra`, 22,790 tokens,
`retry_count=0`, `finish_reason=stop`, no error, and a matching
subscription-included receipt.

The reviewer also ran:

```text
PYTHONPATH=. .venv/bin/python -m pytest -q \
  tests/test_theory_semantic_contract_v11_canary.py \
  tests/test_theory_semantic_contract_oracle.py
```

Result: `7 passed`.

Provider-free preflight passed with no schema or equivalence failures and
rejected the registered polarity corruption. Frozen verification reproduced
`status=completed`, `passed=false`, and `decision=revise_before_heldout`, with
the expected nonzero exit. Independent parse/compile replay exactly reproduced
the saved carrier. Corrected scoring accepted the saved carrier and rejected
the registered polarity corruption.

## Five-gate assessment

### Validity: pass

Provider-boundary completion, a single-call/no-retry ledger, strict generated
schema replay, exact parse/compile replay, committed hashes, the positive
equivalence control, and rejection of the registered corruption are authentic.
The oracle blind spots described below prohibit a complete semantic-pass claim,
but do not prevent designing an evaluation that corrects them.

### Representativeness: pass

This is one disclosed synthetic development control. The protocol records
`heldout_selected=false` and disclaims representative coverage. No held-out
case was selected or executed.

### Diagnosis: pass

The frozen scorer hard-coded proposition ID `scoped_states`. The saved output
instead used `asserted_configuration_in_bounded_episode` consistently in the
proposition and cross-reference, with denotation `asserted_configuration` and
the correct theory-version pin. Git history, hashes, and observability show
that the corrected oracle was applied after the saved run without a retry or a
new model call.

### Generalization: pass

No generalization is claimed or evidenced. The frozen failure and posthoc
correction do not establish held-out validity, compiler or schema sufficiency,
real-world coverage, adoption readiness, or migration readiness.

### Decision: pass

The evidence supports only designing one genuinely fresh held-out evaluation.
It does not support executing that evaluation, adoption, migration, schema
generalization, or reclassifying the posthoc corrected result as a
preregistered pass.

Failed gates: none.

## Required corrections before any held-out execution

Adversarial mutations showed that the current corrected fixture oracle does not
reject a wrong contribution outcome or negative contribution polarity. A fresh
held-out design must preregister an identifier-neutral oracle and add material
corruption controls for:

- contribution outcome and reference role;
- contribution polarity and relation family;
- proposition count and order assumptions; and
- cross-reference linkage.

## Allowed decision

**DESIGN ONLY** of one genuinely fresh held-out evaluation may proceed. This
sign-off does not authorize held-out execution, adoption, migration, schema
generalization, or treatment of the posthoc corrected score as a preregistered
pass.
