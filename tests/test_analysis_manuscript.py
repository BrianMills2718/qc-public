from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from qc_clean.core.analysis_manuscript import (
    AnalysisManuscriptPackage,
    AnalysisManuscriptProposal,
    ManuscriptParagraphProposal,
    ManuscriptSectionProposal,
    ManuscriptSemanticAudit,
    ManuscriptSemanticDefect,
    apply_manuscript_paragraph_corrections,
    apply_audited_manuscript_corrections,
    attach_quote_source_references,
    build_manuscript_audit_prompt,
    build_manuscript_correction_prompt,
    build_manuscript_prompt,
    build_targeted_manuscript_correction_prompt,
    compile_manuscript_audit_output,
    compile_manuscript_source_catalog,
    iter_proposal_paragraphs,
    manuscript_audit_output_schema,
    manuscript_correction_output_schema,
    manuscript_output_schema,
    merge_deterministic_manuscript_defects,
    project_analysis_manuscript,
)
from qc_clean.core.public_demo import (
    PublicExampleManifest,
    load_public_example,
    load_public_relationship_evidence_audit,
    load_public_research_report,
)


def _package_root() -> Path:
    return Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"


def _catalog():
    root = _package_root()
    _, state = load_public_example(root)
    return compile_manuscript_source_catalog(
        load_public_research_report(root, state),
        load_public_relationship_evidence_audit(root, state),
        state,
    )


def _paragraph(text: str, *aliases: str) -> ManuscriptParagraphProposal:
    return ManuscriptParagraphProposal(text=text, reference_aliases=list(aliases))


def _proposal() -> AnalysisManuscriptProposal:
    return AnalysisManuscriptProposal(
        title="Conditional openness and disciplinary variation in linguistics",
        abstract=_paragraph(
            "Interview accounts framed openness as access and reviewability while "
            "also describing ethical, legal, and practical conditions that make "
            "sharing a continuum rather than an unrestricted requirement.",
            "RQ1_ANSWER",
            "RQ1_BLOCK_2",
        ),
        keywords=[
            "open science",
            "linguistics",
            "qualitative analysis",
            "research transparency",
        ],
        introduction=ManuscriptSectionProposal(
            heading="Introduction",
            paragraphs=[
                _paragraph(
                    "The analysis examines how linguists define openness, how awareness "
                    "develops, and how disciplinary settings condition the feasibility "
                    "and form of open practices across the interview corpus.",
                    "RQ1_ANSWER",
                    "RQ2_ANSWER",
                    "RQ3_ANSWER",
                )
            ],
        ),
        results=[
            ManuscriptSectionProposal(
                heading="Openness as access and inspectability",
                paragraphs=[
                    _paragraph(
                        "Participants described openness through accessible outputs and "
                        "inspectable decisions, while treating sensitive materials and "
                        "copyright restrictions as reasons for conditional access.",
                        "RQ1_ANSWER",
                        "RQ1_BLOCK_2",
                    )
                ],
            ),
            ManuscriptSectionProposal(
                heading="Awareness through local pathways",
                paragraphs=[
                    _paragraph(
                        "Awareness developed through supervisors, peers, libraries, "
                        "training, and practical encounters with unavailable materials "
                        "rather than through one uniform disciplinary route.",
                        "RQ2_ANSWER",
                    )
                ],
            ),
            ManuscriptSectionProposal(
                heading="Disciplinary conditions and implementation",
                paragraphs=[
                    _paragraph(
                        "Implementation varied with data type, research purpose, local "
                        "norms, infrastructure, incentives, and the labor required to "
                        "prepare materials for responsible reuse.",
                        "RQ3_ANSWER",
                    )
                ],
            ),
        ],
        discussion=ManuscriptSectionProposal(
            heading="Discussion",
            paragraphs=[
                _paragraph(
                    "Together, the accounts position openness as a negotiated practice "
                    "whose practical form depends on both normative commitments and the "
                    "conditions under which evidence can be shared and interpreted.",
                    "RQ1_ANSWER",
                    "RQ3_ANSWER",
                )
            ],
        ),
        limitations=ManuscriptSectionProposal(
            heading="Limitations",
            paragraphs=[
                _paragraph(
                    "The interview corpus supports an interpretive account of reported "
                    "experiences and perceptions, but it does not establish prevalence "
                    "across linguistics or causal effects of particular practices.",
                    "RQ1_BLOCK_2",
                    "RQ3_ANSWER",
                )
            ],
        ),
        conclusion=ManuscriptSectionProposal(
            heading="Conclusion",
            paragraphs=[
                _paragraph(
                    "Open practice in linguistics is best understood as evidence access "
                    "and decision transparency implemented through context-sensitive "
                    "forms of sharing, support, and institutional alignment.",
                    "RQ1_ANSWER",
                    "RQ2_ANSWER",
                    "RQ3_ANSWER",
                )
            ],
        ),
    )


