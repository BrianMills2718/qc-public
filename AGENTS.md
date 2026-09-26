# Qualitative Coding Repository Instructions

**Updated:** 2026-09-06
**Role:** Canonical repository operating instructions for Claude Code and Codex.

## Outcome

Optimize for rapid, visible progress toward a compelling Super Qualitative
Analysis demonstration. Apply YAGNI aggressively. The prototype should automate
labor-intensive, in-depth qualitative research while preserving exact evidence,
method, uncertainty, alternatives, and researcher control.

Judge progress by what a researcher can now do or understand—not by contracts,
tests, plans, or infrastructure accumulated.

## Canonical authorities

- Product direction and repository boundary:
  `docs/VISION_AND_ARCHITECTURE.md`
- Current status, active outcome, pauses, and next direction:
  `docs/CURRENT_STATE_AND_ROADMAP.md`
- Qualitative methods, grounded theory, theory representation, and downstream
  testing boundary: `docs/METHODS_AND_THEORY.md`
- Current deployment procedure: `docs/PUBLIC_DEMO_OPERATIONS.md`
- Completed-plan and evaluation recovery: `docs/HISTORICAL_EVIDENCE_LEDGER.md`

Historical plans, benchmark packages, external-review briefs, and worked
examples provide evidence and context. They do not override these authorities.

## Product boundary

This repository is the qualitative evidence and interpretation engine within a
larger evidence-to-action architecture. It owns ingestion, source anchors,
coding, cases, entities, relationships, findings, claims, patterns, negative
cases, grounded-theory objects, evidence appraisal, review, reports, and
qualitative exports.

It may produce hypotheses and method-specific research-design inputs. Do not
reimplement process-tracing likelihood appraisal, fit an SEM from interview or
code counts, or generalize a cross-project theory ontology without an explicit
user-approved need.

## Principles

- Prefer one authentic researcher-visible vertical over horizontal
  infrastructure.
- Before the first visible observation, keep verification around 20 percent of
  implementation effort unless a reproduced failure warrants more.
- Use focused checks for the changed path. Run broad suites, live canaries,
  viewport matrices, release checks, or documentation reconciliation only at a
  real integration boundary or when the user requests them.
- Do not initiate security, privacy, compliance, authentication, retention,
  scalability, production hardening, generalized custody, or exhaustive
  edge-case programs unless explicitly requested or required by the current
  demonstrated path.
- Preserve secret non-exposure, exact destructive targets, source identity, and
  fail-loud behavior as baseline invariants.
- Do not create a new plan or evidence package when a direct reversible change
  is clear.
- When planning, testing, or instrumentation is proposed, ask: **Will this
  materially reduce expected time to a correct visible result?**
- At roughly 45–60 minutes or after two non-outcome increments, compare the
  current path with the most useful visible result achievable in the next hour.

## Method and claim discipline

- SOTA/SOTA+ means capability and methodological coverage relative to current
  tools and documented practice. Do not silently translate it into an empirical
  superiority claim.
- Counts are not theoretical importance, participant prevalence, causal
  strength, or SEM-ready observations.
- Reviewed proposition prose remains authoritative. Graphs and structured
  theory objects are inspection and projection layers.
- Preserve relation kind, role, scope, level, time, modality, polarity,
  configuration, alternatives, and evidence lineage when transforming theory.
- Do not causalize constitutive, interpretive, associational, or temporal claims.
- Distinguish `not retrieved`, `retrieved but non-addressing`, supporting,
  qualifying, challenging, and unresolved evidence.
- Fixed-corpus adequacy is not theoretical saturation.
- The neutral theory carrier is experimental. The Open Science and Entman
  examples do not authorize generic schema adoption or migration.
- The numbered neutral-theory `v12` evaluation remains paused. Do not select a
  case or make a model call for it without new user authorization.

## Architecture invariants

- Pydantic models are the durable typed contracts.
- `ProjectState` is the canonical persisted project state; do not introduce a
  parallel analysis store casually.
- Language models make semantic judgments. Deterministic code owns source
  identity, validation, arithmetic, lineage, and rendering contracts.
- Semantic analysis uses the approved shared `llm_client`; inspect traces before
  blaming a model.
- Ground source quotations to exact document offsets and hashes. Fail visibly
  when an anchor cannot be verified.
- Keep model and human judgments distinguishable.
- Keep derived co-occurrence distinct from asserted analytic relationships.
- UI views render persisted semantics; they do not infer important spans,
  causal meaning, or evidence stance through display-time heuristics.
