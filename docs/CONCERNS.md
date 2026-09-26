# Qualitative Coding Concern Register

**Status:** Supporting historical risk register, not an active roadmap. Current
product direction and priorities are owned by
[Current State and Roadmap](CURRENT_STATE_AND_ROADMAP.md). Security, privacy,
publication, or empirical-evaluation concerns below become active only when the
current work crosses that boundary or the user explicitly selects them.

Wiki home: http://localhost:8088/index.php/Project_Wiki

## Open Concerns

| ID | Concern | Severity | Current mitigation | Next evidence/action |
|---|---|---:|---|---|
| QC-SYN-001 | Exact synthesis evidence custody does not by itself prove that generated proposition language is semantically entailed by the selected applications. | High | Plans #321–#329 built, tested, and observed the default-disabled verifier seam; a `partial` verdict stopped promotion with no state mutation at `$0.0195515`. Plan #330 and the completed Plan #332 demo expose that rejected outcome. This is bounded safety evidence, not broad verifier accuracy or runtime readiness. | Keep the verifier opt-in and retain the rejected outcome in future demos. Any default/promotion claim requires representative source-bound evidence and separate review. |
| QC-PORT-001 | No authorized sanitized real-data reviewer corpus is published. | High | Plan #250 completed an attributed, license- and hash-bound real run over three consented/anonymized CC BY 4.0 Princeton transcripts. Its safe aggregate record is committed, while PDFs, extracted text, quotations, state, report, API snapshots, and model logs remain local-only after privacy review. This closes the default-path real-corpus execution gap, not the public reviewer-corpus or methodological-evidence gap. | Obtain an independently privacy-reviewed release decision before publishing non-synthetic reviewer content; otherwise keep using the real-run aggregate record beside the synthetic public walkthrough. |
| QC-PORT-010 | Sanitization/de-identification is needed before any public/shareable real-corpus claim. | Medium | Plans #239/#243-#246 define the governed boundary, implement strict contracts and fail-closed human review finalization, exercise a local-only NASA package, and allow public output only for explicitly approved synthetic fixtures. No restricted run, privacy guarantee, or non-synthetic publication clearance exists. | Obtain explicit source authority and named human review before a restricted-corpus run; controlled/public non-synthetic release requires the remaining human gates and separate evidence. |
| QC-PORT-002 | Public D3/D7 comparator results are not held-out validity evidence. | High | Plans #251-#259 produced validated public D3 comparator results. Plans #261-#270 built two public D7 comparators and rejected sentence-allocation caps and simple title overlap. Plan #271's true document-content-first mode improved FEVER anchors 73→87 and no-gold-document claims 27→17; Plan #272 confirmed the unchanged mode on SciFact at 29→41 anchors and 23→14 no-gold-document claims. Both frozen public-comparator gates passed, nominating only a separate default-promotion review. The default remains unchanged; state/gold/corpus hashes are bound, no gold answer leaks into retrieval, and source/per-unit artifacts remain local. SciFact and FEVER are public/contamination-possible fact verification, not qualitative interview disconfirmation. | Review default promotion separately and keep public-comparator gains distinct from product validity. Require independently governed held-out/expert interview-domain D3/D7 evidence for any validity claim. |
| QC-PORT-011 | The selected Open Science interview comparator has source-linked human analysis but is neither held out nor multi-coder gold. | High | Plans #273/#275 built the exact comparator; Plans #283/#286 completed fail-closed coverage; and Plans #287–#291 completed XAI-FUNGI transfer plus zero-call localization/component diagnostics. Plan #333 Packet 4.6 then accounted for all 47/73 applications across 34 system source units and exposed 10,015 system-only boundary characters plus three human-only applications inside `no_code` segments. Its LLM semantic judge was independently rejected after repeated control/cardinality failures, so no semantic remediation ranking survives. Packet 4.7 reconstructed the frozen participant-focus boundary, executed exactly two zero-retry calls, scored all 73 human applications, passed all four pre-registered region thresholds, and received independent sign-off. The original package bytes are unavailable; Plan #334 binds surviving system state to a rebuilt human package as an explicitly distinct recovery recomparison. | Treat Packet 4.7 as historical bounded evidence and the recovery route as a separate non-identical readout. Retain Plan #289 pairwise results as primary and require independently governed held-out multi-reviewer evidence to distinguish usefulness, coding correctness, and taxonomy granularity. Never describe current results as parity, reliability, broad validity, superiority, or SOTA. |
| QC-COST-001 | Coverage-oriented application and downstream context serialization are too expensive to scale without route and serialization review. | Medium | Plan #292 reproduced all 98 calls and localized 95.6% of spend to application. Repeated fixed material is 23.70% of application input, unit structure 22.63%, and 72.73% of completion tokens are absent from visible JSON. Batch 32 stays under the projected output ceiling but yields only modest conservative savings; batch 48/64 cross it. Plan #333 Packet 4.5 then completed a cheap three-document DeepSeek V4 Flash run for `$0.02549909`, but negative-case analysis alone consumed 112,489 of 232,512 input tokens and `$0.010176642`, showing a separate downstream serialization risk even when call count and model price are low. | Before another full run, register a controlled frozen-subset comparison of a current cheaper low-reasoning application route, with exact decision/coverage/quality gates and a cost projection. Before scaling the Packet 4.5 workflow or using an expensive model, inspect and compact the negative-case context compiler while preserving exact source custody. Treat batch 32 and compact source-role-safe serialization as secondary factors; do not weaken data-boundary safety or change discovery/semantic models casually. |
| QC-OPS-001 | Shared-client SQLite observability can silently miss completed calls even when the JSONL dual-write succeeds. | Medium | The final Plan #340 deployment canary retained all six exact calls in JSONL, while SQLite retained only the first three. The full JSONL was copied under the persistent runtime mount and `LLM_CLIENT_DATA_ROOT` now writes future JSONL there directly; analysis execution and the browser result completed normally. | Reproduce and diagnose the shared-client SQLite dual-write boundary before treating SQLite alone as complete trace/cost evidence. Until then, require JSONL/SQLite count reconciliation for deployment canaries and retain both on persistent storage. |
| QC-OPS-002 | Shared-client records for provider-accepted responses that fail local structured-output validation can omit token and cost fields. | Medium | Plan #343 retained the complete failed responses and validation errors for database records 12025 and 12026, but their token and cost fields are null. The subsequent valid Terra call has complete observed usage and cost. No missing cost is estimated or silently treated as zero. | Repair the shared-client validation-failure observability boundary so provider usage is retained before local parsing raises; until then, report failed-call spend as unknown and distinguish it from fully observed successful calls. |
| QC-PORT-003 | Grounded-theory language can overclaim methodological fidelity. | High | Docs use "grounded-theory-inspired" and warn against "full GT". | Create D8 GT-fidelity protocol results before any stronger GT claim. |
| QC-PORT-012 | The public grounded-theory demonstration shows theory objects that a researcher's own run cannot produce, which a reviewer can reasonably read as a claim about the tool. `/public` presents typed propositions, proposition appraisal for fit and counterevidence, category-adequacy questions, revision, and a source-linked theory report. All of these come from `qc_clean/core/grounded_theory_development.py`, which is imported by the demo, the API server, and one-off scripts over the pinned Open Science corpus, and by **zero pipeline stages**. `project run --methodology grounded_theory` yields only open codes, axial relationships, core categories, a theoretical model, and memos. | High | Recorded 2026-09-06 in the [Capability Dependency Graph](CAPABILITY_DEPENDENCY_GRAPH.md) as capability `T1` and in the [Current State and Roadmap](CURRENT_STATE_AND_ROADMAP.md) as the declared finish line, so the split is stated rather than implied. Distinct from QC-PORT-003, which concerns GT claim language rather than the demo/pipeline capability split. | Until `T1` lands, do not describe the demonstrated theory-development capabilities as available to a user's own corpus; say explicitly that they are shown over a pinned corpus. Closing `T1` retires this concern. |
| QC-PORT-004 | Prompt-boundary evidence can be mistaken for broad prompt-injection robustness. | Medium | INV-7 docs and canary READMEs caveat fixture/canary scope. | Run broader held-out adversarial fixtures under a committed protocol. |
| QC-PORT-006 | Competitor landscape changes quickly, and the current field separates mature commercial workflow breadth from narrower but empirically studied research prototypes. | Medium | The 2026-07-24 landscape re-audit (recoverable through the [historical evidence ledger](HISTORICAL_EVIDENCE_LEDGER.md)) confirms QC's distinctive implementation bundle but also records gaps: no held-out multi-reviewer interview result, no human workflow study, no shared cost/latency comparison, and product-breadth deficits versus commercial CAQDAS. Plans #332 and #333 completed their bounded configuration, source-steppable analysis, and researcher-workflow tracks without claiming parity. | Re-audit immediately before public comparative language. Resume Plan #331 plus a pre-registered shared evaluation before using empirical SOTA, parity, best, superiority, or better-workflow language. |
| QC-PORT-007 | The system is extensive enough that reviewers may miss the main story. | Low | Plans #246-#249 provide a generated five-stage synthetic evidence brief and a provenance-bound UI screenshot; Plan #250 adds a compact real-corpus source/run record without publishing source passages. | Lead reviewers through the synthetic visual walkthrough, then the Plan #250 aggregate real-run evidence; keep the synthetic/public and real/local-only boundaries explicit. |
| QC-ABD-002 | Abductive candidate quality thresholds are exploratory and should not be frozen prematurely. | Medium | `docs/LONG_TERM_EXECUTION_PLAN.md` treats candidate quality as a readout/rubric dependency, not a fixed proof threshold. | Use reviewer packets and later adjudication rubrics to discover stable quality dimensions. |
| QC-WB-001 | Future `mixed_methods_workbench` / `process_tracing` alignment can drift if QC exports untyped JSON. | Low | Plan #233 adds a strict schema_version=1 QC-side handoff package and validator while keeping process-tracing inference outside this repo. Process-tracing consumer review on 2026-06-25 accepted it as a QC-side fixture/adaptor input and requested no QC schema changes. | Keep the seam caveated: the package is not a runnable PT input. Future PT/workbench adapter work must supply the research-design/source-packet overlay outside QC. |

