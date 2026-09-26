import hashlib

import pytest

from qc_clean.core.source_roles import (
    SourceRoleProjectionAudit,
    project_target_speaker_evidence,
)
from qc_clean.schemas.domain import (
    CodeApplication,
    Corpus,
    Document,
    EvidenceEmphasis,
    ProjectState,
)


def _emphasis(content: str, text: str) -> EvidenceEmphasis:
    start = content.index(text)
    return EvidenceEmphasis(
        start_char=start,
        end_char=start + len(text),
        exact_text=text,
        exact_hash=hashlib.sha256(text.encode()).hexdigest(),
    )


def _application(
    content: str,
    *,
    application_id: str,
    emphasis_texts: list[str],
) -> CodeApplication:
    return CodeApplication(
        id=application_id,
        code_id="code-1",
        doc_id="doc-1",
        quote_text=content,
        start_char=0,
        end_char=len(content),
        quote_hash=hashlib.sha256(content.encode()).hexdigest(),
        emphasis=[_emphasis(content, text) for text in emphasis_texts],
    )


def _state(applications: list[CodeApplication]) -> ProjectState:
    content = "Interviewer: Training?\nInterviewee 02: Very early in the Bachelor."
    return ProjectState(
        name="source roles",
        corpus=Corpus(
            documents=[Document(id="doc-1", name="A02.txt", content=content)]
        ),
        code_applications=applications,
    )


def test_projects_primary_evidence_to_explicit_target_speaker():
    content = "Interviewer: Training?\nInterviewee 02: Very early in the Bachelor."
    state = _state([
        _application(
            content,
            application_id="participant-only",
            emphasis_texts=["Very early in the Bachelor"],
        ),
        _application(
            content,
            application_id="context-only",
            emphasis_texts=["Training"],
        ),
        _application(
            content,
            application_id="mixed",
            emphasis_texts=["Training", "Bachelor"],
        ),
    ])

    projected, audit = project_target_speaker_evidence(
        state,
        target_speakers_by_document={"doc-1": ["Interviewee 02"]},
    )

    assert [app.id for app in projected.code_applications] == [
        "participant-only",
        "mixed",
    ]
    assert {app.speaker for app in projected.code_applications} == {"Interviewee 02"}
    assert all(app.quote_text == "Very early in the Bachelor." for app in projected.code_applications)
    assert [item.exact_text for item in projected.code_applications[1].emphasis] == [
        "Bachelor"
    ]
    assert [segment.speaker for segment in projected.segments] == [
        "Interviewer",
        "Interviewee 02",
    ]
    assert [segment.decision for segment in projected.segments] == [None, "coded"]
    assert audit.source_application_count == 3
    assert audit.retained_application_count == 2
    assert audit.excluded_context_only_count == 1
    assert audit.mixed_application_count == 1


def test_projection_requires_complete_explicit_document_policy():
    state = _state([])
    with pytest.raises(ValueError, match="cover every document exactly"):
        project_target_speaker_evidence(state, target_speakers_by_document={})


def test_projection_fails_when_semantic_emphasis_is_missing():
    content = "Interviewer: Training?\nInterviewee 02: Very early in the Bachelor."
    state = _state([
        CodeApplication(
            id="no-emphasis",
            code_id="code-1",
            doc_id="doc-1",
            quote_text=content,
            start_char=0,
            end_char=len(content),
            quote_hash=hashlib.sha256(content.encode()).hexdigest(),
        )
    ])
    with pytest.raises(ValueError, match="lacks semantic emphasis"):
        project_target_speaker_evidence(
            state,
            target_speakers_by_document={"doc-1": ["Interviewee 02"]},
        )


def test_source_role_audit_rejects_unbalanced_accounting():
    with pytest.raises(ValueError, match="application accounting does not balance"):
        SourceRoleProjectionAudit(
            source_application_count=3,
            retained_application_count=1,
            excluded_context_only_count=1,
            mixed_application_count=0,
            source_segment_count=1,
            projected_segment_count=2,
            projected_target_segment_count=1,
            projected_context_segment_count=1,
            retained_by_document={"doc-1": 1},
            excluded_application_ids=["excluded"],
            mixed_application_ids=[],
        )
