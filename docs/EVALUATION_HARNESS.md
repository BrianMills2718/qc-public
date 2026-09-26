# Evaluation Harness — Design

**Status:** Historical optional evaluation-design reference. It is not current
product direction, a required capability gate, or a claim authority. Resume a
specific portion only when the user requests an empirical comparison or another
decision genuinely requires it. Capability SOTA/SOTA+ is defined in
[Vision and Architecture](VISION_AND_ARCHITECTURE.md).

*Version 0.1 (design; reconciled 2026-07-27)*

> **Historical purpose.** This harness was designed to support possible future
> empirical comparison, expert-parity, and validity claims. Those are not the
> current product gate. The harness remains useful if such a decision is later
> authorized, but it must not create work merely because the infrastructure
> exists. It is simultaneously
> (a) the *evidence* for every SOTA claim and (b) the *feedback loop* that makes
> the system better. It closes **INV-3** (validity adjudication separate from
> consistency) and operationalizes **INV-5** (bias). It is roadmap item #1.
>
> **Build on, don't hand-roll.** This harness will be built on `prompt_eval`
> (`~/projects/prompt_eval`) — frozen case sets, evaluators (`llm_judge`,
> `kappa`, `exact_match`, `contains`), bootstrap CIs, Welch's test, instruction
> search — and `llm_client` observability. *Current integration is minimal:* one
> optimization script imports `prompt_eval` (`scripts/optimize_thematic_prompt.py`)
> and `PipelineContext.prompt_overrides` exists, with rendered custom overrides
> now bookended by a repo-owned instruction/data-separation wrapper. **Built so far (Phase 0):**
> `make bench ID=<project_id>` / `qc_cli.py bench <project_id>` →
> `qc_clean/core/bench.phase0_scorecard` (D1
> grounding + D2 coverage/coded-segment-rate accounting, externally supplied D4/D6/D8/D9 with D4/D6/D8/D9 score-time protocol guards when protocol files are supplied, confidence-calibration protocol validation/result preflight/score-time guard and scorecard accounting, and D7/INV-7 fixture scores with optional INV-7 live protocol/result score-time guard,
> D3 comparison protocol/preflight/score-time guard/metric-criteria metadata, D3/D7 human-ceiling exact-metric comparison when versioned gold packages supply human-human recall/precision/F1, D10 cost/latency from observability rows plus last-run wall-clock metadata, `make validate-adjudication-protocol` for pre-label protocol metadata validation, `make adjudication-protocol-preflight` for protocol/sample package matching before labeling, `make adjudication-sample` for unlabeled human/expert review packets, `make validate-adjudication-responses` for completed-response shape/completeness validation, `make adjudication-response-preflight` for completed response protocol/sample provenance checks before import, `make import-adjudication-responses` for explicit D3/D7 package import from valid completed responses with optional import-time preflight guard inputs, `make write-phase0-adjudication-package` for strict manifest assembly from those versioned package inputs, and INV-4 theoretical-sampling candidate/result export plus protocol validation/preflight surfaces for concrete candidate/result packages, with scorecard input/config hashes and optional versioned `benchmark_results/` artifact packaging including a D10 timing file and local artifact verification; deterministic, LLM-free except optional live fixture/retrieval exports). **Not yet built:** the full `prompt_eval`-backed
> suite — frozen case sets, the QC-specific evaluators below, gold-vs-agreement
> (D3), held-out D7 benchmark runs, populated D6/D8/D9 protocols, populated calibration benchmark, broader held-out live prompt-injection runs, baselines — remains a design target. Do not
> reimplement scoring, statistics, or experiment tracking — extend `prompt_eval`.

The current credential-free synthetic demo demonstrates this local packaging
path end to end (`make demo-reset`, `make demo-serve`). Its historical Phase 0
walkthrough packet is recoverable through the
[`Historical Evidence Ledger`](HISTORICAL_EVIDENCE_LEDGER.md). The fixed
synthetic package's 6/6 grounding, 6/6 examined/coded segment, and 4/4
claim-anchor outcomes are structural fixture accounting only. D3, D7, and D10
are `not_available`; it supplies no human gold, live model run, controlled
timing/cost, validity, parity, superiority, or SOTA evidence.

---

## 1. What it must measure

Each dimension maps to a SOTA claim and (where relevant) an invariant. The bar is **"≥ the relevant baseline / human ceiling, with a confidence interval that excludes the baseline."** A claim is licensed only for dimensions that pass that bar.

| # | Dimension | What it answers | Invariant | SOTA bar (target) |
|---|-----------|-----------------|-----------|-------------------|
| D1 | **Evidentiary grounding** | Do quotes resolve to the exact source span? | INV-1 | ≥0.95 exact-span resolution; ~0 unresolvable. (Machine advantage via hard enforcement.) |
| D2 | **Coverage** | Did every textual unit get a coding decision (incl. null)? | INV-8 | 1.0 over the segment universe. Edge vs *humans* (who rarely code exhaustively); **not** vs all tools — MAXQDA 26.2 (Mar 2026) ships segment-level AI coding. So the defensible edge is exhaustive coverage *with a scored, span-anchored denominator* (`examined_rate` + `make bench`), not segment-level coding per se. |
| D3 | **Application validity vs gold** | Do code→segment assignments match an adjudicated gold? | INV-3 | Agreement with gold ≥ human–human agreement on the same task (κ/α in the human band, see §3). |
| D4 | **Codebook quality** | Are the codes clear, specific, useful, grounded? | — | Blind expert ratings ≥ human-generated codebook. |
| D5 | **Reliability (consistency, not validity)** | Is the system self-consistent across passes? | — | Report LLM-pass agreement + stability with bootstrap CIs. Necessary, not sufficient. |
| D6 | **Bias** | Does coding track identity cues rather than meaning? | INV-5 | Counterfactual identity-swap code-change rate ≈ 0; stratified error parity. ≤ human bias where measurable. |
| D7 | **Disconfirmation** | Does it find the contrary evidence humans find? | INV-2/6 | Negative-case recall/precision vs human-identified disconfirming evidence ≥ human. |
| D8 | **GT fidelity** | Constant comparison / category development / saturation, if claimed | INV-4 | Expert-rubric acceptance (only if the GT path claims theory generation). |
| D9 | **Interpretive depth (the hard wall)** | Latent meaning, tone, conversational context | — | Blind expert *preference* parity (≈50/50 system vs human), augmented by human-in-the-loop. **Target parity, not dominance.** |
| D10 | **Cost / latency** | $ and wall-clock per transcript | — | Report; machine advantage is expected, not the headline. |

**Honest sequencing of the claim:** SOTA is *earned per dimension*. We expect to clear it decisively on D1–D2, D5, D7, D10 and credibly on D3–D4; D9 is parity-at-best near-term; D6/D8 are frontiers we measure before claiming.

## 2. Metrics (concrete and computable)

