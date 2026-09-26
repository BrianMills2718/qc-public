from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.relationship_consolidation import (
    PairConsolidationCall,
    RejectedPairDecision,
    RelationshipConsolidationCheckpoint,
    RetainedPairDecision,
    discovery_checkpoint_sha256,
    project_relationship_consolidation_read,
    project_relationship_pair_candidates,
    validate_pair_decision,
)
from qc_clean.core.relationship_discovery import (
    FocalRelationshipScreen,
    ProposedFocalRelationship,
    RelationshipDiscoveryCheckpoint,
    project_focal_relationship_candidate_set,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)
from scripts.run_public_relationship_consolidation import (
    build_consolidation_prompt,
    consolidation_output_schema,
    resolve_consolidation_output,
)


def _application(app_id: str, code_id: str, document: Document, quote: str) -> CodeApplication:
    start = document.content.index(quote)
    return CodeApplication(
        id=app_id,
        code_id=code_id,
        doc_id=document.id,
        quote_text=quote,
        start_char=start,
        end_char=start + len(quote),
        quote_hash=hashlib.sha256(quote.encode()).hexdigest(),
    )


def _state_and_discovery() -> tuple[ProjectState, RelationshipDiscoveryCheckpoint]:
    document = Document(
        id="doc-1",
        name="Interview 1",
        content="Training enabled awareness. Privacy was discussed separately.",
    )
    state = ProjectState(
        id="project",
        name="Consolidation fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(id="AWARENESS", name="Awareness"),
                Code(id="PRIVACY", name="Privacy"),
                Code(id="TRAINING", name="Training"),
            ]
        ),
        code_applications=[
            _application("a", "AWARENESS", document, "Training enabled awareness."),
            _application("p", "PRIVACY", document, "Privacy was discussed separately."),
            _application("t", "TRAINING", document, "Training enabled awareness."),
        ],
    )
    screens: list[FocalRelationshipScreen] = []
    for focal in ("AWARENESS", "PRIVACY", "TRAINING"):
        candidate = project_focal_relationship_candidate_set(state, focal)
        other_ids = [item.code_id for item in candidate.other_codes]
        proposals: list[ProposedFocalRelationship] = []
        not_supported = list(other_ids)
        if focal == "AWARENESS":
            proposals.append(
                ProposedFocalRelationship(
                    other_code_id="TRAINING",
                    direction="other_to_focal",
                    relationship_type="enables",
                    rationale="Training enabled awareness.",
                    supporting_passage_ids=[candidate.passages[0].passage_id],
                )
            )
            not_supported.remove("TRAINING")
        if focal == "TRAINING":
            proposals.append(
                ProposedFocalRelationship(
                    other_code_id="AWARENESS",
                    direction="focal_to_other",
                    relationship_type="enables",
                    rationale="Training enabled awareness.",
                    supporting_passage_ids=[candidate.passages[0].passage_id],
                )
            )
            not_supported.remove("AWARENESS")
        screens.append(
            FocalRelationshipScreen(
                focal_code_id=focal,
                candidate_set_sha256=candidate.candidate_set_sha256,
                logical_call_id=f"llmcall-{focal.lower()}",
                review_complete=True,
                proposed_relationships=proposals,
                not_supported_code_ids=not_supported,
            )
        )
    discovery = RelationshipDiscoveryCheckpoint(
        source_state_sha256="a" * 64,
        model_name="test/model",
        reasoning_effort="medium",
        trace_id="test/discovery",
        prompt_revision="test-v1",
        focal_screens=screens,
    )
    return state, discovery


def test_pair_projection_merges_reciprocal_proposals_and_source_passages() -> None:
    state, discovery = _state_and_discovery()
    candidates = project_relationship_pair_candidates(state, discovery)

    assert len(candidates) == 1
    candidate = candidates[0]
    assert candidate.left_code.code_id == "AWARENESS"
    assert candidate.right_code.code_id == "TRAINING"
    assert len(candidate.source_proposals) == 2
    assert len(candidate.passages) == 1
    assert candidate.passages[0].application_ids in (["a"], ["t"])


