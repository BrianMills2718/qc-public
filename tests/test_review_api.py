"""
Tests for the review UI API endpoints.

Uses FastAPI TestClient with a temp ProjectStore.
"""

import pytest
from pathlib import Path

from fastapi.testclient import TestClient

from qc_clean.plugins.api.api_server import QCAPIServer
from qc_clean.core.codebook_policy import (
    codebook_sha256,
    record_codebook_proposals,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import (
    AnalyticGoal,
    AnalyticClaim,
    AbductiveCandidateExplanation,
    AbductiveExplanationStatus,
    ClaimAnchor,
    ClaimRelationship,
    ClaimKind,
    ClaimScope,
    Code,
    CodeApplication,
    CodeRelationship,
    Codebook,
    CodebookSeedKind,
    CodebookSeedRecord,
    CodebookSeedRequest,
    CodebookSeedCompositionRequest,
    CodebookSeedMergeReviewCreateRequest,
    CodebookSemanticConflictCandidate,
    CodebookPolicy,
    Corpus,
    CorpusScope,
    DomainEntityRelationship,
    Document,
    Entity,
    ObservedPattern,
    ObservedPatternKind,
    PipelineStatus,
    ProjectState,
    Provenance,
    Segment,
    ClaimAdjudicationStatus,
    NewCodePolicy,
)


@pytest.fixture
def tmp_store(tmp_path):
    """A ProjectStore writing to a temp directory."""
    return ProjectStore(projects_dir=tmp_path)


@pytest.fixture
def review_project(tmp_store):
    """A saved project with codes and applications, paused for review."""
    codes = [
        Code(id="C1", name="Theme A", description="desc A", mention_count=5,
             confidence=0.82, example_quotes=["quote one", "quote two"]),
        Code(id="C2", name="Theme B", description="desc B", mention_count=3,
             confidence=0.65),
        Code(id="C3", name="Theme C", description="desc C", mention_count=1,
             confidence=0.30),
    ]
    apps = [
        CodeApplication(id="A1", code_id="C1", doc_id="d1", quote_text="evidence 1",
                        speaker="P1", confidence=0.85),
        CodeApplication(id="A2", code_id="C1", doc_id="d1", quote_text="evidence 2",
                        speaker="P2", confidence=0.78),
        CodeApplication(id="A3", code_id="C2", doc_id="d1", quote_text="evidence 3",
                        confidence=0.70),
        CodeApplication(id="A4", code_id="C3", doc_id="d1", quote_text="evidence 4",
                        confidence=0.40),
    ]
    state = ProjectState(
        id="test-project-123",
        name="Test Review Project",
        corpus=Corpus(documents=[Document(id="d1", name="interview1.txt", content="sample")]),
        corpus_scope=CorpusScope(
            phenomenon="AI workflow adoption",
            population="Clinic staff",
            sampling_frame="Pilot clinic interviewees",
            inclusion_criteria=["Participated in the pilot"],
            exclusion_criteria=["Vendors"],
            notes="Scope fixture.",
        ),
        codebook=Codebook(codes=codes),
        code_applications=apps,
        code_relationships=[
            CodeRelationship(
                id="CR1",
                source_code_id="C1",
                target_code_id="C2",
                relationship_type="supports",
                strength=0.7,
                evidence=["evidence 1"],
            )
        ],
        entities=[
            Entity(id="E1", name="Scheduler", entity_type="tool"),
            Entity(id="E2", name="Front desk", entity_type="team"),
        ],
        entity_relationships=[
            DomainEntityRelationship(
                id="ER1",
                entity_1_id="E1",
                entity_2_id="E2",
                relationship_type="used_by",
                strength=0.8,
                supporting_evidence=["evidence 2"],
            )
        ],
        claims=[
            AnalyticClaim(
                id="claim-review-api",
                claim_kind=ClaimKind.CODE,
                source_stage="thematic_coding",
                claim_text="Theme A is a code.",
                scope=ClaimScope(code_ids=["C1"]),
                origin_object_type="code",
                origin_object_id="C1",
            )
        ],
        pipeline_status=PipelineStatus.PAUSED_FOR_REVIEW,
        current_phase="thematic_coding",
    )
    tmp_store.save(state)
    return state


@pytest.fixture
def client(tmp_store, review_project, monkeypatch):
    """FastAPI TestClient wired to the temp store."""
    # Patch ProjectStore so the server endpoints use our temp store
    monkeypatch.setattr(
        "qc_clean.core.persistence.project_store.DEFAULT_PROJECTS_DIR",
        tmp_store.projects_dir,
    )

    server = QCAPIServer(config={"background_processing_enabled": False})
    from fastapi import FastAPI
    server._app = FastAPI()
    server._register_default_endpoints()
    return TestClient(server._app)


def _replace_with_two_claims(tmp_store, review_project):
    """Replace the review fixture claim ledger with two ordered claims."""
    review_project.claims = [
        AnalyticClaim(
            id="claim-1",
            claim_kind=ClaimKind.CODE,
            source_stage="thematic_coding",
            claim_text="Claim 1.",
            scope=ClaimScope(code_ids=["C1"]),
            origin_object_type="code",
            origin_object_id="C1",
        ),
        AnalyticClaim(
            id="claim-2",
            claim_kind=ClaimKind.CODE,
            source_stage="thematic_coding",
            claim_text="Claim 2.",
            scope=ClaimScope(code_ids=["C2"]),
            origin_object_type="code",
            origin_object_id="C2",
        ),
    ]
    tmp_store.save(review_project)


def test_codebook_policy_api_reads_legacy_and_imports_native_seed(client, tmp_store):
    legacy = client.get("/projects/test-project-123/codebook/policy")
    assert legacy.status_code == 200
    assert legacy.json()["policy"] is None

    project = ProjectState(id="codebook-api-project", name="Codebook API")
    tmp_store.save(project)
    codebook = Codebook(codes=[Code(id="TRUST", name="Trust", level=0)])
    request = CodebookSeedRequest(
        seed=CodebookSeedRecord(
            id="seed-api",
            kind=CodebookSeedKind.HUMAN,
            actor=Provenance.HUMAN,
            source_label="API fixture",
            codebook_sha256=codebook_sha256(codebook),
        ),
        codebook=codebook,
    )

    response = client.post(
        "/projects/codebook-api-project/codebook/seeds",
        json=request.model_dump(mode="json"),
    )
    assert response.status_code == 200
    assert response.json()["imported_code_ids"] == ["TRUST"]
    policy = client.get("/projects/codebook-api-project/codebook/policy")
    assert policy.status_code == 200
    assert policy.json()["policy"]["new_code_policy"] == "forbid"


def test_codebook_policy_api_applies_autonomous_preset(client, tmp_store):
    tmp_store.save(ProjectState(id="autonomous-api-project", name="Autonomous API"))
    response = client.post(
        "/projects/autonomous-api-project/codebook/preset",
        json={"preset": "autonomous"},
    )
    assert response.status_code == 200
    assert response.json()["policy"]["preset"] == "autonomous"
    assert response.json()["policy"]["application_mode"] == "exhaustive"


def test_codebook_policy_api_composes_native_template_seeds(client, tmp_store):
    tmp_store.save(ProjectState(id="compose-api-project", name="Compose API"))
    human_codebook = Codebook(codes=[Code(id="TRUST", name="Trust", level=0)])
    template_codebook = Codebook(codes=[Code(id="CONCERN", name="Concern", level=0)])
    payload = CodebookSeedCompositionRequest(
        seeds=[
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="human-compose", kind=CodebookSeedKind.HUMAN,
                    actor=Provenance.HUMAN, source_label="Human fixture",
                    codebook_sha256=codebook_sha256(human_codebook),
                ),
                codebook=human_codebook,
            ),
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="template-compose", kind=CodebookSeedKind.TEMPLATE,
                    actor=Provenance.HUMAN, source_label="Template fixture",
                    codebook_sha256=codebook_sha256(template_codebook),
                ),
                codebook=template_codebook,
            ),
        ]
    )
    response = client.post(
        "/projects/compose-api-project/codebook/compose-native",
        json=payload.model_dump(mode="json"),
    )
    assert response.status_code == 200
    assert response.json()["imported_code_ids"] == ["TRUST", "CONCERN"]


