"""Source-cited analytic write-up contract and integrity tests."""

from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.sourced_writeup import (
    SourcedWriteupIntegrityError,
    SourcedWriteupUnavailableError,
    project_sourced_writeup,
)
from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.schemas.domain import (
    AnalyticGoal,
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
    Synthesis,
    SynthesisProposition,
)


def test_writeup_publishes_supported_finding_and_separates_unresolved():
    state = _state()

    writeup = project_sourced_writeup(state)

    assert writeup.counts.model_dump() == {
        "sourced_sections": 1,
        "unresolved_propositions": 1,
        "unique_citations": 1,
    }
    assert writeup.sections[0].citation_markers == ["Q1"]
    assert writeup.sections[0].heading == "Finding 1"
    citation = writeup.citations[0]
    assert citation.application_id == "app-1"
    assert citation.quote_text == "The board makes blocked work visible."
    assert citation.document_name == "avery.txt"
    assert writeup.unresolved[0].proposition_id == "finding:unresolved"
    assert "The board makes blocked work visible." in writeup.markdown
    assert "[Q1]" in writeup.markdown
    assert "## Needs evidence" in writeup.markdown
    assert writeup.source_state_sha256


def test_writeup_groups_citations_sharing_one_source_span_without_repeating_quote_text():
    state = _state()
    quote = state.corpus.documents[0].content
    state.codebook.codes.append(Code(id="ACCOUNTABLE", name="Accountability"))
    state.code_applications.append(
        CodeApplication(
            id="app-2",
            code_id="ACCOUNTABLE",
            doc_id=state.corpus.documents[0].id,
            quote_text=quote,
            speaker="Avery",
            start_char=0,
            end_char=len(quote),
            quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
        )
    )
    state.synthesis.propositions[0].supporting_application_ids = ["app-1", "app-2"]
    state.synthesis.propositions[0].supporting_code_ids = ["VISIBLE", "ACCOUNTABLE"]

    writeup = project_sourced_writeup(state)

    section = writeup.sections[0]
    assert section.citation_markers == ["Q1", "Q2"]
    # Both markers cite the exact same document span, so they must collapse
    # into one quote group rather than being treated as two distinct quotes.
    assert section.citation_groups == [["Q1", "Q2"]]
    # The quote text itself must appear exactly once in the rendered
    # Markdown, not once per marker citing that same span.
    assert writeup.markdown.count(quote) == 1
    assert "Workflow Visibility [Q1]" in writeup.markdown
    assert "Accountability [Q2]" in writeup.markdown


def test_writeup_reuses_one_stable_citation_across_propositions():
    state = _state()
    state.synthesis.propositions[1] = SynthesisProposition(
        id="pattern:reuse",
        kind="cross_cutting_pattern",
        text="Visibility affects coordination.",
        supporting_application_ids=["app-1"],
        supporting_code_ids=["VISIBLE"],
    )

    writeup = project_sourced_writeup(state)

    assert [section.citation_markers for section in writeup.sections] == [
        ["Q1"],
        ["Q1"],
    ]
    assert writeup.sections[1].heading == "Cross-cutting pattern 1"
    assert len(writeup.citations) == 1


@pytest.mark.parametrize(
    ("mutation", "message"),
    [
        (lambda state: setattr(state.synthesis.propositions[0], "supporting_application_ids", ["missing"]), "unknown application"),
        (lambda state: setattr(state.code_applications[0], "quote_hash", "0" * 64), "source anchor or quote hash is invalid"),
        (lambda state: setattr(state.code_applications[0], "codebook_version", 2), "stale codebook version"),
        (lambda state: setattr(state.synthesis.propositions[0], "supporting_code_ids", ["OTHER"]), "unknown or inactive supporting codes"),
    ],
)
def test_writeup_fails_complete_projection_on_invalid_declared_support(
    mutation,
    message,
):
    state = _state()
    mutation(state)

    with pytest.raises(SourcedWriteupIntegrityError, match=message):
        project_sourced_writeup(state)


def test_writeup_requires_canonical_synthesis_propositions():
    state = _state()
    state.synthesis = None

    with pytest.raises(SourcedWriteupUnavailableError, match="requires canonical"):
        project_sourced_writeup(state)


def test_writeup_reports_frozen_run_goal_not_later_config_goal():
    state = _state()
    run_goal = AnalyticGoal(
        analytic_profile="thematic_framework",
        research_questions=["How do participants understand Open Science?"],
        intended_use="descriptive_mapping",
        requested_outputs=["themes", "sourced_writeup"],
    )
    state.last_run_analytic_goal = freeze_analytic_goal(
        run_goal,
        trace_id="qualitative_coding/project/writeup/run-1",
        frozen_at="2026-07-27T20:00:00+00:00",
    )
    state.config.analytic_goal = run_goal.model_copy(
        update={"research_questions": ["A later project question?"]}
    )

    writeup = project_sourced_writeup(state)

    assert "How do participants understand Open Science?" in writeup.analytic_goal_statement
    assert "A later project question?" not in writeup.analytic_goal_statement
    assert writeup.analytic_goal_sha256 == state.last_run_analytic_goal.goal_sha256
    assert writeup.analytic_goal is not None
    assert writeup.analytic_goal.research_questions == [
        "How do participants understand Open Science?"
    ]
    assert "## Research goal" in writeup.markdown
    assert "### Research questions" in writeup.markdown
    assert "- **Intended use:** Descriptive mapping" in writeup.markdown


def _state() -> ProjectState:
    quote = "The board makes blocked work visible."
    document = Document(id="doc-1", name="avery.txt", content=quote)
    return ProjectState(
        id="writeup-project",
        name="Write-up Project",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(codes=[Code(id="VISIBLE", name="Workflow Visibility")]),
        code_applications=[
            CodeApplication(
                id="app-1",
                code_id="VISIBLE",
                doc_id=document.id,
                quote_text=quote,
                speaker="Avery",
                start_char=0,
                end_char=len(quote),
                quote_hash=hashlib.sha256(quote.encode("utf-8")).hexdigest(),
            )
        ],
        synthesis=Synthesis(
            propositions=[
                SynthesisProposition(
                    id="finding:visible",
                    kind="key_finding",
                    text="Shared visibility helps teams identify blocked work.",
                    supporting_application_ids=["app-1"],
                    supporting_code_ids=["VISIBLE"],
                ),
                SynthesisProposition(
                    id="finding:unresolved",
                    kind="key_finding",
                    text="Visibility may also change accountability.",
                    supporting_code_ids=["VISIBLE"],
                ),
            ]
        ),
    )