def test_manuscript_catalog_and_prompt_exclude_human_paper_content() -> None:
    catalog = _catalog()
    prompt = build_manuscript_prompt(catalog)

    assert len(catalog.references) > 35
    assert {item.kind for item in catalog.references} == {
        "report_block",
        "relationship",
        "negative_case",
    }
    assert len(
        [item for item in catalog.references if item.kind == "negative_case"]
    ) == 5
    assert len([item for item in catalog.quotes if item.alias.startswith("NEG_")]) == 5
    assert len(catalog.quotes) > 45
    assert all(len(item.quote_text) <= 700 for item in catalog.quotes)
    assert "Elen Le Foll" not in prompt
    assert "public_comparison" not in prompt
    assert "source_catalog" in prompt
    assert "quote_catalog" in prompt
    assert "declared population" in prompt
    assert "five to eight integrated results sections" in prompt
    assert "Build an explanatory argument rather than a list of themes" in prompt
    assert "juxtapose materially different cases" in prompt
    assert "at least three paragraphs with analytic_role=cross_case_contrast" in prompt
    assert "at least two paragraphs with analytic_role=negative_case_integration" in prompt


def test_manuscript_native_schema_rejects_unknown_reference_alias() -> None:
    catalog = _catalog()
    schema = manuscript_output_schema(catalog)
    payload = _proposal().model_dump(mode="json")
    payload["abstract"]["analytic_role"] = "synthesis"
    for section_name in ("introduction", "discussion", "limitations", "conclusion"):
        for paragraph in payload[section_name]["paragraphs"]:
            paragraph["analytic_role"] = "context"
    for section in payload["results"]:
        for paragraph in section["paragraphs"]:
            paragraph["analytic_role"] = "finding"
    payload["abstract"]["reference_aliases"] = ["NOT_IN_CATALOG"]

    with pytest.raises(ValidationError):
        schema.model_validate(payload)


def test_selected_quote_gets_one_known_parent_source() -> None:
    catalog = _catalog()
    selected_quote = catalog.quotes[0]
    proposal = _proposal()
    proposal.results[0].paragraphs[0].quote_aliases = [selected_quote.alias]

    normalized = attach_quote_source_references(proposal, catalog)
    paragraph = normalized.results[0].paragraphs[0]

    assert set(paragraph.reference_aliases).intersection(
        selected_quote.source_reference_aliases
    )
    assert len(paragraph.reference_aliases) == 3


def test_audit_schema_requires_canonical_location() -> None:
    proposal = _proposal()
    schema = manuscript_audit_output_schema(proposal)
    paragraphs = [
        {"location": location, "is_valid": True, "defects": []}
        for location, _ in iter_proposal_paragraphs(proposal)
    ]

    parsed = schema.model_validate({"paragraphs": paragraphs})

    assert compile_manuscript_audit_output(parsed).is_valid

    with pytest.raises(ValidationError):
        schema.model_validate({"paragraphs": paragraphs[:-1]})

    paragraphs[0]["location"] = "Results > vague prose location"
    with pytest.raises(ValidationError):
        schema.model_validate({"paragraphs": paragraphs})


