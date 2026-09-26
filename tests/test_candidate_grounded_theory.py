from pathlib import Path

from qc_clean.core.candidate_grounded_theory import (
    CandidateGroundedTheoryPackage,
    CandidateGroundedTheoryProposal,
    CandidateTheoryRun,
    TheoryCategory,
    TheoryGap,
    TheoryMemo,
    TheoryProposition,
    TheoryRelationship,
    project_candidate_grounded_theory,
)
from qc_clean.core.public_demo import load_public_example
from qc_clean.plugins.api.public_demo_ui import (
    render_public_candidate_grounded_theory,
)
from qc_clean.core.theory_quality_audit import (
    TheoryChallengeDisposition,
    TheoryQualityAuditProposal,
    TheoryPropositionAudit,
    TheoryQualityAuditPackage,
    TheoryRevisionProposal,
    TheoryRevisionRun,
    project_theory_proposition_candidate_set,
    project_theory_quality_audit,
    validate_theory_revision_proposal,
)


ROOT = Path(__file__).resolve().parents[1] / "public_demo_assets" / "open_science"


def _package():
    _manifest, state = load_public_example(ROOT)
    evidence = [item.id for item in state.code_applications[:20]]
    names = [
        "Conditional openness",
        "Practical capability",
        "Local support",
        "Sustained practice",
    ]
    return state, CandidateGroundedTheoryPackage(
        source_state_sha256="a" * 64,
        analytic_goal_sha256=state.last_run_analytic_goal.goal_sha256,
        source_analytic_depth_sha256="b" * 64,
        source_participant_typology_sha256="c" * 64,
        source_relationship_audit_sha256="d" * 64,
        run=CandidateTheoryRun(
            generation_mode="deterministic_recovery",
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/theory",
            logical_call_id="logical-test",
            prompt_revision="test-v1",
            repair_note="Test fixture",
        ),
        proposal=CandidateGroundedTheoryProposal(
            title="Making openness workable",
            central_process="Moving from support for openness to situated practice.",
            theory_in_one_sentence="Researchers sustain openness when capability and support make conditional sharing workable.",
            categories=[
                TheoryCategory(
                    name=name,
                    is_core=index == 0,
                    definition=f"Definition of {name}.",
                    explanatory_role=f"How {name} contributes to the process.",
                    properties=["property"],
                    dimensions=["low to high"],
                    evidence_application_ids=evidence[index : index + 2],
                )
                for index, name in enumerate(names)
            ],
            relationships=[
                TheoryRelationship(
                    source_category_index=index + 1,
                    relation_type="enables",
                    target_category_index=(index + 1) % len(names) + 1,
                    explanation="The source category makes the target more feasible.",
                    scope_conditions=["When resources are available"],
                    supporting_application_ids=evidence[index + 4 : index + 6],
                )
                for index in range(4)
            ],
            propositions=[
                TheoryProposition(
                    statement=f"Proposition {index + 1} links support to practice.",
                    category_indices=[1, 2],
                    supporting_application_ids=evidence[index + 8 : index + 10],
                )
                for index in range(3)
            ],
            analytic_memos=[
                TheoryMemo(
                    title=f"Comparison {index + 1}",
                    category_indices=[1, 2],
                    comparison="Compared cases with direct and constrained sharing.",
                    analytic_decision="Retained conditionality as part of the explanation.",
                    uncertainty="The fixed corpus cannot show later change.",
                    evidence_application_ids=evidence[index + 12 : index + 14],
                )
                for index in range(2)
            ],
            adequacy_gaps=[
                TheoryGap(
                    category_indices=[1],
                    unresolved_question="Does the process persist after institutional support changes?",
                    why_it_matters="It distinguishes temporary compliance from sustained practice.",
                    suggested_next_case_or_data="A longitudinal case after a policy or funding change.",
                )
            ],
            integrative_narrative="Conditional openness connects values, capability, support, and sustained practice.",
        ),
    )


def test_candidate_theory_projects_to_exact_evidence_and_renders():
    state, package = _package()
    theory = project_candidate_grounded_theory(
        state,
        package,
        source_state_sha256="a" * 64,
        analytic_depth_sha256="b" * 64,
        participant_typology_sha256="c" * 64,
        relationship_audit_sha256="d" * 64,
    )
    assert theory.core_category == "Conditional openness"
    assert theory.relationships[0].source_category == "Conditional openness"
    assert theory.categories[0].evidence[0].quote_text
    assert (
        theory.categories[0].evidence[0].application_id == state.code_applications[0].id
    )

    html = render_public_candidate_grounded_theory(theory)
    assert "Theory in one sentence" in html
    assert "Candidate grounded theory from the fixed corpus" in html
    assert "/public/example/cases/" in html
    assert "/public/example/codes/" in html
    assert "What evidence would develop the theory next" in html


def test_candidate_theory_rejects_category_position_outside_declared_list():
    _state, package = _package()
    payload = package.model_dump(mode="json")
    payload["proposal"]["relationships"][0]["source_category_index"] = 99

    try:
        CandidateGroundedTheoryPackage.model_validate(payload)
    except ValueError as error:
        assert "out-of-range category positions" in str(error)
    else:
        raise AssertionError("Expected an out-of-range category reference to fail")


