# Mixed-Methods Workbench QC Fixture

`qc_handoff_v1.json` is the canonical qualitative-coding fixture for the
future `mixed_methods_workbench`. It was generated through the producer-owned
`qualitative_coding.process_tracing_handoff` export surface from a real
three-interview NASA NACA project state and validates as strict
`schema_version=1`.

The package contains qualitative evidence context: corpus scope, document
content hashes, descriptive observed patterns, analytic claims, source
anchors, provenance, and caveats. It is not causal proof, process-tracing
output, method validation, representative evidence, endorsement, or SOTA
evidence.

## Consumer Contract

- Consume `qc_handoff_v1.json` as data through a workbench-owned compatible
  model. Do not import QC internal modules or internal `ProjectState` schemas.
- Preserve package, project, document, pattern, claim, and anchor identifiers.
  Preserve source scope and caveats when normalizing or rendering the data.
- Treat observed patterns as descriptive and analytic claims according to
  their QC support and adjudication statuses.
- Do not convert QC confidence or support fields into causal probability,
  likelihood, posterior belief, or comparative support.
- The first fixture has an empty `abductive_candidates` collection. The field
  is optional in substance but required by schema; when populated, its rows
  are provisional hypotheses for review, not causal conclusions.

The workbench must not add process-tracing inference fields to this producer
artifact. Any later causal diagnostic testing belongs to a separate,
producer-owned process-tracing export and must retain its own estimand and
limitations.

## Validate

No ignored project data, `.env`, API credential, network access, or LLM call is
needed to consume or validate the committed fixture:

```bash
.venv/bin/python scripts/validate_process_tracing_handoff.py \
  docs/fixtures/mixed_methods_workbench/qc_handoff_v1.json
sha256sum docs/fixtures/mixed_methods_workbench/qc_handoff_v1.json
```

The expected package hash is recorded in `manifest.json`. The repository test
also verifies the package schema, manifest binding, source-state hash, fixed
counts, caveat language, and absence of forbidden process-tracing inference
fields.

## Regenerate

The exact generation command, producer commit, fixed generation timestamp,
source project ID, source-state hash, and package hash are recorded in
`manifest.json`. The source `ProjectState` is a local real-run artifact and is
not part of this committed fixture. A clean checkout can validate and consume
the fixture, but exact regeneration additionally requires restoring a project
state whose deterministic hash matches the manifest. The fixed
`--generated-at` value makes an export from that state byte-reproducible.

The source corpus is a purposive software-validation seed of three complete
NASA-published NACA Lewis oral histories. Its scope explicitly disclaims
representativeness of NACA, NASA, or the workforce.
