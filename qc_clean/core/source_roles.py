"""Structural source-role projection for dialogue evidence.

Speaker labels and exact source offsets determine which turns are eligible as
primary evidence. This module does not infer participant meaning, relevance, or
codes; it narrows already selected semantic emphasis to an explicitly supplied
set of target speakers and keeps all other turns available as source context.
"""

from __future__ import annotations

import hashlib
from collections import Counter
from collections.abc import Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.pipeline.stages.ingest import _detect_speakers
from qc_clean.core.segmentation import segment_corpus
from qc_clean.schemas.domain import (
    AnalysisMemo,
    AnalyticClaim,
    ClaimAnchor,
    ClaimKind,
    CodeApplication,
    ProjectState,
    Provenance,
    Segment,
)


class SourceRoleProjectionAudit(BaseModel):
    """Accounting record for one target-speaker evidence projection."""

    model_config = ConfigDict(extra="forbid")

    source_application_count: int = Field(ge=0)
    retained_application_count: int = Field(ge=0)
    excluded_context_only_count: int = Field(ge=0)
    mixed_application_count: int = Field(ge=0)
    source_segment_count: int = Field(ge=0)
    projected_segment_count: int = Field(ge=0)
    projected_target_segment_count: int = Field(ge=0)
    projected_context_segment_count: int = Field(ge=0)
    retained_by_document: dict[str, int]
    excluded_application_ids: list[str]
    mixed_application_ids: list[str]

    @model_validator(mode="after")
    def validate_accounting(self) -> "SourceRoleProjectionAudit":
        if self.source_application_count != (
            self.retained_application_count + self.excluded_context_only_count
        ):
            raise ValueError("Source-role application accounting does not balance")
        if self.projected_segment_count != (
            self.projected_target_segment_count
            + self.projected_context_segment_count
        ):
            raise ValueError("Source-role segment accounting does not balance")
        if sum(self.retained_by_document.values()) != self.retained_application_count:
            raise ValueError("Source-role document accounting does not balance")
        if len(set(self.excluded_application_ids)) != len(
            self.excluded_application_ids
        ) or len(self.excluded_application_ids) != self.excluded_context_only_count:
            raise ValueError("Excluded source-role application IDs do not balance")
        if len(set(self.mixed_application_ids)) != len(
            self.mixed_application_ids
        ) or len(self.mixed_application_ids) != self.mixed_application_count:
            raise ValueError("Mixed source-role application IDs do not balance")
        if set(self.excluded_application_ids) & set(self.mixed_application_ids):
            raise ValueError("Excluded and mixed source-role applications overlap")
        if self.mixed_application_count > self.retained_application_count:
            raise ValueError("Mixed source-role applications exceed retained applications")
        return self