## Current Triage — 2026-07-28

Plans #333–#340 are complete. The canonical no-login Mac mini + Tailscale
Funnel demo passed desktop/mobile browser checks, excluded-route negatives, and
a paid guest-analysis canary over the fixed public model. Its preloaded
25-interview Open Science analysis remains an exploratory public-source artifact,
not validation or superiority evidence. The separately prepared real Open Science route
is a labeled recovery recomparison because original Packet 4.7 package bytes
are unavailable; its bound corpus/human inputs fail closed, its real review
route is browser-covered, and retained Packet 4.7 usage is identified as
historical. The existing workspace now has a
typed, source-integrity-checked matrix; theme/attention navigation; durable
evidence collections; saved queries; attribute comparison; source-character
sequence; a real/synthetic walkthrough; a source-cited write-up; and a
credential-free reset/serve/restart path. Packet 4.6's semantic evaluator
failed closed; no judgment from it is used. Packet 4.7 passed its bounded
controls; it is historical evidence rather than a byte-identical same-route
replay. The scoped deductive SOTA+ capability readiness milestone remains
closed for the synthetic credential-free workspace. Held-out
evaluation, collaboration/multimodal, source-time, numeric/date, and named-tool
interoperability require explicit selection. QC-OPS-001 records the observed
SQLite/JSONL dual-write gap; persistent JSONL now prevents container replacement
from deleting the complete fallback trace. QC-PORT-006 and QC-SYN-001 remain
open: this is feature/workflow evidence, not usability, empirical parity,
methodological validity, superiority, or empirical SOTA.

