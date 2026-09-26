from __future__ import annotations

import hashlib

from qc_clean.core.relationship_core import (
    CoreRelationshipDecision,
    RelationshipCoreCandidate,
)
from qc_clean.core.relationship_core_audit import (
    CoreRelationshipAuditEntry,
    CoreRelationshipAuditPackage,
    project_core_code_relationship,
    validate_core_relationship_audit_entry,
)
from qc_clean.core.relationship_evidence_audit import (
    project_relationship_candidate_set,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def _fixture() -> tuple[ProjectState, RelationshipCoreCandidate, CoreRelationshipDecision]:
    document = Document(
        id="doc",
        name="Interview",
        content="Training enables awareness.",
    )
    quote = document.content
    applications = [
        CodeApplication(
            id=f"app-{code_id}",
            code_id=code_id,
            doc_id=document.id,
            quote_text=quote,
            start_char=0,
            end_char=len(quote),
            quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
        )
        for code_id in ("A", "T")
    ]
    state = ProjectState(
        id="project",
        name="Core audit fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[Code(id="A", name="Awareness"), Code(id="T", name="Training")]
        ),
        code_applications=applications,
    )
    candidate = RelationshipCoreCandidate(
        pair_id="pair-at",
        left_code_id="A",
        left_code_name="Awareness",
        right_code_id="T",
        right_code_name="Training",
        direction="right_to_left",
        relationship_family="enables",
        relationship_label="training enables awareness",
        rationale="Training enables awareness.",
        evidence_passage_ids=["source-passage"],
        candidate_sha256="a" * 64,
    )
    decision = CoreRelationshipDecision(
        pair_id=candidate.pair_id,
        candidate_sha256=candidate.candidate_sha256,
        status="core",
        core_role="mechanism",
        research_question_indices=[2],
        selection_reason="Distinct awareness mechanism.",
    )
    return state, candidate, decision


def test_core_relationship_projection_preserves_direction_and_semantics() -> None:
    _state, candidate, decision = _fixture()

    relationship = project_core_code_relationship(candidate, decision)

    assert relationship.source_code_id == "T"
    assert relationship.target_code_id == "A"
    assert relationship.relationship_type == "enables"
    assert relationship.evidence == [candidate.rationale]


def test_core_audit_entry_requires_exact_candidate_source_ids() -> None:
    state, candidate, decision = _fixture()
    relationship = project_core_code_relationship(candidate, decision)
    candidate_set = project_relationship_candidate_set(state, relationship)
    entry = CoreRelationshipAuditEntry(
        relationship_id=relationship.id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        supporting_passage_ids=[candidate_set.passages[0].passage_id],
        logical_call_id="llmcall-audit",
        trace_id="test/audit/001",
    )

    assert validate_core_relationship_audit_entry(candidate_set, entry) is entry

    try:
        validate_core_relationship_audit_entry(
            candidate_set,
            entry.model_copy(update={"supporting_passage_ids": ["unknown"]}),
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected unknown source evidence to fail")


def test_core_audit_package_rejects_duplicate_relationships_and_calls() -> None:
    entry = CoreRelationshipAuditEntry(
        relationship_id="pair-at",
        candidate_set_sha256="a" * 64,
        logical_call_id="llmcall-audit",
        trace_id="test/audit/001",
    )
    try:
        CoreRelationshipAuditPackage(
            source_state_sha256="1" * 64,
            source_core_sha256="2" * 64,
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/audit",
            prompt_revision="test-v1",
            relationship_audits=[entry, entry],
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected duplicate audit identity to fail")

    second = entry.model_copy(
        update={"relationship_id": "pair-other", "logical_call_id": "llmcall-other"}
    )
    try:
        CoreRelationshipAuditPackage(
            source_state_sha256="1" * 64,
            source_core_sha256="2" * 64,
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/audit",
            prompt_revision="test-v1",
            relationship_audits=[entry, second],
        )
    except ValueError as error:
        assert "repeats a trace" in str(error)
    else:
        raise AssertionError("Expected duplicate trace identity to fail")
