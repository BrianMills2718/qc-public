# Archived benchmark evidence bundles

Historical `docs/benchmarks/` evidence directories with no live reference from
this repository, checked three ways before moving: exact path string (whole
repo, every file type), the bundle's own plan number (`Plan #NNN` / `planNNN`,
against `docs/CONCERNS.md` and the whole repo), and a descriptive-keyword
search against `scripts/`, `qc_clean/`, and `tests/` for a still-running
consumer under a shorter name than the folder's own. Moved here with full git
history preserved, under Plan #257's wiki-rollout lane rework — the same
pattern applied first to `agentic-engineering-system` (PR #58) and
`agent-skills` (PR #202).

36 directories, 62 files. Most contain only `run_summary.json`/`protocol.json`
data artifacts, not Markdown narrative — the active-Markdown-count metric this
plan otherwise reports (91 → 88, -3) understates this lane's real cleanup for
that reason; see the PR description for the fuller count.

**Deliberately left in `docs/benchmarks/` (not archived), with the reason:**

- Plan numbers with a still-open concern in `docs/CONCERNS.md`: 289, 290, 291,
  292 (QC-PORT-011); 323, 324, 325, 326, 328, 329 (QC-SYN-001).
- Plan numbers with a live code/test/Makefile consumer that re-runs the same
  experiment: 293, 294, 295 (`xai_fungi_*`), 303 (`tests/test_pipeline_stages.py`).
- 307 (`synthesis_relationship_coverage`): a live test
  (`tests/test_schema_robustness.py`) shares its descriptive name for an
  unrelated schema-shape assertion, not a direct dependency on this bundle
  specifically — kept conservatively rather than resolved with confidence.
- `neutral_theory_heldout_v12_design_2026_08_05`: matches the `v12` evaluation
  this repo's own `CLAUDE.md` and `docs/CURRENT_STATE_AND_ROADMAP.md`
  explicitly name as paused, not abandoned.
- Three benchmark `README.md` files the historical evidence ledger already
  names as kept because deterministic fixture tests assert their committed
  record shape (per `docs/HISTORICAL_EVIDENCE_LEDGER.md`).
