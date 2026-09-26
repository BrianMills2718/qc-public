# Cloudflare public edge

This Worker publishes <https://qual.brianmills.dev/>. It holds no application
code: it proxies every request to the full workbench running on Brian's
personal netcup VPS (`personal-vps` `apps/qual`, `start_server.py` on :8014,
reached through the Cloudflare tunnel hostname `qual-api.brianmills.dev`), and
serves a plain "temporarily unavailable" page when that backend does not
answer, so the site explains itself instead of showing a Cloudflare error.

It used to run the app itself in a Cloudflare Container. That was dropped on
2026-09-15: container disks are ephemeral, so every restart destroyed the
projects visitors had created, and live analysis was switched off because there
was nowhere durable to keep results. The VPS keeps `/srv/apps/qual/data` on a
real volume that is backed up nightly to Google Drive.

**Public demo, no sign-in.** There is no password, login, access code, or
Cloudflare Access on this hostname, and there must not be one. Spend is bounded
on the backend instead — per-visitor hourly limits keyed on `CF-Connecting-IP`,
a global daily budget, a per-run ceiling, and llm_client's monthly stop. Today's
usage is public at <https://qual.brianmills.dev/workspace/limits>, and a capped
visitor gets a plain sentence in the page's status line. See
`docs/PUBLIC_DEMO_OPERATIONS.md`.

The Worker refuses `POST /analyze`. That legacy API starts an analysis without
the workspace's per-visitor and daily reservation, so proxying it would bypass
the public spend controls. Read-only `/projects/{id}` APIs remain available to
the graph and review interfaces; new analyses must enter through the capped
`/workspace/projects/preset` or `/workspace/projects/upload` routes.

## Deploy

```bash
npm install
npm test
npm run check          # wrangler types + tsc + dry-run deploy
npm run deploy
```

Wrangler authenticates from `CLOUDFLARE_API_KEY` and `CLOUDFLARE_EMAIL` (in
`~/.secrets/api_keys.env`) or an interactive `wrangler login`. Never print or
commit either value.

`QC_BACKEND_ORIGIN` in `wrangler.jsonc` is the only thing to change if the
backend hostname moves. Deploying the backend itself is
`personal-vps apps/qual/deploy.sh <qc checkout>`.

## Checking it

```bash
curl -s https://qual.brianmills.dev/health           # mode workspace, live_analysis true
curl -s https://qual.brianmills.dev/workspace/limits # today's caps and usage
curl -s -o /dev/null -w '%{http_code}\n' -X POST \
  -H 'content-type: application/json' --data '{}' \
  https://qual.brianmills.dev/analyze                 # 404 at the Worker
```

Stopping the backend (`ssh personal-vps 'cd /srv/apps/qual && docker-compose stop'`)
must leave `https://qual.brianmills.dev/` answering 503 with the explanation
page rather than a Cloudflare error screen.
