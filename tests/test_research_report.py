from copy import deepcopy

import pytest

from qc_clean.core.case_profiles import CaseProfilesRead
from qc_clean.core.proposition_evidence_audit import EvidenceAuditRead
from qc_clean.core.research_report import (
    AuditedClaimReference,
    CaseAssertionReference,
    RelationshipReference,
    ReportBlockProposal,
    ReportSemanticAudit,
    ReportSemanticDefect,
    ResearchQuestionProposal,
    ResearchReportPackage,
    alias_report_proposal_references,
    build_report_semantic_audit_prompt,
    build_research_report_correction_prompt,
    build_research_report_prompt,
    compile_report_candidate_catalog,
    merge_report_deterministic_defects,
    project_research_report,
    report_proposal_output_schema,
    resolve_report_proposal_references,
    validate_report_semantic_audit,
)
from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.plugins.api.public_demo_ui import render_public_research_report
from qc_clean.schemas.domain import (
    AnalyticGoal,
    Code,
    CodeApplication,
    CodeRelationship,
    Document,
    ProjectState,
)


STATE_HASH = "a" * 64
AUDIT_HASH = "b" * 64
PROFILE_HASH = "c" * 64


def _state() -> ProjectState:
    state = ProjectState(name="Report fixture")
    state.corpus.documents = [
        Document(
            id="doc-a", name="Interview A", content="Access makes work inspectable."
        ),
        Document(
            id="doc-b", name="Interview B", content="Open research is a better label."
        ),
    ]
    state.codebook.codes = [
        Code(
            id="ACCESS",
            name="Access",
            description="Access",
            semantic_definition="Access",
        ),
        Code(
            id="TERMS",
            name="Terminology",
            description="Terms",
            semantic_definition="Terms",
        ),
    ]
    state.code_applications = [
        CodeApplication(
            id="app-a",
            code_id="ACCESS",
            doc_id="doc-a",
            quote_text="Access makes work inspectable.",
        ),
        CodeApplication(
            id="app-b",
            code_id="TERMS",
            doc_id="doc-b",
            quote_text="Open research is a better label.",
        ),
    ]
    state.code_relationships = [
        CodeRelationship(
            id="rel-1",
            source_code_id="ACCESS",
            target_code_id="TERMS",
            relationship_type="qualifies",
            conditions=["Terminology changes the scope of openness."],
            consequences=["Definitions remain context dependent."],
        )
    ]
    state.last_run_analytic_goal = freeze_analytic_goal(
        AnalyticGoal(
            analytic_profile="qualitative_content_analysis",
            category_development="hybrid",
            research_questions=["How do participants define and delimit openness?"],
            intended_use="descriptive_mapping",
            requested_outputs=["case_comparison", "sourced_writeup"],
        ),
        trace_id="qualitative_coding/test/report",
    )
    return state