## Historical Slice-Boundary Triage

### Plan #332 completion

Plan #332 completion triage: QC-WORKFLOW-001 is resolved. The persisted
semantic seed-conflict review preserves source snapshots, explicit decisions,
and atomic activation across CLI/API/browser surfaces. The credential-free
workbench demo exposes that applied review with policy/model identity, separate
coding/calibration layers, hierarchy/stale impact, semantic-rejection context,
and native exports. QDC/QDPX/Excel import, manual user annotation,
collaboration, multimodal input, visualization, and held-out validation remain
deferred rather than blocked. QC-PORT-006 and all comparative claim restrictions
remain open.

## Slice-Boundary Triage — 2026-07-24

Plan #329 completion triage: QC-SYN-001 remains open but the integrated strict
two-call seam was observed below its `$0.05` ceiling. A verifier `partial`
verdict stopped promotion and preserved input state; no retry or fallback
occurred. QC-COST-001 gains a small synthesis/verifier observation but remains
open for corpus-scale application. Plan #330 owns outcome-oriented demo evidence
packaging; no default, validity, parity, or SOTA claim changes.

Plan #328 completion triage: QC-SYN-001 remains open but the verified internal
seam now fails closed before state mutation. QC-COST-001 remains open for an
integrated run: the verifier's per-call cap is explicit, but combined
synthesis-plus-verifier cost is unobserved. Focused tests pass 70/70; one
adjacent stale-default expectation is inherited, and a broad-suite attempt was
stopped after known inherited failures stalled. Plan #329 owns no-spend canary
preflight. No provider/default/CLI/API/persistent-verdict change exists.
All other concerns retain their prior dispositions.

