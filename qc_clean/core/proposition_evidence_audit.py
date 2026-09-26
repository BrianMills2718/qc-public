"""Typed, source-bound semantic evidence audits for synthesis propositions."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.schemas.domain import (
    AnalyticClaim,
    ClaimKind,
    ClaimScope,
    CodeApplication,
    Document,
    EvidenceEmphasis,
    ProjectState,
    SynthesisProposition,
)
from qc_clean.core.disconfirmation import retrieve_disconfirmation_candidates
from qc_clean.core.segmentation import segment_corpus


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


EvidenceDisposition = Literal["supporting", "qualifying", "contradictory", "unrelated"]
CorpusFrequencyTerm = Literal[
    "commonly",
    "widely",
    "repeatedly",
    "often",
    "rarely",
    "widespread",
    "common in this corpus",
]


class EvidenceCandidate(_StrictModel):
    """One exact source passage, possibly reached through several code applications."""

    passage_id: str
    document_id: str
    document_name: str
    speaker: str | None
    start_char: int
    end_char: int
    quote_text: str
    quote_hash: str
    source_kind: Literal[
        "coded_evidence",
        "negative_case",
        "coded_and_negative_case",
        "counterevidence_candidate",
    ]
    application_ids: list[str]
    code_ids: list[str]
    emphasis: list[EvidenceEmphasis]
    counterevidence_retrieved: bool = False


class PropositionCandidateSet(_StrictModel):
    proposition_id: str
    proposition_kind: Literal["key_finding", "cross_cutting_pattern"]
    proposition_text: str
    supporting_code_ids: list[str]
    selected_passage_ids: list[str]
    passages: list[EvidenceCandidate]
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class AtomicClaimProposal(_StrictModel):
    """Model-owned semantic judgment; stable claim identity is assigned afterward."""

    text: str = Field(min_length=1)
    corpus_frequency_wording: CorpusFrequencyTerm | None = None
    supporting_passage_ids: list[str] = Field(default_factory=list)
    qualifying_passage_ids: list[str] = Field(default_factory=list)
    contradictory_passage_ids: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_disposition_exclusivity(self) -> "AtomicClaimProposal":
        groups = (
            self.supporting_passage_ids,
            self.qualifying_passage_ids,
            self.contradictory_passage_ids,
        )
        if any(len(group) != len(set(group)) for group in groups):
            raise ValueError("A semantic disposition contains duplicate passage IDs")
        if not self.supporting_passage_ids:
            raise ValueError("Every displayed atomic claim requires supporting evidence")
        if (
            self.corpus_frequency_wording
            and self.corpus_frequency_wording.casefold() not in self.text.casefold()
        ):
            raise ValueError(
                "Corpus frequency wording must appear verbatim in the atomic claim text"
            )
        return self


class PropositionAuditProposal(_StrictModel):
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    review_complete: Literal[True]
    atomic_claims: list[AtomicClaimProposal] = Field(min_length=1)

    @model_validator(mode="after")
    def require_distinct_atomic_claims(self) -> "PropositionAuditProposal":
        normalized = [claim.text.casefold().strip() for claim in self.atomic_claims]
        if len(normalized) != len(set(normalized)):
            raise ValueError("Atomic evidence-audit claims must be distinct")
        return self


class PropositionEvidenceAudit(_StrictModel):
    proposition_id: str
    candidate_set_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    atomic_claims: list[AtomicClaimProposal] = Field(min_length=1)


class EvidenceAuditPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    model_name: str = Field(min_length=1)
    trace_id: str = Field(min_length=1)
    prompt_revision: str = Field(min_length=1)
    proposition_audits: list[PropositionEvidenceAudit] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_propositions(self) -> "EvidenceAuditPackage":
        ids = [audit.proposition_id for audit in self.proposition_audits]
        if len(ids) != len(set(ids)):
            raise ValueError("Evidence audit contains duplicate proposition IDs")
        return self


class EvidenceDispositionRead(_StrictModel):
    disposition: EvidenceDisposition
    passages: list[EvidenceCandidate]
    passage_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class SupportingCodeRead(_StrictModel):
    code_id: str
    code_name: str
    related_passage_count: int = Field(ge=0)
    related_document_count: int = Field(ge=0)


class AtomicClaimAuditRead(_StrictModel):
    claim_id: str
    text: str
    corpus_frequency_wording: CorpusFrequencyTerm | None
    corpus_basis: str | None
    selected_exemplars: list[EvidenceCandidate]
    dispositions: list[EvidenceDispositionRead]


class PropositionEvidenceAuditRead(_StrictModel):
    proposition_id: str
    proposition_kind: Literal["key_finding", "cross_cutting_pattern"]
    original_text: str
    related_application_count: int = Field(ge=0)
    related_passage_count: int = Field(ge=0)
    coded_passage_count: int = Field(ge=0)
    negative_case_passage_count: int = Field(ge=0)
    related_document_count: int = Field(ge=0)
    corpus_document_count: int = Field(ge=1)
    supporting_codes: list[SupportingCodeRead]
    atomic_claims: list[AtomicClaimAuditRead]


class EvidenceAuditRead(_StrictModel):
    schema_version: Literal[1] = 1
    source_state_sha256: str
    model_name: str
    trace_id: str
    propositions: list[PropositionEvidenceAuditRead]


def _canonical_digest(payload: object) -> str:
    encoded = json.dumps(
        payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _passage_id(application: CodeApplication) -> str:
    if application.start_char is None or application.end_char is None:
        raise ValueError(f"Code application {application.id!r} lacks an exact source interval")
    if not application.quote_hash:
        raise ValueError(f"Code application {application.id!r} lacks an exact quote hash")
    key = {
        "document_id": application.doc_id,
        "start_char": application.start_char,
        "end_char": application.end_char,
        "quote_hash": application.quote_hash,
    }
    return f"passage:{_canonical_digest(key)}"


def _anchored_passage_id(
    *, document_id: str, start_char: int, end_char: int, quote_hash: str
) -> str:
    return f"passage:{_canonical_digest({'document_id': document_id, 'start_char': start_char, 'end_char': end_char, 'quote_hash': quote_hash})}"


def _validate_source_span(
    *,
    document_text: str,
    start_char: int,
    end_char: int,
    quote_text: str,
    quote_hash: str,
    source_id: str,
) -> None:
    if document_text[start_char:end_char] != quote_text:
        raise ValueError(f"Evidence source text drifted for {source_id!r}")
    if hashlib.sha256(quote_text.encode("utf-8")).hexdigest() != quote_hash:
        raise ValueError(f"Evidence quote hash drifted for {source_id!r}")


def project_candidate_set(
    state: ProjectState,
    proposition: SynthesisProposition,
    *,
    include_counterevidence: bool = True,
) -> PropositionCandidateSet:
    """Build the complete deterministic evidence universe for one proposition."""
    documents = {document.id: document for document in state.corpus.documents}
    selected_application_ids = set(proposition.supporting_application_ids)
    grouped: dict[str, list[CodeApplication]] = defaultdict(list)
    for application in state.code_applications:
        if application.code_id in proposition.supporting_code_ids:
            grouped[_passage_id(application)].append(application)
    passages: list[EvidenceCandidate] = []
    selected_passage_ids: list[str] = []
    for passage_id in sorted(grouped):
        applications = sorted(grouped[passage_id], key=lambda item: item.id)
        first = applications[0]
        document = documents.get(first.doc_id)
        if document is None:
            raise ValueError(f"Evidence passage references unknown document {first.doc_id!r}")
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
            for item in applications[1:]
        ):
            raise ValueError(f"Evidence passage identity collision for {passage_id!r}")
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
            application_ids=[item.id for item in applications],
            code_ids=sorted({item.code_id for item in applications}),
            emphasis=sorted(
                {
                    (emphasis.start_char, emphasis.end_char): emphasis
                    for item in applications
                    for emphasis in item.emphasis
                }.values(),
                key=lambda emphasis: (emphasis.start_char, emphasis.end_char),
            ),
        )
        passages.append(candidate)
        if selected_application_ids.intersection(candidate.application_ids):
            selected_passage_ids.append(passage_id)
    passage_indexes = {item.passage_id: index for index, item in enumerate(passages)}
    supporting_codes = set(proposition.supporting_code_ids)
    for claim in state.claims:
        if claim.claim_kind.value != "negative_case":
            continue
        overlapping_codes = sorted(supporting_codes.intersection(claim.scope.code_ids))
        if not overlapping_codes:
            continue
        for anchor in claim.contrary_anchors:
            if (
                anchor.start_char is None
                or anchor.end_char is None
                or not anchor.quote_text
                or not anchor.quote_hash
            ):
                raise ValueError(
                    f"Negative-case claim {claim.id!r} lacks an exact contrary anchor"
                )
            document = documents.get(anchor.doc_id)
            if document is None:
                raise ValueError(
                    f"Negative-case claim {claim.id!r} references unknown document {anchor.doc_id!r}"
                )
            _validate_source_span(
                document_text=document.content,
                start_char=anchor.start_char,
                end_char=anchor.end_char,
                quote_text=anchor.quote_text,
                quote_hash=anchor.quote_hash,
                source_id=claim.id,
            )
            passage_id = _anchored_passage_id(
                document_id=anchor.doc_id,
                start_char=anchor.start_char,
                end_char=anchor.end_char,
                quote_hash=anchor.quote_hash,
            )
            if passage_id in passage_indexes:
                index = passage_indexes[passage_id]
                existing = passages[index]
                if (
                    existing.quote_text != anchor.quote_text
                    or existing.quote_hash != anchor.quote_hash
                ):
                    raise ValueError(
                        f"Negative-case passage identity collision for {passage_id!r}"
                    )
                passages[index] = existing.model_copy(
                    update={
                        "source_kind": "coded_and_negative_case",
                        "application_ids": sorted(
                            {
                                *existing.application_ids,
                                *(
                                    [anchor.code_application_id]
                                    if anchor.code_application_id
                                    else []
                                ),
                            }
                        ),
                        "code_ids": sorted({*existing.code_ids, *overlapping_codes}),
                    }
                )
                continue
            passages.append(
                EvidenceCandidate(
                    passage_id=passage_id,
                    document_id=anchor.doc_id,
                    document_name=document.name,
                    speaker=None,
                    start_char=anchor.start_char,
                    end_char=anchor.end_char,
                    quote_text=anchor.quote_text,
                    quote_hash=anchor.quote_hash,
                    source_kind="negative_case",
                    application_ids=(
                        [anchor.code_application_id]
                        if anchor.code_application_id
                        else []
                    ),
                    code_ids=overlapping_codes,
                    emphasis=[],
                )
            )
            passage_indexes[passage_id] = len(passages) - 1
    # Supporting-code evidence is appropriate for establishing positive support,
    # but it is a biased universe for testing a proposition. Reuse the existing
    # whole-corpus disconfirmation retriever to surface a bounded set of passages
    # that may challenge the proposition. Retrieval is candidate generation only:
    # lexical scores never become semantic evidence dispositions.
    if include_counterevidence:
        _append_counterevidence_candidates(
            state=state,
            proposition=proposition,
            documents=documents,
            passages=passages,
        )
    passages.sort(key=lambda item: item.passage_id)
    candidate_digest = _canonical_digest(
        [
            {
                "passage_id": passage.passage_id,
                "application_ids": passage.application_ids,
                "code_ids": passage.code_ids,
                "quote_hash": passage.quote_hash,
                "source_kind": passage.source_kind,
                **(
                    {"counterevidence_retrieved": passage.counterevidence_retrieved}
                    if include_counterevidence
                    else {}
                ),
            }
            for passage in passages
        ]
    )
    return PropositionCandidateSet(
        proposition_id=proposition.id,
        proposition_kind=proposition.kind,
        proposition_text=proposition.text,
        supporting_code_ids=list(proposition.supporting_code_ids),
        selected_passage_ids=selected_passage_ids,
        passages=passages,
        candidate_set_sha256=candidate_digest,
    )


def _append_counterevidence_candidates(
    *,
    state: ProjectState,
    proposition: SynthesisProposition,
    documents: dict[str, Document],
    passages: list[EvidenceCandidate],
) -> None:
    retrieval_state = state
    if not state.segments:
        retrieval_state = state.model_copy(
            update={"segments": segment_corpus(state.corpus.documents)}
        )
    target = AnalyticClaim(
        id=f"proposition-audit:{proposition.id}",
        claim_kind=ClaimKind.SYNTHESIS_FINDING,
        source_stage="proposition_evidence_audit",
        claim_text=proposition.text,
        scope=ClaimScope(
            corpus_level=True,
            code_ids=list(proposition.supporting_code_ids),
            application_ids=list(proposition.supporting_application_ids),
        ),
        origin_object_type="synthesis_proposition",
        origin_object_id=proposition.id,
    )
    retrieved = retrieve_disconfirmation_candidates(
        retrieval_state,
        [target],
        candidates_per_claim=12,
        retrieval_mode="lexical_bm25_document_cap_2",
    )
    passage_indexes = {item.passage_id: index for index, item in enumerate(passages)}
    segments = {segment.id: segment for segment in retrieval_state.segments}
    for candidate in retrieved:
        if not candidate.quote_hash:
            raise ValueError(
                f"Counterevidence candidate {candidate.id!r} lacks an exact quote hash"
            )
        document = documents.get(candidate.doc_id)
        if document is None:
            raise ValueError(
                f"Counterevidence candidate {candidate.id!r} references unknown document "
                f"{candidate.doc_id!r}"
            )
        _validate_source_span(
            document_text=document.content,
            start_char=candidate.start_char,
            end_char=candidate.end_char,
            quote_text=candidate.quote_text,
            quote_hash=candidate.quote_hash,
            source_id=candidate.id,
        )
        passage_id = _anchored_passage_id(
            document_id=candidate.doc_id,
            start_char=candidate.start_char,
            end_char=candidate.end_char,
            quote_hash=candidate.quote_hash,
        )
        if passage_id in passage_indexes:
            index = passage_indexes[passage_id]
            existing = passages[index]
            passages[index] = existing.model_copy(
                update={"counterevidence_retrieved": True}
            )
            continue
        segment = segments.get(candidate.segment_id or "")
        passages.append(
            EvidenceCandidate(
                passage_id=passage_id,
                document_id=candidate.doc_id,
                document_name=document.name,
                speaker=(segment.speaker or None) if segment is not None else None,
                start_char=candidate.start_char,
                end_char=candidate.end_char,
                quote_text=candidate.quote_text,
                quote_hash=candidate.quote_hash,
                source_kind="counterevidence_candidate",
                application_ids=[],
                code_ids=[],
                emphasis=[],
                counterevidence_retrieved=True,
            )
        )
        passage_indexes[passage_id] = len(passages) - 1


def validate_audit_proposal(
    candidate_set: PropositionCandidateSet,
    proposal: PropositionAuditProposal,
) -> PropositionEvidenceAudit:
    if proposal.candidate_set_sha256 != candidate_set.candidate_set_sha256:
        raise ValueError("Semantic audit candidate-set digest does not match its source")
    available = {passage.passage_id for passage in candidate_set.passages}
    for claim in proposal.atomic_claims:
        referenced = {
            *claim.supporting_passage_ids,
            *claim.qualifying_passage_ids,
            *claim.contradictory_passage_ids,
        }
        unknown = referenced - available
        if unknown:
            raise ValueError(f"Semantic audit references unknown passage IDs: {sorted(unknown)}")
    return PropositionEvidenceAudit(
        proposition_id=candidate_set.proposition_id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        atomic_claims=proposal.atomic_claims,
    )


def project_evidence_audit(
    state: ProjectState, package: EvidenceAuditPackage
) -> EvidenceAuditRead:
    propositions = {item.id: item for item in state.synthesis.propositions}
    codes = {item.id: item for item in state.codebook.codes}
    rows: list[PropositionEvidenceAuditRead] = []
    for audit in package.proposition_audits:
        proposition = propositions.get(audit.proposition_id)
        if proposition is None:
            raise ValueError(f"Evidence audit references unknown proposition {audit.proposition_id!r}")
        candidate_set = project_candidate_set(
            state,
            proposition,
            include_counterevidence=package.prompt_revision.startswith(
                "proposition-evidence-audit-v10-"
            ),
        )
        if audit.candidate_set_sha256 != candidate_set.candidate_set_sha256:
            raise ValueError(f"Evidence audit candidate universe drifted for {proposition.id!r}")
        passages = {item.passage_id: item for item in candidate_set.passages}
        code_passages: dict[str, set[str]] = defaultdict(set)
        code_documents: dict[str, set[str]] = defaultdict(set)
        for passage in candidate_set.passages:
            for code_id in passage.code_ids:
                code_passages[code_id].add(passage.passage_id)
                code_documents[code_id].add(passage.document_id)
        supporting_codes = []
        for code_id in proposition.supporting_code_ids:
            code = codes.get(code_id)
            if code is None:
                raise ValueError(f"Evidence audit references unknown code {code_id!r}")
            supporting_codes.append(
                SupportingCodeRead(
                    code_id=code_id,
                    code_name=code.name,
                    related_passage_count=len(code_passages[code_id]),
                    related_document_count=len(code_documents[code_id]),
                )
            )
        atomic_claims = []
        for index, claim in enumerate(audit.atomic_claims, start=1):
            ids_by_disposition = {
                "supporting": claim.supporting_passage_ids,
                "qualifying": claim.qualifying_passage_ids,
                "contradictory": claim.contradictory_passage_ids,
            }
            mentioned = {item for values in ids_by_disposition.values() for item in values}
            ids_by_disposition["unrelated"] = sorted(set(passages) - mentioned)
            disposition_rows = []
            for disposition in ("supporting", "qualifying", "contradictory", "unrelated"):
                items = [passages[passage_id] for passage_id in ids_by_disposition[disposition]]
                disposition_rows.append(
                    EvidenceDispositionRead(
                        disposition=disposition,
                        passages=items,
                        passage_count=len(items),
                        document_count=len({item.document_id for item in items}),
                    )
                )
            selected = [
                passage_id
                for passage_id in candidate_set.selected_passage_ids
                if passage_id in claim.supporting_passage_ids
            ]
            selected.extend(
                passage_id
                for passage_id in claim.supporting_passage_ids
                if passage_id not in selected
            )
            support_documents = {
                passages[passage_id].document_id
                for passage_id in claim.supporting_passage_ids
            }
            corpus_basis = None
            if claim.corpus_frequency_wording:
                corpus_basis = (
                    f"{len(claim.supporting_passage_ids):,} supporting passages across "
                    f"{len(support_documents):,} of {len(state.corpus.documents):,} interviews"
                )
            atomic_claims.append(
                AtomicClaimAuditRead(
                    claim_id=f"{proposition.id}:atomic:{index}",
                    text=claim.text,
                    corpus_frequency_wording=claim.corpus_frequency_wording,
                    corpus_basis=corpus_basis,
                    selected_exemplars=[passages[item] for item in selected[:3]],
                    dispositions=disposition_rows,
                )
            )
        rows.append(
            PropositionEvidenceAuditRead(
                proposition_id=proposition.id,
                proposition_kind=proposition.kind,
                original_text=proposition.text,
                related_application_count=sum(
                    len(item.application_ids) for item in candidate_set.passages
                ),
                related_passage_count=len(candidate_set.passages),
                coded_passage_count=sum(
                    item.source_kind in {"coded_evidence", "coded_and_negative_case"}
                    for item in candidate_set.passages
                ),
                negative_case_passage_count=sum(
                    item.source_kind in {"negative_case", "coded_and_negative_case"}
                    for item in candidate_set.passages
                ),
                related_document_count=len(
                    {item.document_id for item in candidate_set.passages}
                ),
                corpus_document_count=len(state.corpus.documents),
                supporting_codes=supporting_codes,
                atomic_claims=atomic_claims,
            )
        )
    return EvidenceAuditRead(
        source_state_sha256=package.source_state_sha256,
        model_name=package.model_name,
        trace_id=package.trace_id,
        propositions=rows,
    )
