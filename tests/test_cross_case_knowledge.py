from __future__ import annotations

import hashlib

import pytest

from qc_clean.core.case_profiles import (
    CaseProfile,
    CaseProfileAssertion,
    CaseProfilePackage,
    project_case_profiles,
)
from qc_clean.core.cross_case_knowledge import (
    project_analytic_relationship_graph,
    project_cross_case_knowledge,
)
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


def _fixture():
    documents = [
        Document(id="doc-a", name="Interview A", content="Training raised awareness."),
        Document(id="doc-b", name="Interview B", content="Peers raised awareness."),
    ]
    rows = [
        ("app-a1", "TRAINING", documents[0], "Training raised awareness."),
        ("app-a2", "AWARENESS", documents[0], "Training raised awareness."),
        ("app-b1", "PEERS", documents[1], "Peers raised awareness."),
        ("app-b2", "AWARENESS", documents[1], "Peers raised awareness."),
    ]
    applications = []
    for application_id, code_id, document, text in rows:
        applications.append(
            CodeApplication(
                id=application_id,
                code_id=code_id,
                doc_id=document.id,
                quote_text=text,
                start_char=0,
                end_char=len(text),
                quote_hash=hashlib.sha256(text.encode()).hexdigest(),
            )
        )
    state = ProjectState(
        id="project",
        name="Cross-case fixture",
        corpus=Corpus(documents=documents),
        codebook=Codebook(
            codes=[
                Code(id="TRAINING", name="Training"),
                Code(id="PEERS", name="Peers"),
                Code(id="AWARENESS", name="Awareness"),
            ]
        ),
        code_applications=applications,
        code_relationships=[
            CodeRelationship(
                id="rel",
                source_code_id="TRAINING",
                target_code_id="AWARENESS",
                relationship_type="enables",
            )
        ],
    )
    profiles = project_case_profiles(
        CaseProfilePackage(
            analytic_goal_sha256="a" * 64,
            model_name="test/model",
            profiles=[
                CaseProfile(
                    document_id="doc-a",
                    overview="Training shaped this case.",
                    positions=[
                        CaseProfileAssertion(
                            text="Formal training raised awareness.",
                            application_ids=["app-a1", "app-a2"],
                        ),
                        CaseProfileAssertion(
                            text="Awareness was actionable.",
                            application_ids=["app-a2"],
                        ),
                    ],
                ),
                CaseProfile(
                    document_id="doc-b",
                    overview="Peers shaped this case.",
                    positions=[
                        CaseProfileAssertion(
                            text="Peers raised awareness.",
                            application_ids=["app-b1", "app-b2"],
                        ),
                        CaseProfileAssertion(
                            text="Awareness spread locally.",
                            application_ids=["app-b2"],
                        ),
                    ],
                ),
            ],
        ),
        state,
    )
    candidate = project_relationship_candidate_set(state, state.code_relationships[0])
    support_id = next(
        item.passage_id
        for item in candidate.passages
        if item.document_id == "doc-a"
    )
    relationship_audit = project_relationship_evidence_audit(
        state,
        RelationshipAuditPackage(
            source_state_sha256="b" * 64,
            model_name="test/model",
            reasoning_effort="none",
            trace_id="test/relationship-audit",
            prompt_revision="test-v1",
            relationship_audits=[
                validate_relationship_audit_proposal(
                    candidate,
                    RelationshipAuditProposal(
                        candidate_set_sha256=candidate.candidate_set_sha256,
                        review_complete=True,
                        supporting_passage_ids=[support_id],
                    ),
                )
            ],
        ),
    )
    return state, profiles, relationship_audit


def test_cross_case_projection_preserves_each_position_once_and_indexes_codes() -> None:
    state, profiles, relationship_audit = _fixture()

    result = project_cross_case_knowledge(state, profiles, relationship_audit)

    assert result.position_count == 4
    assert len({item.assertion_id for item in result.positions}) == 4
    assert result.case_count == 2
    awareness = next(item for item in result.codes if item.code_id == "AWARENESS")
    assert awareness.position_count == 4
    assert awareness.case_count == 2
    training = next(item for item in result.codes if item.code_id == "TRAINING")
    assert training.position_count == 1
    assert result.positions[0].profile_href.endswith(
        "/doc-a#case:doc-a:position:1"
    )
    assert result.relationships[0].supporting_passage_count == 1