def test_targeted_correction_returns_and_changes_only_audited_paragraph() -> None:
    prior = _proposal()
    audit = ManuscriptSemanticAudit(
        is_valid=False,
        defects=[
            ManuscriptSemanticDefect(
                location="results:0:0",
                defect_kind="unsupported_clause",
                problematic_text="Prior claim.",
                explanation="The claim needs narrowing.",
            )
        ],
    )
    corrected_text = (
        "This corrected paragraph now makes a narrower evidence-supported claim about "
        "how participants described access and reviewability in their accounts."
    )
    corrected_paragraph = prior.results[0].paragraphs[0].model_copy(
        update={"text": corrected_text, "analytic_role": "finding"}
    )
    schema = manuscript_correction_output_schema(prior, audit, _catalog())
    parsed = schema.model_validate(
        {
            "corrections": [
                {
                    "location": "results:0:0",
                    "paragraph": corrected_paragraph.model_dump(mode="json"),
                }
            ]
        }
    )

    merged = apply_manuscript_paragraph_corrections(prior, parsed)

    assert merged.results[0].paragraphs[0].text == corrected_text
    assert merged.results[1].paragraphs[0].text == prior.results[1].paragraphs[0].text
    with pytest.raises(ValidationError):
        schema.model_validate({"corrections": []})


def test_correction_changes_only_audited_paragraph() -> None:
    prior = _proposal()
    corrected = prior.model_copy(deep=True)
    corrected.title = "A changed title that must not escape the audited paragraph"
    corrected.results[0].paragraphs[0].text = (
        "This corrected paragraph now makes a narrower evidence-supported claim about "
        "how participants described access and reviewability in their accounts."
    )
    corrected.results[1].paragraphs[0].text = (
        "This unrelated paragraph was silently changed and must be discarded by the seam."
    )
    audit = ManuscriptSemanticAudit(
        is_valid=False,
        defects=[
            ManuscriptSemanticDefect(
                location="results:0:0",
                defect_kind="unsupported_clause",
                problematic_text="Prior claim.",
                explanation="The claim needs narrowing.",
            )
        ],
    )

    merged = apply_audited_manuscript_corrections(prior, corrected, audit)

    assert merged.title == prior.title
    assert (
        merged.results[0].paragraphs[0].text
        == corrected.results[0].paragraphs[0].text
    )
    assert merged.results[1].paragraphs[0].text == prior.results[1].paragraphs[0].text


def test_manuscript_audit_requires_declared_cross_case_and_negative_case_depth() -> None:
    proposal = _proposal()
    proposal = proposal.model_copy(
        update={
            "results": [
                section.model_copy(
                    update={
                        "paragraphs": [
                            paragraph.model_copy(update={"analytic_role": "finding"})
                            for paragraph in section.paragraphs
                        ]
                    }
                )
                for section in proposal.results
            ]
        }
    )
    audit = merge_deterministic_manuscript_defects(
        ManuscriptSemanticAudit(is_valid=True, defects=[]), proposal, _catalog()
    )

    assert {item.defect_kind for item in audit.defects}.issuperset(
        {
            "missing_cross_case_integration",
            "missing_negative_case_integration",
        }
    )


def test_manuscript_audit_uses_only_selected_sources_and_requests_all_defects() -> None:
    proposal = _proposal()
    prompt = build_manuscript_audit_prompt(proposal, _catalog())

    assert "RQ1_ANSWER" in prompt
    assert "REL_35" not in prompt
    assert "one verdict for every supplied paragraph location" in prompt


def test_targeted_correction_prompt_excludes_unaudited_manuscript() -> None:
    proposal = _proposal()
    audit = ManuscriptSemanticAudit(
        is_valid=False,
        defects=[
            ManuscriptSemanticDefect(
                location="abstract",
                defect_kind="overclaim",
                problematic_text="Participants always agreed.",
                explanation="Selected evidence does not support a universal claim.",
            )
        ],
    )

    prompt = build_targeted_manuscript_correction_prompt(
        proposal, audit, _catalog()
    )
    full_prompt = build_manuscript_correction_prompt(proposal, audit, _catalog())

    assert proposal.abstract.text in prompt
    assert proposal.results[0].paragraphs[0].text not in prompt
    assert len(prompt) < len(full_prompt) / 2


def test_prose_only_correction_preserves_sources_without_full_catalog() -> None:
    proposal = _proposal()
    audit = ManuscriptSemanticAudit(
        is_valid=False,
        defects=[
            ManuscriptSemanticDefect(
                location="abstract",
                defect_kind="overclaim",
                problematic_text="Participants always agreed.",
                explanation="Selected evidence does not support a universal claim.",
            )
        ],
    )

    prompt = build_manuscript_correction_prompt(proposal, audit, _catalog())

    assert "Preserve every reference_aliases and quote_aliases array exactly" in prompt
    assert "REL_35" not in prompt


