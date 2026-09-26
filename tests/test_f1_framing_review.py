"""Tests for explicit F1 coding review and final export."""

from __future__ import annotations

from hashlib import sha256
from pathlib import Path

import pytest
from pydantic import ValidationError

from qc_clean.core.f1_framing_review import (
    CellReviewDecision,
    DecisionUniverseMismatchError,
    finalize_f1_bundle,
    load_coding_review,
)

CANDIDATES = Path("docs/fixtures/f1/candidate_run_v1.json")
REVIEW = Path("docs/fixtures/f1/review_decisions_v1.json")
EXPECTED_BUNDLE_SHA256 = "c135da965f0fa61da85aa49008c7fe93711368ac8422c5c83816c69a0346934f"


def test_committed_review_finalizes_complete_bundle() -> None:
    """The real run joins to sixteen reviewed cells without scientific overclaim."""

    bundle = finalize_f1_bundle(
        candidate_path=CANDIDATES,
        review=load_coding_review(REVIEW),
        bundle_id="qc-f1-framing-observations-v1",
    )

    assert len(bundle.observations) == 16
    assert all(row.review.decision in {"accepted", "revised"} for row in bundle.observations)
    assert sum(row.review.decision == "revised" for row in bundle.observations) == 1
    assert bundle.scientific_review_status == "not_performed"
    assert bundle.raw_source_content_included is False
    assert bundle.run.execution_models == ["openrouter/openai/gpt-5-mini"]
    serialized = (bundle.model_dump_json(indent=2) + "\n").encode("utf-8")
    assert sha256(serialized).hexdigest() == EXPECTED_BUNDLE_SHA256


def test_review_hash_rejects_candidate_substitution() -> None:
    """A review cannot be replayed against a different candidate-run file."""

    review = load_coding_review(REVIEW).model_copy(
        update={"candidate_run_sha256": "0" * 64}
    )
    with pytest.raises(ValueError, match="does not bind"):
        finalize_f1_bundle(
            candidate_path=CANDIDATES,
            review=review,
            bundle_id="qc-f1-framing-observations-v1",
        )


def test_review_universe_mismatch_has_a_native_typed_failure() -> None:
    """Consumers can distinguish this native invariant without parsing prose."""

    review = load_coding_review(REVIEW)
    foreign_decisions = [
        decision.model_copy(update={"candidate_id": f"foreign-candidate-{index}"})
        for index, decision in enumerate(review.decisions)
    ]
    foreign_review = review.model_copy(update={"decisions": foreign_decisions})

    with pytest.raises(
        DecisionUniverseMismatchError,
        match="review decisions must match the complete candidate run",
    ):
        finalize_f1_bundle(
            candidate_path=CANDIDATES,
            review=foreign_review,
            bundle_id="qc-f1-framing-observations-v1",
        )


def test_revision_requires_complete_final_coding() -> None:
    """A reviewer cannot partially override a candidate and leave mixed state."""

    with pytest.raises(ValidationError):
        CellReviewDecision.model_validate(
            {
                "candidate_id": "candidate-1",
                "decision": "revised",
                "rationale": "Needs revision.",
                "final_status": "present",
            }
        )
