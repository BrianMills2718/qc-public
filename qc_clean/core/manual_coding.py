"""Human-authored coding decisions with exact source-span custody.

This layer deliberately does not reuse ``CodeApplication``: model applications
and researcher decisions are separate evidence streams for later calibration.
"""

from qc_clean.core.grounding import quote_hash
from qc_clean.schemas.domain import (
    HumanCodingDecision,
    HumanCodingDecisionRequest,
    ManualCodingDisposition,
    ProjectState,
)


def record_manual_coding(
    state: ProjectState, request: HumanCodingDecisionRequest
) -> HumanCodingDecision:
    """Validate and append one exact human coding decision.

    The service derives quote text and its hash from the authoritative document;
    callers cannot submit a mutable evidence copy.  Non-applied dispositions
    represent a complete pre-existing segment, while applied decisions may use
    arbitrary, overlapping, and nested spans.
    """
    if request.codebook_version != state.codebook.version:
        raise ValueError(
            "Manual coding request targets codebook version "
            f"{request.codebook_version}, but active version is {state.codebook.version}"
        )
    document = state.corpus.get_document(request.doc_id)
    if document is None:
        raise ValueError(f"Manual coding document not found: {request.doc_id}")
    if request.end_char > len(document.content):
        raise ValueError(
            f"Manual coding span [{request.start_char}, {request.end_char}) exceeds "
            f"document length {len(document.content)}"
        )
    if request.start_char >= request.end_char:
        raise ValueError("Manual coding span must have a positive length")

    if request.disposition == ManualCodingDisposition.APPLIED:
        if len(set(request.code_ids)) != len(request.code_ids):
            raise ValueError("Manual coding code IDs must not repeat")
        active_code_ids = {code.id for code in state.codebook.codes}
        missing = sorted(set(request.code_ids) - active_code_ids)
        if missing:
            raise ValueError(f"Manual coding references inactive code IDs: {', '.join(missing)}")
        selected = set(request.code_ids)
        conflicts = [
            group.name
            for group in state.codebook.mutually_exclusive_groups
            if len(selected.intersection(group.code_ids)) > 1
        ]
        if conflicts:
            raise ValueError(
                "Manual coding selects mutually exclusive codes in group(s): "
                + ", ".join(conflicts)
            )
    else:
        segment = next((item for item in state.segments if item.id == request.segment_id), None)
        if segment is None:
            raise ValueError(f"Manual coding segment not found: {request.segment_id}")
        if (
            segment.doc_id != request.doc_id
            or segment.start_char != request.start_char
            or segment.end_char != request.end_char
        ):
            raise ValueError(
                "Non-applied manual coding must exactly match its selected segment's document and offsets"
            )

    decision = HumanCodingDecision(
        doc_id=request.doc_id,
        start_char=request.start_char,
        end_char=request.end_char,
        quote_text=document.content[request.start_char:request.end_char],
        quote_hash=quote_hash(document.content, request.start_char, request.end_char),
        code_ids=list(request.code_ids),
        disposition=request.disposition,
        actor=request.actor,
        rationale=request.rationale,
        codebook_version=request.codebook_version,
        segment_id=request.segment_id,
    )
    state.human_coding_decisions.append(decision)
    return decision
