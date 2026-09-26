# Executable semantic-contract v7 canary

**Status:** The frozen v7 development call failed before scoring; no retry,
sign-off, or held-out selection is authorized.

V7 evaluates the semantic constraints introduced at canonical revision
`8cb6f6d3`. Its disclosed control requires two co-instantiated states about one
bounded episode—positive surface compliance and negative reflective learning—
grouped as an assertoric conjunction. A second proposition references that
configuration with explicit `asserted_configuration` denotation and a pin to
the containing theory version.

The positive control must parse and compile through `CoreTheoryExtractionIR`.
The negative control changes the negative learning characterization to positive;
the semantic scorer must reject it. Before any authentic call, the harness,
prompt, response schema, v6 implementation, source, scorer, budget, trace, and
zero-retry rule must be frozen. A pass may request independent sign-off only;
it cannot authorize held-out execution, adoption, migration, or generality.

## Result

The one permitted Terra call reached structured validation but paired the
canonical predicate `contributes_to` with relation family `causal`. The v6
runtime registry correctly rejects that pairing: `contributes_to` permits only
`directional` or `functional`. However, the model-facing JSON Schema exposes
predicate and relation-family enums independently, so it does not communicate
their compatibility before generation. The frozen result is
`revise_before_heldout`.

This is a model-facing contract defect, not evidence against the carrier or the
source-level semantic design. The next correction must expose predicate-
specific relation variants (or an equivalent schema-visible compatibility
constraint) while retaining runtime registry validation. The v7 artifacts
remain immutable and cannot be converted into a pass.