## Slice-Boundary Triage — 2026-07-23

Plan #327 completion triage: QC-SYN-001 remains open but its integration
architecture is decided. ADR 0004 requires an explicit opt-in verifier model,
budget, output cap, timeout, shared trace/distinct task, and zero retries;
every noneligible or corrupt verdict fails before mutation. QC-COST-001 remains
open for integrated execution because the existing budget field is per-call,
not a total-run cap; the later canary must preflight combined cost. Plan #328
owns provider-free implementation, with no runtime/default/CLI/API change.
All other concerns retain their prior dispositions.

Plan #326 completion triage: QC-SYN-001 remains open but advances to a
provider-free runtime-integration design. One zero-retry `$0.0090735` Luna call
matched all five document-disjoint held-out clause, evidence, and publication
decisions; trace and independent sign-off select only
`nominate-runtime-design`. QC-COST-001 is satisfied with exact accounting and
no retry, repair, replay, or fallback. Plan #327 owns the opt-in design; no
runtime/default change exists. All other concerns retain their prior
dispositions.

Plan #325 completion triage: QC-SYN-001 remains open with a materially stronger
next test. Five expected dispositions and evidence relations are independently
signed off over five source-verified documents disjoint from the prior
calibration documents; answer leakage and deterministic rebuild checks pass.
QC-COST-001 is satisfied because no provider call occurred and the successor is
bounded to one zero-retry `$0.03` call. Plan #326 owns execution. All other
concerns retain their prior dispositions.

Plan #324 completion triage: QC-SYN-001 remains open. Luna returned all four
clause dispositions exactly in one zero-retry `$0.01098775` call. Independent
review rejected the original evidence scorer because it conflated support for
one constituent with whole-clause publication eligibility; the corrected
provider-free readout passes, but visible calibration cases cannot authorize
runtime promotion. QC-COST-001 is satisfied for this slice: one physical call,
zero retries, exact token/cost accounting, and no repair or replay. Plan #325
owns the provider-free held-out control design. All other concerns retain their
prior dispositions.

Plan #323 completion triage: QC-SYN-001 remains open and verifier semantics
remain unknown. The exact packet was ready, but OpenRouter reported a negative
balance and direct OpenAI rejected the sole request as insufficient quota.
Independent sign-off confirms the qualified `reject-verifier` decision for this
unavailable run. QC-COST-001 is preserved: no tokens or cost were recorded, no
retry/fallback occurred, and Plan #324 cannot spend until fresh positive funding
evidence exists. All other concerns retain their prior dispositions.

Plan #322 completion triage: QC-SYN-001 remains open but its deterministic
contract risk is retired. The provider-free boundary rejects digest drift,
missing/padded identities, every non-supported clause disposition, irrelevant
selected evidence, and unavailable verification before input-state mutation.
The wrapper remains unwired, so this is not yet a working runtime safeguard.
Plan #323 owns the one remaining immediate empirical dependency: whether a
role-separated verifier correctly distinguishes the frozen cases. QC-COST-001
is bounded by one small packet, zero retries, and a `$0.05` ceiling. All other
concerns retain their prior dispositions.

