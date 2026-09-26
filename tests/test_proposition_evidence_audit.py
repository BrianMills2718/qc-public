from __future__ import annotations

import hashlib
from pathlib import Path

import pytest

from qc_clean.core.proposition_evidence_audit import (
    AtomicClaimProposal,
    EvidenceAuditPackage,
    PropositionAuditProposal,
    project_candidate_set,
    project_evidence_audit,
    validate_audit_proposal,
)
from qc_clean.core.public_demo import PublicExampleManifest
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Synthesis,
    SynthesisProposition,
)
from scripts.run_public_proposition_evidence_audit import _manifest_with_evidence_audit


def _state() -> ProjectState:
    text = "Access matters. Privacy can qualify immediate release."
    document = Document(id="doc-1", name="Interview 1", content=text)
    first = "Access matters."
    second = "Privacy can qualify immediate release."
    first_start = text.index(first)
    second_start = text.index(second)
    applications = [
        CodeApplication(
            id="app-1",
            code_id="OPENNESS",
            doc_id=document.id,
            quote_text=first,
            start_char=first_start,
            end_char=first_start + len(first),
            quote_hash=hashlib.sha256(first.encode()).hexdigest(),
        ),
        CodeApplication(
            id="app-2",
            code_id="OPENNESS",
            doc_id=document.id,
            quote_text=second,
            start_char=second_start,
            end_char=second_start + len(second),
            quote_hash=hashlib.sha256(second.encode()).hexdigest(),
        ),
    ]
    proposition = SynthesisProposition(
        id="finding:0",
        kind="key_finding",
        text="Access was common, but privacy qualified immediate release.",
        supporting_application_ids=["app-1"],
        supporting_code_ids=["OPENNESS"],
    )
    return ProjectState(
        id="project",
        name="Audit fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[Code(id="OPENNESS", name="Openness", description="Open access")]
        ),
        code_applications=applications,
        synthesis=Synthesis(propositions=[proposition]),
    )


def _proposal(state: ProjectState) -> tuple[object, PropositionAuditProposal]:
    candidate = project_candidate_set(state, state.synthesis.propositions[0])
    passages = {item.quote_text: item.passage_id for item in candidate.passages}
    proposal = PropositionAuditProposal(
        candidate_set_sha256=candidate.candidate_set_sha256,
        review_complete=True,
        atomic_claims=[
            AtomicClaimProposal(
                text="Access was common in this corpus.",
                corpus_frequency_wording="common in this corpus",
                supporting_passage_ids=[passages["Access matters."]],
                qualifying_passage_ids=[passages["Privacy can qualify immediate release."]],
            )
        ],
    )
    return candidate, proposal


def test_audit_projects_atomic_claim_counts_codes_and_full_dispositions() -> None:
    state = _state()
    candidate, proposal = _proposal(state)
    audit = validate_audit_proposal(candidate, proposal)
    package = EvidenceAuditPackage(
        source_state_sha256="a" * 64,
        model_name="test/model",
        trace_id="test/audit",
        prompt_revision="proposition-evidence-audit-v10-test",
        proposition_audits=[audit],
    )

    result = project_evidence_audit(state, package)

    proposition = result.propositions[0]
    assert proposition.related_application_count == 2
    assert proposition.related_passage_count == 3
    assert proposition.related_document_count == 1
    assert proposition.supporting_codes[0].code_name == "Openness"
    claim = proposition.atomic_claims[0]
    assert claim.corpus_basis == "1 supporting passages across 1 of 1 interviews"
    assert [row.passage_count for row in claim.dispositions] == [1, 1, 0, 1]
    assert claim.selected_exemplars[0].quote_text == "Access matters."
    assert claim.selected_exemplars[0].emphasis == []


