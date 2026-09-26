from scripts.run_theory_semantic_contract_v7_canary import (
    corrupt,
    development_ir,
    preflight,
    semantic_failures,
)

from qc_clean.core.theory_extraction_ir import compile_theory_extraction


def test_v7_provider_free_preflight_passes() -> None:
    result = preflight()
    assert result["passed"]
    assert result["proposition_reference_fields_exposed"]


def test_v7_corruption_is_detected() -> None:
    compiled = compile_theory_extraction(development_ir())
    assert semantic_failures(compiled) == []
    assert semantic_failures(corrupt(compiled)) == [
        "scoped positive/negative state pair is not exact"
    ]
