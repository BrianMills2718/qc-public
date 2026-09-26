# ADR 0002: Risk-Order The Roadmap Around End-to-End Human Comparison

## Status

Accepted on 2026-07-22.

## Context

The repository has broad implementation and evaluation infrastructure, a real
three-interview operational run, public fixed-code and fact-verification
component comparators, and strong grounding/provenance controls. Its largest
remaining product risk is not another missing feature: it is whether the whole
workflow produces useful, traceable qualitative analysis when compared with an
independently authored human analysis of the same real interviews.

Plan #273 selected a public corpus that makes this question testable without
new user annotation. The Open Science linguist dataset provides 25 English
interviews, 39 human categories, 758 uniquely recoverable coded rows, explicit
publication consent, and an associated peer-reviewed analysis. It is public,
single-coder evidence and therefore cannot establish held-out expert parity or
methodological validity.

Continuing feature-ordered component work would reduce known local defects
while leaving the largest product-level uncertainty unanswered.

## Decision

Risk-order the near-term roadmap as follows:

1. Build a deterministic source/gold-separated adapter before any pipeline
   run. Treat file/hash/schema/span/reproducibility behavior as deductive.
2. Freeze and execute one end-to-end run plus comparison instrument. Treat
   operational correctness as deductive and substantive code/theme/finding
   usefulness as exploratory readouts, not pre-declared validity thresholds.
3. Localize failures and permit at most one targeted improvement hypothesis at
   a time, with a frozen transfer check before any default promotion.
4. Transfer to XAI-FUNGI only after the first instrument is understood.
5. Seek genuinely held-out multi-reviewer evidence only after the public
   instrument identifies stable dimensions worth paying humans to judge.

Every slice ends only when its test/readout is complete, adversarial findings
are dispositioned, cleanup is complete, the concern register is triaged, and
the verified increment is committed and pushed.

## Borrow Versus Build

Borrow and compose:

- `ProjectState`, canonical segmentation, grounding, project-store isolation,
  hash manifests, package validators, CLI/Make patterns, and benchmark caveats;
- the study's released transcripts, human-coded passages, code categories,
  published analysis, rights, and consent provenance;
- existing exact span-overlap and aggregate evaluation machinery where its
  semantics genuinely match.

Build narrowly:

- one source-specific deterministic adapter because the OpenQDA offsets do not
  match released TXT bytes;
- one comparison instrument that keeps exact coded-region facts separate from
  automated semantic alignment;
- only the minimum new package fields needed to expose failures and step down
  from aggregate readouts to local-only concrete cases.

Do not build or pretend:

- a new general QDA platform, a replacement human codebook, fabricated expert
  labels, fuzzy gold placement, or human-code leakage into pipeline inputs;
- an exact-label D3 score across unrelated inductive code namespaces;
- a fixed semantic-quality threshold before observing the comparison
  instrument;
- another retrieval/default optimization lane before this product-level readout.

## Alternatives Considered

### Continue component benchmark optimization

Rejected as the immediate priority. SciFact and FEVER improved retrieval, but
fact verification cannot answer whether the qualitative workflow is useful.

### Use synthetic interviews

Rejected as primary evidence. Synthetic fixtures remain appropriate for tests
and public demonstrations but cannot supply independent human analysis.

### Ask the user to annotate a corpus

Rejected by explicit user constraint and unnecessary given the selected public
study.

### Start with XAI-FUNGI

Deferred as transfer evidence. Its multi-coder process is stronger, but the
released thematic results are participant/code counts rather than exact coded
passages and its transcripts are Polish. The Open Science corpus attacks source
linkage with less operational ambiguity.

## Consequences

Positive:

- The earliest work attacks the largest product uncertainty.
- Exact facts and exploratory judgments remain distinguishable.
- Failed results remain useful because the instrument localizes them.
- Human labor is deferred until stable review dimensions exist.

Negative:

- The selected public/single-coder corpus cannot establish expert parity.
- Semantic comparison will require an explicitly imperfect automated or
  researcher-constructed mapping layer.
- Full-corpus model runs may cost money and require strict budget/trace
  registration.
- Raw transcripts, annotations, predictions, and logs must remain local.

## Supersession Conditions

Revisit this decision if the adapter cannot reproduce 758 exact released-byte
anchors, rights/consent provenance changes, the associated analysis cannot be
operationalized without inventing gold, or a stronger open English corpus with
exact multi-coder passage annotations becomes available before the run is
registered.

## Non-Decisions

This ADR does not select a model, prompt, budget, semantic judge, quality
threshold, default change, publication release, or validity claim. Those belong
to later pre-registered slices.