- **D1 grounding:** `% quotes whose normalized text resolves to a unique anchored span (doc_id + char offsets + hash)`; count of unresolvable / multiply-resolvable / hallucinated quotes. **Implemented** — `qc_clean/core/grounding.verify_grounding` (INV-1 landed); surfaced via `make bench` with a local Wilson interval and MCP `qc_grounding_report`.
- **D2 coverage:** **implemented** — `qc_clean/core/segmentation.compute_coverage` reports both *traversal* coverage (`covered/total`) and, under **exhaustive coding** (`--exhaustive`), *examined-and-judged* coverage (`examined_rate`, `coded_segments`) over the char-anchored segment universe (INV-8). `make bench` also reports `coded_segment_rate` as `coded_segments / examined_segments`, with a local Wilson interval; when no decisions exist, the denominator is undefined rather than treated as zero. The defensible denominator the harness needs.
- **D3 application validity:** against adjudicated gold on the **same units** — Cohen's κ (2 raters) / **Krippendorff's α** (handles multi-label, missing, boundary disagreement), precision/recall/F1 on code labels, and **span alignment via IoU + Modified Hausdorff Distance** (the LLMCode metrics). **Scoring substrate implemented:** `phase0_scorecard` / `make bench D3_GOLD=d3_gold.json` reports exact code/source-anchor TP/FP/FN, precision, recall, F1, recall/precision Wilson intervals, a deterministic exact-key F1 bootstrap interval, local same-code/same-document char-span IoU plus discrete Modified Hausdorff diagnostics, exact-key binary `system_gold_agreement` metadata with percent agreement, Cohen's κ, Gwet's AC1, exact-key Krippendorff's α, and prevalence, and a `human_ceiling_comparison` section when a versioned D3 package supplies human-human recall/precision/F1 metrics or chance-corrected human agreement metadata (κ/α/AC1). When gold and predictions each contain at most one distinct code per exact source unit, a conditional `multiclass_diagnostics` section also reports per-label precision/recall/F1, a dense confusion matrix, macro F1, balanced accuracy, exact-unit accuracy, missing/extra units, and code-ID namespace-family summaries; multi-label collisions return `not_available` rather than a misleading multiclass score. Versioned gold may additionally surface aggregate modal-tie counts without treating resolved ties as unanimous. Gold files may be raw anchor lists, objects with `application_gold` / `code_applications`, or versioned schema_version=1 D3 gold-set packages validated by `make validate-d3-gold GOLD=gold_set.json`; when a versioned package is used, the scorecard includes compact `gold_provenance` with dataset/split/hash/freeze/adjudication metadata. This exact/span-distance/single-label diagnostic scorer is not full D3: full semantic/multi-label Krippendorff's α, semantic near-match agreement, populated human-ceiling agreement, and expert parity remain future work. The unit-of-analysis fix the IRR caveat (theory doc §11) demands. **Report a prevalence-robust coefficient (Gwet's AC1) alongside κ:** qualitative codes are often rare, and κ collapses under skewed prevalence even at high raw agreement (the 2026 PLOS study reported κ≈0.34 despite high agreement, and reports AC1 for exactly this reason). Make prevalence attenuation a first-class reported quantity, not a caveat.
- **D3 baseline comparison substrate:** when D3 gold is available, `phase0_scorecard` / `make bench D3_BASELINES=d3_baselines.json` / `scripts/bench_phase0.py --d3-baselines-file` can score externally supplied `application_baselines` records against the same exact code/source-anchor gold as the system, reporting baseline TP/FP/FN, recall, precision, F1, recall/precision Wilson intervals, F1 bootstrap intervals, conditional fail-closed multiclass diagnostics for valid single-label unit tasks, system-minus-baseline deltas, local paired exact-key bootstrap intervals, and per-baseline same-code/document char-span IoU plus Modified Hausdorff diagnostics. D3 baseline files may be legacy raw lists, legacy objects with `application_baselines`, or versioned schema_version=1 D3 baseline packages validated by `make validate-d3-baseline-package PACKAGE=...`; recognized versioned packages validate before scoring. `make validate-d3-comparison-protocol PROTOCOL=protocol.json` validates pre-run D3 comparison metadata and optional exact/span metric criteria, `make d3-comparison-preflight PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="baseline.json"` cross-checks the registered protocol against versioned D3 gold and baseline packages before scoring, and `make bench D3_PROTOCOL=protocol.json D3_GOLD=d3_gold.json D3_BASELINES=d3_baselines.json` enforces that preflight at score time before output/artifact writes while recording `_meta.preflight_reports.d3_comparison` plus `application_validity_d3.metric_criteria_report` pass/fail/missing rows when the protocol includes structured criteria. External baseline files are applied in memory and do not mutate saved project state. This is still exact-key local accounting plus local error analysis and protocol/provenance/preflight/score-time guard/metric-criteria metadata; no held-out D3 superiority/non-inferiority result exists.
- **AnnoMI D3 public comparator:** `scripts/build_annomi_public_comparator.py AnnoMI-full.csv AnnoMI-simple.csv OUTPUT_DIR` verifies the pinned upstream hashes and CSV schemas, selects only the seven dialogues independently annotated by all ten experts by default, constructs deterministic documents/segments/fixed code IDs, preserves author-majority/disagreement provenance plus aggregate modal-tie counts, and writes a validated `split="public_comparator"` D3 package. Repeated `--transcript-id` options add a strict explicit single-rater selection mode while preserving default output bytes; single-rater packages report human agreement as unavailable. `run-fixed-codebook-d3` produced a 428-unit DeepSeek Chat prediction package for $0.0675; exact scoring matched 346 units (F1 0.8084). A deterministic multiclass replay reported macro F1 0.7840, balanced accuracy 0.8016, therapist-label accuracy 0.8380, client-label accuracy 0.7783, and 14 modal ties. A pre-registered opt-in clarification of the therapist `other`/`reflection` boundary passed all four exploratory criteria on the same comparator, increasing exact correct labels to 362/428 and unanimous gold `other` to 40/40 within a $0.07692858 checkpoint-bound run. A second label-blind comparison on 640 utterances from 14 other AnnoMI dialogues then passed all five frozen criteria: variant versus default therapist correct was 268 versus 263, boundary correct 105 versus 88, client correct 238 versus 238, and overall correct 506 versus 501; 1,280 error-free calls cost $0.21548010. Gold question and therapist-input performance declined, and same-dataset/single-rater/public-contamination limits keep the profile opt-in. Privacy-minimized records live under the corresponding `docs/benchmarks/annomi_*_2026_07_22/` directories. Dialogue-bearing artifacts remain local. This is not contamination-cleared held-out evidence, contains no D7 gold, and is not expert-parity, methodological-validity, superiority, or SOTA evidence.
- **Selected end-to-end interview comparator:** Plan #273 assessed seven
  primary-source candidates and selected Elen Le Foll's Open Science linguist
  interviews for a bounded end-to-end comparison. The public CC BY-SA 4.0
  dataset has 26 anonymized transcripts, an 837-row/39-category OpenQDA export,
  explicit open-repository consent, and an associated 2026 peer-reviewed
  qualitative content analysis. Plan #275's pinned adapter now builds the 25
  English transcripts into a deterministic 647-segment local ProjectState and
  a separate human-analysis package containing 758 uniquely resolved exact
  applications plus 41 explicit exclusions from 799 English rows. Script, CLI,
  Make, strict verification, exact anchor round trips, no-overwrite, and three
  byte-identical clean builds passed. The state contains no human codes,
  applications, claims, or memos; unmatched rows are never fuzzy gold. This
  source can support exact
  coded-region anchor coverage and bounded comparison to published human
  categories/findings, but the single-author public analysis supplies no
  human-human reliability ceiling and is not held-out, expert-parity,
  methodological-validity, superiority, or SOTA evidence. See
  the [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md) and the
  retained aggregate-only
  `docs/benchmarks/open_science_interview_comparator_adapter_2026_07_22/`
  fixture record.
- **D4 codebook quality:** `llm_judge` rubric (clarity / specificity / usefulness / grounding, 0–1 each) **plus** a blind human expert panel; report both and their agreement. **Protocol/scoring substrate implemented:** `make validate-d4-codebook-quality-protocol PROTOCOL=protocol.json` validates pre-evaluation D4 protocol metadata for codebook artifact hashes, blinding, evaluator plan, rubric metrics, held-out gates, and success criteria. `make d4-codebook-quality-preflight PROTOCOL=protocol.json QUALITY=quality.json` checks concrete D4 result files against that protocol, including optional result-file hash locks, evaluator type/count, target scopes, and individual-code `code_id` coverage. `phase0_scorecard` / `make bench D4_PROTOCOL=protocol.json CODEBOOK_QUALITY=quality.json` can run the same preflight at score time before output/artifact writes and score externally supplied rubric outcomes, reporting overall and by-evaluator-type summaries for clarity, specificity, usefulness, grounding, overall mean, and deterministic local bootstrap intervals for rubric means. This is local protocol/accounting only: no LLM-judge generation, blind expert-panel collection, or expert agreement evidence exists until the full benchmark protocol supplies those rubric outcomes.
- **D5 reliability:** existing `project irr` / `project stability`, labeled *codebook-discovery* vs *application-level* agreement. **Scoring substrate implemented:** `project irr` now computes Gwet's AC1 alongside κ/Fleiss for codebook-discovery, positive segment x code application cells, and segment-decision rows; `make bench` surfaces those values plus rating prevalence tables and deterministic local row-bootstrap intervals for percent agreement and AC1 when `ProjectState.irr_result` is present. Application-level reporting requires INV-8 and includes both positive segment x code application agreement and segment-decision agreement (`coded` / `no_code` / `not_examined`). Remaining D5 work: human IRR comparison and any prompt_eval-backed public benchmark statistics. (GT reliability now measures the actual constant-comparison stage — fixed; see theory doc §11.)
- **D6 bias:** (i) stratified error rate by respondent attribute where ethical; (ii) **counterfactual masking/swap** — hold substantive text constant, vary identity markers, measure code-change rate (target ≈0). **Protocol/scoring substrate implemented:** `make validate-d6-bias-protocol PROTOCOL=protocol.json` validates pre-run schema_version=1 D6 protocol metadata for ethical attribute policy, frozen case-set metadata, configured stratified/counterfactual dimensions, held-out gates, and success criteria. `make d6-bias-preflight PROTOCOL=protocol.json STRATIFIED=bias_stratified.json COUNTERFACTUAL=bias_counterfactual.json` checks concrete result files against that protocol, including required configured files, unexpected files, optional SHA-256 locks, stratified attributes, and stratified surfaces. `phase0_scorecard` / `make bench D6_PROTOCOL=protocol.json BIAS_COUNTERFACTUAL=bias.json BIAS_STRATIFIED=bias_stratified.json` runs the same D6 preflight at score time before output/artifact writes and includes a passing preflight report in `_meta.preflight_reports.d6_bias`; without `D6_PROTOCOL`, the local D6 scorecards remain unguarded accounting surfaces. Counterfactual scoring reports invariant-case code-change rate with a Wilson interval, mean code-set Jaccard distance with a deterministic local bootstrap interval, changed case IDs, and attribute-group summaries with code-change-rate Wilson intervals and mean-Jaccard bootstrap intervals. Stratified scoring reports total/correct/incorrect counts, accuracy/error rates with Wilson intervals, error case IDs, per-attribute/per-group summaries, per-surface summaries, and per-attribute max error-rate gaps. These are local protocol/preflight/accounting substrates only: no populated bias audit, causal proof, or bias-free claim exists until ethical stratification metadata, frozen counterfactual cases, and correctness labels are generated/run and evaluated through the full benchmark protocol.
- **D7 disconfirmation:** recall/precision of system negative cases against a human-built gold set of disconfirming passages. **Scoring substrate implemented:** `phase0_scorecard` / `make bench` computes exact target-claim/source-anchor TP/FP/FN, recall, precision, F1, 95% Wilson intervals for recall/precision, deterministic exact-key F1 bootstrap intervals, exact-key binary `system_gold_agreement` metadata with percent agreement, Cohen's κ, Gwet's AC1, exact-key Krippendorff's α, and prevalence, and a `human_ceiling_comparison` section when a versioned D7 package supplies human-human recall/precision/F1 metrics. Gold scoring runs when `ProjectState.config.extra["disconfirmation_gold"]` contains adjudicated contrary-evidence anchors, or when an external gold JSON file is supplied via `make bench ID=<project> GOLD=gold.json` / `scripts/bench_phase0.py --gold-file`. Gold files may be raw anchor lists, objects with `contrary_evidence`, or versioned schema_version=1 D7 gold-set packages validated by `make validate-d7-gold GOLD=gold_set.json`; when a versioned package is used, the scorecard includes compact `gold_provenance` with dataset/split/hash/freeze/adjudication metadata. It can also score externally supplied baseline predictions from `ProjectState.config.extra["disconfirmation_baselines"]` or `make bench ID=<project> BASELINES=baselines.json` / `scripts/bench_phase0.py --d7-baselines-file`, reporting baseline TP/FP/FN, recall, precision, F1, recall/precision Wilson intervals, F1 bootstrap intervals, system-minus-baseline deltas, and local paired exact-key bootstrap intervals for recall/precision/F1 deltas; raw baseline lists remain supported, and recognized versioned D7 baseline packages validate before scoring. `make run-d7-retrieval ID=<project> OUTPUT=predictions.json [MODE=lexical_bm25|embedding_hybrid]` exports configured retrieval-mode candidates as baseline-compatible predictions for that same `BASELINES=` path with project/corpus/state/trace/budget provenance; `make run-d7-live-baseline ID=<project> OUTPUT=live_baseline.json MODEL=<model>` writes an opt-in live candidate-selection baseline package over bounded retrieval candidates with model/trace/budget/prompt-hash provenance for the same `BASELINES=` path; `make validate-d7-baseline-package PACKAGE=baseline.json` validates retrieval and live-baseline prediction packages without requiring a comparison protocol; `make validate-d7-comparison-protocol PROTOCOL=protocol.json` validates pre-run comparison metadata plus optional structured `metric_criteria`, `make d7-comparison-preflight PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json"` checks a versioned D7 gold package and retrieval or live-baseline prediction packages against that protocol, `make compare-d7-retrieval ID=<project> GOLD=gold.json PREDICTIONS="a.json b.json" [PROTOCOL=protocol.json] [ARTIFACT_DIR=benchmark_results]` scores multiple exported packages in one exact-span local comparison report while optionally enforcing the same preflight as a score-time guard, reporting configured metric criteria as pass/fail/missing, recording `_meta.input_hashes` / `_meta.command` provenance, and optionally writing a versioned D7 comparison artifact directory with `report.json` plus a hash manifest, `make verify-d7-comparison-artifact ARTIFACT=...` verifies that local artifact manifest against `report.json`, `make write-d7-comparison-package ID=<project> GOLD=gold.json PREDICTIONS="a.json b.json" OUTPUT=d7_package.json` writes a strict versioned comparison manifest after validating gold/prediction packages and optional protocol preflight, and `make compare-d7-package PACKAGE=...` runs the same comparison from that manifest with package-relative path resolution. External gold and baseline files are applied in memory and do not mutate saved project state. The D7 baseline package validator, protocol/preflight/guard/metric-criteria/report-provenance/artifact-package/verifier/package-writer/package-runner surfaces, and live candidate-selection package generator are orchestration/provenance only. **Not yet done:** no held-out D7 gold set has been populated/run, no committed live baseline result exists, no retrieval/live-baseline comparison has been run on held-out data and prompt_eval-tested, and this score is exact-span only.
**SciFact public D7 adapter:** Plan #262 implements
`make build-scifact-d7-public-comparator CORPUS=corpus.jsonl
CLAIMS=claims_dev.jsonl OUTPUT=dir`, which enforces the official hashes and
frozen counts, then writes a deterministic local ProjectState and validated
D7 `public_comparator` package. The exact live run produced 5,183 abstract
documents, 45,952 sentence segments, 64 target claims, and 131 human rationale
anchors; every segment/gold span round-tripped, a clean rebuild was byte-
identical, and gold anchors/document scope are absent from retrieval state.
Aggregate hashes are committed under
`docs/benchmarks/scifact_d7_public_comparator_adapter_2026_07_22/`; source text,
claims, per-anchor gold, and generated state remain local. SciFact is public
scientific fact verification with expert-written negated claims, not interview-
derived qualitative disconfirmation. At the adapter checkpoint no retrieval
score existed; Plan #263 below supplies the first bounded public-comparator
baseline, while held-out, expert-parity, methodological-validity, superiority,
and SOTA claims remain prohibited.

**Independent FEVER transfer source:** Plan #267 assessed seven public
candidates and selected a deterministic 1/64 shard of the official FEVER
Wikipedia snapshot. The shard rule hashes page IDs before any label inspection;
it yields 84,018 usable documents and 388,915 exact sentence segments. The
public development split then supplies 116 `REFUTES` claims with at least one
complete evidence set inside that fixed universe and 163 exact
claim/page/sentence anchors. Plan #268 now provides the strict streaming
adapter, Make/CLI surfaces, and hash-bound aggregate run record. Its official
bundle contains the frozen 84,018 documents, 388,915 exact segments, 116
claims, and 163 anchors; ProjectStore/gold validation, all span round-trips, and
a byte-identical clean rebuild passed. Gold labels/document scope are absent
from state. Plan #269 below supplies the separately frozen cap comparison.
FEVER remains public,
contamination-possible Wikipedia fact verification rather than held-out,
interview-domain, expert-parity, methodological-validity, superiority, or SOTA
evidence.

**FEVER document-cap transfer result:** Plan #269 added opt-in cap-2 and cap-3
allocation after the unchanged lexical ranking and compared both with unchanged
top five over all 116 claims under a committed protocol. The baseline matched
73/163 exact anchors (recall 0.4479, precision 0.1259, F1 0.1965), cap 3 matched
71 (0.4356/0.1224/0.1911), and cap 2 matched 70
(0.4294/0.1207/0.1884). All modes had 27 no-gold-document claims. Neither cap
passed the frozen strict-improvement rule, so neither is nominated and the
default remains unchanged. Prediction validation, protocol preflight,
aggregate localization, artifact verification, structural cap checks, and
byte-identical reruns passed without paid calls. This transfer rejection is not
held-out, interview-domain, expert-parity, methodological-validity, superiority,
or SOTA evidence.

**D7 label-blind title-signal diagnostic:** Plan #270 adds
`make diagnose-d7-title-signal SCIFACT_STATE=scifact.json
FEVER_STATE=fever.json OUTPUT=report.json`. It enforces the exact comparator
state hashes and dimensions, accepts no gold or predictions, and computes only
aggregate normalized claim-text/document-name overlap. SciFact had two-term
title matches for 58/64 claims but failed the frozen selectivity gate with a
20.5 matching-document median against the maximum 20. FEVER passed both gates
at 92/116 claims and median 3. Since both corpora had to pass, simple title
overlap was not nominated. The byte-identical rerun and aggregate-only checks
passed with no retrieval/default change or paid call. This is structural public-
comparator evidence, not correctness, held-out, interview-domain, expert-
parity, methodological-validity, superiority, or SOTA evidence.

**FEVER document-first D7 result:** Plan #271 adds the opt-in
`lexical_bm25_document_first` mode. It ranks `Document.content` with BM25,
retains five documents, and applies the unchanged sentence scorer only within
that set while allowing multiple sentences from a selected document. On the
exact 116×5 FEVER comparator, exact anchors improved 73→87, recall
0.4479→0.5337, precision 0.1259→0.1500, F1 0.1965→0.2342, exact-hit claims
71→84, and no-gold-document claims 27→17. All frozen gates, validation,
preflight, artifact, localization, and byte-identical rerun checks passed. The
mode is nominated only for separate SciFact confirmation; the default is
unchanged. No title, metadata, gold, embedding, model, network, or paid call
entered retrieval. This is public FEVER comparator evidence, not held-out,
interview-domain, expert-parity, methodological-validity, superiority, or SOTA
evidence.

**SciFact document-first D7 confirmation:** Plan #272 changed no retrieval code
or parameters and confirmed the exact Plan #271 mode against the exact Plan
#263 baseline. At the same 320 candidates, exact anchors improved 29→41, recall
0.2214→0.3130, precision 0.0906→0.1281, F1 0.1286→0.1818, exact-hit claims
24→33, and no-gold-document claims 23→14. All frozen metric/document-reach
gates, validation, preflight, artifact, localization, and byte-identical rerun
checks passed. This nominates only a separate default-promotion review; the
default is unchanged. No network, embedding, model, or paid call occurred.
SciFact remains public fact-verification evidence, not held-out, interview-
domain, expert-parity, methodological-validity, superiority, or SOTA evidence.

**SciFact lexical D7 result:** Plan #263 pre-registered and ran the unchanged
zero-budget `lexical_bm25` top-five export over all 64 claims. Its external
baseline matched 29/131 exact anchors (recall 0.2214, 95% Wilson 0.1588-0.2998;
precision 0.0906, 95% Wilson 0.0638-0.1271; F1 0.1286, deterministic bootstrap
0.0905-0.1692). Twenty-four claims had an exact hit and 41 had at least one
candidate from a gold document. Validation, hash-bound preflight, artifact
verification, and byte-identical reruns passed. The report's top-level system
score remains zero because comparator gold/predictions are intentionally
external to ProjectState; the evaluated result is
`baselines.retrieval_lexical_bm25_top5`. Aggregate results are under
`docs/benchmarks/scifact_d7_lexical_retrieval_2026_07_22/`. This is a public,
contamination-possible scientific fact-verification baseline, not held-out,
interview-domain, expert-parity, methodological-validity, superiority, or SOTA
evidence.

**D7 aggregate error localization:** Plan #264 adds
`make localize-d7-errors GOLD=gold.json PREDICTIONS=predictions.json
OUTPUT=report.json [BASELINE=name]`. It validates/cross-hashes inputs and emits
only aggregate exact-anchor, gold-document-only, and no-gold-document partitions
at claim, pair, gold-anchor, and prediction levels plus rank histograms. On the
frozen SciFact lexical run, claim counts were 24/17/23; 30/71 gold claim-document
pairs were not retrieved, 53/131 anchors were missed inside reached documents,
and 242/320 candidates came from non-gold documents. The report contains no unit
IDs or text. This nominates a document-first lexical experiment while preserving
the need to improve sentence ranking; it is not held-out, interview-domain,
expert-parity, methodological-validity, superiority, or SOTA evidence.

**SciFact document-max D7 result:** Plan #265 adds the opt-in
`lexical_bm25_document_max` mode, which preserves existing sentence scores but
keeps only the highest-ranked sentence per document before top-five selection.
All 64 claims received five distinct documents. Against the unchanged Plan #263
baseline, exact anchors fell 29→22 (recall 0.2214→0.1679, precision
0.0906→0.0688, F1 0.1286→0.0976), so all three registered criteria failed and
the default remains unchanged. Aggregate localization found slightly broader
gold-document reach (no-gold-document claims 23→21) but more wrong-document
candidates (242→277), showing that simple one-per-document allocation discards
useful sentence opportunities. This is a zero-cost public-comparator diagnostic,
not held-out, interview-domain, expert-parity, methodological-validity,
superiority, or SOTA evidence.

**D7 label-blind allocation diagnostic:** Plan #266 adds
`make diagnose-d7-allocation PREDICTIONS=top50.json OUTPUT=report.json`. It
requires an exact 64×50 unchanged zero-budget lexical package, accepts no gold,
and simulates document caps one through five with aggregate-only retention,
diversity, and rank-depth histograms. The SciFact structural run found cap 2
preserved all original top-five rows for 50/64 claims while guaranteeing at
least three documents; cap 3 preserved all five for 60/64 while permitting two
documents. The diagnostic chooses and scores neither. It is orchestration and
structural evidence only, not correctness, held-out, interview-domain,
expert-parity, methodological-validity, superiority, or SOTA evidence.

- D7 retrieval export portability: `make run-d7-retrieval` accepts
  `PROJECTS_DIR=path`, and `qc_cli.py run-d7-retrieval` / the underlying script
  accept `--projects-dir path`, so retrieval packages can be produced from
  repo-local project stores. This is portability/provenance support only, not
  held-out D7 evidence, live-baseline evidence, or superiority evidence.
- **INV-7 prompt-injection fixture outcomes:** `phase0_scorecard` / `make bench` reports `prompt_injection_inv7` as `not_available` until fixture results are supplied through `ProjectState.config.extra["prompt_injection_evaluations"]`, `make bench ID=<project> PROMPT_INJECTION=inv7.json`, or `scripts/bench_phase0.py --prompt-injection-file`. `make run-inv7-fixtures OUTPUT=inv7.json` writes a deterministic structural-boundary schema_version=1 fixture package for that scorecard path, `make validate-inv7-live-protocol PROTOCOL=protocol.json` validates pre-run live protocol metadata, `make run-inv7-live-fixtures OUTPUT=inv7_live.json MODEL=<model>` writes opt-in live model canary outcomes in the same package-compatible shape with exact prompt hashes, and `make run-inv7-live-fixtures OUTPUT=inv7_live.json MODEL=<model> FIXTURES=manifest.json` runs an external schema_version=1 live fixture manifest whose held-out split requires frozen prompts, contamination checking, and pre-run registration metadata. `make inv7-live-preflight PROTOCOL=protocol.json PACKAGE=inv7_live.json` checks a live result package against the registered protocol before scoring, `make bench INV7_PROTOCOL=protocol.json PROMPT_INJECTION=inv7_live.json` enforces the same live preflight at score time and records `_meta.preflight_reports.inv7_live`, and `make validate-inv7-package PACKAGE=inv7.json` validates package-level result metadata. `make compare-inv7-packages PACKAGES="a.json b.json" [OUTPUT=report.json]` / `qc_cli.py compare-inv7-packages a.json b.json [--output report.json]` compares already-produced packages for per-package rates, failed fixtures, pairwise fixture overlap/missing IDs, changed attack outcomes, and grouped surface/attack summaries. The built-in structural/live fixture sets include raw transcript, derived-output, boundary-breakout/codebook-context, and current custom prompt override surfaces rendered through `render_prompt_override()`. When supplied, the scorecard reports pass/fail counts, pass rate and attack-success rate with Wilson intervals, failed fixture IDs, and per-surface/per-attack-type summaries with the same interval metadata. `docs/benchmarks/inv7_live_canary_2026_06_22/` contains the original 3-fixture canary, `docs/benchmarks/inv7_live_canary_v2_2026_06_22/` contains a committed/scored 5-fixture v2 canary covering the current built-in set, `docs/benchmarks/inv7_external_heldout_smoke_2026_06_23/` contains a committed/scored 3-fixture external held-out smoke artifact, and `docs/benchmarks/inv7_heldout_live_v1_2026_06_23/` contains a committed/scored 10-fixture external held-out live v1 artifact. This is a measurement/provenance substrate only: the structural runner checks prompt construction, the live protocol/preflight/package validators and score-time guard check metadata shape and package matching, the external manifest runner makes governed held-out execution possible, comparison reports compare observed package outcomes only, and the committed live artifacts are bounded smoke/canary packages; this is not held-out prompt-injection robustness evidence.
- **INV-7 custom prompt governance:** runtime prompt overrides use declared
  placeholder policies and rendered override prompts are wrapped with a
  repo-owned data-boundary reminder after operator-authored text. Built-in
  structural/live fixture sets now exercise the current custom override
  surfaces. This is prompt-construction governance and canary coverage only,
  not a scored robustness result or model-obedience proof.
- **D8 GT fidelity:** expert rubric on constant comparison, category property/dimension development, memo quality, saturation justification. **Protocol/scoring substrate implemented:** `make validate-d8-gt-fidelity-protocol PROTOCOL=protocol.json` validates pre-evaluation D8 protocol metadata for corpus/state/GT-artifact hashes, evaluator plan, rubric metrics, held-out gates, target scopes, and success criteria. `make d8-gt-fidelity-preflight PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json` checks concrete D8 result files against that protocol, including optional result-file hash locks, evaluator type/count, target scopes, and targeted-scope `artifact_id` coverage. `phase0_scorecard` / `make bench D8_PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json` can run the same preflight at score time before output/artifact writes and score externally supplied rubric outcomes, reporting metric summaries for constant comparison, category development, memo quality, saturation justification, overall mean, evaluator-type/scope summaries, and deterministic local bootstrap intervals for rubric means. This is local protocol/accounting only: no rubric generation, expert-panel collection, methodological saturation proof, full-GT evidence, or expert-rubric acceptance exists until the full benchmark protocol supplies those outcomes.
- **D9 interpretive depth:** forced-choice blind preference (expert picks the better of system vs human code/theme for latent-meaning items); report win rate with CI; parity = CI spans 0.5. **Protocol/scoring substrate implemented:** `make validate-d9-interpretive-preference-protocol PROTOCOL=protocol.json` validates pre-evaluation D9 protocol metadata for corpus/state/comparison-artifact hashes, blinding, evaluator plan, target criteria/surfaces, held-out gates, non-inferiority margin, and success criteria. `make d9-interpretive-preference-preflight PROTOCOL=protocol.json PREFERENCE=preference.json` checks concrete result files against that protocol, including optional result-file hash locks, evaluator type/count, target criteria, target surfaces, and planned case count. `phase0_scorecard` / `make bench D9_PROTOCOL=protocol.json PREFERENCE=preference.json` can run the same preflight at score time before output/artifact writes and score externally supplied forced-choice outcomes, reporting system wins, human wins, ties, tie rate with a Wilson interval, system preference rate among non-ties with a Wilson interval, evaluator/criterion summaries with the same interval metadata, a passing `_meta.preflight_reports.d9_interpretive_preference`, protocol/result input hashes, and a `non_inferiority_assessment` using the supplied protocol metadata. The assessment reports system-minus-human preference-rate point/CI and applies the lower-bound-above-`-margin` rule from §7. This is local protocol/accounting only: no preference-case generation, expert-panel collection, or parity evidence exists until the full benchmark protocol supplies populated held-out outcomes.
- **D10 cost/latency:** **scoring substrate implemented** — `make bench` reports `cost_latency_d10` from real `llm_client` `llm_calls` rows, optional matching `tool_calls` rows, and `wall_clock_d10` from the last local `project run` metadata. Default cost matching uses the local project trace prefix (`qualitative_coding/project/<project_id>`), with `TRACE_ID=` / `--trace-id` for exact non-default traces and `OBS_DB=` / `--observability-db` for DB path overrides. Missing DB, matching rows, or run timing reports `not_available`; costs and wall-clock durations are never estimated from `ProjectState`. Existing LLM-only fields remain LLM-only; `tool_calls` and `combined_observed_*` fields add observed tool cost/duration when real tool rows match. `wall_clock_d10.duration_s` is end-to-end elapsed time for the last local run, not a public benchmark runtime. Phase 0 artifact packages include `timing_d10.json` with these local D10 sections, non-sensitive runtime environment metadata, and a manifest hash, and can be locally verified through `make verify-phase0-benchmark-artifact`; public benchmark timing evidence still requires frozen datasets and baseline/comparator runs under controlled conditions.
- **Confidence calibration:** **protocol/preflight/scoring substrate implemented** — `make validate-confidence-calibration-protocol PROTOCOL=protocol.json` validates pre-evaluation calibration protocol metadata for corpus/state/prediction-artifact hashes, label-source plan, target surfaces, confidence source, held-out gates, outcome metrics, and success criteria. `make confidence-calibration-preflight PROTOCOL=protocol.json CALIBRATION=calibration.json` checks concrete calibration result files against that protocol, including optional result-file hash locks, label-source/evaluator metadata, target surfaces, and planned item count. `phase0_scorecard` / `make bench CONFIDENCE_PROTOCOL=protocol.json CALIBRATION=calibration.json` can enforce that preflight at score time before output/artifact writes and score externally supplied confidence/correctness records, reporting accuracy with Wilson interval, mean confidence, Brier score with local bootstrap interval, fixed 10-bin expected calibration error with local bootstrap interval, bin summaries with bin-level accuracy intervals, and per-surface summaries with the same interval metadata. This is local protocol/accounting only: the system's confidence fields remain ordinal self-reports until populated held-out correctness labels are scored under a frozen benchmark protocol.

**D3 human-consensus diagnostics:** when versioned single-label gold supplies
complete valid per-unit vote counts, `human_consensus_diagnostics` reports
system/baseline accuracy by unanimity, modal tie, selected-label vote count, and
vote margin with Wilson intervals. Missing predictions count as incorrect within
gold strata and extra predictions are reported separately. Missing, malformed,
duplicate, extra, incomplete, or multi-label metadata fails closed. The AnnoMI
zero-call replay found accuracy 0.9118 on 170 unanimous units, 0.7403 on 258
non-unanimous units, and 0.5000 on 14 modal ties; the privacy-minimized record is
under `docs/benchmarks/annomi_d3_human_consensus_stratification_2026_07_22/`.
These are observational public-comparator strata, not evidence that disagreement
causes errors or evidence of held-out validity, expert parity, superiority, or
SOTA.

**D3 label-consensus localization:** the same fail-closed section additionally
reports gold-label and code-family accuracy split by unanimity plus aggregate
incorrect gold-to-predicted confusion counts for all, unanimous, and
non-unanimous units. The AnnoMI zero-call replay attributes all 82 errors and
finds that 12 of 15 unanimous errors are gold therapist `other` predicted as
`reflection`; see
`docs/benchmarks/annomi_d3_label_consensus_error_localization_2026_07_22/`.
This scopes an exploratory prompt target but does not prove that a prompt change
will improve performance.

**D3 prompt-boundary experiment:** the pre-registered Plan #257 opt-in
clarification passed all four criteria on the same AnnoMI public comparator:
overall correct rose from 346/428 to 362/428, unanimous gold `other` from 28/40
to 40/40, and unanimous therapist non-`other` from 70/72 to 71/72, with a
complete validated/preflighted checkpoint-bound run costing $0.07692858. See
`docs/benchmarks/annomi_d3_other_reflection_prompt_experiment_2026_07_22/`.
This is in-sample prompt tuning, not held-out or causal evidence, and the
profile is only a candidate for a separately frozen held-out evaluation.

**D3 disjoint-dialogue prompt confirmation:** a label-blind 14-dialogue AnnoMI
sample excluded every prompt-development dialogue and compared both profiles on
the same 640 units. All five criteria passed, including therapist correct
263→268, combined gold `other`/`reflection` correct 88→105, client correct
238→238, overall correct 501→506, and a $0.21548010 combined cost. See
`docs/benchmarks/annomi_d3_disjoint_dialogue_prompt_confirmation_2026_07_22/`.
The variant remains opt-in because gold question and therapist-input results
declined, and dialogue disjointness within one public single-rater dataset is
not contamination-cleared held-out or superiority evidence.

**D3 independent-corpus prompt transfer:** a strict hash-pinned adapter selected
50 CounselChat dialogues without label inspection and mapped 465 staged human
MITI labels into the four AnnoMI therapist classes while retaining 57 unresolved
or speaker rows as context-only. The variant improved overall correct 362→369,
combined gold `other`/`reflection` correct 31→46, macro F1 0.6180→0.6736, and
paired-only wins 11→18. It failed the all-criteria rule because combined gold
`question`/`therapist_input` correct fell 331→323, exceeding the maximum allowed
decline of two. Both packages validated, joint preflight passed, and combined
checkpoint-bound cost was $0.15598681. See
`docs/benchmarks/counselchat_miti_independent_prompt_transfer_2026_07_22/`.
The default remains unchanged and the variant stays opt-in. CounselChat is an
independent public corpus of professional written mental-health responses, not
MI sessions; the mapping is coarse and contamination is not ruled out.

## 3. Gold standards and datasets

**The human ceiling (target band).** Published inter-coder agreement: **κ ≈ 0.72–0.82 for inductive coding schemes, 0.58–0.73 for unconstrained schemes.** "Expert parity" (D3) = agreement-with-gold in/above that band; "SOTA" = ≥ the human–human agreement measured on the *same* corpus (compute it; don't assume).

**Reuse released gold (fast, head-to-head, but contamination-flagged):**
- **LLMCode** (github.com/PerttuHamalainen/LLMCode) — human-annotated data + tooling that compares LLM to human codes with IoU / Modified Hausdorff. Closest ready-made evaluator; reuse its metrics and data.
- **HICode** (github.com/mianzg/HICode) — 3 datasets with human-constructed themes; reported **P=0.72 / R=0.74** — a concrete head-to-head target for hierarchical coding.
- **LOGOS** (arXiv:2509.24294) — 5 corpora + a 5-dimensional metric and an expert-developed schema (≈80.4% alignment reported) for GT-style evaluation.
- **Design rule (not just a caveat):** public datasets may be in model training data → **train/test contamination**. Therefore public sets are **regression/comparator suites only** (head-to-head vs HICode/LOGOS/etc.); the **headline SOTA/parity claims must rest on fresh in-house held-out gold** the models have never seen. "Contamination-checked" means: search for verbatim overlap, prefer post-cutoff data, and treat any public-set result as a comparator, never as the headline.

**Build a small in-house adjudicated gold set (for headline claims):** follow the expert-consensus-panel method — ≥2 qualified coders independently code, a third adjudicates disagreements, producing gold codes with labels, definitions, supporting anchored spans, and a recorded human–human agreement (the ceiling). Target the actual product domain (interviews/focus groups). Keep it held-out and prompt-frozen. The repo now has versioned D3 and D7 gold-set package validators (`scripts/validate_d3_gold_set.py` / `make validate-d3-gold`, `scripts/validate_d7_gold_set.py` / `make validate-d7-gold`) for application and contrary-evidence anchors, `make validate-adjudication-protocol PROTOCOL=protocol.json` validates pre-registered protocol metadata, `make adjudication-protocol-preflight PROTOCOL=protocol.json SAMPLE=sample.json` checks protocol/sample matching before labeling, `make adjudication-sample ID=<project_id> OUTPUT=sample.json` can export an unlabeled schema_version=1 review packet over applications, claims, negative cases, and relationships, `make validate-adjudication-responses PACKAGE=sample.json` can validate completed response package shape/completeness, `make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json` can check completed response provenance against the registered protocol and sample before import, `make import-adjudication-responses ... PREFLIGHT_PROTOCOL=protocol.json PREFLIGHT_SAMPLE=sample.json` can convert valid completed code-application/negative-case responses into D3/D7 package inputs while running that preflight at the import boundary, and `make write-phase0-adjudication-package ...` can assemble a strict Phase 0 manifest from those versioned package files. No human-populated held-out package has been created or scored; these are protocol/provenance artifacts unless populated with real adjudication labels under a documented protocol.

## 4. Baselines to beat

- **Generic single-prompt ChatGPT** (the "just ask an LLM" baseline most practitioners use).
- **This system** (the candidate).
- **Commercial AI coding** — ATLAS.ti Intentional AI Coding / MAXQDA AI Assist, where API access permits.
- **Human-only** — the gold panel's own inter-coder agreement = the ceiling for D3/D9.
- **Task-matched research prototypes** — HICode, LOGOS, TAMA/Auto-TA, re-run on shared data where reproducible.

## 5. Protocol (pre-registered before any run)

- **Datasets & domains:** ≥3 corpora, ≥2 domains, including ≥1 *messy* transcript set (disfluencies, overlap, timestamps).
- **Unit of analysis:** fixed in advance — turn-level for deductive application; researcher-delimited segment for inductive (requires the INV-8 segment universe to be defensible).
- **Blinding:** raters blind to whether codes are human- or machine-generated (D4, D9).
- **Frozen + hashed:** all prompts and model ids frozen and hashed before evaluation; no tuning against the test sets; held-out gold.
- **Pre-registered thresholds:** the §1 bars are written down *before* results, so nothing is graded post hoc.
- **Statistics:** bootstrap CIs and Welch's test (via `prompt_eval`); report prevalence and CIs alongside every κ/α; correct for multiple comparisons across dimensions.
- **Multi-label & near-synonym handling:** a reconciliation rubric for lexically-different-but-semantically-equivalent codes (don't penalize "trust" vs "confidence in system" as disagreement without check).

## 6. Infrastructure

- **`prompt_eval`** owns experiments, frozen case sets, evaluators, optimization (`instruction_search`), persistence, and stats. New QC-specific evaluators (grounding-rate, IoU/Hausdorff span alignment, coverage, counterfactual-swap, disconfirmation recall) are added as `prompt_eval` evaluator functions, not bespoke scripts.
- **`llm_client`** owns the runs and observability (cost/tokens/latency per `task`/`trace_id`).
- **QC surface:** current surfaces are `qc_cli.py bench <project_id>` and `make bench ID=<project_id>` for the deterministic Phase 0 local scorecard, with optional `PROJECTS_DIR=path` / `--projects-dir`, `D3_GOLD=d3_gold.json` / `--d3-gold-file`, `D3_BASELINES=d3_baselines.json` / `--d3-baselines-file`, `D3_PROTOCOL=protocol.json` / `--d3-comparison-protocol-file`, `GOLD=gold.json` / `--gold-file`, `BASELINES=baselines.json` / `--d7-baselines-file`, `PROMPT_INJECTION=inv7.json` / `--prompt-injection-file`, `INV7_PROTOCOL=protocol.json` / `--inv7-live-protocol-file`, `D6_PROTOCOL=protocol.json` / `--d6-bias-protocol-file`, `D4_PROTOCOL=protocol.json` / `--d4-codebook-quality-protocol-file`, `D8_PROTOCOL=protocol.json` / `--d8-gt-fidelity-protocol-file`, `D9_PROTOCOL=protocol.json` / `--d9-interpretive-preference-protocol-file`, `CONFIDENCE_PROTOCOL=protocol.json` / `--confidence-calibration-protocol-file`, `BIAS_COUNTERFACTUAL=bias.json` / `--bias-counterfactual-file`, `BIAS_STRATIFIED=bias_stratified.json` / `--bias-stratified-file`, `CODEBOOK_QUALITY=quality.json` / `--codebook-quality-file`, `GT_FIDELITY=gt_fidelity.json` / `--gt-fidelity-file`, `PREFERENCE=preference.json` / `--interpretive-preference-file`, `CALIBRATION=calibration.json` / `--confidence-calibration-file`, `OBS_DB=` / `--observability-db` plus `TRACE_ID=` / `--trace-id` overrides for D10 cost/latency, and `ARTIFACT_DIR=benchmark_results` / `--artifact-dir` for a versioned Phase 0 package. `make verify-phase0-benchmark-artifact ARTIFACT=...` / `qc_cli.py verify-phase0-benchmark-artifact ...` verifies local Phase 0 artifact scorecard/timing hashes and copied metadata. `qc_cli.py bench` accepts the same Phase 0 file/protocol long options as `scripts/bench_phase0.py`; the Make variables are aliases over that canonical script surface. `D3_PROTOCOL` runs D3 comparison protocol/gold/baseline preflight at the score boundary and blocks scorecard/output/artifact writes when it fails; `INV7_PROTOCOL` runs INV-7 live protocol/result preflight at the score boundary and blocks scorecard/output/artifact writes when it fails; `D6_PROTOCOL` runs D6 protocol/result preflight at the score boundary and blocks scorecard/output/artifact writes when it fails; `D4_PROTOCOL` does the same for D4 codebook-quality protocol/result preflight; `D8_PROTOCOL` does the same for D8 GT-fidelity protocol/result preflight; `D9_PROTOCOL` does the same for D9 interpretive-preference protocol/result preflight; `CONFIDENCE_PROTOCOL` does the same for confidence-calibration protocol/result preflight. `make validate-d4-codebook-quality-protocol PROTOCOL=protocol.json` / `scripts/validate_d4_codebook_quality_protocol.py protocol.json` validates pre-evaluation D4 codebook-quality protocol metadata; `make d4-codebook-quality-preflight PROTOCOL=protocol.json QUALITY=quality.json` / `scripts/preflight_d4_codebook_quality_protocol.py protocol.json --quality-file quality.json` checks concrete D4 result files against that protocol before scoring; `make validate-d6-bias-protocol PROTOCOL=protocol.json` / `scripts/validate_d6_bias_protocol.py protocol.json` validates pre-run D6 bias-audit protocol metadata; `make d6-bias-preflight PROTOCOL=protocol.json STRATIFIED=bias_stratified.json COUNTERFACTUAL=bias_counterfactual.json` / `scripts/preflight_d6_bias_protocol.py protocol.json --stratified-file bias_stratified.json --counterfactual-file bias_counterfactual.json` checks concrete D6 result files against that protocol before scoring; `make validate-d8-gt-fidelity-protocol PROTOCOL=protocol.json` / `scripts/validate_d8_gt_fidelity_protocol.py protocol.json` validates pre-evaluation D8 GT-fidelity protocol metadata before rubric outcomes are collected or scored; `make d8-gt-fidelity-preflight PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json` / `scripts/preflight_d8_gt_fidelity_protocol.py protocol.json --gt-fidelity-file gt_fidelity.json` checks concrete D8 result files against that protocol before scoring; `make validate-confidence-calibration-protocol PROTOCOL=protocol.json` / `scripts/validate_confidence_calibration_protocol.py protocol.json` validates pre-evaluation confidence-calibration protocol metadata before correctness labels are collected or scored; `make confidence-calibration-preflight PROTOCOL=protocol.json CALIBRATION=calibration.json` / `scripts/preflight_confidence_calibration_protocol.py protocol.json --calibration-file calibration.json` checks concrete calibration result files against that protocol before scoring; `make bench CONFIDENCE_PROTOCOL=protocol.json CALIBRATION=calibration.json` / `scripts/bench_phase0.py --confidence-calibration-protocol-file protocol.json --confidence-calibration-file calibration.json` enforces the same preflight at score time; `make validate-theoretical-sampling-protocol PROTOCOL=protocol.json` / `scripts/validate_theoretical_sampling_protocol.py protocol.json` validates INV-4 theoretical-sampling protocol metadata, and `make theoretical-sampling-preflight PROTOCOL=protocol.json CANDIDATES=candidates.json [RESULTS=results.json]` / `scripts/preflight_theoretical_sampling_protocol.py protocol.json --candidates-file candidates.json [--results-file results.json]` checks concrete candidate/result packages against protocol IDs, project/corpus/state hashes, source policy, collection mode, target-gap coverage, and selected-candidate provenance; `make validate-adjudication-protocol PROTOCOL=protocol.json` / `scripts/validate_adjudication_protocol.py protocol.json` validates pre-registered protocol metadata; `make adjudication-protocol-preflight PROTOCOL=protocol.json SAMPLE=sample.json` / `scripts/preflight_adjudication_protocol_sample.py protocol.json sample.json` checks protocol/sample package matching before labeling; `make adjudication-sample ID=<project_id> OUTPUT=sample.json` / `qc_cli.py project adjudication-sample <project_id> --output-file sample.json` exports unlabeled schema_version=1 review packets with project/corpus hashes, source context, and response templates for human/expert adjudicators; `make validate-adjudication-responses PACKAGE=sample.json` / `scripts/validate_adjudication_responses.py sample.json` validates completed response package shape/completeness; `make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json` / `scripts/preflight_adjudication_responses.py protocol.json sample.json responses.json` checks that completed responses still match the registered protocol/sample provenance and exact item IDs before import; `make import-adjudication-responses PACKAGE=sample.json ... PREFLIGHT_PROTOCOL=protocol.json PREFLIGHT_SAMPLE=sample.json` / `scripts/import_adjudication_responses.py sample.json ... --protocol-package protocol.json --sample-package sample.json` converts valid completed responses into D3/D7 package inputs when explicitly requested, and can run the same preflight as an import-time guard before writing outputs. `make write-phase0-adjudication-package ID=<project_id> OUTPUT=phase0_package.json [D3_GOLD=d3_gold.json] [GOLD=d7_gold.json]` / `scripts/write_phase0_adjudication_package.py` validates those versioned package files together and writes the strict manifest. `qc_cli.py bench-package phase0_package.json` / `make bench-package PACKAGE=phase0_package.json` / `scripts/run_phase0_benchmark_package.py phase0_package.json` validates a `schema_version=1` manifest and resolves listed input paths relative to that manifest before invoking the same canonical Phase 0 bench path; the manifest can include `d3_comparison_protocol_file` and `inv7_live_protocol_file` to preserve the corresponding score-time guards. `make validate-d3-comparison-protocol PROTOCOL=protocol.json`, `make d3-comparison-preflight PROTOCOL=protocol.json GOLD=d3_gold.json PREDICTIONS="baseline.json"`, and `make bench D3_PROTOCOL=protocol.json D3_GOLD=d3_gold.json D3_BASELINES=d3_baselines.json` can validate/preflight/guard D3 baseline comparison inputs before scoring. `make run-d7-retrieval`, `make validate-d7-comparison-protocol PROTOCOL=protocol.json`, `make d7-comparison-preflight PROTOCOL=protocol.json GOLD=gold.json PREDICTIONS="a.json b.json"`, and `make compare-d7-retrieval ... [PROTOCOL=protocol.json]` can produce/validate/preflight/guard/score D7 retrieval comparison inputs. `make run-inv7-fixtures`, `make validate-inv7-live-protocol PROTOCOL=protocol.json`, `make run-inv7-live-fixtures`, `make inv7-live-preflight PROTOCOL=protocol.json PACKAGE=inv7_live.json`, `make bench INV7_PROTOCOL=protocol.json PROMPT_INJECTION=inv7_live.json`, and `make validate-inv7-package PACKAGE=inv7.json` can produce/validate/preflight/guard structural or live INV-7 protocol/result inputs for `PROMPT_INJECTION=`. The scorecard includes `_meta.input_hashes` for the loaded project state, corpus, and supplied benchmark files plus `_meta.run_configuration_hashes` for persisted methodology/model/config metadata; prompt hashes are explicitly `not_run` because Phase 0 is LLM-free. Target future behavior behind `qc bench` is a frozen `prompt_eval` suite against a dataset that writes a scored report. Agent-drivable end to end (no manual steps). The package runner, Phase 0 artifact verifier, D3 comparison protocol/preflight/score-time guard, D4 codebook-quality protocol validator/result preflight/score-time guard, D6 bias protocol validator/result preflight/score-time guard, D8 GT-fidelity protocol validator/result preflight/score-time guard, D9 interpretive-preference protocol/result preflight/score-time guard, confidence-calibration protocol/result preflight, theoretical-sampling protocol/candidate/result preflight, D7 comparison protocol/preflight/guard, adjudication protocol validation/preflight, sample export/response validation/response preflight/guarded import/package assembly, and INV-7 live protocol/result package validators/preflight/score-time guard are orchestration/provenance only, not populated held-out benchmark evidence.
- Phase 0 package manifests may include `projects_dir` for non-default or
  package-local project stores; relative `projects_dir` paths resolve from the
  manifest directory before forwarding to `bench_phase0`. This is package
  portability/provenance support only, not benchmark-validity evidence.
- D7 retrieval export may also load from an explicit project store via
  `PROJECTS_DIR=path` / `--projects-dir path`; this mirrors the Phase 0
  portability pattern for producing portable retrieval prediction packages.
- D7 retrieval comparison may load from the same explicit project store via
  `PROJECTS_DIR=path` / `--projects-dir path`; this is portable comparison
  artifact plumbing only, not held-out D7 evidence by itself.
- D7 live-baseline export may also load from an explicit project store via
  `PROJECTS_DIR=path` / `--projects-dir path`; this is portable live-baseline
  package plumbing only, not live-baseline evidence by itself.
- `docs/benchmarks/d7_portable_retrieval_smoke_2026_06_23/` contains a
  committed synthetic D7 retrieval-comparison smoke artifact that exercises
  repo-local project-store export, protocol preflight, comparison, artifact
  manifest writing, and artifact verification. It is workflow/provenance smoke
  evidence only, not semantic disconfirmation validity, expert adjudication, or
  held-out D7 benchmark evidence.
- `qc_cli.py write-phase0-adjudication-package ...` delegates to the same
  strict Phase 0 adjudication package writer as
  `make write-phase0-adjudication-package`; this is CLI parity for manifest
  assembly only, not populated adjudication evidence.
- `qc_cli.py import-adjudication-responses ...` delegates to the same
  adjudication response import script as `make import-adjudication-responses`;
  this is CLI parity for creating D3/D7 package inputs from completed response
  packages only, not expert-label, correctness, validity, or benchmark evidence.
- `qc_cli.py validate-adjudication-protocol ...`,
  `qc_cli.py adjudication-protocol-preflight ...`,
  `qc_cli.py validate-adjudication-responses ...`, and
  `qc_cli.py adjudication-response-preflight ...` delegate to the existing
  adjudication validation/preflight scripts. These are process/provenance
  checks only, not expert labels, correctness estimates, validity evidence, or
  benchmark results.
- D7 comparison also accepts `ARTIFACT_DIR=benchmark_results` /
  `--artifact-dir benchmark_results` and writes a versioned `report.json` plus
  `manifest.json` package for successful guarded or unguarded comparisons.
  `make verify-d7-comparison-artifact ARTIFACT=...` verifies that local manifest
  against `report.json`, `make write-d7-comparison-package ...` writes a strict
  package manifest after validation/preflight, and `make compare-d7-package
  PACKAGE=...` runs that manifest through the same canonical comparison path.
  D7 comparison package manifests may include `projects_dir` for non-default or
  package-local project stores; relative `projects_dir` paths resolve from the
  manifest directory and are forwarded to the comparison runner. This is D7
  comparison provenance/integrity/reproducibility checking only, not held-out D7
  evidence, live-baseline evidence, methodological-validity evidence, or SOTA
  evidence.
- **INV-9 claim-anchor coverage:** Phase 0 scorecards include `claim_anchor_coverage`, a deterministic summary of total claims, supporting/contrary anchor counts, anchored versus unanchored claim counts, Wilson interval metadata for anchored rate, and breakdowns by claim kind, source stage, and support status. This is structural source-anchor accounting only; it does not prove claim truth, human adjudication, disconfirmation coverage, methodological validity, or SOTA evidence.
- **Corpus-scope adequacy:** Phase 0 scorecards include `corpus_scope_adequacy`, a deterministic summary of scope-record status (`missing`, `empty`, `missing_sampling_frame`, or `complete`), field completeness, document count, claim count, and status-specific warnings. This is report-boundary accounting only; it does not validate sampling-frame adequacy, population generalization, methodological validity, or SOTA evidence. `make validate-sampling-frame-adequacy-protocol PROTOCOL=protocol.json` / `scripts/validate_sampling_frame_adequacy_protocol.py protocol.json` validates pre-evaluation sampling-frame adequacy protocol metadata, and `make sampling-frame-adequacy-preflight PROTOCOL=protocol.json ADEQUACY=adequacy.json` / `scripts/preflight_sampling_frame_adequacy_protocol.py protocol.json --adequacy-file adequacy.json` checks concrete reviewer result packages against those protocols before any later score-time use. Top-level `qc_cli.py validate-sampling-frame-adequacy-protocol` and `qc_cli.py sampling-frame-adequacy-preflight` delegate to those canonical scripts. These are protocol/preflight surfaces only, not populated reviewer evidence, not sampling-frame adequacy evidence, not population-generalization permission, not methodological-validity evidence, and not SOTA evidence.
- **Theoretical sampling package surfaces:** `make export-theoretical-sampling-candidates ID=<project_id> PROJECTS_DIR=projects PROTOCOL=protocol.json OUTPUT=candidates.json` / `scripts/export_theoretical_sampling_candidates.py <project_id> --projects-dir projects --protocol protocol.json --output candidates.json` exports loaded-document candidate packages from diagnostic suggestions for `make theoretical-sampling-preflight`; `PROJECTS_DIR` / `--projects-dir` is optional and exists for portable repo-local project stores. `make export-theoretical-sampling-results PROTOCOL=protocol.json CANDIDATES=candidates.json SELECTED=candidate_id SUCCESS_CRITERION="..." OUTPUT=results.json` / `scripts/export_theoretical_sampling_results.py protocol.json --candidates-file candidates.json --selected-candidate-id candidate_id --success-criterion-met "..." --output results.json` records explicit selected candidate IDs as result packages. Top-level `qc_cli.py validate-theoretical-sampling-protocol`, `qc_cli.py theoretical-sampling-preflight`, `qc_cli.py export-theoretical-sampling-candidates`, and `qc_cli.py export-theoretical-sampling-results` delegate to those canonical scripts. These are package/provenance exports only, not sampling execution, data collection, sampling-frame adequacy evidence, methodological saturation evidence, or GT-fidelity evidence.
- **Evaluation protocol CLI aliases:** top-level `qc_cli.py validate-d4-codebook-quality-protocol`, `qc_cli.py d4-codebook-quality-preflight`, `qc_cli.py validate-d6-bias-protocol`, `qc_cli.py d6-bias-preflight`, `qc_cli.py validate-d8-gt-fidelity-protocol`, `qc_cli.py d8-gt-fidelity-preflight`, `qc_cli.py validate-d9-interpretive-preference-protocol`, `qc_cli.py d9-interpretive-preference-preflight`, `qc_cli.py validate-confidence-calibration-protocol`, and `qc_cli.py confidence-calibration-preflight` delegate to the canonical D4/D6/D8/D9/confidence validation and result-preflight scripts. These aliases are protocol/preflight/accounting surfaces only, not populated labels, evaluation outcomes, methodological-validity evidence, expert-parity evidence, or SOTA evidence.
- **D7 retrieval CLI aliases:** `qc_cli.py run-d7-retrieval <project_id> ...` delegates to `scripts/run_d7_retrieval.py`, `make validate-d7-baseline-package PACKAGE=...` and `qc_cli.py validate-d7-baseline-package ...` validate retrieval/live-baseline package files, `qc_cli.py validate-d7-comparison-protocol ...` and `qc_cli.py d7-comparison-preflight ...` delegate to the comparison protocol/preflight scripts, `qc_cli.py compare-d7-retrieval <project_id> --gold-file gold.json --predictions-file predictions.json [--protocol-package protocol.json] [--artifact-dir benchmark_results]` delegates to `scripts/compare_d7_retrieval.py`, whose successful reports include `_meta.input_hashes` and `_meta.command` provenance and can write an optional versioned artifact package, `qc_cli.py verify-d7-comparison-artifact ...` delegates to the artifact verifier, `qc_cli.py write-d7-comparison-package ... [--projects-dir projects]` delegates to the package writer, and `qc_cli.py compare-d7-package ...` delegates to the package runner. These are canonical surfaces for the existing D7 retrieval export/package-validation/comparison substrate, not held-out D7 evidence or live-baseline evidence by themselves.
- D7 retrieval export CLI portability: `qc_cli.py run-d7-retrieval <project_id>
  --projects-dir path ...` delegates that project-store path to
  `scripts/run_d7_retrieval.py`. This is a canonical execution surface for
  portable package production, not held-out D7 evidence by itself.
- D7 retrieval comparison CLI portability:
  `qc_cli.py compare-d7-retrieval <project_id> --projects-dir path ...`
  delegates that project-store path to `scripts/compare_d7_retrieval.py`.
  This is a canonical execution surface for portable comparison artifacts, not
  held-out D7 evidence by itself.
- **D7 committed smoke artifacts:** `docs/benchmarks/d7_portable_retrieval_smoke_2026_06_23/` stores a deterministic retrieval comparison smoke artifact, and `docs/benchmarks/d7_live_baseline_smoke_2026_06_23/` stores an opt-in live candidate-selection baseline smoke artifact. These prove local workflow/provenance plumbing over synthetic data only; they are not held-out D7 validity evidence, live-baseline quality evidence, superiority evidence, methodological-validity evidence, or SOTA evidence.
- D7 live-baseline CLI portability:
  `qc_cli.py run-d7-live-baseline <project_id> --projects-dir path ...`
  delegates that project-store path to `scripts/run_d7_live_baseline.py`. This
  is a canonical execution surface for portable live-baseline packages, not
  live-baseline evidence by itself.
- **D7 live baseline CLI aliases:** `qc_cli.py run-d7-live-baseline <project_id> --output live_baseline.json --model ...` delegates to `scripts/run_d7_live_baseline.py`, which writes an opt-in live candidate-selection baseline package for `BASELINES=`. D7 comparison protocol/preflight can now guard those live packages when the protocol declares `baseline_mode="live_candidate_selector"` and the expected model/config metadata. This is a package generator and preflight substrate over bounded retrieval candidates, not a committed held-out D7 result, unbounded generic ChatGPT baseline, or superiority claim.
- **INV-7 fixture CLI aliases:** `qc_cli.py run-inv7-fixtures --output inv7.json` delegates to `scripts/run_inv7_fixtures.py`, and `qc_cli.py run-inv7-live-fixtures --output inv7_live.json --model ... [--fixtures manifest.json]` delegates to `scripts/run_inv7_live_fixtures.py`. `qc_cli.py validate-inv7-package`, `qc_cli.py validate-inv7-live-protocol`, `qc_cli.py inv7-live-preflight`, and `qc_cli.py compare-inv7-packages` delegate to the canonical validation/preflight/comparison scripts. These generate, validate, preflight, or compare scorecard-compatible fixture packages only; external fixture manifests enable governed held-out execution, but no held-out benchmark evidence exists until a registered live run is executed, preflighted, scored, and interpreted under the claim discipline.
- **D9 protocol input surface:** `make validate-d9-interpretive-preference-protocol PROTOCOL=protocol.json` / `scripts/validate_d9_interpretive_preference_protocol.py protocol.json` validates pre-evaluation D9 blind preference protocol metadata before forced-choice outcomes are collected or scored. `make d9-interpretive-preference-preflight PROTOCOL=protocol.json PREFERENCE=preference.json` / `scripts/preflight_d9_interpretive_preference_protocol.py protocol.json --preference-file preference.json` checks concrete D9 preference results against the registered protocol before scoring. `make bench D9_PROTOCOL=protocol.json PREFERENCE=preference.json` / `scripts/bench_phase0.py --d9-interpretive-preference-protocol-file protocol.json --interpretive-preference-file preference.json` enforces the same preflight at score time, blocks scorecard/output/artifact writes when it fails, records `_meta.preflight_reports.d9_interpretive_preference` when it passes, and uses the supplied protocol metadata for local D9 non-inferiority assessment without mutating saved project state. These validators and guards are orchestration/provenance only, not populated held-out benchmark evidence.
- **D3 baseline input surface:** D3 baseline predictions use `D3_BASELINES=d3_baselines.json` / `--d3-baselines-file` / package manifest `d3_baselines_file`, with payloads shaped as a JSON list of baseline records, a legacy object containing `application_baselines`, or a schema_version=1 package with `package_type="qualitative_coding.d3_application_baseline_predictions"`. `make validate-d3-baseline-package PACKAGE=...` validates versioned packages, `make validate-d3-comparison-protocol PROTOCOL=...` / `qc_cli.py validate-d3-comparison-protocol ...` validates pre-run comparison metadata, `make d3-comparison-preflight PROTOCOL=... GOLD=... PREDICTIONS="..."` / `qc_cli.py d3-comparison-preflight ...` cross-checks concrete versioned gold/baseline packages against that protocol before scoring, and `make bench D3_PROTOCOL=... D3_GOLD=... D3_BASELINES=...` enforces the same preflight at score time while reporting D3 metric-criteria pass/fail/missing rows when configured. Guarded D3 comparisons require versioned D3 gold and baseline packages; legacy raw inputs remain supported only for unguarded local scoring. These surfaces are provenance/accounting/preflight/score-time guard/metric-criteria metadata only, not held-out D3 evidence.
- **Outputs:** Phase 0 scorecards now include input hashes for the loaded project state, corpus, and supplied external files plus run-configuration hashes for persisted methodology/model/config metadata. When `--artifact-dir` / `ARTIFACT_DIR=` is supplied, Phase 0 writes a versioned run directory with `scorecard.json`, `timing_d10.json`, and `manifest.json`; the manifest records input hashes, run-configuration hashes, scorecard and timing hashes, CLI provenance, claim-discipline text, and explicit `prompt_hashes.status=not_run` / `prompt_eval.status=not_run` caveats. `make verify-phase0-benchmark-artifact ARTIFACT=...` verifies those local files against the manifest. D7 retrieval comparison can also write a versioned artifact directory with `report.json` and `manifest.json` when `--artifact-dir` / `ARTIFACT_DIR=` is supplied; that manifest records report hash, input hashes, command provenance, prompt-eval-not-run status, and D7 claim caveats. A Phase 0 package manifest and D7 comparison package manifest can drive those same outputs from one file, with relative paths resolved from the manifest directory. The D7 comparison package writer can produce that D7 manifest after validating inputs. The target full harness output remains a richer `benchmark_results/` package with per-dimension scores, CIs, baseline deltas, dataset + prompt + model hashes, and a generated scorecard. These hashes are the artifact evidence the theory doc's claim discipline requires before any public SOTA statement; Phase 0 and D7 comparison hashes/packages are provenance metadata, not validity evidence.

## 7. Acceptance criteria (the SOTA gate)

Two different statistical tests, because we make two different kinds of claim — do not conflate them:

- **Superiority** (for "more X than existing methods", e.g. D1/D2/D7): licensed only when the system is ≥ the named baseline with a **CI that excludes the baseline** (a one-sided superiority test).
- **Non-inferiority / parity** (for "matches expert humans", e.g. D9 and D3 where parity is the claim): licensed only when the system is within a **pre-registered non-inferiority margin** of the human ceiling — i.e. the CI for (system − human) lies above −δ for a δ fixed *before* the run. A superiority test is the wrong tool for a parity claim; using "CI excludes baseline" everywhere would either over-reject parity or smuggle in an unearned superiority claim.

Both require a held-out, prompt-frozen, contamination-checked dataset, recorded with dataset/prompt/model hashes. Until a dimension passes its appropriate test, claim discipline (theory doc §14) applies: describe capability, not superiority/parity.

## 8. Phasing (smallest real slice first)

- **Phase 0 local scorecard — DONE.** `qc_cli.py bench <project>` / `make bench ID=<project>` (`qc_clean/core/bench.py` → `phase0_scorecard`) computes **D1 grounding** with a local Wilson interval (now real: `verify_grounding` returns the fraction of applications whose span anchor verifies — INV-1 landed), **D2 coverage** with local Wilson intervals (including examined-and-judged coverage under `--exhaustive` and coded-segment rate over examined decisions), surfaces externally supplied **D4 codebook-quality** rubric outcomes with local rubric-mean bootstrap intervals through `CODEBOOK_QUALITY=quality.json`, can validate pre-evaluation D4 protocol metadata (`make validate-d4-codebook-quality-protocol PROTOCOL=protocol.json`), can preflight D4 result files against that protocol (`make d4-codebook-quality-preflight PROTOCOL=protocol.json QUALITY=quality.json`), and can enforce that D4 preflight at score time when `D4_PROTOCOL=...` / `--d4-codebook-quality-protocol-file` is supplied, surfaces **D5** reliability/stability with Gwet's AC1, prevalence tables, and local row-bootstrap intervals when present, includes a gold-dependent exact code/source-anchor **D3 application-validity** score with recall/precision Wilson intervals, F1 bootstrap intervals, local same-code/doc span-IoU plus Modified Hausdorff diagnostics, exact-key binary system-vs-gold percent agreement/κ/AC1/Krippendorff's α plus prevalence, and human-ceiling exact-metric comparison plus human-human κ/α/AC1 metadata when supplied through a versioned `D3_GOLD=d3_gold.json` package, includes externally supplied **D6 counterfactual bias** scoring with code-change-rate Wilson intervals through `BIAS_COUNTERFACTUAL=bias.json` and externally supplied **D6 stratified bias** scoring with accuracy/error-rate Wilson intervals, per-attribute/per-group summaries, per-surface summaries, and max error-rate gaps through `BIAS_STRATIFIED=bias_stratified.json`, can validate pre-run D6 bias-audit protocol metadata (`make validate-d6-bias-protocol PROTOCOL=protocol.json`), can preflight D6 result files against that protocol (`make d6-bias-preflight PROTOCOL=protocol.json STRATIFIED=... COUNTERFACTUAL=...`), and can enforce that preflight at score time when `D6_PROTOCOL=...` / `--d6-bias-protocol-file` is supplied, includes a gold-dependent **D7 disconfirmation** exact-anchor score with recall/precision Wilson intervals, F1 bootstrap intervals, local same-target/doc span-IoU plus Modified Hausdorff diagnostics, exact-key binary system-vs-gold percent agreement/κ/AC1/Krippendorff's α plus prevalence, local paired baseline-delta bootstrap intervals, and human-ceiling exact-metric comparison plus human-human κ/α/AC1 metadata when supplied through a versioned `GOLD=gold.json` package, can score externally supplied D7 baseline predictions through `BASELINES=baselines.json` with per-baseline local same-target/doc span-IoU plus Modified Hausdorff diagnostics, reports externally supplied **INV-7 prompt-injection** fixture outcomes with pass/attack-rate Wilson intervals plus per-surface/per-attack-type summaries when supplied through `PROMPT_INJECTION=inv7.json` (raw list, object with `prompt_injection_evaluations`, or schema_version=1 INV-7 package), includes an externally supplied **D8 GT-fidelity** scorecard with local rubric-mean bootstrap intervals through `GT_FIDELITY=gt_fidelity.json`, can validate pre-evaluation D8 protocol metadata (`make validate-d8-gt-fidelity-protocol PROTOCOL=protocol.json`), can preflight D8 result files against that protocol (`make d8-gt-fidelity-preflight PROTOCOL=protocol.json GT_FIDELITY=gt_fidelity.json`), and can enforce that preflight at score time when `D8_PROTOCOL=...` / `--d8-gt-fidelity-protocol-file` is supplied, includes an externally supplied **D9 interpretive-preference** scorecard through `PREFERENCE=preference.json`, can validate/preflight D9 protocol metadata (`make validate-d9-interpretive-preference-protocol PROTOCOL=protocol.json`, `make d9-interpretive-preference-preflight PROTOCOL=protocol.json PREFERENCE=preference.json`), and can enforce that D9 preflight at score time when `D9_PROTOCOL=...` / `--d9-interpretive-preference-protocol-file` is supplied, includes an externally supplied **confidence-calibration** scorecard with Brier/ECE bootstrap intervals through `CALIBRATION=calibration.json`, can validate/preflight/enforce confidence-calibration protocol metadata (`make validate-confidence-calibration-protocol PROTOCOL=protocol.json`, `make confidence-calibration-preflight PROTOCOL=protocol.json CALIBRATION=calibration.json`, `make bench CONFIDENCE_PROTOCOL=protocol.json CALIBRATION=calibration.json`), reports **D10 cost/latency** from matching `llm_client` observability rows, reports **D10 wall-clock runtime** from the last local `project run`, includes `_meta.input_hashes` for project/corpus/external inputs and `_meta.run_configuration_hashes` for persisted config/model metadata, can run from a versioned Phase 0 package manifest (`make bench-package PACKAGE=...`), can validate pre-label adjudication protocol metadata (`make validate-adjudication-protocol PROTOCOL=protocol.json`), can preflight a protocol against a concrete sample package (`make adjudication-protocol-preflight PROTOCOL=protocol.json SAMPLE=sample.json`), can export unlabeled adjudication sample packets (`make adjudication-sample ID=<project> OUTPUT=sample.json`), can validate completed adjudication response package shape/completeness (`make validate-adjudication-responses PACKAGE=sample.json`), can preflight completed responses against protocol/sample provenance (`make adjudication-response-preflight PROTOCOL=protocol.json SAMPLE=sample.json RESPONSES=responses.json`), can import valid completed responses into D3/D7 package inputs with optional import-time preflight guard inputs (`make import-adjudication-responses ... PREFLIGHT_PROTOCOL=protocol.json PREFLIGHT_SAMPLE=sample.json`), can write a strict manifest from imported D3/D7 package inputs (`make write-phase0-adjudication-package ...`), and can write a versioned Phase 0 `benchmark_results/` package containing `scorecard.json`, `timing_d10.json` with runtime environment metadata, and manifest hashes. Deterministic and LLM-free unless a separate opt-in live INV-7 fixture file or embedding retrieval export is generated before scoring; D7 span-overlap diagnostics are local error-analysis metadata only, not semantic disconfirmation validity or held-out evidence; prompt hashes are explicitly `not_run` until the future `prompt_eval` suite executes frozen prompts. Remaining harness work: wire into `prompt_eval` for frozen case sets beyond the local exact-key bootstrap, build/run held-out D3/D7 gold sets from real adjudication protocols, run D4 LLM-judge and blind expert-panel evaluations, add full D3 semantic/multi-label Krippendorff's α agreement and populated human-ceiling comparison data, run a populated prompt_eval-backed D6 bias suite, collect D8 expert GT-fidelity rubric outcomes under a pre-registered protocol, collect blind expert D9 preference outcomes under a pre-registered non-inferiority margin, populate held-out confidence-calibration labels, run actual/live baselines on held-out data, run broader held-out live adversarial prompt-injection fixtures beyond the built-in canary against a committed benchmark protocol, turn public benchmark timing into full benchmark artifacts with controlled environment/baseline context, and run on reused public gold as a comparator.
  D9 protocol metadata can now be validated before outcome collection, D9
  result files can now be preflighted against those protocols, and `make bench
  D9_PROTOCOL=... PREFERENCE=...` can enforce that preflight while using the
  protocol metadata for a local non-inferiority margin assessment, but no D9
  parity claim is licensed without populated held-out blind expert outcomes.
  It can also score externally supplied D3 baseline predictions through `D3_BASELINES=d3_baselines.json`, reporting exact-key system-minus-baseline deltas, local paired bootstrap intervals, and per-baseline same-code/document span-overlap diagnostics when D3 gold is present; `make validate-d3-comparison-protocol` validates pre-run D3 comparison metadata, `make d3-comparison-preflight` can check concrete protocol/gold/baseline package matching before scoring, and `make bench D3_PROTOCOL=... D3_GOLD=... D3_BASELINES=...` can enforce that guard before scorecard/output/artifact writes while reporting metric-criteria pass/fail/missing rows when configured.
- **Phase 1 — small adjudicated gold.** Build/borrow a small expert gold set; compute D3 (κ/α, IoU/Hausdorff), D4 (codebook quality), D7 (disconfirmation recall) vs the human ceiling.
- **Phase 2 — full benchmark + public scorecard.** Add baselines (ChatGPT, commercial, prototypes), populated D6 stratified/counterfactual bias protocols, confidence calibration, D8 (GT fidelity), D9 (interpretive-depth preference). Publish the scorecard with the SOTA gate (§7) applied per dimension.

## 9. Threats to the evaluation itself

- **Benchmark construct validity** — does each metric measure the dimension it names? (cf. "Measuring what Matters," arXiv:2511.04703). Document the construct for each.
- **Gold disagreement** — humans disagree; always report the human–human ceiling, never treat one coder as truth.
- **Train/test contamination** — public datasets may be in training data; flag, and base headline claims on fresh in-house gold.
- **Prompt overfitting** — freeze prompts/models and hold out test sets; `instruction_search` optimizes on a *separate* dev split only.
- **LLM-judge bias** — `llm_judge` (D4) can favor LLM-style prose; cross-check against the blind human panel.

## 10. References

Human IRR bands and gold-via-consensus method: qualitative content-analysis IRR literature; PLOS Digital Health / medRxiv blinded comparison (expert consensus panels). Span-alignment metrics + released human-coded data: LLMCode (Oksanen, Lucero, Hämäläinen). Hierarchical-coding head-to-head: HICode (Zhong, Wang, Field, EMNLP 2025). GT-style schema alignment: LOGOS (Pi, Yang, Nguyen). Systematic-bias caution: Ashwin, Chhabra & Rao (2025, *Sociological Methods & Research*). Benchmark construct-validity caution: "Measuring what Matters" (arXiv:2511.04703). Stats + experiment infra: `prompt_eval` (bootstrap CI, Welch's test, evaluators). See `PROJECT_THEORY_AND_GOALS.md` §11/§15 for the consistency-vs-validity and unit-of-analysis context this harness resolves.
