# V5 eval-decision sign-off

**Decision:** Proceed only to design one genuinely fresh held-out theory
evaluation. Do not execute, adopt, migrate, or generalize from v5.

**Eval:** `neutral_theory_core_schema_v5_2026_08_05` at immutable result commit
`1814651e61b71ac62e0923e02014884041d67108`.

**Verdict:** `SIGNED-OFF`

## Gates

1. **Validity — PASS.** Independent execution reproduced the provider-free
   preflight, 15 focused tests, saved-result verification, exact regenerated
   protocol and response-schema bytes, and the corruption rejection. A
   read-only observability query found exactly one authentic call, zero retries,
   no error, full response persistence, and receipt-matching model, logical call
   ID, and 19,292-token usage.
2. **Representativeness — PASS, decision-scoped.** The disclosed PMT canary is
   curated and nonrepresentative. It licenses only designing the fresh held-out
   evaluation needed to test representativeness; it licenses no capability or
   generality conclusion.
3. **Diagnosis — N/A.** The passing result does not drive a failure diagnosis.
   The prior v4 failure is nevertheless bound at the class level as an invalid
   unordered collection carrying numbered members.
4. **Generalization — N/A.** No unseen same-class result exists. Held-out
   execution, adoption, migration, and generalization remain unauthorized.
5. **Decision — PASS.** The frozen run requested sign-off rather than directly
   firing a continue rule. Designing a held-out evaluation is reversible and is
   the entire signed-off action.

## Independent execution evidence

- `preflight` returned `passed=true`, with the positive, prior-failure,
  ordering-state, and corruption controls passing.
- `verify` returned `passed=true`, `status=completed`, and
  `decision=request_independent_signoff`.
- Focused pytest execution returned `15 passed`.
- Regenerated protocol and response schema matched the frozen files exactly.
- Read-only trace inspection found one call, zero retries, no error, and receipt
  identity/usage matching the saved result.

## Required boundaries

- Before execution, preregister and freeze a genuinely unseen theory set with
  relevant failure-class coverage and contamination controls.
- `e110e5d3` is the implementation freeze predating the v5 harness;
  `571b8d18` is the protocol-freeze revision whose recorded harness/compiler
  hashes match the executed package.
- Any claim of representativeness, generality, adoption readiness, or migration
  readiness from this canary is rejected.
