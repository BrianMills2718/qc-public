"""Evidence-steppable quality audits for fixed-corpus candidate theories."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.candidate_grounded_theory import CandidateGroundedTheoryPackage
from qc_clean.core.proposition_evidence_audit import (
    EvidenceCandidate,
    _passage_id,
    _validate_source_span,
)
from qc_clean.schemas.domain import CodeApplication, ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


TheoryEvidenceDisposition = Literal[
    "supporting", "qualifying", "contradictory", "unrelated"
]
# Owned by qc_clean/schemas/grounded_theory.py so ProjectState can reach them
# without importing qc_clean/core. Re-exported here for existing callers.
from qc_clean.schemas.grounded_theory import (  # noqa: E402
    TheoryFitStatus,
    TheoryRevisionAction,
    TheoryWorkabilityStatus,
)


def _canonical_digest(payload: object) -> str:
    return hashlib.sha256(
        json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()


class TheoryPropositionCandidateSet(_StrictModel):
    proposition_id: str
    statement: str
    category_names: list[str] = Field(min_length=1)
    candidate_code_ids: list[str] = Field(min_length=1)
    selected_passage_ids: list[str]
    passages: list[EvidenceCandidate] = Field(min_length=1)
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class TheoryChallengeDisposition(_StrictModel):
    passage_id: str
    disposition: Literal["qualifying", "contradictory"]


class TheoryQualityAuditProposal(_StrictModel):
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_complete: Literal[True]
    supporting_passage_ids: list[str] = Field(min_length=1)
    challenging_evidence: list[TheoryChallengeDisposition] = Field(default_factory=list)
    fit_status: TheoryFitStatus
    fit_rationale: str = Field(min_length=1, max_length=800)
    stated_condition: str | None = Field(default=None, max_length=500)
    stated_process_or_response: str | None = Field(default=None, max_length=500)
    stated_consequence: str | None = Field(default=None, max_length=500)
    workability_status: TheoryWorkabilityStatus
    variation_summary: str = Field(min_length=1, max_length=900)
    revision_action: TheoryRevisionAction
    revision_rationale: str = Field(min_length=1, max_length=800)

    @model_validator(mode="after")
    def validate_reference_uniqueness(self) -> "TheoryQualityAuditProposal":
        if len(self.supporting_passage_ids) != len(set(self.supporting_passage_ids)):
            raise ValueError("Theory audit contains duplicate supporting passage IDs")
        challenges: dict[str, str] = {}
        for item in self.challenging_evidence:
            prior = challenges.get(item.passage_id)
            if prior is not None and prior != item.disposition:
                raise ValueError(
                    "A theory-audit passage cannot be both qualifying and contradictory"
                )
            challenges[item.passage_id] = item.disposition
        if self.workability_status == "complete_explanatory_proposition" and not all(
            (
                self.stated_condition,
                self.stated_process_or_response,
                self.stated_consequence,
            )
        ):
            raise ValueError(
                "A complete explanatory proposition requires condition, process/response, and consequence"
            )
        return self


class TheoryRevisionRun(_StrictModel):
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)


class TheoryRevisionProposal(_StrictModel):
    proposition_id: str = Field(min_length=1)
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    revision_action: TheoryRevisionAction
    original_statement: str = Field(min_length=1, max_length=900)
    revised_statement: str = Field(min_length=1, max_length=900)
    change_summary: str = Field(min_length=1, max_length=700)
    retained_logic: str = Field(min_length=1, max_length=700)
    added_scope_conditions: list[str] = Field(default_factory=list, max_length=6)
    supporting_passage_ids: list[str] = Field(min_length=1)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)
    run: TheoryRevisionRun

    @model_validator(mode="after")
    def validate_reference_uniqueness(self) -> "TheoryRevisionProposal":
        for field_name in (
            "supporting_passage_ids",
            "qualifying_passage_ids",
            "contradictory_passage_ids",
        ):
            values = getattr(self, field_name)
            if len(values) != len(set(values)):
                raise ValueError(f"Theory revision contains duplicate {field_name}")
        return self


class TheoryPropositionAudit(_StrictModel):
    proposition_id: str
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    supporting_passage_ids: list[str] = Field(min_length=1)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)
    fit_status: TheoryFitStatus
    fit_rationale: str
    stated_condition: str | None = None
    stated_process_or_response: str | None = None
    stated_consequence: str | None = None
    workability_status: TheoryWorkabilityStatus
    variation_summary: str
    revision_action: TheoryRevisionAction
    revision_rationale: str
    proposed_revision: TheoryRevisionProposal | None = None

    @model_validator(mode="after")
    def validate_workability_fields(self) -> "TheoryPropositionAudit":
        if self.workability_status == "complete_explanatory_proposition" and not all(
            (
                self.stated_condition,
                self.stated_process_or_response,
                self.stated_consequence,
            )
        ):
            raise ValueError(
                "A complete explanatory proposition requires condition, process/response, and consequence"
            )
        return self


class TheoryQualityAuditPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_candidate_theory_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    reasoning_effort: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    proposition_audits: list[TheoryPropositionAudit] = Field(min_length=1)

    @model_validator(mode="after")
    def all_propositions_are_unique(self) -> "TheoryQualityAuditPackage":
        ids = [item.proposition_id for item in self.proposition_audits]
        if len(ids) != len(set(ids)):
            raise ValueError("Theory-quality audit contains duplicate proposition IDs")
        return self


class TheoryEvidenceDispositionRead(_StrictModel):
    disposition: TheoryEvidenceDisposition
    passages: list[EvidenceCandidate]
    passage_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class TheoryPropositionAuditRead(_StrictModel):
    proposition_id: str
    candidate_passage_count: int = Field(ge=1)
    candidate_document_count: int = Field(ge=1)
    candidate_code_count: int = Field(ge=1)
    category_names: list[str]
    selected_supporting_exemplars: list[EvidenceCandidate]
    dispositions: list[TheoryEvidenceDispositionRead]
    fit_status: TheoryFitStatus
    fit_rationale: str
    stated_condition: str | None
    stated_process_or_response: str | None
    stated_consequence: str | None
    workability_status: TheoryWorkabilityStatus
    variation_summary: str
    revision_action: TheoryRevisionAction
    revision_rationale: str
    proposed_revision: "TheoryRevisionProposalRead | None" = None


class TheoryRevisionProposalRead(_StrictModel):
    proposition_id: str
    revision_action: TheoryRevisionAction
    original_statement: str
    revised_statement: str
    change_summary: str
    retained_logic: str
    added_scope_conditions: list[str]
    supporting_evidence: list[EvidenceCandidate]
    qualifying_evidence: list[EvidenceCandidate]
    contradictory_evidence: list[EvidenceCandidate]
    run: TheoryRevisionRun


class TheoryQualityAuditRead(_StrictModel):
    schema_version: Literal[1] = 1
    model_name: str
    reasoning_effort: str
    trace_id: str
    propositions: list[TheoryPropositionAuditRead]


def project_theory_proposition_candidate_set(
    state: ProjectState,
    package: CandidateGroundedTheoryPackage,
    proposition_index: int,
) -> TheoryPropositionCandidateSet:
    """Derive all code passages for the proposition's declared categories."""
    proposal = package.proposal
    proposition = proposal.propositions[proposition_index]
    category_names = [proposal.categories[index - 1].name for index in proposition.category_indices]
    selected_ids = {
        application_id
        for index in proposition.category_indices
        for application_id in proposal.categories[index - 1].evidence_application_ids
    }
    applications = {item.id: item for item in state.code_applications}
    missing_selected_ids = sorted(selected_ids - set(applications))
    if missing_selected_ids:
        raise ValueError(
            "Theory proposition references missing category evidence: "
            f"{missing_selected_ids}"
        )
    codes = {item.id for item in state.codebook.codes if not item.deprecated}
    category_code_ids = {
        applications[application_id].code_id for application_id in selected_ids
    }
    if len(category_code_ids) == 0:
        raise ValueError("Theory proposition has no resolvable category evidence codes")
    missing_code_ids = sorted(category_code_ids - codes)
    if missing_code_ids:
        raise ValueError(
            f"Theory proposition references missing or deprecated codes: {missing_code_ids}"
        )
    documents = {item.id: item for item in state.corpus.documents}
    grouped: dict[str, list[CodeApplication]] = defaultdict(list)
    for application in state.code_applications:
        if application.code_id in category_code_ids:
            grouped[_passage_id(application)].append(application)
    passages: list[EvidenceCandidate] = []
    selected_passage_ids: list[str] = []
    for passage_id in sorted(grouped):
        rows = sorted(grouped[passage_id], key=lambda item: item.id)
        first = rows[0]
        document = documents.get(first.doc_id)
        if document is None:
            raise ValueError(f"Theory candidate references unknown document {first.doc_id!r}")
        _validate_source_span(
            document_text=document.content,
            start_char=first.start_char,
            end_char=first.end_char,
            quote_text=first.quote_text,
            quote_hash=first.quote_hash,
            source_id=first.id,
        )
        if any(
            (item.start_char, item.end_char, item.quote_text, item.quote_hash)
            != (first.start_char, first.end_char, first.quote_text, first.quote_hash)
            for item in rows[1:]
        ):
            raise ValueError(f"Theory candidate passage identity collision for {passage_id!r}")
        candidate = EvidenceCandidate(
            passage_id=passage_id,
            document_id=first.doc_id,
            document_name=document.name,
            speaker=first.speaker,
            start_char=first.start_char,
            end_char=first.end_char,
            quote_text=first.quote_text,
            quote_hash=first.quote_hash,
            source_kind="coded_evidence",
            application_ids=[item.id for item in rows],
            code_ids=sorted({item.code_id for item in rows}),
            emphasis=[],
        )
        passages.append(candidate)
        if selected_ids.intersection(candidate.application_ids):
            selected_passage_ids.append(passage_id)
    digest = _canonical_digest(
        [
            {
                "passage_id": item.passage_id,
                "application_ids": item.application_ids,
                "code_ids": item.code_ids,
                "quote_hash": item.quote_hash,
            }
            for item in passages
        ]
    )
    return TheoryPropositionCandidateSet(
        proposition_id=f"theory-proposition-{proposition_index + 1:02d}",
        statement=proposition.statement,
        category_names=category_names,
        candidate_code_ids=sorted(category_code_ids),
        selected_passage_ids=selected_passage_ids,
        passages=passages,
        candidate_set_sha256=digest,
    )