def test_codebook_seed_merge_review_api_preserves_draft_until_explicit_apply(client, tmp_store):
    project_id = "seed-merge-api-project"
    tmp_store.save(ProjectState(id=project_id, name="Seed Merge API"))
    human_codebook = Codebook(codes=[Code(
        id="JOB_INSECURITY", name="Job insecurity", level=0,
    )])
    imported_codebook = Codebook(codes=[Code(
        id="AUTOMATION_ANXIETY", name="Automation anxiety", level=0,
    )])
    request = CodebookSeedMergeReviewCreateRequest(
        composition=CodebookSeedCompositionRequest(seeds=[
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="human-merge", kind=CodebookSeedKind.HUMAN,
                    actor=Provenance.HUMAN, source_label="Human fixture",
                    codebook_sha256=codebook_sha256(human_codebook),
                ),
                codebook=human_codebook,
            ),
            CodebookSeedRequest(
                seed=CodebookSeedRecord(
                    id="imported-merge", kind=CodebookSeedKind.IMPORTED_NATIVE,
                    actor=Provenance.HUMAN, source_label="Imported fixture",
                    codebook_sha256=codebook_sha256(imported_codebook),
                ),
                codebook=imported_codebook,
            ),
        ]),
        semantic_candidates=[CodebookSemanticConflictCandidate(
            left_seed_id="human-merge", left_code_id="JOB_INSECURITY",
            right_seed_id="imported-merge", right_code_id="AUTOMATION_ANXIETY",
            detector_id="deterministic-fixture-detector-v1",
            rationale="Both codes concern automation-related job threat.",
        )],
    )
    prepared = client.post(
        f"/projects/{project_id}/codebook/seed-reviews",
        json=request.model_dump(mode="json"),
    )
    assert prepared.status_code == 200
    review = prepared.json()["review"]
    assert review["status"] == "draft"
    assert tmp_store.load(project_id).codebook.codes == []

    unresolved = client.post(
        f"/projects/{project_id}/codebook/seed-reviews/{review['id']}/apply"
    )
    assert unresolved.status_code == 409
    assert tmp_store.load(project_id).codebook.codes == []

    item = review["items"][0]
    resolved = client.post(
        f"/projects/{project_id}/codebook/seed-reviews/{review['id']}/items/{item['id']}/decision",
        json={
            "action": "merge_into_new",
            "actor": "researcher@example.test",
            "rationale": "Use one umbrella code.",
            "replacement_code": {
                "id": "AUTOMATION_INSECURITY",
                "name": "Automation insecurity",
                "level": 0,
            },
            "source_to_result_code_ids": {
                "human-merge:JOB_INSECURITY": "AUTOMATION_INSECURITY",
                "imported-merge:AUTOMATION_ANXIETY": "AUTOMATION_INSECURITY",
            },
        },
    )
    assert resolved.status_code == 200
    assert resolved.json()["review"]["status"] == "resolved"
    applied = client.post(
        f"/projects/{project_id}/codebook/seed-reviews/{review['id']}/apply"
    )
    assert applied.status_code == 200
    assert applied.json()["review"]["status"] == "applied"
    assert [code.id for code in tmp_store.load(project_id).codebook.codes] == [
        "AUTOMATION_INSECURITY"
    ]
    listed = client.get(f"/projects/{project_id}/codebook/seed-reviews")
    assert listed.status_code == 200
    assert listed.json()["items"][0]["review"]["id"] == review["id"]


def test_codebook_policy_api_imports_csv_seed(client, tmp_store):
    tmp_store.save(ProjectState(id="csv-api-project", name="CSV API"))
    response = client.post(
        "/projects/csv-api-project/codebook/import-csv",
        json={
            "source_label": "codebook.csv",
            "csv_text": "id,name,parent_id\nTRUST,Trust,\nTRUST_HIGH,High trust,TRUST\n",
        },
    )
    assert response.status_code == 200
    assert response.json()["imported_code_ids"] == ["TRUST", "TRUST_HIGH"]


def test_codebook_proposal_api_lists_and_decides(client, tmp_store):
    codebook = Codebook(codes=[Code(id="TRUST", name="Trust", level=0)])
    state = ProjectState(
        id="proposal-api-project",
        name="Proposal API",
        codebook=codebook,
        code_applications=[CodeApplication(code_id="TRUST", doc_id="doc", quote_text="x")],
        config={
            "codebook_policy": CodebookPolicy(
                seeds=[
                    CodebookSeedRecord(
                        id="seed-proposal-api",
                        kind=CodebookSeedKind.HUMAN,
                        actor=Provenance.HUMAN,
                        source_label="API fixture",
                        codebook_sha256=codebook_sha256(codebook),
                    )
                ],
                new_code_policy=NewCodePolicy.PROPOSE_FOR_REVIEW,
                application_mode="exhaustive",
            )
        },
    )
    record_codebook_proposals(
        state,
        [Code(id="CONCERN", name="Concern", level=0)],
        trace_id="test/proposal-api",
        model_name="deterministic-test-double",
    )
    tmp_store.save(state)

    listed = client.get("/projects/proposal-api-project/codebook/proposals")
    assert listed.status_code == 200
    proposal_id = listed.json()["items"][0]["id"]
    decided = client.post(
        f"/projects/proposal-api-project/codebook/proposals/{proposal_id}/decision",
        json={"action": "approve", "rationale": "Useful analytic distinction."},
    )
    assert decided.status_code == 200
    assert decided.json()["status"] == "approved"
    assert decided.json()["decision_rationale"] == "Useful analytic distinction."
    assert client.get("/projects/proposal-api-project/codebook/policy").json()["stale_recode_required"] is True


