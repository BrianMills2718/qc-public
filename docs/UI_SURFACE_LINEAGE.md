# UI Surface Lineage Gallery

**Status:** Review inventory; not a product-design decision or retirement plan
**Updated:** 2026-08-18 — four independent unfamiliar-reviewer passes
completed (Standalone corpus workspace, Super Qualitative Analysis public
landing, Open Science run-and-compare, and the Review & approve surface),
replacing prior function-only automated coverage. Findings below are cited to
those passes; see [Current State and Roadmap](CURRENT_STATE_AND_ROADMAP.md#current-constraints-and-blockers)
for the standing status line.

This gallery is the one review surface for the major researcher-facing UI
generations in Qualitative Coding. It preserves what a person could see, the
source that produced it, and the minimum recovery path. It does **not** declare
one of these variants canonical or authorize deleting another variant.

## How to use this gallery

Review the entries in order, recording three decisions for each:

1. What user job it performed well.
2. What visual or interaction element belongs in the next canonical desktop
   product.
3. Whether its code is a reusable source, a reference only, or a recovery
   fallback.

The next product decision should select one entry journey, then deliberately
compose retained capabilities. Do not create another parallel landing page as a
substitute for that decision.

## Primary UI generations

### 1. Walkthrough-era public landing

![Walkthrough-era public landing](ui_lineage/01-walkthrough-era-public-landing.png)

| Item | Record |
| --- | --- |
| User job | Understand QC, follow a guided example, inspect Open Science, or begin a small analysis. |
| Distinctive strength | It made **Walkthrough** a named first-class choice beside the other entry paths. |
| Exact source | Git commit `4c928e36` (recover with `git show 4c928e36:qc_clean/plugins/api/public_demo_ui.py`). |
| Recovery | Mac mini retains `qc-public-demo:4c928e3` locally; source is recoverable from the Git commit. This is not an active share URL. |
| Current disposition | `historical_reference` — candidate conceptual baseline for the next entry flow. |

### 2. Super Qualitative Analysis public landing

![Super Qualitative Analysis public landing](ui_lineage/02-sqa-public-landing.png)

| Item | Record |
| --- | --- |
| User job | Understand the product, open a completed analysis, inspect a published theory, or start an analysis. |
| Distinctive strength | Analytically the richest surface of the four by a wide margin: 13 distinct pages under one completed example, including a full generated manuscript with baseline-vs-revised diffing, a natural-language "ask the corpus" interface, and a blind LLM-judge comparison against the human study author's own coding — the only surface where the tool's output is checked against independent ground truth, shown honestly ("stable tradeoff, no overall winner"). A consistent Prev/Next chain plus a "Review in order" checklist kept navigation oriented despite the page-per-view structure. |
| Known defects (2026-08-18) | Landing page has three equal-weight cards with no stated primary path. Core vocabulary sits behind hover tooltips instead of inline explanation. `/public/theory/entman` is jargon-dense ("Theory Forge," "seam," "reified semantic graph") with no plain-language framing — its own deductive-example sub-page explains the idea far better. `/public/example/writeup` silently duplicates `/research` with no link or redirect. Its own guest "Start an analysis" flow produces a stripped-down view+matrix+writeup+per-code result — less complete than the standalone workspace's own-analysis treatment. |
| Exact source | Live container `qc-public-demo:0ab97068`; primary renderer: [`public_demo_ui.py`](../qc_clean/plugins/api/public_demo_ui.py). |
| Live review | **Unpublished as of 2026-09-06.** Funnel port `8443` now serves an unrelated service; this surface is reachable only on the Mac mini at `http://127.0.0.1:8014/`. See [Public Demo Operations](PUBLIC_DEMO_OPERATIONS.md). |
| Current disposition | `active_public_surface` — it remains separately deployed and must not be overwritten by standalone-workspace work. |

### 3. Reviewer evidence workspace

![Reviewer evidence workspace](ui_lineage/03-reviewer-workspace.png)

| Item | Record |
| --- | --- |
| User job | Inspect codes, source anchors, review decisions, analytic objects, and advanced evidence. |
| Distinctive strength | `review_ui.py` (reached at `/review/{project_id}`) is the deepest capability of the four surfaces: blind-then-assisted calibration with a real scored readout ("exact F1: 1" against blind human decisions), and abductive-hypothesis review with rival explanations and evidence gaps. Every action's tooltip is scoped correctly by content type. This is the one capability that is native to the pipeline itself — reusable on any project — rather than a one-off precomputed showcase. |
| Known defects (2026-08-18) | ~~`/review/{id}` is reached only by a single header pill link, styled with the same visual weight as "Raw project data (JSON)," and is absent from `graph_ui.py`'s primary tab row with no cross-link in either direction — a first-time visitor is unlikely to find it.~~ **Fixed 2026-08-19:** `graph_ui.py`'s primary tab row now carries dedicated "Calibration" and "Abductive Candidates" tabs, deep-linked to `/review/{project_id}?mode=calibration` and `?mode=abductive_candidates` (a reciprocal `Analysis` link back to `/graph/{project_id}` already existed in `review_ui.py`). The generic "Review & approve" header link remains for Codes/Claims/Manual Coding/Codebook Policy access. ~~The "what to inspect" guidance box does not update on the Manual Coding or Calibration tabs (stays stuck on Codes-tab text).~~ **Fixed 2026-08-19:** found during a fresh-eyes walkthrough immediately after the tabs above shipped — `modeHelp()` in `review_ui.py` had no case for `manual_coding` or `calibration`, so both silently fell through to the Codes-tab default; added both cases and verified locally that each mode now shows correct guidance. Still open: opening Codebook Policy flips the header to "0 codes / 0 applications" on a fully populated, completed project — reads as data loss. The "Show Frozen Model Applications" button on Calibration fires a real request, receives real data, and renders nothing. Codebook Policy's raw-JSON textarea workflows are a correct expert/secondary surface but are currently reached the same way as everything else. |
| Exact source | [`graph_ui.py`](../qc_clean/plugins/api/graph_ui.py) and [`review_ui.py`](../qc_clean/plugins/api/review_ui.py); deterministic fixture builder: [`build_reviewer_demo.py`](../scripts/build_reviewer_demo.py). |
| Live review | <https://brian-mac-mini.tail9c321e.ts.net:8444/demo> (analysis tabs) and `/review/{project_id}` (review surface) |
| Current disposition | `active_embedded_surface` — candidate analytical core, not a replacement landing page. Its review half now has a real front door from the primary chassis; the remaining defects above are cosmetic/functional polish, not discoverability. |

### 4. Standalone corpus workspace

![Standalone corpus workspace](ui_lineage/04-standalone-workspace.png)

| Item | Record |
| --- | --- |
| User job | Upload a corpus, use a released sample, resume a durable project, and enter its result surfaces. |
| Distinctive strength | The best-built onboarding chassis of the four: a three-path landing page with no ambiguity about which path does what, and a guided tour that spotlights the literal element it is describing and scroll-anchors the tab bar to follow it. Epistemic honesty runs through every tab — a "needs evidence" bucket, derived-vs-asserted relationships kept distinct, a methodology page that opens with its own limitations. Of the four surfaces reviewed, this is the only one where the unfamiliar reviewer never lost orientation. It is also the analytically shallowest surface — it has no equivalent of the public landing's manuscript/comparison depth or the review surface's calibration proof. |
| Known defects (2026-08-18) | The guided tour silently skips narrating the Relationships and Saved Queries tabs — no error is shown, they simply get less explanation than the other 9. The tour's closing step renders a double-escaped HTML entity ("Review &amp;amp; approve") live in the popover. The Attention tab is an unfiltered, unsorted 935-item flat list with no grouping by type. Claim Graph's default "Fit to View" zoom renders 913 nodes as an unreadable dense line — a rendering gap, not a reason to cap the underlying data. Entity Map shows the same nodes as Code Hierarchy/Code Network with raw `UPPER_SNAKE_CASE` labels instead of extracted named entities on the current pilot dataset. |
| Exact source | [`workspace_ui.py`](../qc_clean/plugins/api/workspace_ui.py) and workspace routes in [`api_server.py`](../qc_clean/plugins/api/api_server.py). |
| Live review | <https://brian-mac-mini.tail9c321e.ts.net:8444/workspace> |
| Current disposition | `active_standalone_surface` — retain its intake/durability role and keep it as the primary onboarding chassis; do not let it silently replace the richer analytical UI, and close its capability gap by bringing content in rather than by regressing its navigation shape. |

## Related UI surfaces

These are important capabilities inside the overall experience, not additional
competing landing-page generations:

| Surface | Role | Source | Recovery/disposition |
| --- | --- | --- | --- |
| Open Science run-and-compare | A bounded real public-corpus analysis and comparison flow, designed to run a live small-sample analysis and compare it region-by-region against a separately-stored human coder's own work — a more exacting check than a scored judge comparison. Its epistemic copy ("real and synthetic results are never aggregated," dollar caps as "hard admission limits, not estimates," an 8-step walkthrough tagging every stop REAL/SYNTHETIC/FAILURE BOUNDARY) is the most disciplined writing found in any surface. | [`open_science_demo_ui.py`](../qc_clean/plugins/api/open_science_demo_ui.py) | **Fully working and verified 2026-08-19.** Fixed 2026-08-18 (`status: ready`, correct cost/call-count observability). After the OpenRouter account was topped up 2026-08-19, a real default-config run (`deepseek-v4-flash`, `reasoning_effort=none`) completed end to end: 12 codes, 67 source applications, 9 calls, $0.0168. `make verify-open-science-demo-ui` passes clean against the live Funnel URL (desktop + mobile, zero console errors). Investigation trail before the successful run, kept for context: two earlier runs failed at `synthesis` with `"...cross-cutting pattern support must cover every emitted statement index exactly"`, a third failed at `thematic_coding` with a dangling code `parent_id` — both were stochastic `reasoning_effort=none` output flakiness (recoverable on retry), not deterministic bugs; a `gpt-5.6-luna` attempt failed on what was misdiagnosed as an OpenRouter routing gap before being traced to the OpenRouter account being genuinely out of money (`GET /api/v1/credits`, not `/api/v1/key`, shows the real wallet balance). The verify script itself needed a small fix — it only recognized two of three valid status-copy variants and had never been run against this project's actual (fallback) `analysis_condition` copy. |
| Public theory views | Published theory and theory-to-code inspection. | [`public_demo_ui.py`](../qc_clean/plugins/api/public_demo_ui.py) | Preserve as a specialized exploration route. |

## Recovery and retirement rules

1. A UI is retired only after a successor demonstrably covers its named user
   job and the decision is recorded here.
2. Retiring a live service means stopping its container only after its exact Git
   revision, representative capture, and recovery command/image reference are
   recorded.
3. Do not copy historical code into an archive directory. Git commits own code
   recovery; this gallery owns discoverability and visual evidence.
4. Before an archive move, use the repository archive procedure and preserve
   inbound references and recovery paths. No archive action is authorized by
   this inventory alone.

## Best-of-all-worlds decision frame

**Updated 2026-08-18** from the four unfamiliar-reviewer passes cited above,
replacing the earlier untested composition. **All four rows below are now
realized as of 2026-08-19** — this was a proposed composition to assess, not
an adopted design, when first written; it has since been implemented.

| Retain from | Candidate role in one desktop product |
| --- | --- |
| Standalone corpus workspace | The primary chassis: three-path landing, the guided tour, and the tabbed single-page analysis view. This is the only surface where an unfamiliar reviewer never lost orientation — do not regress toward a page-per-view structure to gain depth. |
| SQA public landing | **Realized 2026-08-19.** Its precomputed manuscript and human-comparison content is now in the workspace chassis as new tabs (`Manuscript/Paper`, `Human Comparison` on `/graph/{project_id}`), reading `public_demo_assets/open_science/*.json` for project `open-science-interview-comparator-v1` — no new model spend. |
| Reviewer evidence workspace | **Realized 2026-08-19.** Its calibration and abductive-hypothesis review content now has a real front door: dedicated `Calibration`/`Abductive Candidates` tabs in `graph_ui.py`'s primary row, deep-linked into `/review/{project_id}`, rather than a header pill at debug-link weight. Still the stronger long-term credibility proof of the two, because it is native to the pipeline and reusable on any project rather than fixed to one showcase. |
| Walkthrough-era public landing | Explicit guided walkthrough as a primary entry choice — already realized in the standalone workspace's current tour. |

The first integration slice should prove one path: choose **Explore a
completed analysis** from the canonical landing, take the guided tour, then
reach at least one piece of the manuscript/comparison or calibration content
that is not visible in the workspace today. The nine confirmed defects listed
against each surface above should be fixed regardless of composition decision
— they are cheap and independent of any scope call.

### Open decisions

These require a product-scope call, not further audit:

1. **Open Science run-and-compare's fate.** Resolved 2026-08-19: fixed,
   integrated, and verified with a real completed run (see the surface row
   above and Public Demo Operations for the exact env vars and revision).
   Two of the three failures hit along the way turned out to be stochastic
   `reasoning_effort=none` output flakiness rather than a deterministic bug —
   no further action needed unless a future run shows a *repeated* identical
   validation failure, which would indicate a real, fixable pipeline defect
   rather than model variance.
   **2026-08-19 addendum — `gpt-5.6-luna` still doesn't work here, and it's
   not credits.** With the account funded, isolated direct OpenRouter
   testing found the real trigger: a forced/named `tool_choice` (Instructor's
   structured-extraction mode, used throughout this pipeline) combined with
   `provider.require_parameters=True` has no matching endpoint for
   `gpt-5.6-luna` right now. Bare calls, `reasoning_effort`,
   `response_format`/json_schema-strict, and `tool_choice="auto"` all
   succeed individually — only the forced named choice 404s, even though the
   model's advertised `supported_parameters` lists `tool_choice`. This is a
   real, current reason not to default this (or any other exhaustive-coding)
   call site to `gpt-5.6-luna` via OpenRouter, independent of the earlier
   credits issue, until either `llm_client` changes Instructor's mode for
   this route or OpenRouter's routing catches up to its own capability
   metadata.
2. **Where `open-science-interview-comparator-v1` lives.** Resolved
   2026-08-18: seeded into the standalone workspace's project store via
   `scripts/seed_open_science_comparator.py`, with two new tabs
   (Manuscript/Paper, Human Comparison) on `/graph/{project_id}` reading the
   precomputed manuscript and human comparison directly from
   `public_demo_assets/open_science/`. Live-verified with
   `scripts/verify_open_science_comparator_tabs_ui.py`.
