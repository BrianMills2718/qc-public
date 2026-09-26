# Open Science Interview Comparator Adapter — 2026-07-22

Plan #275 exercised the strict deterministic adapter against the exact official
Zenodo metadata, coded CSV, and A02-A26 transcript files selected by Plan #273.
The local bundle contains 25 English interview documents, 647 canonical source
segments, 39 human code categories, 758 uniquely recovered exact applications,
and 41 explicit exclusions from 799 English annotation rows. Every accepted
span round-trips against the original released UTF-8 transcript content; no
fuzzy or ambiguous placement is allowed.

The ProjectState contains zero human codes, zero code applications, zero
claims, and zero memos. Human categories, passages, applications, and imported
OpenQDA offsets exist only in the separate local comparison package. Script,
top-level CLI, and Make build/verification surfaces passed. Three clean builds
produced byte-identical state, human-analysis, source-manifest, and bundle-
manifest files, and an attempted overwrite was rejected in deterministic tests.

Only aggregate provenance, counts, and hashes are committed here. Transcripts,
coded passages, per-unit mappings, generated state, manifests, and article PDF
remain ignored/local. This is adapter evidence only: the source is public,
single-coder, and not held out. It is not a D3 score, human-human reliability,
expert parity, methodological validity, superiority, or SOTA evidence. A later
plan must freeze the model, prompts, budget, exact-region measures, semantic
comparison method, and prohibited claims before any qualitative pipeline run.

Primary sources:

- <https://zenodo.org/records/17630137>
- <https://doi.org/10.3998/jep.7974>
