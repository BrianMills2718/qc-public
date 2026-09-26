# Neutral Theory Roundtrip v2

**Status:** Heldout sources and gold rubric frozen after implementation commit
`98d8aed1` and before encoder calls. No result exists yet.

The original protocol was recorded in the now-retired exploratory
theory-representation bake-off. Its Git history and this immutable benchmark
package preserve the evidence; current interpretation is in
[Methods and Theory](../../METHODS_AND_THEORY.md).
`sources.json` contains bounded analyst paraphrases with scholarly provenance,
selection reasons, limitations, and exclusions. `gold_rubric.json` contains the
material distinctions that will be scored without being shown to encoders or
reviewers.

Evidence sequence:

1. `ae38cae1` — protocol only; no guide, implementation, or heldouts.
2. `98d8aed1` — encoding guide, deterministic normalizer, and development tests;
   no heldout identities or answers.
3. This checkpoint — heldout sources and gold fields; no encoder calls.

The three cases are Policy Feedback Theory, Prospect Theory, and Life Course
Theory. This is a deliberately small qualitative probe. It cannot estimate
population performance or establish that the carrier is reusable.

Before any encoder call, harness build-adequacy work exposed that an incoming
qualifier cannot be reachable when its target relation or expression is itself
the sole proposition root. The gold rubric was therefore amended to require a
neutral `framework` collection root containing the decisive component and its
qualifier. This pre-execution correction is committed separately and becomes
part of the frozen protocol hash; no model output existed when it was made.

Attempt 1 stopped before scoring because a structured encoder response was not
schema-valid: it omitted one used vocabulary term and one referenced expression
result component. `invalid_attempt_1.json` records the failure. The only
amendment clarifies those two existing schema obligations in the encoder prompt;
sources, gold, carrier, normalizer, and semantic scoring are unchanged. The
amended prompt and harness are frozen in `protocol_amendment_1.json` before the
rerun.

The amended attempt also stopped before scoring: the generated Prospect Theory
and Life Course packets contained component-reference cycles. No reviewer ran,
and the semantic representation was never tested. The terminal decision is
therefore **invalid evaluation; do not continue to a pilot**. This is not a
failure of the five-component carrier. It raises, but does not establish, the
hypothesis that direct generation of its recursive, cross-referenced wire form
is the wrong LLM-facing boundary.

One plausible next experiment would put a shallow typed extraction IR in front
of the carrier. A deterministic Theory Forge-style compiler/adapter could own IDs,
vocabulary declaration, referential closure, reachability, and construction of
the recursive `TheoryVersion`. The LLM should own source interpretation and
explicit semantic choices, not graph bookkeeping. Fresh heldouts are required
before that revised interface is evaluated. Independent sign-off rejected any
stronger conclusion because trace custody, freeze timing, diagnosis, and
fresh-heldout generalization were insufficient; see
`EVAL_DECISION_SIGNOFF.md`.
