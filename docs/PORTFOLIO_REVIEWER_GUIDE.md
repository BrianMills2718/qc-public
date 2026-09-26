# Qualitative Coding Portfolio Reviewer Guide

Wiki home: http://localhost:8088/index.php/Project_Wiki

## Portfolio Claim

This project should be presented as computational social-science infrastructure for rigorous qualitative coding, not as an older RAND-style labeling tool. The strongest claim is that LLM assistance can be wrapped in review, span anchoring, stability checks, IRR-style evaluation, and explicit claim discipline.

## What Makes It Different

| Older qualitative-analysis tooling | Portfolio framing for this project |
|-----------------------------------|------------------------------------|
| Produces codes or summaries | Produces reviewable coded spans with project state |
| Treats LLM output as the result | Treats LLM output as a candidate requiring evaluation |
| Relies on manual spot checks | Plans stability, IRR, and benchmark harnesses |
| Optimizes throughput | Optimizes interpretive discipline and traceability |

## Ten-Minute Reviewer Path

1. Run `make demo-reset`, then `make demo-serve`, and open
   `http://127.0.0.1:8002/demo`. No API key or network access is required.
2. Use the demo's **Walkthrough** tab in order. It identifies its synthetic
   advanced-workflow data, then directs you to the evidence matrix, source
   review, and sourced write-up. The separately prepared Open Science route is
   a visibly labeled recovery recomparison, not a replay of the original Packet
   4.7 result; any displayed Packet 4.7 calls/cost are explicitly historical,
   not recovery-run spend.
3. In the workspace, open one aggregate and step down to its exact source
   record. Then read one supported finding and its analytic quotation; confirm
   that unsupported analysis remains visibly unresolved.
4. Read the [historical evidence ledger](HISTORICAL_EVIDENCE_LEDGER.md)
   for consolidated release and verification history. The `partial` synthesis
   verifier example remains a fail-closed safety boundary, not a semantic-quality claim.
5. Finish with the [Validation Register](VALIDATION.md)
   and the retained real-run boundary in the [artifact register](ARTIFACTS.md).
   Treat both as bounded operational/integration evidence, not human agreement.

For deeper implementation details, read the [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md),
`docs/PROJECT_THEORY_AND_GOALS.md`, and `docs/EVALUATION_HARNESS.md`.

## Current Use In The Portfolio

This is analyst-facing evidence of method translation: turning qualitative
research practice into structured artifacts that an agent can assist with and a
human can audit. The
[`historical synthetic walkthrough record`](HISTORICAL_EVIDENCE_LEDGER.md)
connects mixed sanitization decisions to exact analysis inputs, anchored coding,
claims, bounded review decisions, export, and a versioned verified Phase 0
package. Its available rates are structural accounting over hand-authored
fixtures, while D3/D7 gold and D10 observability are absent. It contains no real
data and is not proof of privacy performance, model quality, or methodological
validity.

Its generated
[`historical reviewer evidence brief`](HISTORICAL_EVIDENCE_LEDGER.md)
is the shortest path through representative records and their limits.

![Synthetic reviewer-demo code review UI](portfolio/screenshots/reviewer_demo_review_ui.png)

This is a real local browser render of the synthetic state. The adjacent
[`provenance sidecar`](portfolio/screenshots/reviewer_demo_review_ui.json)
binds its bytes to the source-state hash and capture environment; the image is
presentation evidence only.

![Synthetic reviewer-demo abductive candidate review UI](portfolio/screenshots/reviewer_demo_abductive_candidates.png)

The candidate view makes provisional explanations, mechanisms, rivals,
observable implications, evidence gaps, source-pattern IDs, and bounded review
controls inspectable in the browser. Its adjacent
[`provenance sidecar`](portfolio/screenshots/reviewer_demo_abductive_candidates.json)
binds the image to the same committed synthetic state. This is workflow
presentation evidence, not candidate-quality, causal, process-tracing, expert,
or methodological-validity evidence.

The
[`historical open-licensed gig-worker real-run record`](HISTORICAL_EVIDENCE_LEDGER.md)
then shows that the same default pipeline, review/API/UI, Phase 0, export, scope,
and cost-observability paths completed on three real published transcripts. Its
committed files contain attribution, hashes, aggregate metrics, and caveats only;
the corpus and generated textual outputs remain local-only, and no human labels
or validity scores were created.

## Caveat

Do not overclaim that the system has validated social-science findings. The
supported claim is scoped deductive SOTA+ capability readiness for the
text-interview workflow: software and workflow design with no known material
first-principles gap in that scope. Methodological validity, empirical
superiority, and usability still depend on corpus selection, human review, and
evaluation evidence.