Plan #321 completion triage (2026-07-23): QC-SYN-001 is added as the
highest-priority local correctness concern. The current deterministic
application/offset/hash boundary remains necessary but is explicitly
insufficient for entailment. Plan #322 is limited to provider-free clause,
packet, verdict, and atomic-publication contracts; Plan #323 owns the unresolved
verifier behavior. QC-COST-001 is respected by excluding a full synthesis prompt
from calibration. All prior concerns retain their existing dispositions; no
validity, parity, or default-promotion claim changes.

## Slice-Boundary Triage — 2026-07-22

Plan #277 completion triage: QC-PORT-011 remains open and now points to sparse
default-path selection as the next localizable risk. QC-PORT-001,
QC-PORT-010, and QC-PORT-007 remain mitigated by local-only unit artifacts and
the compact aggregate record. QC-PORT-002/003/004/006, QC-ABD-002, and
QC-WB-001 remain deferred; the comparison did not expand their claim scope.
No new ambient concern was created. The next slice must vary one selection
mechanism only and retain grounding, cost, privacy, and claim-boundary gates.

Plan #278 completion triage: QC-PORT-011 remains open. The fixed-application
lexical candidate was non-dominated but exposed 8.62× greater selected-character
opportunity, so it cannot support a passage-choice or improvement claim.
QC-PORT-001/010/007 remain mitigated by local-only unit artifacts;
QC-PORT-002/003/004/006, QC-ABD-002, and QC-WB-001 remain deferred. No new
ambient product defect was introduced. The next slice must control character
budget and span granularity before transfer or default work.

Plan #279 completion triage: QC-PORT-011 remains open. Exact application-length
matching exposed a 221-character union-topology difference, but the lexical
candidate was dominated even with more union opportunity and is rejected.
QC-PORT-001/010/007 remain mitigated; QC-PORT-002/003/004/006, QC-ABD-002,
and QC-WB-001 remain deferred. No new concern was created. The next decision is
a separately frozen default quote-cap expansion versus the already selected
XAI-FUNGI transfer, with no default promotion before stable evidence.

Plan #280 completion triage: QC-PORT-011 remains open. A two-line five-quote
variant improved paired region recall, precision, grounding acceptance, and
breadth in one stochastic run, nominating confirmation only. QC-PORT-001/010/
007 remain mitigated by local-only unit artifacts; QC-PORT-002/003/004/006,
QC-ABD-002, and QC-WB-001 remain deferred. No new concern was created. Require
one frozen confirmation before transfer and do not treat public single-author
automated overlap as validity or default-promotion evidence.

Plan #281 completion triage: QC-PORT-011 remains open. Expanded-five repeated
overlap gains but failed the frozen grounding-acceptance confirmation gate and
is closed without transfer/default nomination. QC-PORT-001/010/007 remain
mitigated; QC-PORT-002/003/004/006, QC-ABD-002, and QC-WB-001 remain deferred.
No new concern was created. Do not tune another quote cap post hoc on this
corpus; reassess the risk order and preserve the need for independent evidence.

Plan #282 completion triage: QC-PORT-011 remains open and is reframed as a
coverage-boundary risk rather than another quote-count parameter. Exact
grounding and explicit per-segment decisions are invariants; discovery versus
application is architecture; fast versus coverage-oriented analysis is product
policy; batching/model/default choices remain empirical. The existing
one-call exhaustive path is structural substrate, not qualifying operational
coverage evidence. QC-PORT-001/010/007 remain mitigated by local-only unit
artifacts; QC-PORT-002/003/004/006, QC-ABD-002, and QC-WB-001 remain deferred.
No new ambient concern remains. Plan #283 must implement and frozen-run
validate the fail-closed two-pass path before transfer or default review.

Plan #283–#286 completion triage: QC-PORT-011 remains open but its local
execution uncertainty is retired. The opt-in exhaustive path completed a fresh
single-model run with exact decision and grounding coverage; exact-core and
context-passage roles are now separate opt-in layers. The remaining uncertainty
is independent transfer and later human evidence, not another Open Science
batch/span tuning exercise. QC-PORT-001/010/007 remain mitigated by local-only
unit artifacts; QC-PORT-002/003/004/006, QC-ABD-002, and QC-WB-001 remain
deferred. The next registered evidence slice should build the XAI-FUNGI
source/gold-separated transfer substrate and must not silently substitute the
unimplemented external preprocessing producer.

