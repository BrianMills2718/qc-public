# Super Qualitative Analysis

Super Qualitative Analysis (SQA) is an LLM-powered qualitative and mixed-methods
research workbench. It scales labor-intensive analysis—coding, comparison,
memoing, contradiction search, theory development, evidence appraisal, and
reporting—while retaining the source evidence behind each conclusion.

It is not merely an automated coding tool. The product trajectory is:

```text
evidence -> description -> explanation -> theory appraisal
         -> prediction or intervention-oriented research design
```

The larger vision, repository boundary, and meaning of capability SOTA/SOTA+
are defined in [Vision and Architecture](docs/VISION_AND_ARCHITECTURE.md).

## What the current prototype demonstrates

- Configurable research questions, corpus scope, analytic approach, intended
  use, interpretive focus, requested outputs, and non-claims.
- Open, mixed, and closed coding with hierarchical codes and complete source
  context.
- Findings, claims, case summaries, participant positions, relationships,
  mechanisms, contradictions, and negative cases.
- Evidence audits that distinguish supporting, qualifying, challenging, and
  other-reviewed material.
- A fixed-corpus grounded-theory workflow with incidents, constant comparisons,
  categories, memos, propositions, appraisal, revision, and a theory report.
- Reified theory graphs and candidate process-tracing or quantitative research
  designs that preserve method and inference boundaries.
- Human review, audit trails, JSON/CSV/Markdown/QDPX exports, and a typed
  process-tracing handoff.

SOTA/SOTA+ in this project means capability and methodological coverage relative
to current tools and documented practice. It does not independently assert
empirical superiority.

## Public demonstration

The no-login demonstration is available at:

<https://brian-mac-mini.tail9c321e.ts.net:8443/>

Stable review paths include:

- Completed Open Science analysis: `/public/example`
- Open Science candidate theory: `/public/example/theory`
- Open Science theory report: `/public/example/theory/report`
- Entman source-bound theory seam: `/public/theory/entman`
- Entman deductive-coding example: `/public/theory/entman/deductive-example`

Deployment instructions are in
[Public Demo Operations](docs/PUBLIC_DEMO_OPERATIONS.md).

## Run locally

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
make demo-reset
make demo-serve
```

Then open <http://127.0.0.1:8002/demo>.

For the ordinary API server:

```bash
.venv/bin/python start_server.py
```

## Core commands

```bash
# Create and configure a project
.venv/bin/python qc_cli.py project create \
  --name "My Study" --methodology grounded_theory
.venv/bin/python qc_cli.py project goal <project_id> \
  --profile thematic_framework \
  --question "How do participants understand the phenomenon?" \
  --intended-use descriptive_mapping \
  --output themes --output sourced_writeup

# Run locally; no API server required
.venv/bin/python qc_cli.py project run <project_id>
.venv/bin/python qc_cli.py project run <project_id> --exhaustive
.venv/bin/python qc_cli.py project run <project_id> --abductive

# Inspect and export
.venv/bin/python qc_cli.py project claims <project_id> --show-scope --show-anchors
.venv/bin/python qc_cli.py project patterns <project_id> --show-anchors
.venv/bin/python qc_cli.py project export <project_id> --format markdown \
  --output-file report.md
.venv/bin/python qc_cli.py export-process-tracing-handoff <project_id> \
  --output handoff.json
```

Run `python qc_cli.py --help` and `python qc_cli.py project --help` for the
complete command surface.

## Architecture

```text
source files
  -> ingestion and stable source units
  -> methodology-aware LLM stages
  -> Pydantic ProjectState and typed analytic objects
  -> deterministic grounding, validation, accounting, and persistence
  -> API, CLI, browser, graph, report, and export projections
```

Important entry points:

- `qc_clean/schemas/domain.py` — persisted project and analytic objects
- `qc_clean/core/pipeline/` — pipeline engine and analysis stages
- `qc_clean/core/grounding.py` — source anchoring and verification
- `qc_clean/core/theory_model_prototype.py` — isolated neutral theory candidate
- `qc_clean/core/theory_entman_seam.py` — bounded Theory Forge/Entman seam
- `qc_clean/plugins/api/api_server.py` — FastAPI routes
- `qc_clean/plugins/api/public_demo_ui.py` — public researcher views
- `qc_cli.py` — command-line interface

## Verification

Use focused checks for the behavior being changed. Common repository gates are:

```bash
make test
make lint
make docs-check
make test-e2e  # live provider calls; run only when the changed path requires it
```

## Canonical documentation

- [Vision and Architecture](docs/VISION_AND_ARCHITECTURE.md) — product direction
  and repository boundary
- [Current State and Roadmap](docs/CURRENT_STATE_AND_ROADMAP.md) — what exists
  and what happens next
- [Methods and Theory](docs/METHODS_AND_THEORY.md) — analytic methods, theory
  representation, appraisal, and downstream testing boundary
- [Public Demo Operations](docs/PUBLIC_DEMO_OPERATIONS.md) — current deployment
  and rollback procedure
- [Historical Evidence Ledger](docs/HISTORICAL_EVIDENCE_LEDGER.md) — completed
  plans, evaluations, and recovery paths
- [CLAUDE.md](CLAUDE.md) — repository operating instructions; `AGENTS.md` is its
  generated projection
