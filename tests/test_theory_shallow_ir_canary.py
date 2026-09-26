from __future__ import annotations

from scripts.run_theory_shallow_ir_canary import (
    build_prompt,
    corrupt,
    development_positive_ir,
    semantic_failures,
)

from qc_clean.core.theory_extraction_ir import compile_theory_extraction


def test_prompt_exposes_semantics_but_not_answer_key() -> None:
    prompt = build_prompt("guide text")
    assert "component IDs" in prompt
    assert "canonical_concept_keys" in prompt
    assert "required_nary_relations" not in prompt
    assert "expected" not in prompt.casefold()


def test_semantic_corruption_control_changes_the_readout() -> None:
    compiled = compile_theory_extraction(development_positive_ir())
    assert semantic_failures(compiled) == []
    assert semantic_failures(corrupt(compiled))


def test_corruption_requires_its_declared_target() -> None:
    data = development_positive_ir().model_dump(mode="json")
    data["propositions"] = data["propositions"][:1]
    compiled = compile_theory_extraction(development_positive_ir().model_validate(data))
    try:
        corrupt(compiled)
    except ValueError as exc:
        assert "corruption target" in str(exc)
    else:  # pragma: no cover
        raise AssertionError("Unrelated fixture unexpectedly contained inhibits")