def test_cross_case_projection_rejects_duplicate_position_identity() -> None:
    state, profiles, relationship_audit = _fixture()
    duplicate = profiles.profiles[1].positions[0].model_copy(
        update={"assertion_id": profiles.profiles[0].positions[0].assertion_id}
    )
    profiles.profiles[1].positions[0] = duplicate

    with pytest.raises(ValueError, match="duplicated"):
        project_cross_case_knowledge(state, profiles, relationship_audit)


def test_analytic_relationship_graph_projects_audited_topology() -> None:
    state, profiles, relationship_audit = _fixture()
    knowledge = project_cross_case_knowledge(state, profiles, relationship_audit)

    result = project_analytic_relationship_graph(knowledge)

    assert result.node_count == 2
    assert result.edge_count == 1
    assert result.component_count == 1
    assert result.canvas_renderable is True
    assert {item.node_id for item in result.nodes} == {"TRAINING", "AWARENESS"}
    training = next(item for item in result.nodes if item.node_id == "TRAINING")
    assert training.position_count == 1
    assert training.case_count == 1
    assert training.code_href == "/public/example/codes/TRAINING"
    edge = result.edges[0]
    assert edge.edge_id == "rel"
    assert edge.source_id == "TRAINING"
    assert edge.target_id == "AWARENESS"
    assert edge.relationship_label == "Enables"
    assert edge.candidate_passage_count == 2
    assert edge.supporting_passage_count == 1
    assert edge.audit_href == "/public/example/relationships/rel"
    assert {item.disposition for item in edge.dispositions} == {
        "supporting",
        "qualifying",
        "contradictory",
        "unrelated",
    }


def test_analytic_relationship_graph_rejects_duplicate_relationship_identity() -> None:
    state, profiles, relationship_audit = _fixture()
    knowledge = project_cross_case_knowledge(state, profiles, relationship_audit)
    knowledge.relationships.append(knowledge.relationships[0])

    with pytest.raises(ValueError, match="duplicated"):
        project_analytic_relationship_graph(knowledge)


def test_analytic_relationship_graph_rejects_unknown_endpoint() -> None:
    state, profiles, relationship_audit = _fixture()
    knowledge = project_cross_case_knowledge(state, profiles, relationship_audit)
    knowledge.relationships[0] = knowledge.relationships[0].model_copy(
        update={"target_code_id": "UNKNOWN"}
    )

    with pytest.raises(ValueError, match="unknown code"):
        project_analytic_relationship_graph(knowledge)


def test_analytic_relationship_graph_rejects_incomplete_dispositions() -> None:
    state, profiles, relationship_audit = _fixture()
    knowledge = project_cross_case_knowledge(state, profiles, relationship_audit)
    knowledge.relationships[0] = knowledge.relationships[0].model_copy(
        update={"dispositions": knowledge.relationships[0].dispositions[:-1]}
    )

    with pytest.raises(ValueError, match="incomplete or duplicated"):
        project_analytic_relationship_graph(knowledge)


def test_analytic_relationship_graph_disables_canvas_without_truncating_data() -> None:
    state, profiles, relationship_audit = _fixture()
    knowledge = project_cross_case_knowledge(state, profiles, relationship_audit)
    code_template = knowledge.codes[0]
    relationship_template = knowledge.relationships[0]
    knowledge.codes = [
        code_template.model_copy(
            update={"code_id": f"CODE-{index}", "code_name": f"Code {index}"}
        )
        for index in range(41)
    ]
    knowledge.relationships = [
        relationship_template.model_copy(
            update={
                "relationship_id": f"relationship-{index}",
                "source_code_id": f"CODE-{index}",
                "source_code_name": f"Code {index}",
                "target_code_id": f"CODE-{index + 1}",
                "target_code_name": f"Code {index + 1}",
            }
        )
        for index in range(40)
    ]

    result = project_analytic_relationship_graph(knowledge)

    assert result.canvas_renderable is False
    assert result.node_count == len(result.nodes) == 41
    assert result.edge_count == len(result.edges) == 40