def test_review_browser_exposes_codebook_policy_controls(client):
    response = client.get("/review/test-project-123")
    assert response.status_code == 200
    assert "Codebook Policy" in response.text
    assert "Seed-conflict review" in response.text
    assert "Prepare Seed Review" in response.text
    assert "Apply Resolved Seed Review" in response.text
    assert "importNativeCodebookSeed" in response.text
    assert "enableAutonomousMode" in response.text
    assert "decideCodebookProposal" in response.text
    assert "dependent_codes" in response.text
    assert "active_codebook_version" in response.text
    assert "composeNativeCodebookSeeds" in response.text
    assert "importCsvCodebookSeed" in response.text
    assert "/codebook/policy" in response.text
    assert "saveExclusiveGroups" in response.text
    assert "loadCodebookDiff" in response.text


def test_manual_coding_api_preserves_a_separate_source_verified_human_layer(
    client, tmp_store, review_project
):
    review_project.corpus.documents[0].content = "Manual coding source text."
    review_project.segments = [
        Segment(
            id="manual-segment", doc_id="d1", start_char=0, end_char=26,
            text="Manual coding source text.",
        )
    ]
    review_project.codebook.version = 4
    tmp_store.save(review_project)

    response = client.post(
        "/projects/test-project-123/manual-codings",
        json={
            "doc_id": "d1", "start_char": 0, "end_char": 6, "code_ids": ["C1"],
            "disposition": "applied", "actor": "coder-1", "rationale": "Direct evidence.",
            "codebook_version": 4,
        },
    )
    assert response.status_code == 200
    assert response.json()["quote_text"] == "Manual"
    assert response.json()["code_ids"] == ["C1"]

    no_code = client.post(
        "/projects/test-project-123/manual-codings",
        json={
            "doc_id": "d1", "start_char": 0, "end_char": 26, "code_ids": [],
            "disposition": "no_code", "actor": "coder-1", "codebook_version": 4,
            "segment_id": "manual-segment",
        },
    )
    assert no_code.status_code == 200
    read = client.get("/projects/test-project-123/manual-codings")
    assert read.status_code == 200
    assert read.json()["summary"]["decisions_count"] == 2
    assert len(read.json()["decisions"]) == 2
    assert len(read.json()["documents"]) == 1
    assert len(tmp_store.load("test-project-123").code_applications) == 4


def test_review_browser_exposes_manual_coding_controls(client):
    response = client.get("/review/test-project-123")
    assert response.status_code == 200
    assert "Manual Coding" in response.text
    assert "submitManualCoding" in response.text
    assert "/manual-codings" in response.text


def test_review_browser_exposes_calibration_modes_and_readout(client):
    response = client.get("/review/test-project-123")
    assert response.status_code == 200
    assert "Calibration: blind first, assisted second" in response.text
    assert "freezeCalibrationRun" in response.text
    assert "submitBlindCalibrationDecision" in response.text
    assert "openAssistedReview" in response.text
    assert "loadAssistedApplications" in response.text
    assert "loadCalibrationReadout" in response.text
    assert "not independent agreement" in response.text
    assert "/calibration-runs" in response.text


def test_review_browser_mode_help_covers_manual_coding_and_calibration(client):
    response = client.get("/review/test-project-123")
    assert response.status_code == 200
    text = response.text
    calibration_index = text.index('if (mode === "calibration")')
    manual_coding_index = text.index('if (mode === "manual_coding")')
    default_fallback_index = text.index('title: "Codes"')
    assert "order matters for a clean comparison" in text[calibration_index:default_fallback_index]
    assert "stored separately from model applications" in text[manual_coding_index:default_fallback_index]


def test_calibration_api_freezes_blind_packet_and_reports_separate_layers(
    client, tmp_store, review_project
):
    review_project.corpus.documents[0].content = "Manual coding source text."
    review_project.segments = [
        Segment(id="calibration-segment", doc_id="d1", start_char=0, end_char=26, text="Manual coding source text.")
    ]
    review_project.codebook.version = 4
    tmp_store.save(review_project)
    frozen = client.post(
        "/projects/test-project-123/calibration-runs",
        json={
            "name": "API blind packet", "segment_ids": ["calibration-segment"],
            "model_name": "fixture/model",
            "model_applications": [{"id": "frozen-model-app", "code_id": "C1", "doc_id": "d1", "quote_text": "Manual", "start_char": 0, "end_char": 6}],
        },
    )
    assert frozen.status_code == 200
    run_id = frozen.json()["id"]
    blind = client.post(
        f"/projects/test-project-123/calibration-runs/{run_id}/blind-decisions",
        json={"doc_id": "d1", "start_char": 0, "end_char": 6, "code_ids": ["C1"], "disposition": "applied", "actor": "blind-coder", "codebook_version": 4},
    )
    assert blind.status_code == 200
    hidden = client.get(
        f"/projects/test-project-123/calibration-runs/{run_id}/assisted-view"
    )
    assert hidden.status_code == 409
    opened = client.post(
        f"/projects/test-project-123/calibration-runs/{run_id}/open-assisted"
    )
    assert opened.status_code == 200
    assisted = client.post(
        f"/projects/test-project-123/calibration-runs/{run_id}/assisted-reviews",
        json={"model_application_id": "frozen-model-app", "action": "accept", "actor": "reviewer"},
    )
    assert assisted.status_code == 200
    readout = client.get(f"/projects/test-project-123/calibration-runs/{run_id}/readout")
    assert readout.status_code == 200
    assert readout.json()["blind_fidelity"]["metrics"]["exact"]["f1"] == 1.0
    assert readout.json()["assisted_review"]["accept_count"] == 1


def _replace_with_two_patterns(tmp_store, review_project):
    """Replace the review fixture observed patterns with two ordered rows."""
    review_project.observed_patterns = [
        ObservedPattern(
            id="pattern-1",
            source_stage="cross_interview",
            pattern_kind=ObservedPatternKind.CONSENSUS_CODE,
            summary="Theme A appeared across loaded documents.",
            code_ids=["C1"],
            doc_ids=["d1"],
            application_ids=["A1"],
            count=1,
            total=1,
            support_anchors=[
                ClaimAnchor(
                    doc_id="d1",
                    start_char=0,
                    end_char=8,
                    quote_text="evidence",
                    quote_hash="pattern-api-hash",
                    code_application_id="A1",
                )
            ],
        ),
        ObservedPattern(
            id="pattern-2",
            source_stage="cross_interview",
            pattern_kind=ObservedPatternKind.DIVERGENT_CODE,
            summary="Theme B diverged.",
            code_ids=["C2"],
            doc_ids=["d2"],
        ),
    ]
    tmp_store.save(review_project)


