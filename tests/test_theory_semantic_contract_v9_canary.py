from scripts.run_theory_semantic_contract_v9_canary import (
    corrupt,
    development_ir,
    harmless_equivalent,
    preflight,
    semantic_failures,
)

from qc_clean.core.theory_extraction_ir import compile_theory_extraction


def test_v9_provider_schema_preflight_passes() -> None:
    result = preflight()
    assert result["passed"]
    assert result["equivalence_failures"] == []
    assert result["provider_schema_keyword_failures"] == {}
    assert result["provider_schema_root_valid"]
    assert result["proposition_reference_fields_exposed"]


def test_v9_harmless_bookkeeping_and_unordered_reordering_are_equivalent() -> None:
    compiled = compile_theory_extraction(development_ir())
    equivalent = harmless_equivalent(compiled)

    assert equivalent != compiled
    assert semantic_failures(equivalent) == []


def test_v9_material_nonoccurrence_corruption_is_detected() -> None:
    compiled = compile_theory_extraction(development_ir())
    assert semantic_failures(compiled) == []
    assert semantic_failures(corrupt(compiled)) == [
        "scoped positive state/non-occurrence pair is not exact"
    ]
