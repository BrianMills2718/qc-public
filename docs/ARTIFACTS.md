# Qualitative Coding Artifact Register

**Status:** Current artifact navigation — 2026-07-27

This register identifies the compact set of artifacts a reviewer or agent needs
now. Detailed completed-plan, benchmark, research, and run packets are
recoverable through the [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md),
not duplicated here.

## Demonstration and Reviewer Artifacts

| Artifact | Role | Claim boundary |
|---|---|---|
| [README](../README.md) | Setup and canonical demo entrypoint | Software operation and capability orientation, not methodological validity. |
| [Portfolio Reviewer Guide](PORTFOLIO_REVIEWER_GUIDE.md) | Ordered walkthrough | The credential-free synthetic `/demo` is canonical. |
| [Project Dossier](../PROJECT.md) | Concise portfolio framing | Does not claim empirical SOTA, parity, or superiority. |
| [Project Theory and Goals](PROJECT_THEORY_AND_GOALS.md) | Canonical claim ledger | Owns what may and may not be claimed. |
| [Validation Register](VALIDATION.md) | Evidence boundary | Separates software/operational evidence from methodological evidence. |
| [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md) | Recovery index for archived records | Historical evidence does not become a current claim by being recovered. |
| `docs/portfolio/screenshots/` | Hash-bound synthetic UI captures | Presentation evidence only. |

## Durable Method and Governance Artifacts

| Artifact | Role |
|---|---|
| [Methodology](METHODOLOGY.md) | Qualitative-method boundary and promotion rules. |
| [Long-Term Execution Plan](LONG_TERM_EXECUTION_PLAN.md) | Later-lane sequence and stop conditions. |
| [Capability Dependency Graph](CAPABILITY_DEPENDENCY_GRAPH.md) | Cross-capability dependencies and entry gates. |
| [Concern Register](CONCERNS.md) | Current risks and refresh triggers. |
| [Sanitization Workflow](SANITIZATION_WORKFLOW.md) | Local-only, human-gated transformation contract. |
| [ADR directory](adr/) | Durable architecture decisions. |

## Software Surfaces

| Surface | Main location | Meaning |
|---|---|---|
| CLI | `qc_cli.py`, `qc_clean/core/cli/` | Agent-drivable local project creation, run, review, export, and benchmark paths. |
| API and browser | `qc_clean/plugins/api/` | Review, graph, project-data, and demo surfaces. |
| MCP | `qc_mcp_server.py` | Agent-facing project operations. |
| Domain model | `qc_clean/schemas/domain.py` | Typed state for documents, segments, codes, claims, review decisions, and exports. |
| Evaluation core | `qc_clean/core/bench.py` and `scripts/` | Scorecards, package validation, preflight, and artifact verification. |
| Export | `qc_clean/core/export/data_exporter.py` | JSON, CSV, Markdown, and QDPX handoff. |
| Sanitization | `qc_clean/core/sanitization.py` and related scripts | Hash-bound, human-decided local-only transformations; not anonymization or publication clearance. |

## Missing Evidence

The remaining material gaps are external evidence, not missing narrative:
human-adjudicated qualitative-interview data, held-out evaluation, workflow
evidence, and any public claim that requires them. See [Validation](VALIDATION.md)
and [Concerns](CONCERNS.md).
