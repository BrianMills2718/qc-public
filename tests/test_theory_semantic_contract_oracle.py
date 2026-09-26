import hashlib
import json
from pathlib import Path

from qc_clean.core.theory_extraction_ir import compile_theory_extraction
from qc_clean.core.theory_model_prototype import TheoryVersion
from scripts.run_theory_semantic_contract_v11_canary import development_ir
from scripts.theory_semantic_contract_oracle import (
    corrupt_nonoccurrence,
    harmless_equivalent,
    semantic_failures,
)


V11_RESULT = Path(
    "docs/benchmarks/neutral_theory_semantic_contract_v11_2026_08_05/"
    "development_run_summary.json"
)
POSTHOC_SCORE = V11_RESULT.with_name("posthoc_corrected_score.json")
ORACLE_SOURCE = Path("scripts/theory_semantic_contract_oracle.py")


def test_oracle_accepts_proposition_and_component_id_equivalence() -> None:
    compiled = compile_theory_extraction(development_ir())
    equivalent = harmless_equivalent(compiled)

    assert equivalent.propositions[0].id != compiled.propositions[0].id
    assert semantic_failures(equivalent) == []


def test_oracle_rejects_material_nonoccurrence_corruption() -> None:
    compiled = compile_theory_extraction(development_ir())

    assert semantic_failures(corrupt_nonoccurrence(compiled)) == [
        "scoped positive state/non-occurrence pair is not exact"
    ]


def test_corrected_oracle_accepts_saved_v11_model_result() -> None:
    result = json.loads(V11_RESULT.read_text(encoding="utf-8"))
    compiled = TheoryVersion.model_validate(result["compiled_theory"])

    assert result["passed"] is False
    assert result["semantic_failures"] == [
        "proposition denotation/version pin is not exact"
    ]
    assert semantic_failures(compiled) == []


def test_posthoc_score_is_bound_to_result_oracle_and_replayed_decision() -> None:
    result_bytes = V11_RESULT.read_bytes()
    result = json.loads(result_bytes)
    score = json.loads(POSTHOC_SCORE.read_text(encoding="utf-8"))
    compiled = TheoryVersion.model_validate(result["compiled_theory"])
    canonical = json.dumps(
        result["compiled_theory"], sort_keys=True, separators=(",", ":")
    ).encode()

    assert score["original_result_sha256"] == hashlib.sha256(result_bytes).hexdigest()
    assert score["corrected_oracle_sha256"] == hashlib.sha256(
        ORACLE_SOURCE.read_bytes()
    ).hexdigest()
    assert score["compiled_theory_canonical_sha256"] == hashlib.sha256(
        canonical
    ).hexdigest()
    assert semantic_failures(compiled) == score["corrected_semantic_failures"]
    assert semantic_failures(harmless_equivalent(compiled)) == score[
        "corrected_equivalence_failures"
    ]
    assert semantic_failures(corrupt_nonoccurrence(compiled)) == score[
        "corrected_corruption_failures"
    ]
    assert score["corrected_passed"] is True
    assert score["new_model_call"] is False
