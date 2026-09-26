# F1 Framing Measurement Fixture

This directory contains the content-free, source-bound output of qualitative-
coding Plan #243. It is a reviewed coding ledger for the four purposively
selected federal instruments in the frozen F1 packet. It is not a scientific
finding, a prevalence estimate, a causal comparison, or validation of any
government allegation.

## Artifact chain

| Artifact | Authority |
|---|---|
| `input_closure_v1.json` | Exact packet, study, theory, view, and 74-window denominator identities |
| `candidate_run_v1.json` | Sixteen pre-review coding candidates plus model, prompt, config, cost, token, and trace identity |
| `review_decisions_v1.json` | Coding-level review of all four coverage records and sixteen candidate cells |
| `observation_bundle_v1.json` | Strict CSS-facing export of the reviewed 4×4 observation ledger |
| `entman_deductive_example_evidence_v1.json` | Four exact public-source windows used by the bounded theory-to-code walkthrough |

The run used three verified normalized-text instruments. The DOJ indictment's
only available view was unreviewed OCR, so its four cells are explicitly
`not_observable`; the OCR was neither sent to the model nor cited as evidence.
The twelve observable cells were coded `present`. One Treasury treatment-
recommendation candidate was revised during coding review. Scientific review
remains `not_performed` by design.

The effective model calls are retained under trace
`qualitative_coding/f1-framing/2026-07-14-v2` in the shared LLM observability
store. That trace contains three successful JSON-schema calls using
`openrouter/openai/gpt-5-mini`, 5,696 input tokens, 5,841 output tokens, and
$0.0118964 cash cost. The candidate package binds the prompt digest and runner
commit so this local summary is not the operational authority for those facts.

## Visible deductive-coding example

`/public/theory/entman/deductive-example` joins the isolated neutral Entman
theory candidate to the existing reviewed observations for one real document:
the 2024-08-19 joint ODNI, FBI, and CISA statement. The page shows the four
theory-derived codes, completed coding judgments, and full exact supporting
passages. The typed projection is available at
`/public/theory/entman/deductive-example/data`.

The public passage fixture is derived from `BrianMills2718/research-synthesis`
revision `f51fc5be8d2b6c520cb318dc4e843590aa5e7f09`; every passage is checked
against the source-window hash already recorded by the F1 observation bundle.
This fixture does not contain Entman's restricted paper text and does not make
a new model call or scientific claim.

## Validate

```bash
python scripts/finalize_f1_framing_bundle.py \
  --candidates docs/fixtures/f1/candidate_run_v1.json \
  --review docs/fixtures/f1/review_decisions_v1.json \
  --output /tmp/f1-observation-bundle.json \
  --bundle-id qc-f1-framing-observations-v1
python -m pytest -q \
  tests/test_f1_framing_measurement.py \
  tests/test_f1_framing_inputs.py \
  tests/test_f1_framing_runner.py \
  tests/test_f1_framing_review.py
```

The final comparison table and narrative belong to the downstream
computational-social-science application, which must retain the non-observable
DOJ cells and the exclusions carried by the bundle.