def _audit() -> EvidenceAuditRead:
    return EvidenceAuditRead.model_validate(
        {
            "schema_version": 1,
            "source_state_sha256": STATE_HASH,
            "model_name": "audit-model",
            "trace_id": "audit-trace",
            "propositions": [
                {
                    "proposition_id": "finding:0",
                    "proposition_kind": "key_finding",
                    "original_text": "Definitions emphasize access and inspection.",
                    "related_application_count": 1,
                    "related_passage_count": 1,
                    "coded_passage_count": 1,
                    "negative_case_passage_count": 0,
                    "related_document_count": 1,
                    "corpus_document_count": 2,
                    "supporting_codes": [
                        {
                            "code_id": "ACCESS",
                            "code_name": "Access",
                            "related_passage_count": 1,
                            "related_document_count": 1,
                        }
                    ],
                    "atomic_claims": [
                        {
                            "claim_id": "finding:0:atomic:1",
                            "text": "Participants define openness through access and inspectability.",
                            "corpus_frequency_wording": None,
                            "corpus_basis": None,
                            "selected_exemplars": [],
                            "dispositions": [
                                {
                                    "disposition": "supporting",
                                    "passages": [],
                                    "passage_count": 1,
                                    "document_count": 1,
                                },
                                {
                                    "disposition": "qualifying",
                                    "passages": [],
                                    "passage_count": 0,
                                    "document_count": 0,
                                },
                                {
                                    "disposition": "contradictory",
                                    "passages": [],
                                    "passage_count": 0,
                                    "document_count": 0,
                                },
                                {
                                    "disposition": "unrelated",
                                    "passages": [],
                                    "passage_count": 0,
                                    "document_count": 0,
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    )


def _profiles() -> CaseProfilesRead:
    return CaseProfilesRead.model_validate(
        {
            "schema_version": 1,
            "analytic_goal_sha256": _state().last_run_analytic_goal.goal_sha256,
            "model_name": "profile-model",
            "profiles": [
                {
                    "document_id": "doc-a",
                    "document_name": "Interview A",
                    "overview": "Defines openness through access.",
                    "emphasized_codes": [["ACCESS", "Access"]],
                    "positions": [
                        {
                            "assertion_id": "case:doc-a:position:1",
                            "text": "Access makes research inspectable.",
                            "codes": [["ACCESS", "Access"]],
                            "evidence": [
                                {
                                    "application_id": "app-a",
                                    "code_id": "ACCESS",
                                    "code_name": "Access",
                                    "quote_text": "Access makes work inspectable.",
                                    "speaker": None,
                                    "start_char": None,
                                    "emphasis": [],
                                }
                            ],
                        }
                    ],
                    "tensions": [],
                },
                {
                    "document_id": "doc-b",
                    "document_name": "Interview B",
                    "overview": "Qualifies the preferred terminology.",
                    "emphasized_codes": [["TERMS", "Terminology"]],
                    "positions": [],
                    "tensions": [
                        {
                            "assertion_id": "case:doc-b:tension:1",
                            "text": "Open research may be a better label.",
                            "codes": [["TERMS", "Terminology"]],
                            "evidence": [
                                {
                                    "application_id": "app-b",
                                    "code_id": "TERMS",
                                    "code_name": "Terminology",
                                    "quote_text": "Open research is a better label.",
                                    "speaker": None,
                                    "start_char": None,
                                    "emphasis": [],
                                }
                            ],
                        }
                    ],
                },
            ],
        }
    )


def _package() -> ResearchReportPackage:
    audited = AuditedClaimReference(claim_id="finding:0:atomic:1")
    case_a = CaseAssertionReference(assertion_id="case:doc-a:position:1")
    case_b = CaseAssertionReference(assertion_id="case:doc-b:tension:1")
    return ResearchReportPackage(
        coverage="partial",
        included_rq_indexes=[1],
        source_state_sha256=STATE_HASH,
        analytic_goal_sha256=_state().last_run_analytic_goal.goal_sha256,
        evidence_audit_sha256=AUDIT_HASH,
        case_profiles_sha256=PROFILE_HASH,
        model_name="fixture-model",
        reasoning_effort="medium",
        prompt_revision="report-v1",
        trace_ids=["fixture-trace"],
        sections=[
            ResearchQuestionProposal(
                rq_index=1,
                answer=ReportBlockProposal(
                    role="answer",
                    heading="Answer",
                    text="Participants define openness through access and inspectability.",
                    references=[audited],
                ),
                blocks=[
                    ReportBlockProposal(
                        role="finding",
                        heading="Access supports inspection",
                        text="Accessible materials make research decisions inspectable.",
                        references=[audited],
                    ),
                    ReportBlockProposal(
                        role="case_variation",
                        heading="How definitions differ",
                        text="One case stresses access while another qualifies the label itself.",
                        references=[case_a, case_b],
                    ),
                    ReportBlockProposal(
                        role="qualification",
                        heading="Terminology remains conditional",
                        text="Open research may fit some disciplinary identities better.",
                        references=[case_b],
                    ),
                    ReportBlockProposal(
                        role="relationship",
                        heading="Terminology qualifies access",
                        text="The preferred label changes how the scope of openness is understood.",
                        references=[
                            RelationshipReference(relationship_id="rel-1"),
                            audited,
                            case_b,
                        ],
                    ),
                ],
            )
        ],
    )


def _project(package: ResearchReportPackage | None = None):
    return project_research_report(
        package or _package(),
        _state(),
        _audit(),
        _profiles(),
        source_state_sha256=STATE_HASH,
        evidence_audit_sha256=AUDIT_HASH,
        case_profiles_sha256=PROFILE_HASH,
    )


def test_catalog_and_native_schema_preserve_complete_closed_identity_set() -> None:
    catalog = compile_report_candidate_catalog(
        _state(),
        _audit(),
        _profiles(),
        rq_index=1,
        source_state_sha256=STATE_HASH,
    )
    assert [item.claim_id for item in catalog.audited_claims] == ["finding:0:atomic:1"]
    assert {item.assertion_id for item in catalog.case_assertions} == {
        "case:doc-a:position:1",
        "case:doc-b:tension:1",
    }
    assert [item.relationship_id for item in catalog.relationships] == ["rel-1"]
    prompt = build_research_report_prompt(catalog)
    assert "COMPLETE COMPACT CATALOG" in prompt
    assert "at or below 450 characters" in prompt
    assert "exact current question" in prompt
    assert "answers another research question" in prompt
    assert "Exclude awareness pathways" not in prompt
    assert "one to three finding blocks" in prompt
    assert "analytically distinct meanings" in prompt
    assert "silently audit every sentence and reference" in prompt
    assert "every sentence and independent clause" in prompt
    assert "each selected reference must support a clause actually written" in prompt
    assert "say less rather than filling the gap" in prompt
    assert "never copy an entire catalog group" in prompt
    assert "aliases only in the structured references arrays" in prompt
    assert "exactly one relationship plus at least one independent" in prompt
    assert "a=[claim_ref, proposition_kind" in prompt
    assert "c=[case_ref, document_ref" in prompt
    assert "case:doc-a:position:1" not in prompt
    assert '"C1","D1","position"' in prompt
    assert "Access makes work inspectable." not in prompt

    schema = report_proposal_output_schema(catalog)
    aliased = alias_report_proposal_references(_package().sections[0], catalog)
    parsed = schema.model_validate(aliased)
    resolved = resolve_report_proposal_references(parsed, catalog)
    assert resolved == _package().sections[0]
    assert parsed.rq_index == 1
    invalid = deepcopy(aliased)
    invalid["answer"]["references"][0]["claim_id"] = "unknown"
    with pytest.raises(ValueError):
        schema.model_validate(invalid)
    invalid_role_reference = deepcopy(aliased)
    invalid_role_reference["blocks"].insert(
        0,
        {
            "role": "finding",
            "heading": "Invalid finding",
            "text": "This finding cites only a case assertion.",
            "references": [{"kind": "case_assertion", "assertion_id": "C1"}],
        },
    )
    with pytest.raises(ValueError):
        schema.model_validate(invalid_role_reference)

    excessive_findings = deepcopy(aliased)
    finding = {
        "role": "finding",
        "heading": "Additional finding",
        "text": "This statement uses one audited claim.",
        "references": deepcopy(aliased["answer"]["references"]),
    }
    excessive_findings["blocks"].extend(
        [finding, deepcopy(finding), deepcopy(finding)]
    )
    with pytest.raises(ValueError, match="between one and three finding blocks"):
        schema.model_validate(excessive_findings)

    leaked_document_alias = deepcopy(aliased)
    leaked_document_alias["answer"]["text"] = "D1 supplies the evidence."
    parsed_with_leak = schema.model_validate(leaked_document_alias)
    with pytest.raises(ValueError, match="provider reference aliases: D1"):
        resolve_report_proposal_references(parsed_with_leak, catalog)

    final_schema = report_proposal_output_schema(
        catalog,
        conclusion_policy="required",
    )
    missing_conclusion = deepcopy(aliased)
    with pytest.raises(ValueError, match="concluding block last"):
        final_schema.model_validate(missing_conclusion)
    conclusion_prompt = build_research_report_prompt(
        catalog,
        conclusion_policy="required",
    )
    assert "exactly one conclusion block" in conclusion_prompt


def test_semantic_audit_uses_only_selected_records_and_fails_closed() -> None:
    catalog = compile_report_candidate_catalog(
        _state(),
        _audit(),
        _profiles(),
        rq_index=1,
        source_state_sha256=STATE_HASH,
    )
    proposal = report_proposal_output_schema(catalog).model_validate(
        alias_report_proposal_references(_package().sections[0], catalog)
    )
    prompt = build_report_semantic_audit_prompt(
        proposal,
        catalog,
        all_research_questions=[
            "How do participants define and delimit openness?",
            "How did awareness develop?",
        ],
    )

    assert "selected source materially supports" in prompt
    assert "Every sentence and independent clause" in prompt
    assert "ALL DECLARED RESEARCH QUESTIONS" in prompt
    assert '"claim_ref": "A1"' in prompt
    assert '"case_ref": "C1"' in prompt
    assert '"relationship_ref": "R1"' in prompt

    valid = ReportSemanticAudit(is_valid=True, defects=[])
    validate_report_semantic_audit(valid, proposal)
    invalid = ReportSemanticAudit(
        is_valid=False,
        defects=[
            ReportSemanticDefect(
                location="answer",
                defect_kind="unsupported_clause",
                problematic_text="unsupported wording",
                explanation="The selected claim does not state this clause.",
            )
        ],
    )
    correction = build_research_report_correction_prompt(catalog, proposal, invalid)
    assert "failed an independent semantic audit" in correction
    assert "Preserve every unlisted location" in correction
    assert "unsupported wording" in correction

    unknown_location = invalid.model_copy(deep=True)
    unknown_location.defects[0].location = "block_99"
    with pytest.raises(ValueError, match="unknown locations"):
        validate_report_semantic_audit(unknown_location, proposal)
    with pytest.raises(ValueError, match="valid semantic audit has no defects"):
        ReportSemanticAudit(is_valid=True, defects=invalid.defects)

    leaked = proposal.model_copy(deep=True)
    leaked.blocks[0].text = "D1 supplies the first case."
    merged = merge_report_deterministic_defects(valid, leaked, catalog)
    assert merged.is_valid is False
    assert merged.defects[0].location == "block_1"
    assert merged.defects[0].defect_kind == "reference_identity_leakage"


def test_rq1_fixture_projects_with_shared_order_and_source_links() -> None:
    read = _project()
    assert read.coverage == "partial"
    assert read.reasoning_effort == "medium"
    assert read.corpus_scope.document_count == 2
    assert read.analytic_goal.category_development == "hybrid"
    assert (
        read.sections[0].question_text
        == "How do participants define and delimit openness?"
    )
    assert [block.role for block in read.sections[0].blocks] == [
        "finding",
        "case_variation",
        "qualification",
        "relationship",
    ]
    assert (
        "/public/example/evidence-audit/finding%3A0"
        in read.sections[0].answer.references[0].href
    )
    assert (
        "/public/example/cases/doc-a#case%3Adoc-a%3Aposition%3A1"
        in read.sections[0].blocks[1].references[0].href
    )
    assert "Participants define openness" in read.markdown
    assert "## Report basis" in read.markdown
    assert "- Generation model: fixture-model" in read.markdown
    assert "- Thinking level: medium" in read.markdown
    assert "[Participants define openness" in read.markdown
    html = render_public_research_report(read)
    assert "Research report" in html
    assert "Partial report · RQ1 of 1" in html
    assert "How definitions differ" in html
    assert "Medium</strong> thinking level" in html
    assert html.index("How definitions differ") < html.index(
        "Terminology remains conditional"
    )
    assert "View source evidence" in html


def test_complete_report_renders_question_contents_and_sequential_navigation() -> None:
    partial = _project()
    base = partial.sections[0]
    complete = partial.model_copy(
        deep=True,
        update={
            "coverage": "complete",
            "included_rq_indexes": [1, 2, 3],
            "total_research_questions": 3,
            "sections": [
                base.model_copy(
                    deep=True,
                    update={"rq_index": index, "question_text": f"Question {index}?"},
                )
                for index in (1, 2, 3)
            ],
        },
    )

    html = render_public_research_report(complete)

    assert 'aria-label="Research question contents"' in html
    assert 'href="#rq-1"><strong>RQ1</strong> Question 1?</a>' in html
    assert 'href="#rq-2"><strong>RQ2</strong> Question 2?</a>' in html
    assert 'href="#rq-3"><strong>RQ3</strong> Question 3?</a>' in html
    assert html.count('href="#report-contents">↑ Report contents</a>') == 3
    assert html.count("Next: Research question 2 →") == 1
    assert html.count("Next: Research question 3 →") == 1


def test_partial_report_does_not_render_redundant_question_contents() -> None:
    html = render_public_research_report(_project())
    assert 'aria-label="Research question contents"' not in html
    assert "↑ Report contents" not in html


@pytest.mark.parametrize(
    "mutation, message",
    [
        (
            lambda package: package.sections[0].answer.references.__setitem__(
                0, AuditedClaimReference(claim_id="missing")
            ),
            "unknown audited claim",
        ),
        (
            lambda package: (
                package.sections[0]
                .blocks[1]
                .references.__setitem__(
                    1, CaseAssertionReference(assertion_id="case:doc-a:position:1")
                )
            ),
            "distinct documents",
        ),
        (
            lambda package: setattr(
                package.sections[0].blocks[3],
                "references",
                [RelationshipReference(relationship_id="rel-1")],
            ),
            "independently evidence-bearing",
        ),
        (
            lambda package: setattr(
                package.sections[0].blocks[2],
                "references",
                [CaseAssertionReference(assertion_id="case:doc-a:position:1")],
            ),
            "tension or qualifying",
        ),
        (lambda package: setattr(package, "coverage", "complete"), "conclusion"),
        (
            lambda package: setattr(
                package.sections[0].answer, "text", "Supported by finding:0:atomic:1."
            ),
            "internal reference IDs",
        ),
    ],
)
def test_report_role_and_coverage_rules_fail_closed(mutation, message: str) -> None:
    package = deepcopy(_package())
    mutation(package)
    with pytest.raises(ValueError, match=message):
        _project(package)


def test_report_artifact_hash_drift_fails_before_projection() -> None:
    with pytest.raises(ValueError, match="evidence-audit hash mismatch"):
        project_research_report(
            _package(),
            _state(),
            _audit(),
            _profiles(),
            source_state_sha256=STATE_HASH,
            evidence_audit_sha256="d" * 64,
            case_profiles_sha256=PROFILE_HASH,
        )


def test_report_renderer_escapes_model_owned_text() -> None:
    package = _package()
    package.sections[0].blocks[0].text = "<script>alert('report')</script>"
    html = render_public_research_report(_project(package))
    assert "<script>alert" not in html
    assert "&lt;script&gt;alert" in html