def test_pair_decision_requires_exact_candidate_evidence_and_direction_family() -> None:
    state, discovery = _state_and_discovery()
    candidate = project_relationship_pair_candidates(state, discovery)[0]
    retained = RetainedPairDecision(
        pair_id=candidate.pair_id,
        candidate_sha256=candidate.candidate_sha256,
        status="retain",
        direction="right_to_left",
        relationship_family="enables",
        relationship_label="enables",
        rationale="The passage directly states the relationship.",
        evidence_passage_ids=[candidate.passages[0].passage_id],
    )
    assert validate_pair_decision(candidate, retained) is retained

    with pytest.raises(ValueError, match="require a direction"):
        validate_pair_decision(
            candidate, retained.model_copy(update={"direction": "symmetric"})
        )
    with pytest.raises(ValueError, match="unknown evidence"):
        validate_pair_decision(
            candidate,
            retained.model_copy(update={"evidence_passage_ids": ["passage:unknown"]}),
        )


def test_consolidation_read_has_exact_terminal_accounting() -> None:
    state, discovery = _state_and_discovery()
    candidate = project_relationship_pair_candidates(state, discovery)[0]
    rejected = RejectedPairDecision(
        pair_id=candidate.pair_id,
        candidate_sha256=candidate.candidate_sha256,
        status="reject",
        rejection_reason="topical_overlap",
    )
    checkpoint = RelationshipConsolidationCheckpoint(
        source_state_sha256="a" * 64,
        source_discovery_sha256=discovery_checkpoint_sha256(discovery),
        model_name="test/model",
        reasoning_effort="medium",
        trace_id="test/consolidation",
        prompt_revision="test-v1",
        decisions=[rejected],
        calls=[
            PairConsolidationCall(
                logical_call_id="llmcall-consolidation",
                trace_id="test/consolidation/batch-001",
                pair_ids=[candidate.pair_id],
            )
        ],
    )

    read = project_relationship_consolidation_read(state, discovery, checkpoint)

    assert read.candidate_pair_count == 1
    assert read.terminal_pair_count == 1
    assert read.retained_pair_count == 0
    assert read.rejected_by_reason == {"topical_overlap": 1}
    assert read.complete is True

    with pytest.raises(ValueError, match="discovery checkpoint drifted"):
        project_relationship_consolidation_read(
            state,
            discovery,
            checkpoint.model_copy(update={"source_discovery_sha256": "b" * 64}),
        )


def test_checkpoint_requires_exact_decision_to_call_accounting() -> None:
    state, discovery = _state_and_discovery()
    candidate = project_relationship_pair_candidates(state, discovery)[0]
    rejected = RejectedPairDecision(
        pair_id=candidate.pair_id,
        candidate_sha256=candidate.candidate_sha256,
        status="reject",
        rejection_reason="topical_overlap",
    )

    with pytest.raises(ValueError, match="must match traced call pairs"):
        RelationshipConsolidationCheckpoint(
            source_state_sha256="a" * 64,
            source_discovery_sha256=discovery_checkpoint_sha256(discovery),
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/consolidation",
            prompt_revision="test-v1",
            decisions=[rejected],
        )


def test_batch_schema_requires_every_pair_and_resolves_only_supplied_passages() -> None:
    state, discovery = _state_and_discovery()
    candidate = project_relationship_pair_candidates(state, discovery)[0]
    response_model = consolidation_output_schema([candidate])
    parsed = response_model.model_validate(
        {
            "review_complete": True,
            "decisions": {
                "R001": {
                    "status": "retain",
                    "direction": "right_to_left",
                    "relationship_family": "enables",
                    "relationship_label": "enables",
                    "rationale": "Training enabled awareness.",
                    "evidence_passage_refs": ["P001"],
                }
            },
        }
    )
    decisions = resolve_consolidation_output([candidate], parsed)

    assert isinstance(decisions[0], RetainedPairDecision)
    assert decisions[0].evidence_passage_ids == [candidate.passages[0].passage_id]
    assert "mere shared topic" in build_consolidation_prompt([candidate])
    with pytest.raises(ValueError):
        response_model.model_validate(
            {"review_complete": True, "decisions": {}}
        )
