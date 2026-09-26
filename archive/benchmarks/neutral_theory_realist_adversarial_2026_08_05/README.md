# Neutral Theory Adversarial Realist Fixture

**Status:** Synthetic hand-authored design stress test. This is not an
empirical theory of clinics and not evidence that arbitrary theories can be
compiled automatically.

## Theory used for the stress test

1. In under-resourced clinics, protected reflection time can contribute to
   improved coordination when clinic teams interpret it as legitimate
   permission and that interpretation activates collective learning.
2. In the same setting, protected reflection time can instead produce surface
   compliance without collective learning when teams interpret it as
   surveillance and defensive documentation is activated.
3. Improved coordination can reinforce managerial trust, which can sustain
   later protected reflection time and feed back into the positive pathway.

The fixture deliberately combines organizational and team levels, the same
resource under competing interpretations, rival mechanisms, heterogeneous
outcomes, a proposition participating in a later feedback cycle, and one
concept (`managerial_trust`) serving first as an outcome and then as a
condition.

After fresh external review, “surface compliance without learning” is encoded
as two relations about the same `rival_pathway_episode`: surface compliance
characterizes it positively and collective learning characterizes it
negatively. An `assertoric_all` conjunction states that both descriptions apply
without claiming that the combination is necessary or sufficient for another
outcome. References to the earlier positive pathway now explicitly denote the
`asserted_process` and are pinned to this immutable theory version.

## Result

The corrected fixture validates using only `Reference`, `Relation`, `Collection`, and
`Qualifier`. `Expression`, the fifth available primitive, is correctly unused
because the theory states no formal operation. No sixth primitive or opaque
free-text escape was needed.

This is bounded structural evidence. It does not show encoding invariance,
automatic extraction quality, researcher comprehension, or quantitative
readiness.

## Reproduce

```bash
PYTHONPATH=$PWD python -m pytest -q \
  tests/test_theory_model_realist_fixture.py
```

The executable fixture and its three focused assertions are in
`tests/test_theory_model_realist_fixture.py`.