def validate_theory_quality_audit_proposal(
    candidate_set: TheoryPropositionCandidateSet,
    proposal: TheoryQualityAuditProposal,
) -> TheoryPropositionAudit:
    if proposal.candidate_set_sha256 != candidate_set.candidate_set_sha256:
        raise ValueError("Theory-quality audit candidate-set digest does not match source")
    available = {item.passage_id for item in candidate_set.passages}
    references = {
        *proposal.supporting_passage_ids,
        *(item.passage_id for item in proposal.challenging_evidence),
    }
    unknown = sorted(references - available)
    if unknown:
        raise ValueError(f"Theory-quality audit references unknown passages: {unknown}")
    challenges: dict[str, str] = {}
    for item in proposal.challenging_evidence:
        prior = challenges.get(item.passage_id)
        if prior is not None and prior != item.disposition:
            raise ValueError(
                f"Theory-quality audit gives conflicting dispositions for {item.passage_id}"
            )
        challenges[item.passage_id] = item.disposition
    return TheoryPropositionAudit(
        proposition_id=candidate_set.proposition_id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        supporting_passage_ids=proposal.supporting_passage_ids,
        qualifying_passage_ids=[
            passage_id
            for passage_id, disposition in challenges.items()
            if disposition == "qualifying"
        ],
        contradictory_passage_ids=[
            passage_id
            for passage_id, disposition in challenges.items()
            if disposition == "contradictory"
        ],
        fit_status=proposal.fit_status,
        fit_rationale=proposal.fit_rationale,
        stated_condition=proposal.stated_condition,
        stated_process_or_response=proposal.stated_process_or_response,
        stated_consequence=proposal.stated_consequence,
        workability_status=proposal.workability_status,
        variation_summary=proposal.variation_summary,
        revision_action=proposal.revision_action,
        revision_rationale=proposal.revision_rationale,
    )


