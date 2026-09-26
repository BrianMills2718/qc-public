"""Project-local blind/assisted calibration contracts."""

import pytest

from qc_clean.core.calibration import (
    calibration_readout,
    freeze_calibration_run,
    open_assisted_review,
    record_assisted_review,
    record_blind_decision,
)
from qc_clean.schemas.domain import (
    AssistedCalibrationReviewRequest,
    CalibrationRunRequest,
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    HumanCodingDecisionRequest,
    ProjectState,
    Segment,
)


@pytest.fixture
def state():
    return ProjectState(
        corpus=Corpus(documents=[Document(id="d1", name="i.txt", content="Trust improved after the meeting.")]),
        codebook=Codebook(version=2, codes=[Code(id="trust", name="Trust")]),
        segments=[Segment(id="s1", doc_id="d1", start_char=0, end_char=33, text="Trust improved after the meeting.")],
    )


def _freeze(state):
    return freeze_calibration_run(
        state,
        CalibrationRunRequest(
            name="first blind packet", segment_ids=["s1"], model_name="fixture/model",
            model_applications=[CodeApplication(id="model-1", code_id="trust", doc_id="d1", quote_text="Trust", start_char=0, end_char=5)],
        ),
    )


def test_frozen_run_keeps_blind_fidelity_and_assisted_burden_separate(state):
    run = _freeze(state)
    blind = record_blind_decision(
        state, run.id,
        HumanCodingDecisionRequest(doc_id="d1", start_char=0, end_char=5, code_ids=["trust"], disposition="applied", actor="human-1", codebook_version=2),
    )
    open_assisted_review(state, run.id)
    review = record_assisted_review(
        state, run.id,
        AssistedCalibrationReviewRequest(model_application_id="model-1", action="accept", actor="human-1"),
    )
    readout = calibration_readout(state, run.id)

    assert blind.id in run.blind_decision_ids
    assert review.action.value == "accept"
    assert readout["blind_fidelity"]["metrics"]["exact"]["f1"] == 1.0
    assert readout["assisted_review"]["accept_count"] == 1
    assert "not independent agreement" in readout["assisted_review"]["caution"]


def test_blind_sample_and_identity_drift_fail_closed(state):
    run = _freeze(state)
    record_blind_decision(
        state, run.id,
        HumanCodingDecisionRequest(doc_id="d1", start_char=0, end_char=5, code_ids=["trust"], disposition="applied", actor="human-1", codebook_version=2),
    )
    with pytest.raises(ValueError, match="already has human decisions"):
        freeze_calibration_run(
            state,
            CalibrationRunRequest(name="second", segment_ids=["s1"], model_name="fixture/model"),
        )

    state.corpus.documents[0].content = "Changed source."
    with pytest.raises(ValueError, match="corpus changed"):
        calibration_readout(state, run.id)


def test_assisted_review_rejects_unknown_or_duplicate_targets(state):
    run = _freeze(state)
    record_blind_decision(
        state, run.id,
        HumanCodingDecisionRequest(doc_id="d1", start_char=0, end_char=5, code_ids=["trust"], disposition="applied", actor="human-1", codebook_version=2),
    )
    open_assisted_review(state, run.id)
    with pytest.raises(ValueError, match="not a frozen"):
        record_assisted_review(
            state, run.id,
            AssistedCalibrationReviewRequest(model_application_id="missing", action="reject", actor="human-1"),
        )


def test_assisted_transition_requires_blind_work_and_closes_blind_mode(state):
    run = _freeze(state)
    with pytest.raises(ValueError, match="at least one blind"):
        open_assisted_review(state, run.id)
    record_blind_decision(
        state, run.id,
        HumanCodingDecisionRequest(doc_id="d1", start_char=0, end_char=5, code_ids=["trust"], disposition="applied", actor="human-1", codebook_version=2),
    )
    open_assisted_review(state, run.id)
    with pytest.raises(ValueError, match="Blind coding is closed"):
        record_blind_decision(
            state, run.id,
            HumanCodingDecisionRequest(doc_id="d1", start_char=6, end_char=14, code_ids=["trust"], disposition="applied", actor="human-1", codebook_version=2),
        )
    record_assisted_review(
        state, run.id,
        AssistedCalibrationReviewRequest(model_application_id="model-1", action="reject", actor="human-1"),
    )
    with pytest.raises(ValueError, match="only one"):
        record_assisted_review(
            state, run.id,
            AssistedCalibrationReviewRequest(model_application_id="model-1", action="accept", actor="human-1"),
        )