def project_target_speaker_evidence(
    state: ProjectState,
    *,
    target_speakers_by_document: Mapping[str, Sequence[str]],
) -> tuple[ProjectState, SourceRoleProjectionAudit]:
    """Return a copy whose primary applications are target-speaker evidence.

    The caller owns the explicit document-to-target-speaker policy. Every
    semantic emphasis span must resolve to exactly one structural speaker turn.
    Context-only applications are removed. Mixed applications retain only
    target-speaker emphasis and are re-anchored to that complete target turn.
    Application IDs remain stable so downstream semantic references can be
    validated and rebuilt rather than guessed.
    """

    projected = state.model_copy(deep=True)
    documents = {document.id: document for document in projected.corpus.documents}
    supplied_ids = set(target_speakers_by_document)
    document_ids = set(documents)
    if supplied_ids != document_ids:
        missing = sorted(document_ids - supplied_ids)
        extra = sorted(supplied_ids - document_ids)
        raise ValueError(
            "Target-speaker policy must cover every document exactly; "
            f"missing={missing}, extra={extra}"
        )

    normalized_targets: dict[str, frozenset[str]] = {}
    for document_id, document in documents.items():
        detected = _detect_speakers(document.content)
        if not detected:
            raise ValueError(f"No structural speaker labels detected for {document_id}")
        document.detected_speakers = detected
        targets = frozenset(target_speakers_by_document[document_id])
        if not targets:
            raise ValueError(f"No target speaker configured for {document_id}")
        unknown = sorted(targets - set(detected))
        if unknown:
            raise ValueError(
                f"Target speakers are not present in {document_id}: {unknown}"
            )
        normalized_targets[document_id] = targets

    source_segment_count = len(projected.segments)
    projected.segments = segment_corpus(projected.corpus.documents)
    segments_by_document: dict[str, list[Segment]] = {
        document_id: [] for document_id in document_ids
    }
    for segment in projected.segments:
        segments_by_document[segment.doc_id].append(segment)

    retained: list[CodeApplication] = []
    excluded_ids: list[str] = []
    mixed_ids: list[str] = []
    retained_by_document: Counter[str] = Counter()

    for application in projected.code_applications:
        if application.doc_id not in documents:
            raise ValueError(
                f"Application {application.id} references unknown document {application.doc_id}"
            )
        if application.start_char is None or application.end_char is None:
            raise ValueError(f"Application {application.id} lacks an exact source anchor")
        if not application.emphasis:
            raise ValueError(f"Application {application.id} lacks semantic emphasis")

        target_emphasis = []
        context_emphasis = []
        target_turns: dict[str, Segment] = {}
        for emphasis in application.emphasis:
            containing = [
                segment
                for segment in segments_by_document[application.doc_id]
                if segment.start_char <= emphasis.start_char
                and emphasis.end_char <= segment.end_char
            ]
            if len(containing) != 1:
                raise ValueError(
                    f"Emphasis in application {application.id} maps to "
                    f"{len(containing)} speaker turns"
                )
            turn = containing[0]
            if turn.speaker in normalized_targets[application.doc_id]:
                target_emphasis.append(emphasis)
                target_turns[turn.id] = turn
            else:
                context_emphasis.append(emphasis)

        if not target_emphasis:
            excluded_ids.append(application.id)
            continue
        if len(target_turns) != 1:
            raise ValueError(
                f"Application {application.id} targets {len(target_turns)} speaker turns"
            )

        target_turn = next(iter(target_turns.values()))
        if not (
            application.start_char <= target_turn.start_char
            and target_turn.end_char <= application.end_char
        ):
            raise ValueError(
                f"Target turn for application {application.id} falls outside its source unit"
            )
        if context_emphasis:
            mixed_ids.append(application.id)

        retained.append(
            application.model_copy(
                update={
                    "quote_text": target_turn.text,
                    "speaker": target_turn.speaker,
                    "start_char": target_turn.start_char,
                    "end_char": target_turn.end_char,
                    "quote_hash": hashlib.sha256(target_turn.text.encode()).hexdigest(),
                    "emphasis": target_emphasis,
                }
            )
        )
        retained_by_document[application.doc_id] += 1

    projected.code_applications = retained
    coded_intervals = {
        (application.doc_id, application.start_char, application.end_char)
        for application in retained
    }
    coded_segment_ids = {
        segment.id
        for segment in projected.segments
        if (segment.doc_id, segment.start_char, segment.end_char) in coded_intervals
    }
    projected.segments = [
        segment.model_copy(
            update={"decision": "coded" if segment.id in coded_segment_ids else None}
        )
        for segment in projected.segments
    ]

    target_segment_count = sum(
        segment.speaker in normalized_targets[segment.doc_id]
        for segment in projected.segments
    )
    audit = SourceRoleProjectionAudit(
        source_application_count=len(state.code_applications),
        retained_application_count=len(retained),
        excluded_context_only_count=len(excluded_ids),
        mixed_application_count=len(mixed_ids),
        source_segment_count=source_segment_count,
        projected_segment_count=len(projected.segments),
        projected_target_segment_count=target_segment_count,
        projected_context_segment_count=len(projected.segments) - target_segment_count,
        retained_by_document=dict(sorted(retained_by_document.items())),
        excluded_application_ids=excluded_ids,
        mixed_application_ids=mixed_ids,
    )
    return projected, audit