def validate_theory_revision_proposal(
    candidate_set: TheoryPropositionCandidateSet,
    audit: TheoryPropositionAudit,
    proposal: TheoryRevisionProposal,
) -> TheoryRevisionProposal:
    """Validate one semantic revision against the accepted audit boundary."""
    if proposal.proposition_id != candidate_set.proposition_id:
        raise ValueError("Theory revision proposition identity does not match source")
    if proposal.candidate_set_sha256 != candidate_set.candidate_set_sha256:
        raise ValueError("Theory revision candidate-set digest does not match source")
    if proposal.revision_action != audit.revision_action:
        raise ValueError("Theory revision action does not match the accepted audit")
    if proposal.original_statement != candidate_set.statement:
        raise ValueError("Theory revision original statement does not match source")
    if (
        proposal.revision_action in {"narrow", "split", "replace"}
        and proposal.revised_statement == proposal.original_statement
    ):
        raise ValueError("A substantive theory revision must change the proposition")
    permitted = {
        "supporting_passage_ids": set(audit.supporting_passage_ids),
        "qualifying_passage_ids": set(audit.qualifying_passage_ids),
        "contradictory_passage_ids": set(audit.contradictory_passage_ids),
    }
    for field_name, available in permitted.items():
        unknown = sorted(set(getattr(proposal, field_name)) - available)
        if unknown:
            raise ValueError(
                f"Theory revision cites {field_name} outside the accepted audit: {unknown}"
            )
    if (
        proposal.revision_action == "narrow"
        and audit.qualifying_passage_ids
        and not proposal.qualifying_passage_ids
    ):
        raise ValueError("A narrowing revision must cite accepted qualifying evidence")
    return proposal