def test_audit_rejects_candidate_drift_unknown_ids_and_duplicate_dispositions() -> None:
    state = _state()
    candidate, proposal = _proposal(state)
    with pytest.raises(ValueError, match="candidate-set digest"):
        validate_audit_proposal(
            candidate,
            proposal.model_copy(update={"candidate_set_sha256": "0" * 64}),
        )
    bad_claim = proposal.atomic_claims[0].model_copy(
        update={"supporting_passage_ids": ["passage:unknown"]}
    )
    with pytest.raises(ValueError, match="unknown passage"):
        validate_audit_proposal(
            candidate,
            proposal.model_copy(update={"atomic_claims": [bad_claim]}),
        )
    passage_id = candidate.passages[0].passage_id
    with pytest.raises(ValueError, match="duplicate passage IDs"):
        AtomicClaimProposal(
            text="Invalid",
            supporting_passage_ids=[passage_id, passage_id],
        )


def test_audit_rejects_duplicate_atomic_claim_text() -> None:
    state = _state()
    candidate, proposal = _proposal(state)
    duplicate = proposal.atomic_claims[0].model_copy(deep=True)

    with pytest.raises(ValueError, match="must be distinct"):
        PropositionAuditProposal(
            candidate_set_sha256=candidate.candidate_set_sha256,
            review_complete=True,
            atomic_claims=[proposal.atomic_claims[0], duplicate],
        )


def test_candidate_projection_rejects_source_text_drift() -> None:
    state = _state()
    state.code_applications[0].quote_text = "Access changed."

    with pytest.raises(ValueError, match="source text drifted"):
        project_candidate_set(state, state.synthesis.propositions[0])


def test_candidate_projection_retrieves_whole_corpus_counterevidence() -> None:
    state = _state()
    contrary_text = (
        "Access did not matter in this setting, because participants preferred "
        "private exchange."
    )
    contrary_document = Document(
        id="doc-2", name="Interview 2", content=contrary_text
    )
    state.corpus.documents.append(contrary_document)
    # This application deliberately carries a code outside the proposition's
    # supporting codes. The passage must still enter through whole-corpus
    # candidate retrieval, while retrieval itself makes no semantic judgment.
    state.codebook.codes.append(
        Code(id="PRIVATE_EXCHANGE", name="Private exchange", description="Private sharing")
    )
    state.code_applications.append(
        CodeApplication(
            id="app-3",
            code_id="PRIVATE_EXCHANGE",
            doc_id=contrary_document.id,
            quote_text=contrary_text,
            start_char=0,
            end_char=len(contrary_text),
            quote_hash=hashlib.sha256(contrary_text.encode()).hexdigest(),
        )
    )

    candidate = project_candidate_set(state, state.synthesis.propositions[0])

    retrieved = next(
        passage for passage in candidate.passages
        if passage.document_id == contrary_document.id
    )
    assert retrieved.quote_text == contrary_text
    assert retrieved.source_kind == "counterevidence_candidate"
    assert retrieved.counterevidence_retrieved is True
    assert retrieved.application_ids == []
    assert retrieved.code_ids == []


def test_retrieval_candidates_do_not_carry_a_semantic_verdict() -> None:
    state = _state()

    candidate = project_candidate_set(state, state.synthesis.propositions[0])

    retrieved = [
        passage for passage in candidate.passages
        if passage.counterevidence_retrieved
    ]
    assert retrieved
    assert all(
        passage.source_kind in {"coded_evidence", "counterevidence_candidate"}
        for passage in retrieved
    )
    assert all(passage.code_ids == [] for passage in retrieved if not passage.application_ids)


def test_audit_manifest_update_preserves_later_demo_schema() -> None:
    manifest_path = (
        Path(__file__).parents[1]
        / "public_demo_assets"
        / "open_science"
        / "public_example.json"
    )
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())

    updated = _manifest_with_evidence_audit(manifest, "f" * 64)

    assert updated.schema_version == manifest.schema_version
    assert updated.candidate_grounded_theory_path == manifest.candidate_grounded_theory_path
    assert updated.theory_quality_audit_path == manifest.theory_quality_audit_path
    assert updated.evidence_audit_sha256 == "f" * 64
