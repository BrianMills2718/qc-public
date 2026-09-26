/**
 * Public edge for https://qual.brianmills.dev.
 *
 * The site itself runs on Brian's personal netcup VPS (personal-vps `apps/qual`,
 * `start_server.py` on :8014) and reaches the internet through the Cloudflare
 * tunnel hostname in QC_BACKEND_ORIGIN. This Worker is the public front door: it
 * proxies every request there, and when the backend is down it still answers
 * with a page that says so instead of a Cloudflare error.
 *
 * Why the VPS and not the Cloudflare Container that used to live here: container
 * disks are ephemeral, so every restart destroyed the projects visitors created.
 * The VPS keeps them on a real volume that is backed up nightly.
 *
 * No sign-in, no access code, no Cloudflare Access — spend is bounded on the
 * backend by per-visitor and per-day caps, which /workspace/limits publishes.
 */

interface Env {
  QC_BACKEND_ORIGIN: string;
}

const FALLBACK_STATUSES = new Set([502, 503, 504, 521, 522, 523, 524, 530]);

export function isBlockedPublicRoute(pathname: string, method: string): boolean {
  // The workspace creation routes reserve against the public daily budget
  // before starting a pipeline. The older /analyze endpoint starts the same
  // cost-bearing work without making that reservation, so it must never be
  // reachable through the public hostname.
  return method.toUpperCase() === "POST" && /^\/analyze\/?$/.test(pathname);
}

function blockedRouteResponse(): Response {
  return Response.json(
    { detail: "This legacy analysis route is not available on the public demo." },
    {
      status: 404,
      headers: { "cache-control": "no-store" },
    },
  );
}

function unavailablePage(detail: string): Response {
  const body = `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Qualitative Analysis — temporarily unavailable</title>
<style>
:root{color-scheme:light dark}
body{margin:0;background:#f6f7fb;color:#12172a;font:17px/1.6 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
main{max-width:34rem;margin:0 auto;padding:12vh 20px}
h1{font-size:1.6rem;margin:0 0 .6em}
p{margin:0 0 1em}
code{background:rgba(127,127,127,.16);border-radius:5px;padding:.1em .35em;font-size:.92em}
.muted{color:#5a637a;font-size:.93rem}
@media (prefers-color-scheme:dark){body{background:#12151f;color:#e8ebf5}.muted{color:#9aa3bb}}
</style></head>
<body><main>
<h1>Qualitative Analysis is temporarily unavailable</h1>
<p>The analysis server that powers this site is not answering right now. Nothing is
lost — projects are stored on a disk that survives restarts, and they will be here
when the server is back.</p>
<p>This is a public demo: there is no account to sign into and nothing to do on your
side. Reloading in a few minutes is the whole recovery procedure.</p>
<p class="muted">Reported by the Cloudflare edge: <code>${detail}</code></p>
</main></body></html>`;
  return new Response(body, {
    status: 503,
    headers: {
      "content-type": "text/html; charset=utf-8",
      "cache-control": "no-store",
      "retry-after": "120",
    },
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const incoming = new URL(request.url);
    if (isBlockedPublicRoute(incoming.pathname, request.method)) {
      return blockedRouteResponse();
    }

    const origin = env.QC_BACKEND_ORIGIN;
    if (!origin) {
      return unavailablePage("QC_BACKEND_ORIGIN is not configured");
    }

    const target = new URL(incoming.pathname + incoming.search, origin);

    const headers = new Headers(request.headers);
    // The backend keys its per-visitor spend limit on this. Cloudflare sets it
    // at the edge and overwrites anything a client sent, so copying it forward
    // is not a spoofing hole; sending nothing would collapse every visitor onto
    // the tunnel's own address and rate-limit them as one person.
    const visitor = request.headers.get("cf-connecting-ip");
    if (visitor) {
      headers.set("cf-connecting-ip", visitor);
      headers.set("x-forwarded-for", visitor);
    }
    headers.set("x-forwarded-proto", "https");
    headers.set("x-forwarded-host", incoming.host);
    headers.delete("host");

    let response: Response;
    try {
      response = await fetch(
        new Request(target.toString(), {
          method: request.method,
          headers,
          body:
            request.method === "GET" || request.method === "HEAD"
              ? undefined
              : request.body,
          redirect: "manual",
        }),
      );
    } catch (error) {
      console.error("qual backend unreachable", error);
      return unavailablePage(`backend unreachable: ${String(error)}`);
    }

    // A tunnel with no backend behind it answers 5xx from Cloudflare's own
    // edge, which looks like a broken site. Show the explanation instead, but
    // only for a document request — an API call must keep its real status so
    // the page's own error handling still works.
    if (
      FALLBACK_STATUSES.has(response.status) &&
      request.method === "GET" &&
      (request.headers.get("accept") || "").includes("text/html")
    ) {
      return unavailablePage(`backend returned HTTP ${response.status}`);
    }

    const outgoing = new Headers(response.headers);
    outgoing.delete("content-encoding");
    outgoing.delete("content-length");
    return new Response(response.body, {
      status: response.status,
      statusText: response.statusText,
      headers: outgoing,
    });
  },
};
