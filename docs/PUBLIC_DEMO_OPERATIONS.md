# Public Demo Operations

**Status:** Canonical current deployment procedure
**Updated:** 2026-09-13

Historical promotions, canary results, and retired rollback records belong in
the [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md), not here.

## Current services

### Standalone corpus workspace

- Share URL: <https://brian-mac-mini.tail9c321e.ts.net:8444/workspace>
- Host: Brian Mac mini
- Publication: Tailscale Funnel on port `8444`
- Container: `qc-workspace`
- Container application port: `8014`, bound to host loopback port `8018`
- Container command: `python3 start_server.py`
- Persistent runtime root:
  `/Users/b/runtime/qc-workspace-candidate-61c44a55/data`
- Source revision: `cffbf2fd`
- `llm_client` source pin: `ced398d`
- Restart policy: `unless-stopped`
- Current rollback container: `qc-workspace-rollback-cffbf2fd-78885e6f`
- Env vars beyond the image defaults: `QC_OPEN_SCIENCE_DEMO_DIR=/data/comparison`
  (Open Science run-and-compare manifest/status directory) and
  `LLM_OBSERVABILITY_DB=/data/llm_observability/llm_observability.db` (must
  mirror `LLM_CLIENT_DB_PATH`, or observed cost/call-count silently never
  renders after a real run). Added 2026-08-18; carry both forward on every
  future container recreation.

The canonical standalone entry is `/workspace`. It presents two primary paths:
**Explore a completed analysis** and **Analyze your documents**. The real start
page integrates a short preparation guide, field-level help, next-step guidance,
and an optional FAQ rather than sending users to a separate own-analysis guide.
The methodology remains a supporting route with an executive summary.
**Explore a completed analysis** links to `/workspace/walkthrough/completed`,
which redirects to `/graph/1e50b623-1598-40aa-884a-abcbb56df01f?view=walkthrough`
— the persisted 25-interview Open Science pilot project, not the synthetic
reviewer-demo fixture. That project is not reproducibly seeded; it persists
only on the standalone workspace's data volume, so the CTA is hidden with "The
completed example is temporarily unavailable" if it is ever missing. The
`/demo` route and the Open Science run-and-compare surface it serves still
point at reviewer-demo and are unaffected. The reviewer fixture remains
additive for that surface and for review/QA coverage: seed it into the
persistent project directory before starting a promoted workspace image with:

```bash
docker run --rm -v /Users/b/runtime/qc-workspace-candidate-61c44a55/data:/data:rw \
  <workspace-image> python3 scripts/seed_reviewer_demo.py --projects-dir /data/projects
docker run --rm -v /Users/b/runtime/qc-workspace-candidate-61c44a55/data:/data:rw \
  <workspace-image> python3 scripts/seed_open_science_comparator.py --projects-dir /data/projects
```

The Open Science run-and-compare surface (`/demo/open-science`) needs its own
one-time, free (zero-LLM-call) prepare step run against the persistent volume
before it reports `ready` instead of `not_prepared`:

```bash
docker run --rm -v /Users/b/runtime/qc-workspace-candidate-61c44a55/data:/data:rw \
  <workspace-image> python3 scripts/prepare_open_science_demo.py --output /data
```

On 2026-08-17, the external share URL returned `200` for `/health` and
`/workspace`. Project `1e50b623-1598-40aa-884a-abcbb56df01f` completed all
seven stages over 25 Open Science interviews and 534,400 source characters.
Chromium opened the completed project, followed the evidence-matrix link,
opened one nonzero cell to exact source evidence, and opened the sourced
write-up. That run reported zero browser console errors, failed requests, or
HTTP responses at or above 400. Startup was then re-exercised on the exact
revision above; the completed project and its 614 verified anchors remained
available from the persistent volume. The workspace home also offers the
released Open Science quick (3-interview) and full (25-interview) sample
corpora; Chromium selected the quick sample, observed the project form prefill,
and reported no console errors, failed requests, or HTTP responses at or above
400. At a 1440px computer viewport, the workspace presents the project metadata
and analysis approach in one row, then places research documents beside the
research question. Chromium selected the quick sample, observed the project
form prefill, and reported no console errors, failed requests, or HTTP
responses at or above 400.