def rebuild_application_dependent_derivations(
    state: ProjectState,
    *,
    target_speakers_by_document: Mapping[str, Sequence[str]],
    audit: SourceRoleProjectionAudit,
) -> ProjectState:
    """Rebuild deterministic state derived from a source-role projection.

    This operates only after :func:`project_target_speaker_evidence`. It keeps
    semantic synthesis, relationships, and negative-case interpretations, but
    reconstructs their source anchors and corpus arithmetic from the corrected
    applications. The obsolete corpus-wide perspective object is removed;
    evidence-grounded per-document case profiles remain a separate package.
    """

    from qc_clean.core.claims import (
        claim_relationships_for_cross_interview,
        claims_for_code_applications,
        claims_for_codes,
        claims_for_cross_interview,
        claims_for_relationships,
        claims_for_synthesis,
    )
    from qc_clean.core.pipeline.stages.cross_interview import (
        _format_cross_results,
        analyze_cross_interview_patterns,
        observed_patterns_for_cross_interview,
    )

    rebuilt = state.model_copy(deep=True)
    applications_by_id = {
        application.id: application for application in rebuilt.code_applications
    }
    old_claims_by_origin = {
        (claim.source_stage, claim.origin_object_type, claim.origin_object_id): claim
        for claim in rebuilt.claims
    }

    # The legacy perspective stage summarized a multi-document corpus as one
    # speaker. Per-document CaseProfilePackage is now the case authority.
    rebuilt.perspective_analysis = None
    cross_results = analyze_cross_interview_patterns(rebuilt)
    fresh_claims = [
        *claims_for_codes(rebuilt, "thematic_coding"),
        *claims_for_code_applications(rebuilt, "thematic_coding"),
        *claims_for_relationships(rebuilt, "relationship"),
        *claims_for_synthesis(rebuilt, "synthesis"),
        *claims_for_cross_interview(rebuilt, cross_results, "cross_interview"),
    ]
    fresh_claims = [
        _preserve_claim_identity(claim, old_claims_by_origin)
        for claim in fresh_claims
    ]
    code_claim_ids = {
        claim.scope.code_ids[0]: claim.id
        for claim in fresh_claims
        if claim.claim_kind == ClaimKind.CODE and len(claim.scope.code_ids) == 1
    }
    negative_claims = [
        _reanchor_negative_case_claim(
            claim,
            rebuilt,
            target_speakers_by_document,
            code_claim_ids,
        )
        for claim in state.claims
        if claim.claim_kind == ClaimKind.NEGATIVE_CASE
    ]
    rebuilt.claims = [*fresh_claims, *negative_claims]

    rebuilt.observed_patterns = observed_patterns_for_cross_interview(
        rebuilt, cross_results, "cross_interview"
    )
    rebuilt.claim_relationships = claim_relationships_for_cross_interview(
        rebuilt, "cross_interview"
    )
    rebuilt.memos = [
        memo
        for memo in rebuilt.memos
        if memo.title not in {
            "Perspective Analysis Memo",
            "Cross-Interview Pattern Analysis",
        }
    ]
    rebuilt.memos.append(
        AnalysisMemo(
            memo_type="cross_case",
            title="Cross-Interview Pattern Analysis",
            content=_format_cross_results(cross_results),
            code_refs=list(cross_results.shared_codes),
            doc_refs=[document.id for document in rebuilt.corpus.documents],
            created_by=Provenance.SYSTEM,
        )
    )

    config_extra = dict(rebuilt.config.extra)
    config_extra["source_role_projection"] = audit.model_dump(mode="json")
    rebuilt.config = rebuilt.config.model_copy(update={"extra": config_extra})
    rebuilt.data_warnings = [
        warning
        for warning in rebuilt.data_warnings
        if not warning.startswith("Source-role projection:")
    ]
    rebuilt.data_warnings.append(
        "Source-role projection: interviewer turns are retained as context but "
        f"excluded from primary evidence; {audit.excluded_context_only_count} "
        "context-only applications were removed."
    )

    referenced_application_ids = {
        application_id
        for claim in rebuilt.claims
        for application_id in claim.scope.application_ids
    } | {
        anchor.code_application_id
        for claim in rebuilt.claims
        for anchor in [*claim.supporting_anchors, *claim.contrary_anchors]
        if anchor.code_application_id is not None
    }
    unknown_references = sorted(referenced_application_ids - set(applications_by_id))
    if unknown_references:
        raise ValueError(
            "Rebuilt claim ledger retains unknown applications: "
            + ", ".join(unknown_references)
        )
    return rebuilt


def _preserve_claim_identity(
    claim: AnalyticClaim,
    old_claims_by_origin: Mapping[tuple[str, str, str], AnalyticClaim],
) -> AnalyticClaim:
    old = old_claims_by_origin.get(
        (claim.source_stage, claim.origin_object_type, claim.origin_object_id)
    )
    if old is None:
        return claim
    return claim.model_copy(
        update={
            "id": old.id,
            "adjudication_status": old.adjudication_status,
            "revision_history": old.revision_history,
            "created_at": old.created_at,
        }
    )


def _reanchor_negative_case_claim(
    claim: AnalyticClaim,
    state: ProjectState,
    target_speakers_by_document: Mapping[str, Sequence[str]],
    code_claim_ids: Mapping[str, str],
) -> AnalyticClaim:
    anchors = [
        _reanchor_negative_case_anchor(
            anchor,
            state,
            frozenset(target_speakers_by_document[anchor.doc_id]),
        )
        for anchor in claim.contrary_anchors
    ]
    target_claim_ids = [
        code_claim_ids[code_id]
        for code_id in claim.scope.code_ids
        if code_id in code_claim_ids
    ]
    return claim.model_copy(
        update={
            "scope": claim.scope.model_copy(update={"claim_ids": target_claim_ids}),
            "contrary_anchors": anchors,
        }
    )


def _reanchor_negative_case_anchor(
    anchor: ClaimAnchor,
    state: ProjectState,
    target_speakers: frozenset[str],
) -> ClaimAnchor:
    if anchor.start_char is None or anchor.end_char is None:
        raise ValueError("Negative-case anchor lacks an exact source interval")
    candidates = [
        segment
        for segment in state.segments
        if segment.doc_id == anchor.doc_id
        and segment.speaker in target_speakers
        and anchor.start_char <= segment.start_char
        and segment.end_char <= anchor.end_char
    ]
    if len(candidates) != 1:
        raise ValueError(
            f"Negative-case anchor in {anchor.doc_id} contains "
            f"{len(candidates)} configured target turns"
        )
    target = candidates[0]
    return anchor.model_copy(
        update={
            "start_char": target.start_char,
            "end_char": target.end_char,
            "quote_text": target.text,
            "quote_hash": hashlib.sha256(target.text.encode()).hexdigest(),
            "segment_id": target.id,
            "code_application_id": None,
        }
    )
