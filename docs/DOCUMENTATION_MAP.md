# Documentation Map

Start with the smallest authority that answers the question.

| Question | Canonical document |
|---|---|
| What is the product and where does QC fit? | [Vision and Architecture](VISION_AND_ARCHITECTURE.md) |
| What exists, what is paused, and what happens next? | [Current State and Roadmap](CURRENT_STATE_AND_ROADMAP.md) |
| How do coding, grounded theory, theory representation, and theory testing relate? | [Methods and Theory](METHODS_AND_THEORY.md) |
| How is the public service operated? | [Public Demo Operations](PUBLIC_DEMO_OPERATIONS.md) |
| Where are completed plans and evaluations recorded? | [Historical Evidence Ledger](HISTORICAL_EVIDENCE_LEDGER.md) |
| How should an agent work in this repository? | [Repository Instructions](../AGENTS.md) |
| How do I run the product? | [README](../README.md) |
| What blocks a commit, and why? | `hooks/pre-commit` (doc-coupling gate, module-reachability ratchet) wired via `quality.doc_coupling`/`quality.reachability` in [`../meta-process.yaml`](../meta-process.yaml); detector scripts are `../scripts/meta/check_doc_coupling.py`, `../scripts/meta/check_reachability.py`, `../scripts/meta/repo_stats_block.py` |

## Supporting references

Supporting references add detail but do not own current direction or status:

- [Evidence-Steppable Grounded Theory](GROUNDED_THEORY_EXTENSION.md)
- [Grounded Theory to Candidate SEM Worked Walkthrough](THEORY_TO_SEM_WORKED_WALKTHROUGH.md)
- [Theory Representation Integration Decision Brief](THEORY_REPRESENTATION_INTEGRATION_DECISION_BRIEF.md)
- [Validation Register](VALIDATION.md)
- [Artifact Register](ARTIFACTS.md)
- [Concerns Register](CONCERNS.md)
- [UI Surface Lineage Gallery](UI_SURFACE_LINEAGE.md) — review and recovery
  index for major researcher-facing UI generations; not a current-product
  authority.

External-review packets, theory-carrier evaluation versions, benchmark readouts,
and superseded encoding guides are historical evidence. They may explain why a
decision was made, but they are not alternate plans or architecture authorities.
