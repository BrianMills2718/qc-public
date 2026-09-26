from __future__ import annotations

from hashlib import sha256
import json

import pytest
from pydantic import ValidationError

from qc_clean.core.f1_framing import F1_FUNCTIONS, F1FramingObservationBundle
from qc_clean.core.theory_entman_deductive import (
    PINNED_EVIDENCE_PATH,
    PINNED_F1_OBSERVATION_PATH,
    EntmanDeductiveEvidenceFixture,
    load_pinned_entman_deductive_example,
    project_entman_deductive_example,
)
from qc_clean.core.theory_entman_seam import load_pinned_entman_seam


def test_pinned_entman_deductive_example_preserves_theory_and_exact_evidence() -> None:
    example = load_pinned_entman_deductive_example()

    assert tuple(code.function_id for code in example.codes) == F1_FUNCTIONS
    assert all(code.status == "present" for code in example.codes)
    assert all(code.review_decision == "accepted" for code in example.codes)
    assert {passage.window_id for code in example.codes for passage in code.passages} == {
        "odni-2024-08-19-joint-p04",
        "odni-2024-08-19-joint-p05",
        "odni-2024-08-19-joint-p06",
        "odni-2024-08-19-joint-p07",
    }
    for code in example.codes:
        for passage in code.passages:
            assert sha256(passage.text.encode()).hexdigest() == passage.extracted_text_sha256


def test_deductive_evidence_rejects_text_that_does_not_match_its_hash() -> None:
    payload = json.loads(PINNED_EVIDENCE_PATH.read_text(encoding="utf-8"))
    payload["windows"][0]["text"] += " altered"

    with pytest.raises(ValidationError, match="Evidence text does not match"):
        EntmanDeductiveEvidenceFixture.model_validate(payload)


def test_projection_rejects_missing_cited_source_window() -> None:
    observation_bytes = PINNED_F1_OBSERVATION_PATH.read_bytes()
    observation_bundle = F1FramingObservationBundle.model_validate_json(
        observation_bytes
    )
    evidence = EntmanDeductiveEvidenceFixture.model_validate_json(
        PINNED_EVIDENCE_PATH.read_bytes()
    )

    with pytest.raises(ValueError, match="exactly the cited source windows"):
        project_entman_deductive_example(
            seam=load_pinned_entman_seam(),
            observation_bundle=observation_bundle,
            evidence=evidence.model_copy(update={"windows": evidence.windows[:-1]}),
            observation_bundle_sha256=sha256(observation_bytes).hexdigest(),
        )
