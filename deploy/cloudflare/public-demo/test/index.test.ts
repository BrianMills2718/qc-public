import assert from "node:assert/strict";
import test from "node:test";

import worker, { isBlockedPublicRoute } from "../src/index.ts";

test("blocks the uncapped legacy analysis entrypoint", async () => {
  assert.equal(isBlockedPublicRoute("/analyze", "POST"), true);
  assert.equal(isBlockedPublicRoute("/analyze/", "post"), true);

  const response = await worker.fetch(
    new Request("https://qual.brianmills.dev/analyze", { method: "POST" }),
    { QC_BACKEND_ORIGIN: "https://backend.invalid" },
  );

  assert.equal(response.status, 404);
  assert.equal(response.headers.get("cache-control"), "no-store");
  assert.deepEqual(await response.json(), {
    detail: "This legacy analysis route is not available on the public demo.",
  });
});

test("does not block the capped workspace or read-only project routes", () => {
  assert.equal(isBlockedPublicRoute("/workspace/projects/preset", "POST"), false);
  assert.equal(isBlockedPublicRoute("/workspace/projects/upload", "POST"), false);
  assert.equal(isBlockedPublicRoute("/projects/reviewer-demo", "GET"), false);
  assert.equal(isBlockedPublicRoute("/analyze", "GET"), false);
});
