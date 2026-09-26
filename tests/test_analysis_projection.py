"""Contract tests for the source-safe analysis matrix projection."""

import hashlib

import pytest

from qc_clean.core.analysis_projection import (
    AnalysisIntegrityError,
    AnalysisQueryError,
    project_evidence_page,
    project_matrix,
    project_attention,
    project_theme_profile,
)
from qc_clean.schemas.domain import (
    AnalyticClaim,
    Code,
    CodeApplication,
    Codebook,
    CodeRelationship,
    Corpus,
    ClaimScope,
    ClaimKind,
    Document,
    HumanCodingDecision,
    ManualCodingDisposition,
    ProjectState,
)
from qc_clean.schemas.visual_analysis import AnalysisLayer


def _app(record_id: str, code_id: str, document: Document, quote: str) -> CodeApplication:
    start = document.content.index(quote)
    end = start + len(quote)
    return CodeApplication(
        id=record_id,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=end,
        quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        confidence=0.8,
    )


def _state() -> ProjectState:
    avery = Document(id="doc-avery", name="Avery.txt", content="Visibility lets me see the queue.")
    jordan = Document(id="doc-jordan", name="Jordan.txt", content="Monitoring creates anxiety.")
    return ProjectState(
        id="analysis-project",
        name="Analysis fixture",
        corpus=Corpus(documents=[jordan, avery]),
        codebook=Codebook(codes=[
            Code(id="PARENT", name="Parent", level=0),
            Code(id="VISIBILITY", name="Visibility", parent_id="PARENT", level=1),
            Code(id="MONITORING", name="Monitoring", level=0),
        ]),
        code_applications=[
            _app("A_VISIBILITY_AVERY", "VISIBILITY", avery, "Visibility lets me see the queue."),
            _app("A_MONITORING_JORDAN", "MONITORING", jordan, "Monitoring creates anxiety."),
        ],
    )


def test_matrix_is_direct_source_verified_and_hierarchy_ordered():
    matrix = project_matrix(_state())

    assert [document.document_id for document in matrix.documents] == ["doc-avery", "doc-jordan"]
    assert [row.code_id for row in matrix.rows] == ["MONITORING", "PARENT", "VISIBILITY"]
    assert matrix.rows[1].direct_count == 0  # hierarchy does not roll up child counts
    visibility = matrix.rows[2]
    assert [cell.count for cell in visibility.cells] == [1, 0]
    assert visibility.cells[0].verified_count == 1
    assert matrix.totals.records_count == 2


def test_legacy_model_application_without_anchor_is_explicitly_unanchored():
    state = _state()
    state.code_applications.append(
        CodeApplication(id="LEGACY", code_id="VISIBILITY", doc_id="doc-avery", quote_text="old quote")
    )
    page = project_evidence_page(state, code_id="VISIBILITY", document_id="doc-avery")

    assert [item.integrity.value for item in page.evidence] == ["verified", "unanchored"]
    assert any("unanchored" in warning for warning in page.warnings)


def test_bad_anchor_fails_the_entire_projection_loudly():
    state = _state()
    state.code_applications[0].quote_hash = "not-a-source-hash"

    with pytest.raises(AnalysisIntegrityError, match="quote hash"):
        project_matrix(state)


def test_human_layer_requires_exact_anchor_and_never_mixes_model_records():
    state = _state()
    source = state.corpus.documents[1]
    quote = "Visibility lets me see the queue."
    state.human_coding_decisions.append(HumanCodingDecision(
        id="H_VISIBILITY_AVERY", doc_id=source.id, start_char=0, end_char=len(quote),
        quote_text=quote, quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        code_ids=["VISIBILITY"], disposition=ManualCodingDisposition.APPLIED,
        actor="reviewer", codebook_version=1,
    ))

    matrix = project_matrix(state, AnalysisLayer.HUMAN)
    assert matrix.totals.records_count == 1
    assert matrix.rows[-1].direct_count == 1