Plan #287 completion triage: QC-PORT-011 remains open, but transfer source
identity, atomic-row provenance, aggregate-human separation, and released
identifier irregularities are now explicit and verified. The human release has
aggregate participant/code/context counts, not passage labels, per-coder rows,
or an agreement statistic; exact overlap semantics from Open Science therefore
cannot be copied silently. QC-PORT-001/010/007 remain mitigated by ignored raw
and unit-level artifacts plus the aggregate-only record. QC-PORT-002/003/004/
006, QC-ABD-002, and QC-WB-001 remain deferred. No new ambient concern remains.
The next plan must freeze the row-to-coding/context-unit contract and
aggregate-only comparison before any model call; use an external preprocessing
producer only if an implemented accepted handoff actually exists.

Plan #288 completion triage: QC-PORT-011 remains open, but the fragmentary-row
denominator and monolithic-discovery risks are retired without model tuning.
All participant atoms now map once into bounded exact turn units, context is a
separate non-target role, and discovery/application topology is hash-bound
before execution. This is source-structure projection, not ideal semantic
segmentation or external semantic preprocessing. QC-PORT-001/010/007 remain
mitigated by local raw/unit/prompt artifacts and an aggregate-only record.
QC-PORT-002/003/004/006, QC-ABD-002, and QC-WB-001 remain deferred. No new
ambient concern remains. The next plan must freeze provider/model, budget,
checkpoint/resume, and participant/code aggregate comparison semantics before
the first of 96 possible calls (one discovery plus 95 application batches).

Plan #289 completion triage: QC-PORT-011 remains open but independent transfer
execution uncertainty is retired. One Luna route completed all 2,273 decisions
before human outcomes opened, and denominator-honest comparison exposed low
specificity, many-to-many semantic matching, and coverage of only 13/82 human
codes. Those findings do not license threshold tuning, agreement, reliability,
validity, parity, or default promotion. QC-PORT-001/010/007 remain mitigated by
ignored raw/unit/model artifacts and an aggregate-only record. QC-PORT-002/
003/004/006, QC-ABD-002, and QC-WB-001 remain deferred. No new ambient concern
remains. The next slice should be a separately registered zero-call
localization or an accepted preprocessing-producer integration; otherwise the
roadmap advances only with authority for a held-out multi-reviewer study.

Plan #290 completion triage: QC-PORT-011 remains open, but missing-row
arithmetic and generic "many-to-many" explanations are narrowed. Complete
denominators contain 90/94 false positives; high system-over-human prevalence
gaps contain 55/94; and strong topology consists only of five one-to-one plus
four one-system/two-human components. The mandatory reframe classifies the
next question as evaluation-unit architecture, not a semantic threshold or
model parameter. QC-PORT-001/010/007 remain mitigated by local step-down
records and an aggregate-only publication. All other open concerns retain
their prior dispositions. No new ambient concern remains. If pursued, the next
slice must pre-register denominator-honest component semantics and preserve
Plan #289's pairwise result.

Plan #291 completion triage: QC-PORT-011 remains open. The denominator-honest
component operator recovered 29/94 pairwise false-positive instances, proving
that one-system/two-human granularity creates some pairwise double-counting.
However, those four components retain 17 false positives, five true negatives,
and specificity 0.2273. The mandatory reframe therefore classifies
commensurability as a resolved partial artifact and residual cause as a
human-evidence boundary, not an empirical model/prompt parameter. Aggregate
rows cannot separate genuine coding errors from analytically overbroad system
codes. QC-PORT-001/010/007 remain mitigated by local detail and aggregate-only
publication; all other concerns retain their prior dispositions. No new
ambient concern remains.

Plan #292 completion triage: QC-COST-001 is added as a medium operational
concern. Exact attribution identifies application reasoning behavior as the
largest individually actionable cost mechanism, followed by structural
serialization and repeated codebook material. The mandatory reframe classifies
complete coverage and source/data-role safety as invariants; discovery versus
application model responsibility as architecture; cost/speed as product
policy; and replacement-model quality as empirical. QC-PORT-011 and all other
concerns retain their prior dispositions. No full run or default change is
authorized; the next paid slice, if pursued, must be a small controlled
frozen-subset route comparison.