def test_structural_correction_can_search_complete_catalog() -> None:
    proposal = _proposal()
    audit = ManuscriptSemanticAudit(
        is_valid=False,
        defects=[
            ManuscriptSemanticDefect(
                location="results",
                defect_kind="missing_negative_case_integration",
                problematic_text="No integrated negative cases.",
                explanation="Two distinct negative cases are required.",
            )
        ],
    )

    prompt = build_manuscript_correction_prompt(proposal, audit, _catalog())

    assert "complete catalog is supplied" in prompt
    assert "REL_35" in prompt

def test_manuscript_package_accepts_full_two_correction_trace() -> None:
    package = AnalysisManuscriptPackage(
        schema_version=1,
        source_state_sha256="a" * 64,
        analytic_goal_sha256="b" * 64,
        research_report_sha256="c" * 64,
        relationship_core_sha256="d" * 64,
        model_name="fixture-model",
        reasoning_effort="medium",
        prompt_revision="fixture-v1",
        trace_ids=[f"trace-{index}" for index in range(6)],
        logical_call_ids=[f"call-{index}" for index in range(6)],
        proposal=_proposal(),
        semantic_audit=ManuscriptSemanticAudit(is_valid=True, defects=[]),
    )

    assert len(package.trace_ids) == 6


def test_manuscript_projection_is_hash_bound_and_source_linked() -> None:
    root = _package_root()
    manifest = PublicExampleManifest.model_validate_json(
        (root / "public_example.json").read_bytes()
    )
    _, state = load_public_example(root)
    goal_record = state.last_run_analytic_goal
    assert goal_record is not None
    assert manifest.research_report_sha256
    assert manifest.relationship_core_sha256
    catalog = _catalog()
    package = AnalysisManuscriptPackage(
        source_state_sha256=manifest.state_sha256,
        analytic_goal_sha256=goal_record.goal_sha256,
        research_report_sha256=manifest.research_report_sha256,
        relationship_core_sha256=manifest.relationship_core_sha256,
        model_name="codex/gpt-5.6-luna",
        reasoning_effort="high",
        prompt_revision="test-v1",
        trace_ids=["test/manuscript/generate", "test/manuscript/verify"],
        logical_call_ids=["call-generate", "call-verify"],
        proposal=_proposal(),
        semantic_audit=ManuscriptSemanticAudit(is_valid=True, defects=[]),
    )

    read = project_analysis_manuscript(
        package,
        catalog,
        source_state_sha256=manifest.state_sha256,
        analytic_goal_sha256=goal_record.goal_sha256,
        research_report_sha256=manifest.research_report_sha256,
        relationship_core_sha256=manifest.relationship_core_sha256,
    )

    assert read.title == package.proposal.title
    assert len(read.results) == 3
    assert read.input_policy == "qc_artifacts_only_no_human_paper"
    assert read.appendix
    assert all(item.evidence_links for item in read.appendix)
    assert "## Source-linked analytic appendix" in read.markdown


def test_deterministic_manuscript_audit_detects_comparison_leakage() -> None:
    proposal = _proposal()
    proposal = proposal.model_copy(
        update={
            "abstract": proposal.abstract.model_copy(
                update={
                    "text": (
                        "Compared with the human analysis, this manuscript provides "
                        "a broader account of openness and disciplinary variation."
                    )
                }
            )
        }
    )
    audit = merge_deterministic_manuscript_defects(
        ManuscriptSemanticAudit(is_valid=True, defects=[]),
        proposal,
        _catalog(),
    )

    assert audit.is_valid is False
    assert any(item.defect_kind == "comparison_leakage" for item in audit.defects)


def test_semantic_defect_accepts_human_readable_paragraph_location() -> None:
    location = (
        "Results, Related vocabularies and overlapping scopes, paragraph 3"
    )

    defect = ManuscriptSemanticDefect(
        location=location,
        defect_kind="unsupported_clause",
        problematic_text="A sentence whose selected sources do not support it.",
        explanation="The paragraph needs a different source selection.",
    )

    assert defect.location == location
