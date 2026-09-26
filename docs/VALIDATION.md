# Qualitative Coding Validation Register

Wiki home: http://localhost:8088/index.php/Project_Wiki

## Validation Position

This repo has meaningful software and workflow validation. It does not yet have
the public methodological-validation evidence needed for SOTA, expert-parity, or
full-grounded-theory claims.

The right distinction is:

- **software validation:** the code, schemas, commands, and artifacts behave as
  designed;
- **workflow validation:** the system preserves reviewability, provenance,
  grounding, coverage accounting, and export boundaries;
- **operational verification:** default-path visible analytic surfaces have a
  declared producer, explicit real-run inspection requirements, and are not
  treated as complete from schema/tests/synthetic fixtures alone;
- **methodological validation:** expert- or gold-set-backed evidence shows the
  outputs are substantively valid for a defined corpus and task.

The first three have meaningful substrate, but operational verification is now a
separate governance gate rather than an implied property of software/workflow
validation. Methodological validation remains the key remaining portfolio gap.

See `docs/DEFAULT_PATH_OPERATIONAL_CREDIBILITY_POLICY.md` for the specific
default-path surface policy and `docs/governance/default_path_surface_contracts.yaml`
for the current machine-readable registry.

## Current Evidence

| Evidence area | Current status | Claim licensed |
|---|---|---|
| Deterministic tests | `make test`, `make test-quick`, and focused pytest suites exist. | The implementation can be regression-tested. |
| Documentation gates | `make docs-check`, markdown link checks, and plan-index checks exist. | The repo has enforceable documentation consistency. |
| Integrated demo release | Plans #333–#336 establish a credential-free synthetic release plus a separately prepared source-bound Open Science recovery route, with reset/restart and real browser checks. | The defined demo paths are operationally inspectable; this is not usability, agreement, validity, or superiority evidence. |
| Public guest demo | Plan #340's Mac mini + Tailscale Funnel service passed desktop/mobile browser checks over its landing/walkthrough, packaged 25-interview Open Science example, code evidence, sourced write-up, temporary intake, excluded internal routes, and one complete paid guest-analysis canary. | The bounded no-login public workflow is operationally usable for public/non-sensitive demonstration inputs; this is not load, usability, methodological-validity, parity, or superiority evidence. |
| Span anchoring | INV-1 plan and code resolve quote evidence to source spans where uniquely resolvable. | Evidence can be anchored where resolution succeeds. |
| Segment universe | INV-8 provides a denominator and exhaustive-mode coverage accounting. | Coverage can be measured over segments in exhaustive mode. |
| Claim ledger | INV-9 stores analytic assertions as first-class claim objects. | Claims are inspectable and reviewable as objects. |
| D3/D7/D8/D9 protocols | Protocol, preflight, and scorecard substrates exist. | Evaluation can be run when populated evidence exists. |
| INV-7 fixtures/canaries | Built-in structural/live canary artifacts exist. | Specific boundary fixtures have evidence, not general robustness. |
| Export/audit substrates | Export manifests, preflight, event logs, and SQLite mirrors exist. | Local provenance and handoff checks are supported. |
| Real-corpus default path | Plan #250 completed a privacy-minimized three-transcript run over an open, consented, anonymized Princeton collection; all 22 application anchors and all 517 claim anchors verified, API/UI/export paths passed, and D10 used five observed calls. | The bounded real-corpus workflow operated end to end; this is not application validity, expert agreement, representativeness, or methodological validity. |
| Independent thematic transfer | Plans #287–#292 separated XAI-FUNGI source/human packages, projected all 11,434 participant atoms into 2,273 exact targets, completed 96 source-only Luna calls, froze the system, ran two blinded semantic orientations, and added zero-call localization/component/cost diagnostics. Component specificity remained 0.2273; application owned `$2.352609` of `$2.4602542`, with 72.73% of completion tokens absent from visible JSON. | The architecture executed completely after a corpus/language/analyst shift and can step down to topology, denominator, evaluation-unit, and cost mechanisms. Granularity is a partial artifact and lower-reasoning application is a cost hypothesis; neither establishes quality or residual cause. This is not agreement, reliability, validity, parity, translation validation, superiority, causal explanation, or default-readiness evidence. |
| Public annotated-corpus discovery | Plan #251 selected AnnoMI after a nine-candidate source/annotation/rights/privacy assessment and froze exact hashes for seven ten-rater expert-annotated demonstration dialogues. | A rights-compatible D3 public-comparator source exists; no QC score, held-out result, D7 evidence, expert parity, or methodological-validity claim exists yet. |
| AnnoMI public-comparator execution | Plans #252–#256 deterministically map seven ten-rater dialogues to 428 exact segments and fixed D3 labels; a public-comparator DeepSeek Chat package matched 346/428 exact labels (F1 0.8084), with consensus-stratified and multiclass diagnostics retained as aggregates. | The adapter and one contamination-possible public-comparator readout work. This is not held-out interview validity, expert parity, methodological validity, superiority, or SOTA evidence. |

## Evidence Not Yet Present

The following claims are not licensed yet:

- empirical state of the art, parity, or superiority (the completed scoped
  deductive capability-readiness claim is defined separately in
  `docs/PROJECT_THEORY_AND_GOALS.md`);
- expert parity;
- full grounded theory;
- validated social-science findings;
- validated application correctness against a held-out gold set;
- validated D7 contrary-evidence recall;
- broad prompt-injection robustness;
- sampling-frame adequacy or population generalization.

## Commands

Core deterministic verification:

```bash
make test
make docs-check
make check
```

Focused documentation verification:

```bash
python scripts/check_markdown_links.py
python scripts/check_default_path_surface_contracts.py --validate-config
python scripts/check_surface_operational_readiness.py
python scripts/sync_plan_status.py --check
python scripts/meta/check_agents_sync.py --check
```

Phase 0 scorecard path, when a local project exists:

```bash
make bench ID=<project_id> ARTIFACT_DIR=benchmark_results
make verify-phase0-benchmark-artifact ARTIFACT=benchmark_results/<run_dir>
```

Gold/preflight surfaces, when adjudicated packages exist:

```bash
make validate-d3-gold GOLD=d3_gold.json
make validate-d7-gold GOLD=d7_gold.json
make validate-d3-comparison-protocol PROTOCOL=d3_protocol.json
make validate-d7-comparison-protocol PROTOCOL=d7_protocol.json
```

## Portfolio Readiness Gate

The project becomes much stronger for a portfolio when it has all of the
following:

1. An authorized real-data corpus with clear scope. Plan #250 supplies a
   source-authorized, local-only three-transcript operational run and commits
   privacy-minimized provenance/aggregate evidence, not a redistributable
   reviewer corpus.
2. A repeatable walkthrough that starts from raw transcript files. Plan #246
   satisfies this for deterministic synthetic software evidence only.
3. Human-adjudicated D3 and D7 labels for a small governed real case set. The
   AnnoMI public comparator already supplies D3 diagnostic evidence, but it is
   contamination-possible, public, and has no D7 gold; it does not replace this
   requirement.
4. A Phase 0 artifact package with hashes and caveats. Plans #247 and #250
   satisfy structural packaging for synthetic and local-only real runs,
   respectively; neither substitutes for item 3.
5. A public report that avoids every unlicensed claim listed above.

Until then, present this as strong analyst-methods engineering and evaluation
infrastructure, not as completed methodological proof.
