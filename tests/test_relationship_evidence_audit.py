from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.relationship_evidence_audit import (
    RelationshipAuditPackage,
    RelationshipAuditProposal,
    project_relationship_candidate_set,
    project_relationship_evidence_audit,
    validate_relationship_audit_proposal,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    CodeRelationship,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def _application(
    application_id: str,
    code_id: str,
    document: Document,
    quote: str,
) -> CodeApplication:
    start = document.content.index(quote)
    return CodeApplication(
        id=application_id,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
    )


def _state() -> ProjectState:
    document = Document(
        id="doc-1",
        name="Interview 1",
        content=(
            "Training enabled awareness. "
            "Informal mentoring sometimes substituted for courses. "
            "Awareness was mentioned without a pathway."
        ),
    )
    support = "Training enabled awareness."
    qualification = "Informal mentoring sometimes substituted for courses."
    unrelated = "Awareness was mentioned without a pathway."
    return ProjectState(
        id="project",
        name="Relationship audit fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(id="TRAINING", name="Training", description="Formal learning"),
                Code(id="AWARENESS", name="Awareness", description="Knowledge pathways"),
            ]
        ),
        code_applications=[
            _application("support-source", "TRAINING", document, support),
            _application("support-target", "AWARENESS", document, support),
            _application("qualification", "TRAINING", document, qualification),
            _application("unrelated", "AWARENESS", document, unrelated),
        ],
        code_relationships=[
            CodeRelationship(
                id="relationship-1",
                source_code_id="TRAINING",
                target_code_id="AWARENESS",
                relationship_type="enables",
                evidence=["Training can create awareness."],
                conditions=["Training is available."],
                consequences=["Researchers learn open practices."],
            )
        ],
    )


def test_relationship_audit_uses_complete_deduplicated_endpoint_passage_pool() -> None:
    state = _state()
    candidate = project_relationship_candidate_set(state, state.code_relationships[0])

    assert len(candidate.passages) == 3
    shared = next(
        item for item in candidate.passages if item.quote_text == "Training enabled awareness."
    )
    assert shared.application_ids == ["support-source", "support-target"]
    assert shared.code_ids == ["AWARENESS", "TRAINING"]
    assert candidate.source_code_name == "Training"
    assert candidate.target_code_name == "Awareness"


def test_relationship_audit_projects_semantic_dispositions_and_exact_remainder() -> None:
    state = _state()
    candidate = project_relationship_candidate_set(state, state.code_relationships[0])
    passage_ids = {item.quote_text: item.passage_id for item in candidate.passages}
    audit = validate_relationship_audit_proposal(
        candidate,
        RelationshipAuditProposal(
            candidate_set_sha256=candidate.candidate_set_sha256,
            review_complete=True,
            supporting_passage_ids=[passage_ids["Training enabled awareness."]],
            qualifying_passage_ids=[
                passage_ids["Training enabled awareness."],
                passage_ids["Informal mentoring sometimes substituted for courses."]
            ],
            contradictory_passage_ids=[passage_ids["Training enabled awareness."]],
        ),
    )
    result = project_relationship_evidence_audit(
        state,
        RelationshipAuditPackage(
            source_state_sha256="a" * 64,
            model_name="codex/gpt-5.6-luna",
            reasoning_effort="high",
            trace_id="qualitative_coding/test/relationship-audit",
            prompt_revision="test-v1",
            relationship_audits=[audit],
        ),
    )

    relationship = result.relationships[0]
    assert relationship.candidate_passage_count == 3
    assert relationship.candidate_document_count == 1
    assert relationship.supporting_passage_count == 1
    assert relationship.supporting_document_count == 1
    assert [row.passage_count for row in relationship.dispositions] == [1, 2, 1, 1]
    assert relationship.selected_supporting_passages[0].quote_text == (
        "Training enabled awareness."
    )


def test_relationship_audit_allows_zero_support_but_rejects_drift_and_missing_rows() -> None:
    state = _state()
    candidate = project_relationship_candidate_set(state, state.code_relationships[0])
    audit = validate_relationship_audit_proposal(
        candidate,
        RelationshipAuditProposal(
            candidate_set_sha256=candidate.candidate_set_sha256,
            review_complete=True,
        ),
    )
    result = project_relationship_evidence_audit(
        state,
        RelationshipAuditPackage(
            source_state_sha256="a" * 64,
            model_name="test/model",
            reasoning_effort="none",
            trace_id="test/relationship-audit",
            prompt_revision="test-v1",
            relationship_audits=[audit],
        ),
    )
    assert result.relationships[0].supporting_passage_count == 0

    with pytest.raises(ValueError, match="candidate-set digest"):
        validate_relationship_audit_proposal(
            candidate,
            RelationshipAuditProposal(
                candidate_set_sha256="0" * 64,
                review_complete=True,
            ),
        )
    with pytest.raises(ValueError, match="unknown passage IDs"):
        validate_relationship_audit_proposal(
            candidate,
            RelationshipAuditProposal(
                candidate_set_sha256=candidate.candidate_set_sha256,
                review_complete=True,
                supporting_passage_ids=["passage:not-supplied"],
            ),
        )
    with pytest.raises(ValueError, match="exactly the project relationships"):
        project_relationship_evidence_audit(
            state,
            RelationshipAuditPackage(
                source_state_sha256="a" * 64,
                model_name="test/model",
                reasoning_effort="none",
                trace_id="test/relationship-audit",
                prompt_revision="test-v1",
                relationship_audits=[],
            ),
        )


def test_relationship_audit_respects_an_explicit_empty_projection() -> None:
    state = _state()
    result = project_relationship_evidence_audit(
        state,
        RelationshipAuditPackage(
            source_state_sha256="a" * 64,
            model_name="test/model",
            reasoning_effort="none",
            trace_id="test/empty-relationship-audit",
            prompt_revision="test-v1",
            relationship_audits=[],
        ),
        relationships=[],
    )

    assert result.relationships == []
