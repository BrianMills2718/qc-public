# Sanitization Synthetic Fixture

This fixture contains only hand-authored synthetic text and synthetic reviewer
labels. It exercises the Plan #243 plain-text sanitizer without restricted
corpus access, network calls, models, `.env`, or credentials.

Run from the repository root:

```bash
make sanitize-run \
  REQUEST=tests/fixtures/sanitization_synthetic/request.json \
  WORKSPACE=test_output/plan243_sanitization_synthetic/restricted_workspace \
  OUTPUT=test_output/plan243_sanitization_synthetic/package
make validate-sanitization-package \
  PACKAGE=test_output/plan243_sanitization_synthetic/package
```

The resulting package is local-only software/workflow evidence. It is not a
privacy guarantee, publication clearance, human-adjudication result over real
data, methodological-validity evidence, or SOTA evidence.