- Public JSON and browser views of the same object must agree.
- No silent fallback or `except: pass`.

## Workflow

1. Observe the relevant source, runtime, or researcher-visible surface.
2. Define the smallest useful outcome and a compact pass/fail check.
3. Implement in the existing state model and UI path.
4. Run the cheapest focused check capable of invalidating the change.
5. Inspect the changed visible result when the change affects researcher use.
6. Update the one canonical document that owns the changed fact.
7. Commit and push a coherent checkpoint, then close the claimed lane.

## Repository map

```text
qc_cli.py                              command-line entry point
qc_clean/schemas/domain.py             persisted domain model
qc_clean/schemas/analysis_schemas.py   thematic LLM outputs
qc_clean/schemas/gt_schemas.py         grounded-theory LLM outputs
qc_clean/core/pipeline/                pipeline engine and stages
qc_clean/core/grounding.py             source anchors and verification
qc_clean/core/segmentation.py          canonical source-unit segmentation
qc_clean/core/claims.py                analytic claim ledger
qc_clean/core/theory_model_prototype.py isolated neutral theory candidate
qc_clean/core/theory_entman_seam.py     bounded Theory Forge/Entman adapter
qc_clean/core/persistence/             JSON project storage
qc_clean/core/export/                  JSON/CSV/Markdown/QDPX exports
qc_clean/plugins/api/api_server.py     FastAPI routes
qc_clean/plugins/api/public_demo_ui.py public researcher views
tests/                                 deterministic and live-LLM tests
```

## Commands

Use the repository virtual environment.

```bash
# Demo
make demo-reset
make demo-serve

# API
.venv/bin/python start_server.py

# Project workflow
.venv/bin/python qc_cli.py project create --name "Study" --methodology grounded_theory
.venv/bin/python qc_cli.py project run <project_id>
.venv/bin/python qc_cli.py project run <project_id> --exhaustive
.venv/bin/python qc_cli.py project claims <project_id> --show-scope --show-anchors
.venv/bin/python qc_cli.py project patterns <project_id> --show-anchors

# Focused verification
.venv/bin/pytest tests/path_or_test.py -q
.venv/bin/ruff check changed_file.py
make docs-check

# Full deterministic suite (~6 min, 2474 pass)
make test
```

`pytest.ini` sets `pythonpath = .` so a bare `pytest` can import `qc_clean`, and
`addopts = -m "not live_llm"` so live provider tests are opt-in. Do not remove
either: without the first, collection fails on ~108 modules; without the second,
a plain `pytest tests/` spends real money, because `test_e2e.py`'s `skipif` on
`OPENROUTER_API_KEY` cannot fire — `llm_client` populates that variable from
`~/.secrets/api_keys.env` at import time, before the marker is evaluated.

`make test-e2e` makes live provider calls. Run it only when the changed LLM path
requires an authentic observation and the spend is authorized.

**In a linked worktree, pass the interpreter explicitly.** `PYTHON` resolves to
`.venv/bin/python` only when that path exists in the current directory, and a
worktree has no `.venv`. Without it `make` silently falls back to the system
`python3`, which lacks the pinned dependencies, and the suite fails on
`ModuleNotFoundError: No module named 'backoff'` — an environment gap that reads
like a code defect. Use
`make test PYTHON=/home/brian/code/qualitative_coding/.venv/bin/python`, or
create a venv in the worktree.

## Coordination and changes

- Inspect `git status --short`, active claims, and the session mailbox before
  editing.
- Use a claimed linked worktree for coordinated implementation.
- Preserve unrelated and pre-existing work.
- Use `apply_patch` for hand edits.
- Commit and push coherent recoverable checkpoints when authorized.
- Update only the authority that owns the changed fact. Do not duplicate current
  status across instructions, plans, methods, and operations.
- Archive completed narrative through the historical ledger; do not leave it in
  the active roadmap.
- Edit this authored `AGENTS.md` directly when repository instructions change.

## Completion

A development increment is complete when the visible behavior or contract is
implemented, the cheapest focused invalidating check passes, current
documentation remains truthful, and the checkpoint is recoverable. Broader
verification and hardening are separate outcomes unless the changed boundary
requires them.

## References

- `README.md` — product entry point and local run instructions
- `docs/DOCUMENTATION_MAP.md` — canonical and supporting documentation map
- `scripts/relationships.yaml` — documentation and code coupling declarations
- `Makefile` — supported repository commands and worktree/session entry points