def _replace_with_two_abductive_candidates(tmp_store, review_project):
    """Replace the review fixture abductive candidates with two ordered rows."""
    review_project.abductive_explanations = [
        AbductiveCandidateExplanation(
            id="abductive-1",
            source_stage="abductive_synthesis",
            source_pattern_ids=["pattern-1"],
            explanation_text="Coordination friction may explain the pattern.",
            mechanism_summary="More handoffs create adoption friction.",
            rival_explanations=["Documentation artifacts could explain it."],
            observable_implications=["High-handoff teams show more friction."],
            evidence_gaps=["Need process evidence about handoffs."],
            confidence=0.4,
        ),
        AbductiveCandidateExplanation(
            id="abductive-2",
            source_stage="abductive_synthesis",
            source_pattern_ids=["pattern-2"],
            explanation_text="Training access may explain divergence.",
            mechanism_summary="Uneven access changes adoption paths.",
        ),
    ]
    tmp_store.save(review_project)


def _replace_with_two_claim_relationships(tmp_store, review_project):
    """Replace the review fixture claim relationships with two ordered rows."""
    review_project.claims = [
        AnalyticClaim(
            id="claim-1",
            claim_kind=ClaimKind.PERSPECTIVE,
            source_stage="perspective",
            claim_text="Alice sees AI as useful with guardrails.",
            scope=ClaimScope(participant_names=["Alice"]),
            origin_object_type="participant_perspective",
            origin_object_id="Alice",
        ),
        AnalyticClaim(
            id="claim-2",
            claim_kind=ClaimKind.CROSS_CASE,
            source_stage="cross_interview",
            claim_text="Participants converge on the position: AI should be governed.",
            scope=ClaimScope(corpus_level=True, participant_names=["Alice", "Bob"]),
            origin_object_type="cross_interview_perspective_consensus",
            origin_object_id="perspective_consensus:0",
        ),
        AnalyticClaim(
            id="claim-3",
            claim_kind=ClaimKind.CROSS_CASE,
            source_stage="cross_interview",
            claim_text="Participants diverge on the position: Oversight timing remains contested.",
            scope=ClaimScope(corpus_level=True, participant_names=["Alice", "Bob"]),
            origin_object_type="cross_interview_perspective_divergence",
            origin_object_id="perspective_divergence:0",
        ),
    ]
    review_project.claim_relationships = [
        ClaimRelationship(
            id="claim-rel-1",
            source_stage="cross_interview",
            source_claim_id="claim-2",
            target_claim_id="claim-1",
            relationship_type="synthesizes",
            rationale="Cross-case synthesis summarizes a participant-level claim.",
        ),
        ClaimRelationship(
            id="claim-rel-2",
            source_stage="cross_interview",
            source_claim_id="claim-3",
            target_claim_id="claim-1",
            relationship_type="contrasts",
            rationale="Cross-case divergence contrasts participant-level perspective claims.",
        ),
    ]
    tmp_store.save(review_project)