On 2026-08-17, project `31acb565-c40d-48cf-9899-00f26a24cc16` completed all
seven stages from the quick 3-interview preset in 327 seconds. The completed
project exposed the evidence matrix (13 codes, 111 verified anchors) and a
sourced write-up (249 claims). Both opened in Chromium with no console errors
or failed requests, and the project remained available after a container
restart from the mounted `/data/projects` volume.

The current workspace layout is desktop-first: at a 1920x1080 computer
viewport the canvas uses the available width, sample presets sit in a broad
row, and project metadata fields use parallel columns. Chromium selected the
quick sample on this layout with no console errors, failed requests, horizontal
overflow, or HTTP responses at or above 400.

On 2026-08-17, the standalone Funnel service was rechecked from its canonical
`/workspace` entry at a 1920x1080 viewport. It used a 1,368px desktop canvas,
opened the seeded completed-analysis walkthrough and its real evidence graph,
opened the methodology and keyboard-focusable contextual help, followed the
legacy guide URL into the integrated start guidance and FAQ, selected the quick
sample, and retained the visible custom-upload control. The promoted public
route completed this walkthrough with no browser console or failed-network
errors.

On 2026-08-18, the Open Science run-and-compare surface was fixed: the free
prepare step was run against the persistent volume and
`QC_OPEN_SCIENCE_DEMO_DIR`/`LLM_OBSERVABILITY_DB` were added to the running
container. `/demo/open-science/status` moved from `not_prepared` to `ready`.
The running container's `OPENROUTER_API_KEY` was swapped to a second key
from `/home/brian/.secrets/api_keys.env` after the original key ran out of
credits. That second key's account also ran dry mid-investigation (confirmed
via `GET /api/v1/credits`, not `/api/v1/key` — the latter's
`limit`/`limit_remaining` fields reflect a per-key spending cap, not the real
wallet balance, and gave a false "well-funded" read). After a real top-up on
2026-08-19, a default-config run (`openrouter/deepseek/deepseek-v4-flash`,
`reasoning_effort=none`) completed end to end: 12 codes, 67 source
applications, 9 calls, $0.0168. `make verify-open-science-demo-ui
URL=https://brian-mac-mini.tail9c321e.ts.net:8444` passes clean (desktop +
mobile, zero console errors) — that script needed a small fix first (see
`scripts/verify_open_science_demo_ui.py`; it only recognized two of the
three valid status-copy variants and had never been exercised against this
project's actual `analysis_condition` copy). Two of the three failures seen
during the investigation (one at `synthesis`, one at `thematic_coding`, both
detailed in [UI Surface Lineage](UI_SURFACE_LINEAGE.md)) turned out to be
stochastic `reasoning_effort=none` output flakiness, resolved by retrying —
not deterministic pipeline bugs. Note for future retries: switching
`model_name` between attempts on the same project can trip a
stale-checkpoint validation error (`"Thematic coverage checkpoint metadata
does not match this run"`) because `scripts/prepare_open_science_demo.py`
resets the project JSON but not
`<projects_dir>/.checkpoints/<project_id>.*.json`; delete that project's
checkpoint files before retrying with different model parameters.

Separately, the precomputed `open-science-interview-comparator-v1` project
(generated manuscript, blind-judge comparison against the human study
author's own coding) was seeded into the workspace and given two new tabs
(Manuscript/Paper, Human Comparison) on its `/graph/{project_id}` page,
verified live with `scripts/verify_open_science_comparator_tabs_ui.py`
against zero console/network errors.

On 2026-08-19, `graph_ui.py`'s primary tab row gained two more cross-link
tabs, `Calibration` and `Abductive Candidates`, deep-linking into the
existing `/review/{project_id}?mode=...` review workspace (which already
supported the `mode` query param — no server-side change needed there).
This closes the reviewer-workspace discoverability gap the four-surface UX
audit flagged; with it, all four rows of that audit's best-of-all-worlds
composition are realized (see
[UI Surface Lineage](UI_SURFACE_LINEAGE.md)). Verified live in Chromium
against the reviewer-demo fixture with zero unexpected console/network
errors. Source revision `78885e6f`; rollback
`qc-workspace-rollback-78885e6f-29abc248`.

A fresh-eyes walkthrough immediately afterward (landing → completed
walkthrough → all core tabs → both new tab families → the Open Science demo)
surfaced one real pre-existing defect made more visible by the new
Calibration tab: the review workspace's "what to inspect" guidance box had
no case for `manual_coding` or `calibration` and silently fell through to
the Codes-tab text. Fixed the same day (`modeHelp()` in `review_ui.py`),
verified locally that both modes now show correct guidance, and deployed.
Source revision `cffbf2fd`; rollback
`qc-workspace-rollback-cffbf2fd-78885e6f`.

The root of port `8444` is not the product entry point; share the complete
`/workspace` URL.

### Public demonstration

- Public URL: <https://qual.brianmills.dev/>
- Edge: Cloudflare Worker `qc-public`, which proxies to
  `https://qual-api.brianmills.dev`
- Application host: Brian's personal netcup VPS, compose project `qual`,
  `start_server.py` on port 8014 behind the `personal-vps` Cloudflare tunnel
- Persistent data: `/srv/apps/qual/data` on the VPS, included in the nightly
  Google Drive backup
- Runtime mode: full workspace with live analysis and required spend controls
- Deployment configuration: `deploy/cloudflare/public-demo/`

**Verified 2026-09-16.** The public root redirects to `/workspace` and returns
HTTP 200. `/health` reports `mode: workspace`, `live_analysis: true`, and
`spend_controls: true`; `/workspace/limits` reports the public per-run and daily
caps. The persisted project data survived a container recreation. The nightly
backup completed successfully and its Drive copy contains the Qual projects and
spend-control databases.

The former Cloudflare Container is deleted. Its disk was ephemeral and lost
visitor projects on restart, so it is historical deployment evidence rather
than a rollback target. The Worker now holds no application state: it provides
the public hostname, forwards the visitor address needed by the backend's rate
limit, and renders a useful 503 page when the tunnel or VPS backend is down.

Only spend-controlled entry points may start analysis through the public
hostname. `POST /workspace/projects/preset` and
`POST /workspace/projects/upload` reserve the run against the public limits.
The older uncapped `POST /analyze` route is rejected at the Worker. Read-only
`/projects/{project_id}` APIs remain reachable because the graph and review
interfaces use them to render persisted results.

The former Tailscale Funnel publication at
`https://brian-mac-mini.tail9c321e.ts.net:8443/` is historical and displaced;
do not restore it as the canonical public route. The local Mac container may
still be useful for development, but its state says nothing about public
availability.

Do not verify this surface with status codes alone. Check the `/health` mode and
spend-control flag, inspect `/workspace/limits`, exercise the changed route, and
confirm the persisted project remains readable when a deployment touches the
backend.

## Stable routes

### Standalone workspace

- `/workspace` — product landing and saved projects
- `/workspace/new` — guided sample selection, corpus upload, and analysis setup
- `/workspace/methodology` — methodology, executive summary, and limits
- `/workspace/walkthrough/completed` — redirects to the persisted Open Science
  pilot project's guided tour
- `/workspace/walkthrough/your-analysis` — compatibility redirect to the
  integrated guidance on `/workspace/new`
- `/workspace/{project_id}` — persisted progress and result entry points
- `/graph/{project_id}?view=matrix` — evidence matrix
- `/graph/{project_id}?view=writeup` — sourced write-up
- `/graph/open-science-interview-comparator-v1?view=manuscript` — precomputed
  Open Science analysis manuscript
- `/graph/open-science-interview-comparator-v1?view=human_comparison` —
  blind-judge comparison against the human study author's own coding
- `/projects/{project_id}/analysis/manuscript` — precomputed analysis
  manuscript (404 outside the comparator project)
- `/projects/{project_id}/analysis/human-comparison` — precomputed
  human-vs-system qualitative manuscript comparison (404 outside the
  comparator project)
- `/demo/open-science` — Open Science run-and-compare: run a live small-sample
  analysis and compare it against a separately-stored human coder's own work
- `/review/{project_id}?mode=calibration` — blind-then-assisted calibration
  with a scored fidelity readout, deep-linked from a `graph_ui.py` tab
- `/review/{project_id}?mode=abductive_candidates` — abductive-hypothesis
  review with rivals and evidence gaps, deep-linked from a `graph_ui.py` tab
- `/health` — application health

### Public demonstration

- `/` — redirects to the full workspace
- `/workspace` — public workbench landing page
- `/workspace/limits` — current sign-in-free spend limits and daily usage
- `/health` — application health

## Local development

```bash
make demo-reset
make demo-serve
```

Open <http://127.0.0.1:8002/demo>.

## Verify the public service

Use the narrowest check that answers the question:

A status code is not enough here: another service occupies the public port and
answers `200` on every path. Assert on the body.

```bash
curl -fsS https://qual.brianmills.dev/health
curl -fsS https://qual.brianmills.dev/workspace/limits
curl -fsS -L https://qual.brianmills.dev/ \
  | grep -q '<title>Super Qualitative Analysis' && echo "workspace OK"
curl -sS -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'content-type: application/json' --data '{}' \
  https://qual.brianmills.dev/analyze  # must be 404
```

For a changed browser interaction, inspect that exact service and route in
Chromium and check the console and relevant network requests. Do not rerun the
full browser matrix for an unrelated documentation or backend-only change.

## Update procedure

The edge and backend are separate deployments. For an edge-only change, run
`npm test` and `npm run check` in `deploy/cloudflare/public-demo`, deploy the
Worker, and verify the exact changed public route plus `/health` and the root
workspace. For an application change, use `personal-vps`
`apps/qual/deploy.sh <qc-checkout>`; it refuses to replace the container while
an analysis is running and verifies workspace mode after recreation.

Never delete `/srv/apps/qual/data` during a normal update. Retain the prior VPS
image until the changed journey and persisted project have passed through the
public hostname.

## Git and host access

Use `ssh personal-vps` for the backend host. Deploy only a committed exact
revision; `personal-vps apps/qual/deploy.sh` builds that revision on the host.

SSH public-key authorization belongs in the remote account's
`~/.ssh/authorized_keys`, with the directory searchable and the file readable
by that account:

```bash
chmod 700 ~/.ssh
chmod 600 ~/.ssh/authorized_keys
```

If these commands return `Permission denied`, inspect ownership and ACLs rather
than repeatedly appending keys.

## Rollback

Keep one verified prior container or image until the promoted service passes
the changed-path checks through the canonical URL. A rollback should restore
application bytes without deleting persistent project data.

After rollback:

1. verify `/health`;
2. verify the service entry point and the affected route;
3. report the restored revision;
4. preserve the failed candidate for diagnosis if it contains unique evidence.

## Claim boundary

Deployment verification establishes that a route is reachable and behaves as
observed. It does not establish the methodological quality of the underlying
analysis. Capability and method claims are owned by
[Vision and Architecture](VISION_AND_ARCHITECTURE.md) and
[Methods and Theory](METHODS_AND_THEORY.md).