def project_theory_quality_audit(
    state: ProjectState,
    candidate_theory: CandidateGroundedTheoryPackage,
    package: TheoryQualityAuditPackage,
    *,
    source_state_sha256: str,
    source_candidate_theory_sha256: str,
) -> TheoryQualityAuditRead:
    if package.source_state_sha256 != source_state_sha256:
        raise ValueError("Theory-quality audit state custody drifted")
    if package.source_candidate_theory_sha256 != source_candidate_theory_sha256:
        raise ValueError("Theory-quality audit candidate-theory custody drifted")
    expected_ids = [
        f"theory-proposition-{index:02d}"
        for index in range(1, len(candidate_theory.proposal.propositions) + 1)
    ]
    audit_by_id = {item.proposition_id: item for item in package.proposition_audits}
    if sorted(audit_by_id) != expected_ids:
        raise ValueError("Theory-quality audit must terminally review every theory proposition")
    rows: list[TheoryPropositionAuditRead] = []
    for index, proposition_id in enumerate(expected_ids):
        candidate_set = project_theory_proposition_candidate_set(state, candidate_theory, index)
        audit = audit_by_id[proposition_id]
        if audit.candidate_set_sha256 != candidate_set.candidate_set_sha256:
            raise ValueError(f"Theory-quality candidate universe drifted for {proposition_id}")
        passages = {item.passage_id: item for item in candidate_set.passages}
        ids_by_disposition = {
            "supporting": audit.supporting_passage_ids,
            "qualifying": audit.qualifying_passage_ids,
            "contradictory": audit.contradictory_passage_ids,
        }
        mentioned = {item for values in ids_by_disposition.values() for item in values}
        ids_by_disposition["unrelated"] = sorted(set(passages) - mentioned)
        dispositions = [
            TheoryEvidenceDispositionRead(
                disposition=disposition,
                passages=[passages[passage_id] for passage_id in ids_by_disposition[disposition]],
                passage_count=len(ids_by_disposition[disposition]),
                document_count=len(
                    {passages[passage_id].document_id for passage_id in ids_by_disposition[disposition]}
                ),
            )
            for disposition in ("supporting", "qualifying", "contradictory", "unrelated")
        ]
        selected = [
            passage_id
            for passage_id in candidate_set.selected_passage_ids
            if passage_id in audit.supporting_passage_ids
        ]
        selected = selected or audit.supporting_passage_ids
        revision = None
        if audit.proposed_revision is not None:
            proposal = validate_theory_revision_proposal(candidate_set, audit, audit.proposed_revision)
            revision = TheoryRevisionProposalRead(
                proposition_id=proposal.proposition_id,
                revision_action=proposal.revision_action,
                original_statement=proposal.original_statement,
                revised_statement=proposal.revised_statement,
                change_summary=proposal.change_summary,
                retained_logic=proposal.retained_logic,
                added_scope_conditions=proposal.added_scope_conditions,
                supporting_evidence=[passages[item] for item in proposal.supporting_passage_ids],
                qualifying_evidence=[passages[item] for item in proposal.qualifying_passage_ids],
                contradictory_evidence=[
                    passages[item] for item in proposal.contradictory_passage_ids
                ],
                run=proposal.run,
            )
        rows.append(
            TheoryPropositionAuditRead(
                proposition_id=proposition_id,
                candidate_passage_count=len(candidate_set.passages),
                candidate_document_count=len(
                    {item.document_id for item in candidate_set.passages}
                ),
                candidate_code_count=len(candidate_set.candidate_code_ids),
                category_names=candidate_set.category_names,
                selected_supporting_exemplars=[passages[item] for item in selected[:3]],
                dispositions=dispositions,
                fit_status=audit.fit_status,
                fit_rationale=audit.fit_rationale,
                stated_condition=audit.stated_condition,
                stated_process_or_response=audit.stated_process_or_response,
                stated_consequence=audit.stated_consequence,
                workability_status=audit.workability_status,
                variation_summary=audit.variation_summary,
                revision_action=audit.revision_action,
                revision_rationale=audit.revision_rationale,
                proposed_revision=revision,
            )
        )
    return TheoryQualityAuditRead(
        model_name=package.model_name,
        reasoning_effort=package.reasoning_effort,
        trace_id=package.trace_id,
        propositions=rows,
    )
