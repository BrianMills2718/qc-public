"""The grounded-theory development method must work on any corpus, not the demo's.

The demonstration's producers hardcode five named Open Science interview ids, so
`project run --methodology grounded_theory` could never yield these objects for a
researcher's own documents. These tests pin the generalization: the corpus is
read from `ProjectState`, and the prompt carries no demo-specific identifier.
"""

from pathlib import Path

import pytest

from qc_clean.core.grounded_theory_production import (
    build_development_prompt,
    build_source_block,
    corpus_document_ids,
    development_preflight,
    translate_source_refs,
)
from qc_clean.core.public_demo import load_public_example


def _state():
    root = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    _manifest, state = load_public_example(root)
    return state


def test_corpus_document_ids_reads_the_whole_corpus_not_a_constant():
    state = _state()
    ids = corpus_document_ids(state)
    assert ids == [document.id for document in state.corpus.documents]
    # The demo producers pinned exactly five documents; the general path must not.
    assert len(ids) > 5


def test_prompt_carries_no_demo_specific_identifier():
    """Ablation: this is what fails if the corpus binding is hardcoded again."""
    state = _state()
    ids = corpus_document_ids(state)[:3]
    documents = {item.id: item for item in state.corpus.documents}
    from qc_clean.core.grounded_theory_development import selected_source_units

    units = selected_source_units(state, ids)
    block, _aliases = build_source_block(state, units)
    prompt = build_development_prompt(state, block, [documents[i].name for i in ids])

    assert "3 source documents" in prompt
    assert "Stay within these 3 documents" in prompt
    for banned in ("five interview transcripts", "A03, A04, A11, A19, A20", "these five interviews"):
        assert banned not in prompt, f"prompt still hardcodes the demo corpus: {banned!r}"


def test_prompt_retains_the_grounded_theory_method():
    state = _state()
    ids = corpus_document_ids(state)[:2]
    documents = {item.id: item for item in state.corpus.documents}
    from qc_clean.core.grounded_theory_development import selected_source_units

    units = selected_source_units(state, ids)
    block, _aliases = build_source_block(state, units)
    prompt = build_development_prompt(state, block, [documents[i].name for i in ids])
    for required in (
        "constant comparison",
        "negative cases",
        "properties, dimensions",
        "theoretical memos",
        "central process",
        "propositions",
        "Do not claim prevalence, causal proof, theoretical",
    ):
        assert required in prompt, f"method text lost: {required!r}"


def test_preflight_scales_with_the_selected_corpus():
    state = _state()
    ids = corpus_document_ids(state)
    small = development_preflight(state, ids[:2])
    large = development_preflight(state, ids[:6])
    assert small["document_count"] == 2
    assert large["document_count"] == 6
    assert large["source_unit_count"] > small["source_unit_count"]
    assert large["prompt_character_count"] > small["prompt_character_count"]
    assert small["source_units_sha256"] != large["source_units_sha256"]


def test_unknown_alias_fails_loudly_rather_than_being_dropped():
    with pytest.raises(ValueError, match="unknown source aliases"):
        translate_source_refs({"source_unit_ids": ["U001", "U999"]}, {"U001": "unit-1"})


def test_run_together_aliases_are_split_before_resolution():
    resolved = translate_source_refs(
        {"source_unit_ids": ["U001','U002"]}, {"U001": "unit-1", "U002": "unit-2"}
    )
    assert resolved == {"source_unit_ids": ["unit-1", "unit-2"]}


def test_prompt_states_the_schema_bounds_it_will_be_validated_against():
    """A real run returned 36 incidents against a cap of 24 and failed after payment.

    The bounds live only in the proposal schema, so a prompt that omits them asks
    for output the validator then rejects. These must be derived, not retyped.
    """
    from qc_clean.core.grounded_theory_development import GroundedTheoryDevelopmentProposal

    state = _state()
    ids = corpus_document_ids(state)[:2]
    documents = {item.id: item for item in state.corpus.documents}
    from qc_clean.core.grounded_theory_development import selected_source_units

    units = selected_source_units(state, ids)
    block, _aliases = build_source_block(state, units)
    prompt = build_development_prompt(state, block, [documents[i].name for i in ids])

    for name, field in GroundedTheoryDevelopmentProposal.model_fields.items():
        low = high = None
        for entry in field.metadata:
            low = getattr(entry, "min_length", low)
            high = getattr(entry, "max_length", high)
        if low is None and high is None:
            continue
        assert f"{name}: at least {low}, at most {high}" in prompt, (
            f"prompt does not state the bound the schema enforces for {name}"
        )


def test_prompt_states_nested_bounds_not_only_top_level_ones():
    """Two paid runs failed here: the first on a top-level cap, the second on nested minimums.

    Stating only the proposal's own list bounds is not enough. A category citing
    one incident, or a memo citing one source unit, is rejected by a constraint
    the prompt never mentioned, so the guidance must walk nested models too.
    """
    from qc_clean.core.grounded_theory_production import proposal_cardinality_guidance

    guidance = proposal_cardinality_guidance()
    for nested in (
        "categories[].incident_indexes: at least 2",
        "memos[].source_unit_ids: at least 2",
        "core_process[].category_indexes: at least 2",
        "core_process[].source_unit_ids: at least 3",
        "relationships[].source_unit_ids: at least 2",
        "propositions[].category_indexes: at least 2",
        "propositions[].supporting_source_unit_ids: at least 2",
    ):
        assert nested in guidance, f"nested bound missing from prompt guidance: {nested}"