class TestReviewUIPage:
    def test_serves_html(self, client):
        resp = client.get("/review/test-project-123")
        assert resp.status_code == 200
        assert "text/html" in resp.headers["content-type"]
        assert "test-project-123" in resp.text
        assert "Code Review" in resp.text

    def test_review_page_exposes_claim_review_ui(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert 'id="claimModeBtn"' in resp.text
        assert '"/projects/" + PROJECT_ID + "/review/claims"' in resp.text
        assert "function renderClaimCard" in resp.text
        assert 'target_type: "claim"' in resp.text

    def test_review_page_exposes_relationship_review_ui(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert 'id="relationshipModeBtn"' in resp.text
        assert '"/projects/" + PROJECT_ID + "/review/relationships"' in resp.text
        assert "function renderRelationshipCard" in resp.text
        assert "function setRelationshipDecision" in resp.text
        assert "target_type: relationship.target_type" in resp.text

    def test_review_page_exposes_abductive_candidate_review_ui(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert 'id="abductiveCandidateModeBtn"' in resp.text
        assert (
            '"/projects/" + PROJECT_ID + "/review/abductive-candidates"'
            in resp.text
        )
        assert "function renderAbductiveCandidateCard" in resp.text
        assert "function setAbductiveCandidateDecision" in resp.text
        assert 'target_type: "abductive_candidate"' in resp.text
        assert "provisional hypothesis" in resp.text
        assert "source_pattern_ids" in resp.text
        assert "mechanism_summary" in resp.text
        assert "rival_explanations" in resp.text
        assert "observable_implications" in resp.text
        assert "evidence_gaps" in resp.text

    def test_review_page_exposes_negative_case_review_ui(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert 'id="negativeCaseModeBtn"' in resp.text
        assert '"/projects/" + PROJECT_ID + "/review/negative-cases"' in resp.text
        assert "function renderNegativeCases" in resp.text
        assert "renderClaimCard(negativeCase)" in resp.text

    def test_review_page_exposes_orientation_aids(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert "Start here" in resp.text
        assert "What to inspect" in resp.text
        assert "This is a software review surface" in resp.text
        assert 'title="Review code labels, descriptions, and example quotes."' in resp.text
        assert "Approve All Codes" in resp.text
        assert "function renderModeHelp" in resp.text
        assert "function actionTooltip" in resp.text
        assert "Evidence anchors" in resp.text
        assert "Focused review workbench" in resp.text
        assert "function activateReviewCard" in resp.text
        assert 'href="/demo/open-science"' in resp.text
        assert '"manual_coding", "calibration"' in resp.text

    def test_review_page_exposes_anchor_detail_rendering(self, client):
        resp = client.get("/review/test-project-123")

        assert resp.status_code == 200
        assert "function renderAnchorDetails" in resp.text
        assert "contrary_anchor_details" in resp.text
        assert "supporting_anchor_details" in resp.text

    def test_404_for_missing_project(self, client):
        resp = client.get("/review/nonexistent")
        assert resp.status_code == 404


class TestClaimLedgerEndpoint:
    def test_get_project_claims_includes_disconfirmation_summary(self, client):
        resp = client.get("/projects/test-project-123/claims")

        assert resp.status_code == 200
        data = resp.json()
        assert data["claim_summary"]["total_claims"] == 1
        assert data["disconfirmation_summary"]["total_targets"] == 1
        assert data["disconfirmation_summary"]["unchallenged_targets"] == 1

    def test_get_project_claims_includes_limit_metadata(self, client):
        resp = client.get("/projects/test-project-123/claims")

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_claims"] == 1
        assert data["limit"] == 100
        assert data["offset"] == 0

    def test_get_project_claims_limit_parameter(
        self, client, tmp_store, review_project
    ):
        _replace_with_two_claims(tmp_store, review_project)

        limited = client.get("/projects/test-project-123/claims?limit=1")
        negative = client.get("/projects/test-project-123/claims?limit=-5")

        assert limited.status_code == 200
        limited_data = limited.json()
        assert limited_data["returned"] == 1
        assert limited_data["total_claims"] == 2
        assert limited_data["limit"] == 1
        assert limited_data["claims"][0]["id"] == "claim-1"

        assert negative.status_code == 200
        negative_data = negative.json()
        assert negative_data["returned"] == 0
        assert negative_data["total_claims"] == 2
        assert negative_data["limit"] == 0
        assert negative_data["claims"] == []

    def test_get_project_claims_offset_parameter(
        self, client, tmp_store, review_project
    ):
        _replace_with_two_claims(tmp_store, review_project)

        resp = client.get("/projects/test-project-123/claims?limit=1&offset=1")

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_claims"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["claims"][0]["id"] == "claim-2"

    def test_get_project_claims_offset_bounds(
        self, client, tmp_store, review_project
    ):
        _replace_with_two_claims(tmp_store, review_project)

        negative = client.get("/projects/test-project-123/claims?limit=1&offset=-5")
        beyond_end = client.get("/projects/test-project-123/claims?limit=1&offset=99")

        assert negative.status_code == 200
        negative_data = negative.json()
        assert negative_data["returned"] == 1
        assert negative_data["total_claims"] == 2
        assert negative_data["limit"] == 1
        assert negative_data["offset"] == 0
        assert negative_data["claims"][0]["id"] == "claim-1"

        assert beyond_end.status_code == 200
        beyond_end_data = beyond_end.json()
        assert beyond_end_data["returned"] == 0
        assert beyond_end_data["total_claims"] == 2
        assert beyond_end_data["limit"] == 1
        assert beyond_end_data["offset"] == 99
        assert beyond_end_data["claims"] == []

    def test_get_project_claims_includes_anchor_details(
        self, client, tmp_store, review_project
    ):
        review_project.claims[0].supporting_anchors = [
            ClaimAnchor(
                doc_id="d1",
                start_char=0,
                end_char=12,
                quote_text="support text",
                quote_hash="support-hash",
                code_application_id="A1",
            )
        ]
        review_project.claims[0].contrary_anchors = [
            ClaimAnchor(
                doc_id="d1",
                start_char=20,
                end_char=35,
                quote_text="contrary text",
                quote_hash="contrary-hash",
            )
        ]
        tmp_store.save(review_project)

        resp = client.get("/projects/test-project-123/claims")

        assert resp.status_code == 200
        claim = resp.json()["claims"][0]
        assert claim["supporting_anchors"] == 1
        assert claim["contrary_anchors"] == 1
        assert claim["supporting_anchor_details"][0] == {
            "doc_id": "d1",
            "start_char": 0,
            "end_char": 12,
            "quote_hash": "support-hash",
            "quote_text": "support text",
            "segment_id": None,
            "code_application_id": "A1",
        }
        assert claim["contrary_anchor_details"][0]["quote_text"] == "contrary text"

    def test_get_project_claims_includes_scope(self, client):
        resp = client.get("/projects/test-project-123/claims")

        assert resp.status_code == 200
        claim = resp.json()["claims"][0]
        assert claim["scope"]["code_ids"] == ["C1"]
        assert claim["scope"]["corpus_level"] is False


class TestInvalidProjectIDBoundaries:
    @pytest.mark.parametrize("invalid_id", ["test-project-123!", "%2E%2E%2Ftest-project-123"])
    def test_invalid_project_ids_return_404_without_aliasing_existing_project(
        self, client, tmp_store, invalid_id
    ):
        original_scope = tmp_store.load("test-project-123").corpus_scope.model_dump()

        read_responses = [
            client.get(f"/projects/{invalid_id}/claims"),
            client.get(f"/projects/{invalid_id}/review/codes"),
        ]
        mutation_response = client.put(
            f"/projects/{invalid_id}/scope",
            json={
                "phenomenon": "Should not write",
                "population": "Should not write",
            },
        )

        for response in [*read_responses, mutation_response]:
            assert response.status_code == 404

        loaded = tmp_store.load("test-project-123")
        assert loaded.corpus_scope.model_dump() == original_scope


class TestCorpusScopeEndpoint:
    def test_get_project_scope_returns_current_scope(self, client):
        resp = client.get("/projects/test-project-123/scope")

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project-123"
        assert data["is_set"] is True
        assert data["scope"]["phenomenon"] == "AI workflow adoption"
        assert data["scope"]["population"] == "Clinic staff"
        assert data["scope"]["inclusion_criteria"] == ["Participated in the pilot"]

    def test_put_project_scope_updates_scope(self, client, tmp_store):
        resp = client.put("/projects/test-project-123/scope", json={
            "phenomenon": "AI scheduling adoption",
            "population": "Front desk staff",
            "sampling_frame": "Two pilot clinics",
            "inclusion_criteria": ["Used the scheduling tool"],
            "exclusion_criteria": ["No direct scheduling work"],
            "notes": "Updated through API.",
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["scope"]["phenomenon"] == "AI scheduling adoption"
        assert data["scope"]["population"] == "Front desk staff"
        loaded = tmp_store.load("test-project-123")
        assert loaded.corpus_scope is not None
        assert loaded.corpus_scope.sampling_frame == "Two pilot clinics"
        assert loaded.corpus_scope.notes == "Updated through API."


class TestAnalyticGoalEndpoint:
    def test_goal_api_round_trip_and_unknown_field_rejection(self, client, tmp_store):
        payload = {
            "analytic_profile": "thematic_framework",
            "category_development": "inductive",
            "research_questions": ["How do clinic staff use AI scheduling?"],
            "intended_use": "descriptive_mapping",
            "requested_outputs": ["codebook", "themes", "sourced_writeup"],
            "interpretive_focus": "Practices, barriers, and variation.",
            "non_claims": ["No population prevalence estimate."],
        }

        put = client.put("/projects/test-project-123/analytic-goal", json=payload)
        assert put.status_code == 200
        assert put.json()["active_goal"] == payload
        assert put.json()["last_run_goal"] is None

        get = client.get("/projects/test-project-123/analytic-goal")
        assert get.status_code == 200
        assert get.json() == put.json()
        loaded = tmp_store.load("test-project-123")
        assert loaded.config.analytic_goal == AnalyticGoal.model_validate(payload)

        invalid = client.put(
            "/projects/test-project-123/analytic-goal",
            json={**payload, "unexpected": "rejected"},
        )
        assert invalid.status_code == 422
        assert tmp_store.load("test-project-123").config.analytic_goal == loaded.config.analytic_goal

    def test_analyze_request_validates_goal_before_background_dispatch(self, client):
        invalid = client.post(
            "/analyze",
            json={
                "interviews": [{"content": "Participant: Evidence."}],
                "config": {
                    "analytic_goal": {
                        "analytic_profile": "thematic_framework",
                        "research_questions": [],
                        "intended_use": "descriptive_mapping",
                        "requested_outputs": ["themes"],
                    }
                },
            },
        )
        assert invalid.status_code == 422


class TestReviewCodesEndpoint:
    def test_returns_codes_with_applications(self, client):
        resp = client.get("/projects/test-project-123/review/codes")
        assert resp.status_code == 200
        data = resp.json()

        assert data["project_id"] == "test-project-123"
        assert data["project_name"] == "Test Review Project"
        assert data["pipeline_status"] == "paused_for_review"
        assert data["summary"]["codes_count"] == 3
        assert data["summary"]["applications_count"] == 4

        codes = data["codes"]
        assert len(codes) == 3

        # Check first code has applications grouped
        c1 = next(c for c in codes if c["id"] == "C1")
        assert c1["name"] == "Theme A"
        assert c1["confidence"] == 0.82
        assert c1["provenance"] == "llm"
        assert len(c1["applications"]) == 2
        assert c1["applications"][0]["doc_name"] == "interview1.txt"
        assert c1["applications"][0]["speaker"] == "P1"

        # Code with no applications
        c3 = next(c for c in codes if c["id"] == "C3")
        assert len(c3["applications"]) == 1  # A4

    def test_404_for_missing_project(self, client):
        resp = client.get("/projects/nonexistent/review/codes")
        assert resp.status_code == 404


class TestObservedPatternsEndpoint:
    def test_project_patterns_endpoint_returns_bounded_rows(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_patterns(tmp_store, review_project)

        resp = client.get("/projects/test-project-123/patterns?limit=1&offset=1")

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_patterns"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["pattern_summary"]["total_patterns"] == 2
        assert data["patterns"][0]["id"] == "pattern-2"
        assert data["patterns"][0]["pattern_kind"] == "divergent_code"
        assert data["patterns"][0]["causal_interpretation_status"] == "descriptive_only"
        assert "not causal proof" in data["caveat"]

    def test_project_patterns_endpoint_includes_anchor_details(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_patterns(tmp_store, review_project)

        resp = client.get("/projects/test-project-123/patterns?limit=1")

        assert resp.status_code == 200
        pattern = resp.json()["patterns"][0]
        assert pattern["support_anchor_count"] == 1
        assert pattern["support_anchor_details"][0]["quote_hash"] == "pattern-api-hash"

    def test_project_patterns_endpoint_bounds_limit_and_offset(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_patterns(tmp_store, review_project)

        negative = client.get("/projects/test-project-123/patterns?limit=-5")
        beyond_end = client.get("/projects/test-project-123/patterns?limit=1&offset=99")

        assert negative.status_code == 200
        assert negative.json()["returned"] == 0
        assert negative.json()["limit"] == 0

        assert beyond_end.status_code == 200
        assert beyond_end.json()["returned"] == 0
        assert beyond_end.json()["offset"] == 99


class TestAbductiveExplanationsEndpoint:
    def test_project_abductive_endpoint_returns_bounded_rows(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_abductive_candidates(tmp_store, review_project)

        resp = client.get(
            "/projects/test-project-123/abductive-explanations?limit=1&offset=1"
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_candidates"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["candidate_summary"]["total_candidates"] == 2
        assert data["candidates"][0]["id"] == "abductive-2"
        assert data["candidates"][0]["status"] == "candidate"
        assert data["candidates"][0]["source_pattern_ids"] == ["pattern-2"]
        assert "not causal proof" in data["caveat"]

    def test_project_abductive_endpoint_bounds_limit_and_offset(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_abductive_candidates(tmp_store, review_project)

        negative = client.get(
            "/projects/test-project-123/abductive-explanations?limit=-5"
        )
        beyond_end = client.get(
            "/projects/test-project-123/abductive-explanations?limit=1&offset=99"
        )

        assert negative.status_code == 200
        assert negative.json()["returned"] == 0
        assert negative.json()["limit"] == 0

        assert beyond_end.status_code == 200
        assert beyond_end.json()["returned"] == 0
        assert beyond_end.json()["offset"] == 99


class TestClaimRelationshipsEndpoint:
    def test_project_claim_relationships_endpoint_returns_bounded_rows(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_claim_relationships(tmp_store, review_project)

        resp = client.get(
            "/projects/test-project-123/claim-relationships?limit=1&offset=1"
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_relationships"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["claim_relationship_summary"]["total_relationships"] == 2
        row = data["claim_relationships"][0]
        assert row["id"] == "claim-rel-2"
        assert row["relationship_type"] == "contrasts"
        assert row["source_claim_text"] == (
            "Participants diverge on the position: Oversight timing remains contested."
        )
        assert "not a full semantic stance graph" in data["caveat"]

    def test_project_claim_relationships_endpoint_bounds_limit_and_offset(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_claim_relationships(tmp_store, review_project)

        negative = client.get("/projects/test-project-123/claim-relationships?limit=-5")
        beyond_end = client.get(
            "/projects/test-project-123/claim-relationships?limit=1&offset=99"
        )

        assert negative.status_code == 200
        assert negative.json()["returned"] == 0
        assert negative.json()["limit"] == 0

        assert beyond_end.status_code == 200
        assert beyond_end.json()["returned"] == 0
        assert beyond_end.json()["offset"] == 99


class TestReviewClaimsEndpoint:
    def test_returns_claims_for_review(self, client):
        resp = client.get("/projects/test-project-123/review/claims")

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project-123"
        assert data["project_name"] == "Test Review Project"
        assert data["pipeline_status"] == "paused_for_review"
        assert data["summary"]["claims_count"] == 1
        assert data["returned"] == 1
        assert data["total_claims"] == 1
        claim = data["claims"][0]
        assert claim["id"] == "claim-review-api"
        assert claim["kind"] == "code"
        assert claim["source_stage"] == "thematic_coding"
        assert claim["support_status"] == "needs_anchor"
        assert claim["adjudication_status"] == "pending"
        assert claim["claim_text"] == "Theme A is a code."
        assert claim["scope"]["code_ids"] == ["C1"]
        assert claim["origin_object_type"] == "code"
        assert claim["origin_object_id"] == "C1"
        assert claim["supporting_anchors"] == 0
        assert claim["contrary_anchors"] == 0
        assert claim["revision_history_count"] == 0
        assert claim["created_by"] == "llm"

    def test_review_claims_limit_offset(self, client, tmp_store, review_project):
        review_project.claims = [
            AnalyticClaim(
                id="claim-1",
                claim_kind=ClaimKind.CODE,
                source_stage="thematic_coding",
                claim_text="Claim 1.",
                scope=ClaimScope(code_ids=["C1"]),
                origin_object_type="code",
                origin_object_id="C1",
            ),
            AnalyticClaim(
                id="claim-2",
                claim_kind=ClaimKind.CODE,
                source_stage="thematic_coding",
                claim_text="Claim 2.",
                scope=ClaimScope(code_ids=["C2"]),
                origin_object_type="code",
                origin_object_id="C2",
            ),
        ]
        tmp_store.save(review_project)

        resp = client.get("/projects/test-project-123/review/claims?limit=1&offset=1")

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_claims"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["claims"][0]["id"] == "claim-2"

    def test_404_for_missing_project(self, client):
        resp = client.get("/projects/nonexistent/review/claims")
        assert resp.status_code == 404


class TestReviewNegativeCasesEndpoint:
    def test_returns_negative_cases_for_review(self, client, tmp_store, review_project):
        review_project.claims = [
            AnalyticClaim(
                id="claim-normal",
                claim_kind=ClaimKind.CODE,
                source_stage="thematic_coding",
                claim_text="Theme A is a code.",
                scope=ClaimScope(code_ids=["C1"]),
                origin_object_type="code",
                origin_object_id="C1",
            ),
            AnalyticClaim(
                id="neg-1",
                claim_kind=ClaimKind.NEGATIVE_CASE,
                source_stage="negative_case_analysis",
                claim_text="Negative case for Theme A: counterexample.",
                scope=ClaimScope(claim_ids=["claim-normal"], code_ids=["C1"]),
                origin_object_type="negative_case",
                origin_object_id="negative_case:0:Theme A",
                contrary_anchors=[
                    ClaimAnchor(
                        doc_id="d1",
                        start_char=7,
                        end_char=29,
                        quote_text="counterexample evidence",
                        quote_hash="abc123",
                        code_application_id="A1",
                    )
                ],
            ),
        ]
        tmp_store.save(review_project)

        resp = client.get("/projects/test-project-123/review/negative-cases")

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project-123"
        assert data["returned"] == 1
        assert data["total_negative_cases"] == 1
        negative_case = data["negative_cases"][0]
        assert negative_case["id"] == "neg-1"
        assert negative_case["kind"] == "negative_case"
        assert negative_case["scope"]["claim_ids"] == ["claim-normal"]
        assert negative_case["scope"]["code_ids"] == ["C1"]
        assert negative_case["claim_text"] == "Negative case for Theme A: counterexample."
        assert negative_case["contrary_anchors"] == 1
        assert negative_case["contrary_anchor_details"] == [
            {
                "doc_id": "d1",
                "start_char": 7,
                "end_char": 29,
                "quote_hash": "abc123",
                "quote_text": "counterexample evidence",
                "segment_id": None,
                "code_application_id": "A1",
            }
        ]

    def test_review_negative_cases_limit_offset(
        self, client, tmp_store, review_project
    ):
        review_project.claims = [
            AnalyticClaim(
                id="neg-1",
                claim_kind=ClaimKind.NEGATIVE_CASE,
                source_stage="negative_case_analysis",
                claim_text="Negative case 1.",
                scope=ClaimScope(code_ids=["C1"]),
                origin_object_type="negative_case",
                origin_object_id="negative_case:0",
            ),
            AnalyticClaim(
                id="neg-2",
                claim_kind=ClaimKind.NEGATIVE_CASE,
                source_stage="negative_case_analysis",
                claim_text="Negative case 2.",
                scope=ClaimScope(code_ids=["C2"]),
                origin_object_type="negative_case",
                origin_object_id="negative_case:1",
            ),
        ]
        tmp_store.save(review_project)

        resp = client.get(
            "/projects/test-project-123/review/negative-cases?limit=1&offset=1"
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_negative_cases"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["negative_cases"][0]["id"] == "neg-2"

    def test_404_for_missing_project(self, client):
        resp = client.get("/projects/nonexistent/review/negative-cases")
        assert resp.status_code == 404


class TestReviewRelationshipsEndpoint:
    def test_returns_relationships_for_review(self, client):
        resp = client.get("/projects/test-project-123/review/relationships")

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project-123"
        assert data["project_name"] == "Test Review Project"
        assert data["pipeline_status"] == "paused_for_review"
        assert data["summary"]["relationships_count"] == 2
        assert data["returned"] == 2
        assert data["total_relationships"] == 2
        code_rel = data["relationships"][0]
        assert code_rel["target_type"] == "code_relationship"
        assert code_rel["id"] == "CR1"
        assert code_rel["source_name"] == "Theme A"
        assert code_rel["target_name"] == "Theme B"
        assert code_rel["relationship_type"] == "supports"
        assert code_rel["evidence_count"] == 1
        entity_rel = data["relationships"][1]
        assert entity_rel["target_type"] == "entity_relationship"
        assert entity_rel["id"] == "ER1"
        assert entity_rel["source_name"] == "Scheduler"
        assert entity_rel["target_name"] == "Front desk"
        assert entity_rel["relationship_type"] == "used_by"
        assert entity_rel["evidence_count"] == 1

    def test_review_relationships_limit_offset(self, client):
        resp = client.get(
            "/projects/test-project-123/review/relationships?limit=1&offset=1"
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["returned"] == 1
        assert data["total_relationships"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        assert data["relationships"][0]["id"] == "ER1"

    def test_404_for_missing_project(self, client):
        resp = client.get("/projects/nonexistent/review/relationships")
        assert resp.status_code == 404


class TestReviewAbductiveCandidatesEndpoint:
    def test_returns_abductive_candidates_for_review(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_abductive_candidates(tmp_store, review_project)

        resp = client.get(
            "/projects/test-project-123/review/abductive-candidates?limit=1&offset=1"
        )

        assert resp.status_code == 200
        data = resp.json()
        assert data["project_id"] == "test-project-123"
        assert data["project_name"] == "Test Review Project"
        assert data["pipeline_status"] == "paused_for_review"
        assert data["summary"]["abductive_candidates_count"] == 2
        assert data["returned"] == 1
        assert data["total_abductive_candidates"] == 2
        assert data["limit"] == 1
        assert data["offset"] == 1
        candidate = data["abductive_candidates"][0]
        assert candidate["target_type"] == "abductive_candidate"
        assert candidate["id"] == "abductive-2"
        assert candidate["status"] == "candidate"
        assert candidate["source_pattern_ids"] == ["pattern-2"]
        assert "not causal proof" in data["caveat"]

    def test_404_for_missing_project(self, client):
        resp = client.get("/projects/nonexistent/review/abductive-candidates")
        assert resp.status_code == 404

    def test_bounds_limit_and_offset(self, client, tmp_store, review_project):
        _replace_with_two_abductive_candidates(tmp_store, review_project)

        resp = client.get(
            "/projects/test-project-123/review/abductive-candidates?limit=1000"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["limit"] == 100
        assert data["returned"] == 2

        resp = client.get(
            "/projects/test-project-123/review/abductive-candidates?limit=-5&offset=-1"
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["limit"] == 0
        assert data["offset"] == 0
        assert data["returned"] == 0


class TestReviewDecisionsEndpoint:
    def test_submit_decisions(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code", "target_id": "C1", "action": "approve", "rationale": "Good"},
                {"target_type": "code", "target_id": "C3", "action": "reject"},
            ]
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] == 2
        assert data["codes_remaining"] == 2  # C3 was rejected
        assert data["can_resume"] is True

    def test_decisions_persist(self, client, tmp_store):
        """Decisions should be saved to disk."""
        client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code", "target_id": "C2", "action": "modify",
                 "new_value": {"name": "Theme B (revised)"}},
            ]
        })
        # Reload from disk
        state = tmp_store.load("test-project-123")
        c2 = state.codebook.get_code("C2")
        assert c2.name == "Theme B (revised)"
        assert c2.provenance == Provenance.HUMAN

    def test_merge_decision(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code", "target_id": "C3", "action": "merge",
                 "new_value": {"merge_into": "C1"}},
            ]
        })
        assert resp.status_code == 200
        state = tmp_store.load("test-project-123")
        assert state.codebook.get_code("C3") is None
        # A4 should now point to C1
        a4 = next(a for a in state.code_applications if a.id == "A4")
        assert a4.code_id == "C1"

    def test_split_decision(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code", "target_id": "C1", "action": "split",
                 "new_value": {"new_codes": [
                     {"id": "C1a", "name": "Theme A1"},
                     {"id": "C1b", "name": "Theme A2"},
                 ], "application_assignments": {"A1": "C1a", "A2": "C1b"},
                 "child_parent_assignments": {}}},
            ]
        })
        assert resp.status_code == 200
        state = tmp_store.load("test-project-123")
        assert state.codebook.get_code("C1") is None
        assert state.codebook.get_code("C1a") is not None
        assert state.codebook.get_code("C1b") is not None

    def test_application_decision(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code_application", "target_id": "A2", "action": "reject"},
            ]
        })
        assert resp.status_code == 200
        state = tmp_store.load("test-project-123")
        assert all(a.id != "A2" for a in state.code_applications)

    def test_claim_decision_persists(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {
                    "target_type": "claim",
                    "target_id": "claim-review-api",
                    "action": "approve",
                    "rationale": "Reviewed against source evidence.",
                },
            ]
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] == 1
        assert data["claims_count"] == 1
        state = tmp_store.load("test-project-123")
        claim = state.claims[0]
        assert claim.adjudication_status == ClaimAdjudicationStatus.RETAINED
        assert claim.revision_history[-1].action == "approve"
        assert claim.revision_history[-1].rationale == "Reviewed against source evidence."

    def test_relationship_decision_persists(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {
                    "target_type": "code_relationship",
                    "target_id": "CR1",
                    "action": "modify",
                    "rationale": "Reviewer narrowed the relation.",
                    "new_value": {
                        "relationship_type": "moderates",
                        "strength": 0.9,
                        "evidence": ["reviewed evidence"],
                    },
                },
                {
                    "target_type": "entity_relationship",
                    "target_id": "ER1",
                    "action": "reject",
                    "rationale": "Entity link was unsupported.",
                },
            ]
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] == 2
        assert data["relationships_count"] == 1
        state = tmp_store.load("test-project-123")
        assert len(state.entity_relationships) == 0
        assert len(state.code_relationships) == 1
        rel = state.code_relationships[0]
        assert rel.relationship_type == "moderates"
        assert rel.strength == 0.9
        assert rel.evidence == ["reviewed evidence"]

    def test_abductive_candidate_decision_persists(
        self,
        client,
        tmp_store,
        review_project,
    ):
        _replace_with_two_abductive_candidates(tmp_store, review_project)

        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {
                    "target_type": "abductive_candidate",
                    "target_id": "abductive-1",
                    "action": "modify",
                    "rationale": "Reviewer narrowed the mechanism.",
                    "new_value": {
                        "explanation_text": "Handoff friction may explain adoption.",
                        "status": "needs_evidence_review",
                    },
                },
                {
                    "target_type": "abductive_candidate",
                    "target_id": "abductive-2",
                    "action": "reject",
                    "rationale": "Candidate was unsupported.",
                },
            ]
        })

        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] == 2
        assert data["abductive_candidates_count"] == 2
        state = tmp_store.load("test-project-123")
        candidate_1 = state.abductive_explanations[0]
        candidate_2 = state.abductive_explanations[1]
        assert candidate_1.explanation_text == "Handoff friction may explain adoption."
        assert candidate_1.status == AbductiveExplanationStatus.NEEDS_EVIDENCE_REVIEW
        assert candidate_2.status == AbductiveExplanationStatus.REJECTED

    def test_empty_decisions(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": []
        })
        assert resp.status_code == 200
        assert resp.json()["applied"] == 0

    def test_404_for_missing_project(self, client):
        resp = client.post("/projects/nonexistent/review/decisions", json={
            "decisions": []
        })
        assert resp.status_code == 404

    def test_rejects_missing_decision_fields(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [{}]
        })
        assert resp.status_code == 422

    def test_rejects_invalid_action(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "code", "target_id": "C1", "action": "invalid_action"},
            ]
        })
        assert resp.status_code == 422

    def test_rejects_non_list_decisions(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": "not-list"
        })
        assert resp.status_code == 422

    def test_rejects_unsupported_target_type(self, client):
        resp = client.post("/projects/test-project-123/review/decisions", json={
            "decisions": [
                {"target_type": "not_a_target", "target_id": "C1", "action": "approve"},
            ]
        })
        assert resp.status_code == 400
        assert "Unknown target_type" in resp.json()["detail"]


class TestApproveAllEndpoint:
    def test_approve_all(self, client, tmp_store):
        resp = client.post("/projects/test-project-123/review/approve-all")
        assert resp.status_code == 200
        data = resp.json()
        assert data["applied"] == 3
        assert data["can_resume"] is True

        # Verify all codes are now human-approved
        state = tmp_store.load("test-project-123")
        for code in state.codebook.codes:
            assert code.provenance == Provenance.HUMAN

    def test_404_for_missing_project(self, client):
        resp = client.post("/projects/nonexistent/review/approve-all")
        assert resp.status_code == 404


class TestLegacyReviewEndpoint:
    def test_legacy_post_still_works(self, client):
        """The old POST /projects/{id}/review should still work."""
        resp = client.post("/projects/test-project-123/review", json={
            "decisions": [
                {"target_type": "code", "target_id": "C1", "action": "approve"},
            ]
        })
        assert resp.status_code == 200
        assert resp.json()["applied"] == 1

    def test_legacy_post_rejects_invalid_payload(self, client):
        resp = client.post("/projects/test-project-123/review", json={
            "decisions": [{}]
        })
        assert resp.status_code == 422
