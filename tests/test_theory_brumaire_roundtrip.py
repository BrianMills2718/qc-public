import json

import pytest
from pydantic import ValidationError

from qc_clean.core.theory_brumaire_roundtrip import (
    BrumaireFixture,
    PINNED_FIXTURE_PATH,
    PINNED_THEORY_MATERIAL_SHA256,
    load_pinned_brumaire_roundtrip,
)


def fixture_payload() -> dict:
    return json.loads(PINNED_FIXTURE_PATH.read_text(encoding="utf-8"))


def test_roundtrip_preserves_frozen_theory_and_method_owned_result() -> None:
    roundtrip = load_pinned_brumaire_roundtrip()

    assert roundtrip.source_identity.theory_material_sha256 == (
        PINNED_THEORY_MATERIAL_SHA256
    )
    assert [item.id for item in roundtrip.pre_test_theory.propositions] == [
        "h1",
        "h2",
        "h3",
    ]
    assert all(
        item.epistemic_status.term == "pre_test_hypothesis"
        for item in roundtrip.pre_test_theory.propositions
    )
    assert roundtrip.source_identity.inference_status == "exploratory_post_selection"
    assert roundtrip.method_result.post_selection_evidence_count == 82
    assert roundtrip.method_result.comparative_support_count == 0
    assert roundtrip.method_result.verdict_count == 0
    assert roundtrip.method_result.retained_rival_ids == ["h1", "h2", "h3"]
    assert "distinct newly admitted evidence" in (
        roundtrip.method_result.researcher_action
    )


def test_roundtrip_rejects_changed_pretest_theory_bytes() -> None:
    payload = fixture_payload()
    payload["theory_material"] += "\n"

    with pytest.raises(ValidationError, match="frozen pre-test hash"):
        BrumaireFixture.model_validate(payload)


def test_roundtrip_rejects_comparative_verdict_after_post_selection() -> None:
    payload = fixture_payload()
    payload["method_result"]["verdict_count"] = 1

    with pytest.raises(ValidationError):
        BrumaireFixture.model_validate(payload)


def test_roundtrip_rejects_treating_only_some_final_evidence_as_post_selection() -> None:
    payload = fixture_payload()
    payload["method_result"]["post_selection_evidence_count"] = 81

    with pytest.raises(ValidationError, match="Every final Brumaire evidence item"):
        BrumaireFixture.model_validate(payload)


def test_roundtrip_rejects_substituted_rival_identity() -> None:
    payload = fixture_payload()
    payload["rivals"][1]["hypothesis_id"] = "h1"

    with pytest.raises(ValidationError, match="three distinct frozen rivals"):
        BrumaireFixture.model_validate(payload)
