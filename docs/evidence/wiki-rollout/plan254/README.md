# Qualitative Coding governed-wiki rollout evidence

This bundle records Plan 254 adoption against the exact starting revision
`d4a6dbf334238325af9dc65fad98cd8a830ae96e`. Qualitative Coding is an active
project with documentation spread across product, architecture, roadmap,
methodology, evaluation, and historical-evidence surfaces. The rollout adds one
derived router at `wiki/README.md`; it does not replace those native owners.

The shared implementation owner is `BrianMills2718/wiki_methodology` at
revision `59fac1d8b3ff8d885f4fbba2d34e18b1a1004c09`. This repository consumes
that implementation in `external-foundation` mode. Five bounded native files
are retained as immutable, hashed captures under `raw/sources/`.

## Before and after

| Measure | Before | After | Interpretation |
| --- | ---: | ---: | --- |
| Entrypoint hops (overview, derived, authority, evidence) | `0,null,1,1` | `0,1,1,1` | The missing integrated derived route is now one hop from the root |
| Generic broken links | 0 | 0 | No regression |
| Generic orphans | 18 | 18 | Existing documentation sprawl was measured, not rewritten wholesale |
| Duplicate authority candidates | 0 | 0 | The new route declares `authority: derived-router` |
| Orientation estimate | 1,366 tokens | 1,930 tokens | +564 tokens buys the provenance-backed authority map |
| Held-out evidence ledger | 2,841 tokens | 2,841 tokens | Native evidence stayed unchanged |
| Governed bounded selection | unavailable | 276 tokens | Two hash-valid file-backs within a 4 KiB budget |

The 276-token selection is a routing result, not a claim that it replaces the
full evidence ledger. `measurement-after.json` validates both selected
file-backs against their recorded hashes.

## Verification

- Five captures match their exact source bytes at the starting revision.
- `.wiki/state/reverse-manifest.json` maps the derived page to all five source
  authorities and every source back to `wiki/README.md`.
- Strict lint is clean after adding the derived page to the curated index.
- An isolated unresolved wikilink exits 1 and names the affected path, owner,
  and repair action; stale reverse provenance is also detected.
- Removing `.wiki/` from a disposable exact implementation archive preserves
  canonical documents, derived Markdown, and immutable sources byte-for-byte.
- Generic freshness remains `null` because the generic measurement cannot
  establish generated freshness; strict governed-wiki lint is the applicable
  freshness check.

The first initialization call also revealed that `init --skip-bridges` creates
`wiki/_schema.md` and `wiki/_index.md` in addition to `.wiki/` runtime state.
The live claim was reconciled to those deterministic outputs before any further
wiki writes. This is retained as operational evidence rather than treated as a
silent fallback.
