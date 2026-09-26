from __future__ import annotations

from qc_clean.core.relationship_core import (
    CatalogOnlyRelationshipDecision,
    CoreRelationshipDecision,
    RelationshipCoreCandidate,
    RelationshipCoreCheckpoint,
    relationship_core_catalog_sha256,
    validate_relationship_core_decision,
)
from scripts.run_public_relationship_core_selection import (
    build_core_prompt,
    core_output_schema,
    resolve_core_output,
)


def _candidates() -> list[RelationshipCoreCandidate]:
    return [
        RelationshipCoreCandidate(
            pair_id="pair-a",
            left_code_id="A",
            left_code_name="Awareness",
            right_code_id="T",
            right_code_name="Training",
            direction="right_to_left",
            relationship_family="enables",
            relationship_label="training enables awareness",
            rationale="Participants described training as a route to awareness.",
            evidence_passage_ids=["passage-1"],
            candidate_sha256="a" * 64,
        ),
        RelationshipCoreCandidate(
            pair_id="pair-b",
            left_code_id="A",
            left_code_name="Awareness",
            right_code_id="P",
            right_code_name="Publishing",
            direction="symmetric",
            relationship_family="associated_with",
            relationship_label="awareness accompanies publishing",
            rationale="The ideas appeared together but add no distinct explanation.",
            evidence_passage_ids=["passage-2"],
            candidate_sha256="b" * 64,
        ),
    ]


def test_schema_requires_every_relationship_and_resolves_system_identity() -> None:
    candidates = _candidates()
    response_model = core_output_schema(candidates, 3)
    parsed = response_model.model_validate(
        {
            "review_complete": True,
            "decisions": {
                "R001": {
                    "status": "core",
                    "core_role": "mechanism",
                    "research_question_indices": [2],
                    "selection_reason": "This explains an important awareness pathway.",
                },
                "R002": {"status": "catalog_only", "reason": "redundant"},
            },
        }
    )

    decisions = resolve_core_output(candidates, parsed, research_question_count=3)

    assert isinstance(decisions[0], CoreRelationshipDecision)
    assert decisions[0].pair_id == "pair-a"
    assert isinstance(decisions[1], CatalogOnlyRelationshipDecision)
    assert decisions[1].candidate_sha256 == "b" * 64


def test_schema_rejects_missing_relationship_and_unknown_rq() -> None:
    candidates = _candidates()
    response_model = core_output_schema(candidates, 3)
    try:
        response_model.model_validate(
            {
                "review_complete": True,
                "decisions": {
                    "R001": {
                        "status": "core",
                        "core_role": "mechanism",
                        "research_question_indices": [4],
                        "selection_reason": "Invalid RQ.",
                    }
                },
            }
        )
    except ValueError:
        pass
    else:
        raise AssertionError("Expected the strict schema to reject invalid coverage")


def test_core_decision_rejects_duplicate_or_unknown_research_questions() -> None:
    candidate = _candidates()[0]
    decision = CoreRelationshipDecision(
        pair_id=candidate.pair_id,
        candidate_sha256=candidate.candidate_sha256,
        status="core",
        core_role="mechanism",
        research_question_indices=[1],
        selection_reason="Distinct mechanism.",
    )
    assert (
        validate_relationship_core_decision(
            candidate, decision, research_question_count=3
        )
        is decision
    )

    for indices in ([1, 1], [4]):
        try:
            validate_relationship_core_decision(
                candidate,
                decision.model_copy(update={"research_question_indices": indices}),
                research_question_count=3,
            )
        except ValueError:
            pass
        else:
            raise AssertionError("Expected invalid RQ indices to fail")


def test_checkpoint_and_prompt_preserve_complete_catalog_contract() -> None:
    candidates = _candidates()
    decisions = [
        CoreRelationshipDecision(
            pair_id="pair-a",
            candidate_sha256="a" * 64,
            status="core",
            core_role="mechanism",
            research_question_indices=[2],
            selection_reason="Distinct mechanism.",
        ),
        CatalogOnlyRelationshipDecision(
            pair_id="pair-b",
            candidate_sha256="b" * 64,
            status="catalog_only",
            reason="redundant",
        ),
    ]
    checkpoint = RelationshipCoreCheckpoint(
        source_state_sha256="1" * 64,
        source_discovery_sha256="2" * 64,
        source_consolidation_sha256="3" * 64,
        analytic_goal_sha256="4" * 64,
        candidate_catalog_sha256=relationship_core_catalog_sha256(candidates),
        model_name="test/model",
        reasoning_effort="medium",
        trace_id="test/core",
        logical_call_id="llmcall-core",
        prompt_revision="test-v1",
        decisions=decisions,
    )

    assert len(checkpoint.decisions) == 2
    prompt = build_core_prompt(candidates, ["Definitions?", "Pathways?", "Variation?"])
    assert "smallest non-redundant" in prompt
    assert "number is not an occurrence count" in prompt
    assert "R001" in prompt and "R002" in prompt
