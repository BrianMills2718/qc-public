"""Frozen project-local blind fidelity and assisted correction-burden runs."""

from datetime import datetime

from qc_clean.core.bench import score_application_anchors
from qc_clean.core.codebook_policy import codebook_sha256
from qc_clean.core.manual_coding import record_manual_coding
from qc_clean.core.thematic_coverage import source_corpus_sha256
from qc_clean.schemas.domain import (
    AssistedCalibrationReview,
    AssistedCalibrationReviewRequest,
    CalibrationRun,
    CalibrationRunRequest,
    CodeApplication,
    HumanCodingDecisionRequest,
    ManualCodingDisposition,
    ProjectState,
)
from qc_clean.core.d3_gold import ApplicationGoldAnchor


def freeze_calibration_run(state: ProjectState, request: CalibrationRunRequest) -> CalibrationRun:
    """Freeze selected units and attached model output before blind coding starts."""
    selected = _selected_segments(state, request.segment_ids)
    if any(_decision_intersects_segment_ids(state, decision, set(request.segment_ids))
           for decision in state.human_coding_decisions):
        raise ValueError("Calibration sample already has human decisions; it cannot become blind")
    _validate_model_applications(state, request.model_applications, selected)
    run = CalibrationRun(
        name=request.name,
        segment_ids=list(request.segment_ids),
        corpus_sha256=source_corpus_sha256(state.corpus.documents),
        codebook_sha256=codebook_sha256(state.codebook),
        codebook_version=state.codebook.version,
        model_name=request.model_name,
        model_applications=[app.model_copy(deep=True) for app in request.model_applications],
    )
    state.calibration_runs.append(run)
    return run


def record_blind_decision(
    state: ProjectState, run_id: str, request: HumanCodingDecisionRequest
):
    """Record a human decision only within the frozen sample, without model output."""
    run = _require_current_run(state, run_id)
    if run.assisted_opened_at is not None:
        raise ValueError("Blind coding is closed after assisted review opens")
    selected = _selected_segments(state, run.segment_ids)
    if not _request_within_selected_segment(request, selected):
        raise ValueError("Blind decision must be contained by one selected calibration segment")
    decision = record_manual_coding(state, request)
    run.blind_decision_ids.append(decision.id)
    return decision


def record_assisted_review(
    state: ProjectState, run_id: str, request: AssistedCalibrationReviewRequest
) -> AssistedCalibrationReview:
    """Record one correction-burden action against immutable frozen model output."""
    run = _require_current_run(state, run_id)
    if run.assisted_opened_at is None:
        raise ValueError("Open assisted review before recording correction-burden actions")
    if request.model_application_id not in {app.id for app in run.model_applications}:
        raise ValueError("Assisted review target is not a frozen model application")
    if request.model_application_id in {item.model_application_id for item in run.assisted_reviews}:
        raise ValueError("A frozen model application may receive only one assisted review action")
    if request.replacement_decision_id and request.replacement_decision_id not in {
        item.id for item in state.human_coding_decisions
    }:
        raise ValueError("Assisted edit replacement decision was not found")
    review = AssistedCalibrationReview(**request.model_dump(mode="json"))
    run.assisted_reviews.append(review)
    return review


def open_assisted_review(state: ProjectState, run_id: str) -> CalibrationRun:
    """Irreversibly reveal frozen model output after at least one blind decision."""
    run = _require_current_run(state, run_id)
    _require_current_identity(state, run)
    if not run.blind_decision_ids:
        raise ValueError("Record at least one blind decision before opening assisted review")
    if run.assisted_opened_at is None:
        run.assisted_opened_at = datetime.now().isoformat()
    return run