## Prior Slice-Boundary Triage — 2026-07-22

Plan #276 reviewed every open row against the current risk-ordered roadmap.
"Deferred" means deliberately sequenced behind the present evidence risk, not
forgotten or implicitly resolved.

| ID | Disposition | Roadmap effect |
|---|---|---|
| QC-PORT-001 | Mitigated, remains open | The current source is public and consented, but raw text and unit-level artifacts remain local until a separate release review. It does not block the adapter or local run. |
| QC-PORT-010 | Mitigated, remains open | Preserve the local-only artifact boundary through Slices 1–2; revisit only if non-synthetic publication is proposed. |
| QC-PORT-002 | Deferred | Do not review retrieval-default promotion before the end-to-end interview comparison and any one-variable failure localization. |
| QC-PORT-011 | Open; primary current risk | Drives Slices 1–2: strict source/gold separation first, then a pre-registered bounded comparison with single-author/non-held-out limits. |
| QC-PORT-003 | Deferred | D8 evidence belongs in the held-out multi-reviewer slice; keep "GT-inspired" language until then. |
| QC-PORT-004 | Deferred | Broader injection evidence is not on the current critical path; retain existing bounded claims. |
| QC-PORT-005 | Close candidate | No active review-surface drift was found. Remove from the open table at the next concern-register cleanup if the adapter/run adds none. |
| QC-PORT-006 | Deferred | Re-audit the competitor landscape only before public comparative or SOTA language, not during the adapter/run. |
| QC-PORT-007 | Mitigated, remains open | Slices 1–2 must culminate in one compact evidence packet that preserves the synthetic/public versus real/local boundary. |
| QC-ABD-001 | Close candidate | Browser parity remains complete; reopen only on semantic drift. |
| QC-ABD-002 | Open, exploratory | Do not freeze candidate-quality thresholds; use later reviewer readouts to discover stable dimensions. |
| QC-WB-001 | Deferred | The typed seam is adequate for current work; consumer integration remains outside this repository and current critical path. |
| QC-GOV-001 | Resolved in Plan #276 | The stale completed-first roadmap was replaced by a current risk-ordered spine, while the former capability ordering remains explicitly historical. |

## Slice-Boundary Triage — Plan #275 Completion

Every concern was reviewed after the official adapter run and adversarial
audit. No new adapter defect remains ambient.

| IDs | Disposition | Roadmap effect |
|---|---|---|
| QC-PORT-011 | Mitigated, remains the primary open risk | Exact source linkage and source/gold separation now pass. The single-author, public, non-held-out evidence limit moves intact into the frozen run/comparison slice. |
| QC-PORT-001, QC-PORT-010, QC-PORT-007 | Mitigated, remain open | Raw/unit artifacts remain local and the committed record is aggregate-only. The next slice must preserve that boundary and culminate in one compact evidence packet. |
| QC-PORT-002, QC-PORT-003, QC-PORT-004, QC-PORT-006, QC-WB-001 | Deferred, remain open | None blocks the frozen comparison; retain existing claim limits and revisit only in the risk-ordered slice already named for each concern. |
| QC-ABD-002 | Open, exploratory | No candidate-quality threshold was invented; later human-review evidence remains the appropriate resolution path. |
| QC-PORT-005, QC-ABD-001 | Resolved and removed from the open table | The adapter introduced no review-surface drift, and browser candidate parity remains complete. Reopen only if new drift appears. |
| QC-GOV-001 | Remains resolved | Plan #275 followed the corrected risk order and its full audit/cleanup/triage done-when. |

## Portfolio Judgment

This is valuable portfolio work if framed correctly. The high-signal story is
not "LLM does coding." It is "analyst qualitative workflow made inspectable,
reviewable, exportable, and benchmark-ready."

Plan #250 supplies bounded real-corpus operational evidence, and Plan #275 now
supplies an exact source/gold-separated human-comparison substrate. The next
increment is a pre-registered bounded end-to-end comparison; genuinely strong
validity claims still require later independent multi-reviewer evidence.