def test_theory_quality_audit_reviews_complete_category_linked_candidate_pools():
    state, theory = _package()
    candidate_sets = [
        project_theory_proposition_candidate_set(state, theory, index)
        for index in range(len(theory.proposal.propositions))
    ]
    audit = TheoryQualityAuditPackage(
        source_state_sha256="a" * 64,
        source_candidate_theory_sha256="d" * 64,
        model_name="test/model",
        reasoning_effort="none",
        trace_id="test/theory-quality",
        prompt_revision="test-v1",
        proposition_audits=[
            TheoryPropositionAudit(
                proposition_id=item.proposition_id,
                candidate_set_sha256=item.candidate_set_sha256,
                supporting_passage_ids=[item.passages[0].passage_id],
                fit_status="well_supported",
                fit_rationale="The selected source passage directly expresses the proposition.",
                stated_condition="When the named support is present.",
                stated_process_or_response="Researchers act on that support.",
                stated_consequence="Practice becomes feasible.",
                workability_status="complete_explanatory_proposition",
                variation_summary="The fixed fixture cannot establish further variation.",
                revision_action="retain",
                revision_rationale="The proposition remains source-linked.",
            )
            for item in candidate_sets
        ],
    )
    first_audit = audit.proposition_audits[0]
    first_audit.proposed_revision = TheoryRevisionProposal(
        proposition_id=first_audit.proposition_id,
        candidate_set_sha256=first_audit.candidate_set_sha256,
        revision_action=first_audit.revision_action,
        original_statement=candidate_sets[0].statement,
        revised_statement=(
            "Proposition 1 links support to practice while preserving the stated condition."
        ),
        change_summary="Makes the condition explicit.",
        retained_logic="Support still enables practice.",
        supporting_passage_ids=first_audit.supporting_passage_ids,
        run=TheoryRevisionRun(
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/theory-revision",
            prompt_revision="test-v1",
        ),
    )
    read = project_theory_quality_audit(
        state,
        theory,
        audit,
        source_state_sha256="a" * 64,
        source_candidate_theory_sha256="d" * 64,
    )
    assert len(read.propositions) == 3
    assert read.propositions[0].candidate_passage_count >= 1
    assert {
        item.disposition for item in read.propositions[0].dispositions
    } == {"supporting", "qualifying", "contradictory", "unrelated"}
    html = render_public_candidate_grounded_theory(
        project_candidate_grounded_theory(
            state,
            theory,
            source_state_sha256="a" * 64,
            analytic_depth_sha256="b" * 64,
            participant_typology_sha256="c" * 64,
            relationship_audit_sha256="d" * 64,
        ),
        read,
    )
    assert "Evidence-steppable theory-quality audit" in html
    assert "Other reviewed" in html
    assert "Theory Lab · proposed revision" in html
    assert "Original proposition" in html
    assert "Proposed proposition" in html
    assert "test/model with medium thinking" in html


def test_theory_revision_rejects_evidence_outside_accepted_disposition():
    state, theory = _package()
    candidate_set = project_theory_proposition_candidate_set(state, theory, 0)
    audit = TheoryPropositionAudit(
        proposition_id=candidate_set.proposition_id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        supporting_passage_ids=[candidate_set.passages[0].passage_id],
        qualifying_passage_ids=[candidate_set.passages[1].passage_id],
        fit_status="qualified",
        fit_rationale="The proposition is supported with a source-bound condition.",
        stated_condition="When support is available.",
        stated_process_or_response="Researchers respond.",
        stated_consequence="Practice becomes feasible.",
        workability_status="complete_explanatory_proposition",
        variation_summary="The condition varies across cases.",
        revision_action="narrow",
        revision_rationale="The condition must be explicit.",
    )
    proposal = TheoryRevisionProposal(
        proposition_id=candidate_set.proposition_id,
        candidate_set_sha256=candidate_set.candidate_set_sha256,
        revision_action="narrow",
        original_statement=candidate_set.statement,
        revised_statement="Support enables practice when it is locally available.",
        change_summary="Adds the observed condition.",
        retained_logic="Support still enables practice.",
        supporting_passage_ids=[candidate_set.passages[1].passage_id],
        qualifying_passage_ids=[candidate_set.passages[1].passage_id],
        run=TheoryRevisionRun(
            model_name="test/model",
            reasoning_effort="medium",
            trace_id="test/reject-disposition",
            prompt_revision="test-v1",
        ),
    )
    try:
        validate_theory_revision_proposal(candidate_set, audit, proposal)
    except ValueError as error:
        assert "outside the accepted audit" in str(error)
    else:
        raise AssertionError("Expected evidence disposition drift to fail")


def test_theory_quality_audit_rejects_conflicting_challenge_labels():
    try:
        TheoryQualityAuditProposal(
            candidate_set_sha256="a" * 64,
            review_complete=True,
            supporting_passage_ids=["P001"],
            challenging_evidence=[
                TheoryChallengeDisposition(passage_id="P002", disposition="qualifying"),
                TheoryChallengeDisposition(passage_id="P002", disposition="contradictory"),
            ],
            fit_status="qualified",
            fit_rationale="A source-bound qualification applies.",
            stated_condition="When the condition holds.",
            stated_process_or_response="Actors respond.",
            stated_consequence="An outcome follows.",
            workability_status="complete_explanatory_proposition",
            variation_summary="Variation is explicit.",
            revision_action="narrow",
            revision_rationale="The proposition needs a condition.",
        )
    except ValueError as error:
        assert "both qualifying and contradictory" in str(error)
    else:
        raise AssertionError("Expected conflicting challenge labels to fail")


def test_theory_quality_audit_rejects_missing_category_evidence_before_projection():
    state, theory = _package()
    payload = theory.model_dump(mode="json")
    payload["proposal"]["categories"][0]["evidence_application_ids"][0] = "missing"
    invalid = CandidateGroundedTheoryPackage.model_validate(payload)
    try:
        project_theory_proposition_candidate_set(state, invalid, 0)
    except ValueError as error:
        assert "missing category evidence" in str(error)
    else:
        raise AssertionError("Expected missing category evidence to fail")