def calibration_readout(state: ProjectState, run_id: str) -> dict:
    """Return separate blind-fidelity and assisted-review readouts from saved state."""
    run = _require_current_run(state, run_id)
    _require_current_identity(state, run)
    decisions = {item.id: item for item in state.human_coding_decisions}
    blind = [decisions[item_id] for item_id in run.blind_decision_ids]
    human_anchors = _anchors_from_decisions(blind)
    model_anchors = _anchors_from_applications(run.model_applications)
    assisted = run.assisted_reviews
    counts = {action: sum(item.action.value == action for item in assisted)
              for action in ("accept", "reject", "edit")}
    reviewed_count = len(assisted)
    return {
        "run": run.model_dump(mode="json"),
        "blind_fidelity": {
            "status": "scored" if blind else "not_available",
            "human_decision_count": len(blind),
            "human_application_count": len(human_anchors),
            "model_application_count": len(model_anchors),
            "metrics": score_application_anchors(human_anchors, model_anchors) if blind else None,
            "caution": "Blind fidelity is project-local and not population-level human parity.",
        },
        "assisted_review": {
            "status": "reported" if assisted else "not_available",
            "reviewed_model_application_count": reviewed_count,
            "frozen_model_application_count": len(run.model_applications),
            "accept_count": counts["accept"], "reject_count": counts["reject"],
            "edit_count": counts["edit"],
            "pending_count": len(run.model_applications) - reviewed_count,
            "caution": "Assisted actions measure correction burden, not independent agreement.",
        },
    }


def get_calibration_run(state: ProjectState, run_id: str) -> CalibrationRun:
    """Return one frozen calibration run without implying it is safe to disclose."""
    return _require_current_run(state, run_id)


def _require_current_run(state: ProjectState, run_id: str) -> CalibrationRun:
    run = next((item for item in state.calibration_runs if item.id == run_id), None)
    if run is None:
        raise ValueError(f"Calibration run not found: {run_id}")
    return run


def _require_current_identity(state: ProjectState, run: CalibrationRun) -> None:
    if source_corpus_sha256(state.corpus.documents) != run.corpus_sha256:
        raise ValueError("Calibration corpus changed after freeze")
    if codebook_sha256(state.codebook) != run.codebook_sha256 or state.codebook.version != run.codebook_version:
        raise ValueError("Calibration codebook changed after freeze")


def _selected_segments(state: ProjectState, segment_ids: list[str]):
    selected = [segment for segment in state.segments if segment.id in set(segment_ids)]
    if len(selected) != len(set(segment_ids)):
        raise ValueError("Calibration sample references unknown segment IDs")
    return selected


def _validate_model_applications(state: ProjectState, applications: list[CodeApplication], segments) -> None:
    active_codes = {code.id for code in state.codebook.codes}
    for app in applications:
        if app.code_id not in active_codes:
            raise ValueError(f"Frozen model output references inactive code: {app.code_id}")
        if app.start_char is None or app.end_char is None:
            raise ValueError("Frozen model output requires exact source offsets")
        document = state.corpus.get_document(app.doc_id)
        if document is None or app.end_char > len(document.content) or app.start_char < 0 or app.start_char >= app.end_char:
            raise ValueError("Frozen model output has invalid source offsets")
        if not any(app.doc_id == segment.doc_id and app.start_char >= segment.start_char and app.end_char <= segment.end_char for segment in segments):
            raise ValueError("Frozen model output must be contained by a selected calibration segment")


def _request_within_selected_segment(request, segments) -> bool:
    return any(request.doc_id == segment.doc_id and request.start_char >= segment.start_char and request.end_char <= segment.end_char for segment in segments)


def _decision_intersects_segment_ids(state, decision, segment_ids: set[str]) -> bool:
    return any(segment.id in segment_ids and decision.doc_id == segment.doc_id and decision.start_char < segment.end_char and decision.end_char > segment.start_char for segment in state.segments)


def _anchors_from_decisions(decisions) -> list[ApplicationGoldAnchor]:
    return [ApplicationGoldAnchor(code_id=code_id, doc_id=item.doc_id, start_char=item.start_char, end_char=item.end_char)
            for item in decisions if item.disposition == ManualCodingDisposition.APPLIED for code_id in item.code_ids]


def _anchors_from_applications(applications) -> list[ApplicationGoldAnchor]:
    return [ApplicationGoldAnchor(code_id=item.code_id, doc_id=item.doc_id, start_char=item.start_char, end_char=item.end_char)
            for item in applications]