def test_evidence_offset_beyond_the_result_set_fails_loudly():
    with pytest.raises(AnalysisQueryError, match="beyond"):
        project_evidence_page(_state(), code_id="VISIBILITY", document_id="doc-avery", offset=2)


def test_theme_profile_uses_only_explicit_code_identity_and_attention_is_stable():
    state = _state()
    state.stale_recode_required = True
    profile = project_theme_profile(state, code_id="VISIBILITY")
    attention = project_attention(state)

    assert profile.code.code_id == "VISIBILITY"
    assert profile.totals.evidence_count == 1
    assert attention.items[0].reason_code == "stale_codebook"
    assert attention.items[0].review_url.endswith("mode=codebook_policy")


def test_theme_profile_excludes_lexical_false_friend_claims():
    state = _state()
    state.claims.append(AnalyticClaim(
        id="claim-mentions-visibility",
        claim_kind=ClaimKind.SYNTHESIS_FINDING,
        source_stage="fixture",
        claim_text="Visibility is mentioned here but is not assigned to the code.",
        scope=ClaimScope(code_ids=[]),
        origin_object_type="fixture",
        origin_object_id="fixture:1",
    ))

    profile = project_theme_profile(state, code_id="VISIBILITY")

    assert profile.claims == []


def test_attention_shows_human_labels_and_distinguishes_repeated_reasons():
    state = _state()
    state.code_relationships.extend([
        CodeRelationship(
            id="rel-1", source_code_id="VISIBILITY", target_code_id="MONITORING",
            relationship_type="tension_with",
        ),
        CodeRelationship(
            id="rel-2", source_code_id="MONITORING", target_code_id="PARENT",
            relationship_type="influences",
        ),
    ])

    attention = project_attention(state)
    relationship_items = [
        item for item in attention.items if item.reason_code == "pending_code_relationship"
    ]

    assert len(relationship_items) == 2
    for item in relationship_items:
        # Never the raw snake_case reason_code standing in for a label.
        assert item.reason_label != item.reason_code
        assert "_" not in item.reason_label
    # Two items with the identical reason_code must not read as identical
    # rows — each summary names the actual codes involved.
    summaries = {item.summary for item in relationship_items}
    assert len(summaries) == 2
    assert any("Visibility" in summary and "Monitoring" in summary for summary in summaries)
    assert any("Monitoring" in summary and "Parent" in summary for summary in summaries)


def test_attention_rejects_duplicate_review_targets_loudly():
    state = _state()
    state.code_relationships.extend([
        CodeRelationship(
            id="duplicate", source_code_id="VISIBILITY", target_code_id="MONITORING",
            relationship_type="related_to",
        ),
        CodeRelationship(
            id="duplicate", source_code_id="MONITORING", target_code_id="VISIBILITY",
            relationship_type="contradicts",
        ),
    ])

    with pytest.raises(AnalysisIntegrityError, match="duplicate review targets"):
        project_attention(state)


def test_attention_is_bounded_and_pages_stably():
    state = _state()
    state.claims = [
        AnalyticClaim(
            id=f"claim-{index:03d}",
            claim_kind=ClaimKind.SYNTHESIS_FINDING,
            source_stage="fixture",
            claim_text=f"Claim {index}",
            scope=ClaimScope(),
            origin_object_type="fixture",
            origin_object_id=f"fixture:{index}",
        )
        for index in range(101)
    ]

    first = project_attention(state)
    second = project_attention(state, offset=100)

    assert (first.returned, first.total, first.offset) == (100, 101, 0)
    assert [item.target_id for item in first.items] == [f"claim-{index:03d}" for index in range(100)]
    assert [item.target_id for item in second.items] == ["claim-100"]


def test_attention_rejects_unknown_relationship_endpoints_loudly():
    state = _state()
    state.code_relationships.append(
        CodeRelationship(
            id="broken", source_code_id="VISIBILITY", target_code_id="missing", relationship_type="related_to"
        )
    )

    with pytest.raises(AnalysisIntegrityError, match="broken"):
        project_attention(state)
