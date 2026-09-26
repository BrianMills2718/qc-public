# XAI-FUNGI Transfer Unit Projection Preflight — 2026-07-23

Plan #288 replaces two structurally unsafe interpretations of the released
rows without making a model call. It does not treat 11,434 often-fragmentary
participant rows as independent qualitative decisions, and it does not send
the complete 1.6-million-character corpus through monolithic discovery.

The deterministic projector groups consecutive exact rows from the same
participant into conversational turns, splitting only at atomic boundaries
before a source span would exceed 4,000 characters. The official source-only
run produced 2,273 primary units spanning all 11,434 participant rows exactly
once. The 3,400 interviewer rows and one excluded whitespace-only interviewer
row never enter the decision denominator; the excluded row still correctly
breaks a turn.

Context remains a separate non-target role. First turn chunks receive the
nearest preceding interviewer rows under a 2,000-character atomic-boundary
budget. Later chunks of a long turn receive the nearest rows from the previous
chunk under a 1,000-character budget. A single nearest atomic row may exceed a
context budget and remains whole. No source row is truncated or summarized.
The official projection has 2,251 context-bearing units, 3,884 exact context
rows, and 413,825 raw context characters.

Discovery preflight selects the first, middle, and last unit for each of 39
participants without opening the human-analysis package. The resulting
117-unit prompt contains 60,043 primary and 51,015 context characters; its
exact 140,391-character prompt is below the frozen 150,000-character ceiling.
The unchanged safe application batch size of 24 implies 95 future batches.
Those are topology facts, not authorization to call a model.

Script, top-level CLI, and Make builds/verifiers passed. Three clean builds were
byte-identical, and an independent audit rechecked all target mappings, exact
spans, participant strata, hashes, and the excluded-row boundary. Only
aggregate counts, hashes, configuration, and caveats are committed. Projected
text, context text, per-unit mappings, the discovery prompt, and local package
remain ignored.

This is a configurable source-structure projection and execution preflight, not
semantic preprocessing or an implementation of the external preprocessing
roadmap. It is not evidence of ideal segmentation, discovery saturation, code
quality, translation quality, transfer performance, agreement, validity,
parity, superiority, or SOTA.
