# XAI-FUNGI Transfer Substrate Adapter — 2026-07-23

Plan #287 exercised the strict deterministic adapter against the exact six
local release files selected by the risk-ordered roadmap. The source-only
ProjectState contains 38 transcript-member documents and 14,834 exact nonblank
CSV-row segments from 14,835 released rows. One whitespace-only row is an
explicit exclusion. All 380 duplicate-row occurrences within transcript
members remain separately addressable by archive member and CSV row number.

The separate human-analysis package contains 82 hierarchical code paths and all
2,886 released participant/code rows across ten explanation contexts. It
preserves 1,456 explicit zero rows, 1,430 nonzero rows, and 7,600 total
occurrences; participant/code pairs absent from the release remain absent.
These are aggregate human outcomes, not exact passage labels or D3 gold.

The adapter also exposes source defects instead of inventing unique joins:
`__S11__` is duplicated across two slide themes, `__Q16__` and `__Q17__` are
duplicated across slide associations, and transcript rows reference three
slide IDs absent from `SLIDES.csv`. Any drift from those frozen irregularities
fails closed.

Script, top-level CLI, and Make builds and verifiers passed. Three independent
clean builds produced byte-identical state, atomic-map, aggregate-analysis,
source-manifest, and bundle-manifest files. Synthetic tests also reject source
hash/schema/count drift, unsafe and duplicate ZIP members, aggregate ambiguity
drift, tampered anchors, output overwrite, and human-analysis leakage.

Only aggregate provenance, counts, hashes, and caveats are committed.
Transcript text, per-unit mappings, generated state, aggregate human rows, and
local manifests remain ignored/local. Exact released rows are an atomic source
substrate, not a claim of ideal qualitative segmentation. No preprocessing
grouping, context packet, model call, semantic comparison, prompt/default
change, or paid call occurred. This is not held-out evidence, human-human
reliability, transfer performance, expert parity, methodological validity,
superiority, or SOTA evidence.

Primary sources:

- [Official XAI-FUNGI Zenodo record](https://zenodo.org/records/15222484)
- [Scientific Data article](https://www.nature.com/articles/s41597-025-05167-6)
