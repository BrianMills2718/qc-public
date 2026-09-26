from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
import gzip
import hashlib
import json
from pathlib import Path
import shutil
import sqlite3
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from qc_clean.core.public_demo import (
    GuestBudgetLedger,
    GuestRequestRateLimiter,
    GuestAnalysisCreateRequest,
    GuestSessionStore,
    PublicDemoPolicy,
    PublicExampleManifest,
    PublicExampleError,
    load_public_comparison,
    load_public_qualitative_comparison,
    load_public_analysis_manuscript_baseline,
    load_public_analytic_depth,
    load_public_case_profiles,
    load_public_evidence_audit,
    load_public_example,
    load_public_participant_typology,
    load_public_research_report,
    load_public_relationship_evidence_audit,
    load_public_source_role_audit,
    run_guest_analysis,
    verify_public_example,
    write_public_analysis_manuscript_package,
    write_public_example_package,
    write_public_research_report_package,
    write_public_relationship_evidence_audit_package,
)
from qc_clean.core.corpus_question import (
    _catalog,
    CorpusAnswerClaim,
    CorpusAnswerProposal,
    CorpusQuestionRequest,
    SupportedCorpusAnswer,
    answer_corpus_question,
)
from qc_clean.core.cross_case_knowledge import (
    CrossCaseKnowledgeRead,
    KnowledgeCodeSummary,
)
from qc_clean.core.relationship_evidence_audit import (
    RelationshipAuditPackage,
    RelationshipAuditProposal,
    project_relationship_candidate_set,
    validate_relationship_audit_proposal,
)
from qc_clean.core.research_report import ResearchReportPackage
from qc_clean.core.analysis_manuscript import AnalysisManuscriptPackage
from qc_clean.core.analytic_goal import freeze_analytic_goal
from qc_clean.core.sourced_writeup import project_sourced_writeup
from qc_clean.schemas.domain import (
    AnalyticGoal,
    CorpusScope,
    Document,
    EvidenceEmphasis,
    Methodology,
    Segment,
)
from qc_clean.schemas.domain import PipelineStatus
from qc_clean.plugins.api.api_server import QCAPIServer
from qc_clean.plugins.api.public_demo_ui import (
    render_code_evidence,
    render_public_cross_case_knowledge,
    render_public_example,
    render_sourced_analysis,
)
from scripts.build_reviewer_demo import _demo_state


@pytest.fixture(autouse=True)
def public_rate_secret(monkeypatch) -> None:
    monkeypatch.setenv("QC_PUBLIC_RATE_SECRET", "test-public-rate-secret-32-bytes-long")


def _guest_payload(
    *,
    name: str = "interview.txt",
    content: str = "A short interview.",
) -> dict:
    return {
        "documents": [{"name": name, "content": content}],
        "analytic_goal": {
            "analytic_profile": "qualitative_content_analysis",
            "category_development": "hybrid",
            "research_questions": [
                "What matters to this participant?",
                "How does context shape that account?",
            ],
            "intended_use": "descriptive_mapping",
            "requested_outputs": [
                "codebook",
                "themes",
                "claims",
                "negative_cases",
                "sourced_writeup",
            ],
            "interpretive_focus": "Preserve variation by participant role.",
            "non_claims": ["Do not infer population prevalence."],
        },
        "corpus_scope": {
            "phenomenon": "Experiences described in the interviews",
            "population": "Interviewed participants",
            "sampling_frame": "Uploaded interviews selected by the researcher",
            "inclusion_criteria": ["Uploaded plain-text interview"],
            "exclusion_criteria": ["Documents outside the uploaded selection"],
            "notes": "Interpret only within the uploaded corpus.",
        },
    }


def test_public_mode_exposes_only_home_health_and_example(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QC_PUBLIC_EXAMPLE_DIR", str(tmp_path / "missing"))
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    home = client.get("/")
    assert home.status_code == 200
    assert "Do deeper qualitative analysis without losing the evidence" in home.text
    assert "Interview transcripts" in home.text
    assert "Coding and comparison" in home.text
    assert "Inspectable findings" in home.text
    assert "Analyze the whole corpus" in home.text
    assert "Test interpretations" in home.text
    assert "Inspect and revise" in home.text
    assert "Advanced workflows" in home.text
    assert "These are separate examples, not required stages" in home.text
    assert "contradictions and negative cases" in home.text
    assert "<h2>Walkthrough</h2>" not in home.text
    assert "When running your own analysis" not in home.text
    assert 'href="/public/start"' in home.text
    assert 'href="/public/theory/entman"' in home.text
    assert 'href="/public/theory/brumaire-roundtrip"' in home.text
    stable_entry = client.get("/public", follow_redirects=False)
    assert stable_entry.status_code == 307
    assert stable_entry.headers["location"] == "/"
    brumaire = client.get("/public/theory/brumaire-roundtrip")
    assert brumaire.status_code == 200
    assert "No independent comparative verdict" in brumaire.text
    assert "82 of 82" in brumaire.text
    assert "Retain the rivals; do not adopt a revision yet" in brumaire.text
    assert "numerical winner" in brumaire.text
    brumaire_data = client.get("/public/theory/brumaire-roundtrip/data")
    assert brumaire_data.status_code == 200
    assert brumaire_data.json()["schema_version"] == (
        "brumaire-theory-roundtrip-read/1"
    )
    assert [
        item["id"] for item in brumaire_data.json()["pre_test_theory"]["propositions"]
    ] == ["h1", "h2", "h3"]
    assert brumaire_data.json()["method_result"]["comparative_support_count"] == 0
    assert brumaire_data.json()["method_result"]["verdict_count"] == 0
    entman = client.get("/public/theory/entman")
    assert entman.status_code == 200
    assert "Framing Theory — Entman (1993)" in entman.text
    assert "Constitutive definition—not a causal-effect claim" in entman.text
    assert "no minimum cardinality is asserted" in entman.text
    assert "passage_unavailable" in entman.text
    assert 'href="/public/theory/entman/deductive-example"' in entman.text
    entman_data = client.get("/public/theory/entman/data")
    assert entman_data.status_code == 200
    assert entman_data.json()["schema_version"] == "entman-neutral-seam/1"
    assert entman_data.json()["source_binding"]["inspection"][
        "operationalization_artifact_sha256"
    ] == "460e4d6de1dedc2cfa5cff7262244a7d7e6b3a046f3b90fe9a6e7d78f00af3d9"
    deductive = client.get("/public/theory/entman/deductive-example")
    assert deductive.status_code == 200
    assert "See a published theory become a deductive codebook" in deductive.text
    assert "Problem definition" in deductive.text
    assert "Causal diagnosis" in deductive.text
    assert "Moral judgment" in deductive.text
    assert "Treatment recommendation" in deductive.text
    assert "Iran seeks to stoke discord" in deductive.text
    deductive_data = client.get("/public/theory/entman/deductive-example/data")
    assert deductive_data.status_code == 200
    assert deductive_data.json()["schema_version"] == "entman-deductive-example/1"
    assert len(deductive_data.json()["codes"]) == 4
    assert client.get("/public/example").status_code == 503
    assert client.get("/projects/reviewer-demo").status_code == 404
    assert client.get("/docs").status_code == 404


def test_public_example_package_is_hash_bound_and_projection_ready(tmp_path) -> None:
    source = tmp_path / "source.json"
    source.write_text(_demo_state().model_dump_json(), encoding="utf-8")
    output = tmp_path / "example"
    manifest = write_public_example_package(source, output)
    assert verify_public_example(output).example_id == manifest.example_id
    assert (output / "ATTRIBUTION.md").is_file()
    assert not (output / "project_state.json").exists()
    manifest_path = output / "public_example.json"
    manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_payload["state_encoding"] = "identity"
    manifest_path.write_text(json.dumps(manifest_payload), encoding="utf-8")
    with pytest.raises(ValueError, match="path and encoding disagree"):
        verify_public_example(output)
    manifest_path.write_text(manifest.model_dump_json(), encoding="utf-8")
    (output / "project_state.json.gz").write_bytes(gzip.compress(b"tampered", mtime=0))
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_public_example(output)


def test_public_source_role_audit_is_hash_bound_and_matches_state(tmp_path) -> None:
    state = _demo_state()
    audit = {
        "source_application_count": len(state.code_applications),
        "retained_application_count": len(state.code_applications),
        "excluded_context_only_count": 0,
        "mixed_application_count": 0,
        "source_segment_count": len(state.segments),
        "projected_segment_count": len(state.segments),
        "projected_target_segment_count": len(state.segments),
        "projected_context_segment_count": 0,
        "retained_by_document": {
            state.code_applications[0].doc_id: len(state.code_applications)
        },
        "excluded_application_ids": [],
        "mixed_application_ids": [],
    }
    state.config.extra["source_role_projection"] = audit
    source = tmp_path / "source.json"
    source.write_text(state.model_dump_json(), encoding="utf-8")
    output = tmp_path / "example"
    manifest = write_public_example_package(source, output)
    payload = (
        json.dumps({
            "schema_version": 1,
            "source_role_projection": audit,
            "case_profile_reference_pruning": {
                "assertion_count": 0,
                "touched_assertion_count": 0,
                "removed_reference_count": 0,
            },
        }, sort_keys=True) + "\n"
    ).encode()
    (output / "source_role_audit.json").write_bytes(payload)
    manifest = manifest.model_copy(update={
        "source_role_audit_path": "source_role_audit.json",
        "source_role_audit_sha256": hashlib.sha256(payload).hexdigest(),
    })
    (output / "public_example.json").write_text(
        manifest.model_dump_json(), encoding="utf-8"
    )

    assert (
        load_public_source_role_audit(output)
        .source_role_projection.model_dump(mode="json")
        == audit
    )
    (output / "source_role_audit.json").write_text("{}", encoding="utf-8")
    with pytest.raises(PublicExampleError, match="hash mismatch"):
        verify_public_example(output)


def test_public_example_package_can_preserve_comparison_payload(tmp_path) -> None:
    source = tmp_path / "source.json"
    source.write_text(_demo_state().model_dump_json(), encoding="utf-8")
    comparison_source = tmp_path / "comparison.json"
    comparison_source.write_text('{"fixture":true}\n', encoding="utf-8")

    manifest = write_public_example_package(
        source,
        tmp_path / "example",
        comparison_source=comparison_source,
    )

    assert manifest.comparison_path == "public_comparison.json"
    assert manifest.comparison_sha256 == hashlib.sha256(
        comparison_source.read_bytes()
    ).hexdigest()
    assert (tmp_path / "example" / "public_comparison.json").read_bytes() == (
        comparison_source.read_bytes()
    )


def test_public_relationship_evidence_audit_is_hash_bound(tmp_path) -> None:
    state = _demo_state()
    source = tmp_path / "source.json"
    source.write_text(state.model_dump_json(), encoding="utf-8")
    package_root = tmp_path / "example"
    manifest = write_public_example_package(source, package_root)
    audits = []
    for relationship in state.code_relationships:
        candidate = project_relationship_candidate_set(state, relationship)
        audits.append(
            validate_relationship_audit_proposal(
                candidate,
                RelationshipAuditProposal(
                    candidate_set_sha256=candidate.candidate_set_sha256,
                    review_complete=True,
                ),
            )
        )
    package = RelationshipAuditPackage(
        source_state_sha256=manifest.state_sha256,
        model_name="test/model",
        reasoning_effort="none",
        trace_id="test/public-relationship-audit",
        prompt_revision="test-v1",
        relationship_audits=audits,
    )

    read = write_public_relationship_evidence_audit_package(package_root, package)

    assert len(read.relationships) == len(state.code_relationships)
    assert verify_public_example(package_root).relationship_audit_available is True
    assert len(load_public_relationship_evidence_audit(package_root).relationships) == len(
        state.code_relationships
    )
    audit_path = package_root / "relationship_evidence_audit.json"
    audit_path.write_bytes(audit_path.read_bytes() + b"\n")
    with pytest.raises(PublicExampleError, match="relationship evidence audit hash mismatch"):
        load_public_relationship_evidence_audit(package_root)


def test_public_example_report_is_hash_bound_and_reachable(monkeypatch, tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    manifest = PublicExampleManifest.model_validate_json(
        (package / "public_example.json").read_bytes()
    )
    report = ResearchReportPackage.model_validate_json(
        (package / "research_report.json").read_bytes()
    )
    write_public_research_report_package(package, report)
    manifest = PublicExampleManifest.model_validate_json(
        (package / "public_example.json").read_bytes()
    )
    assert manifest.research_report_path == "research_report.json"
    installed_report = load_public_research_report(package)
    assert installed_report.coverage == "complete"
    assert installed_report.included_rq_indexes == [1, 2, 3]

    monkeypatch.setenv("QC_PUBLIC_EXAMPLE_DIR", str(package))
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)
    home_html = client.get("/").text
    assert 'href="/public/example">Inspect the codes, findings, and source evidence' in home_html
    assert 'href="/public/example/theory/report#p5-semantic-thread"' in home_html
    assert "See what the new case found" in home_html
    assert "what remains unresolved" in home_html
    assert 'href="/public/theory/brumaire-roundtrip"' in home_html
    assert home_html.index('id="completed-example"') < home_html.index(
        'id="advanced-workflows"'
    )
    overview_html = client.get("/public/example").text
    assert 'href="/public/example/report"' in overview_html
    assert "Review preview" not in overview_html
    assert overview_html.index('href="/public/example/research"') < overview_html.index(
        'href="/public/example/report"'
    ) < overview_html.index('href="/public/example/paper"')
    assert overview_html.index('href="/public/example/paper"') < overview_html.index(
        'href="/public/example/matrix"'
    )
    assert overview_html.index('href="/public/example/matrix"') < overview_html.index(
        'href="/public/example/cases"'
    )
    assert overview_html.index('href="/public/example/cases"') < overview_html.index(
        'href="/public/example/knowledge"'
    ) < overview_html.index('href="/public/example/theory"')
    assert overview_html.index('href="/public/example/theory"') < overview_html.index(
        'href="/public/example/theory/report"'
    ) < overview_html.index(
        'href="/public/example/findings"'
    )
    research_html = client.get("/public/example/research").text
    assert research_html.count("Next: Research report") == 2
    assert client.get("/public/example/report").status_code == 200
    report_html = client.get("/public/example/report").text
    assert "gpt-5.6-terra" in report_html
    assert "Medium</strong> thinking level" in report_html
    assert report_html.count("← Research goal and corpus") == 3
    assert report_html.count("Next: Analysis paper") == 2
    paper_response = client.get("/public/example/paper")
    assert paper_response.status_code == 200
    assert "Open Science in Linguistics: Meanings, Learning Pathways" in paper_response.text
    assert "Source-linked analytic appendix" in paper_response.text
    assert "Revised reader manuscript" in paper_response.text
    assert "View frozen baseline" in paper_response.text
    assert "View revised paper" not in paper_response.text
    assert "open full source context" in paper_response.text
    assert "Produced solely from frozen Super Qualitative Analysis outputs" in paper_response.text
    assert "gpt-5.6-luna · medium thinking" in paper_response.text
    assert "Compare with the original researcher analysis" not in paper_response.text
    assert client.get("/public/example/paper.md").status_code == 200
    paper_data = client.get("/public/example/data/paper")
    assert paper_data.status_code == 200
    assert len(paper_data.json()["results"]) == 6
    assert paper_data.json()["input_policy"] == "qc_artifacts_only_no_human_paper"
    assert paper_data.json()["appendix"]
    assert client.get("/public/example/paper/baseline").status_code == 200
    assert client.get("/public/example/paper/baseline.md").status_code == 200
    assert client.get("/public/example/data/paper/baseline").status_code == 200
    matrix_html = client.get("/public/example/matrix").text
    assert matrix_html.count("← Analysis paper") == 2
    cases_html = client.get("/public/example/cases").text
    assert cases_html.count("Next: Cross-case knowledge") == 2
    knowledge_response = client.get("/public/example/knowledge")
    assert knowledge_response.status_code == 200
    assert "125 positions across 25 interviews" in knowledge_response.text
    assert "gpt-5.6-luna" in knowledge_response.text
    assert "medium thinking" in knowledge_response.text
    assert "How participants define and delimit key concepts" in knowledge_response.text
    assert "How awareness and practice changed" in knowledge_response.text
    assert "How participants explain change" in knowledge_response.text
    assert "Open Access is narrower" in knowledge_response.text
    assert "From minimal OSF use to routine repository sharing" in knowledge_response.text
    assert "Training and exposure build practical awareness" in knowledge_response.text
    assert knowledge_response.text.count("Next: Candidate grounded theory") == 2
    knowledge_data = client.get("/public/example/data/knowledge")
    assert knowledge_data.status_code == 200
    assert knowledge_data.json()["position_count"] == 125
    assert len(knowledge_data.json()["relationships"]) == 35
    depth_data = client.get("/public/example/data/analytic-depth")
    assert depth_data.status_code == 200
    assert len(depth_data.json()["concept_boundaries"]) == 3
    assert len(depth_data.json()["trajectories"]) == 8
    assert len(depth_data.json()["mechanism_chains"]) == 6
    relationship_graph = client.get(
        "/public/example/data/analytic-relationship-graph"
    )
    assert relationship_graph.status_code == 200
    assert relationship_graph.json()["node_count"] == 29
    assert relationship_graph.json()["edge_count"] == 35
    assert relationship_graph.json()["component_count"] == 2
    assert relationship_graph.json()["canvas_renderable"] is True
    selected_code = next(
        item["code_id"]
        for item in knowledge_data.json()["codes"]
        if item["position_count"] > 0
    )
    assert client.get(
        "/public/example/knowledge", params={"code_id": selected_code}
    ).status_code == 200
    assert client.get(
        "/public/example/knowledge", params={"code_id": "not-a-code"}
    ).status_code == 404
    relationship_id = knowledge_data.json()["relationships"][0]["relationship_id"]
    relationship_html = client.get(
        f"/public/example/relationships/{relationship_id}"
    ).text
    assert "Direct support" in relationship_html
    assert "Adds a condition" in relationship_html
    assert "Points against" in relationship_html
    assert "Other reviewed" in relationship_html
    assert "full_source_passage" not in relationship_html
    theory_response = client.get("/public/example/theory")
    assert theory_response.status_code == 200
    assert "Making openness workable" in theory_response.text
    assert "Conditional and situated openness" in theory_response.text
    assert "Inspect category evidence" in theory_response.text
    assert "Evidence-steppable theory-quality audit" in theory_response.text
    assert "How this theory was developed" in theory_response.text
    assert "Assembling claim-adequate, interpretable access" in theory_response.text
    assert "8 incidents · 8 comparisons · 8 categories · 3 memos" in theory_response.text
    assert theory_response.text.index(
        "Assembling claim-adequate, interpretable access"
    ) < theory_response.text.index("Making openness workable")
    assert "Complementary earlier code-derived synthesis" in theory_response.text
    assert theory_response.text.count("Evidence appraisal") == 6
    assert "Evidence-based revision" in theory_response.text
    assert "source units are counted in both direct support and added conditions" in theory_response.text
    assert "Appraised by codex/gpt-5.6-terra with medium thinking" in theory_response.text
    assert theory_response.text.count("Next: Grounded-theory report") == 2
    grounded_theory_report = client.get("/public/example/theory/report")
    assert grounded_theory_report.status_code == 200
    assert "Grounded-theory report" in grounded_theory_report.text
    assert "The explanatory model" in grounded_theory_report.text
    assert "Evidence-appraised propositions" in grounded_theory_report.text
    assert "What the corpus supports—and what to sample next" in grounded_theory_report.text
    assert "Seven effective propositions" in grounded_theory_report.text
    assert "Effective proposition P4a" in grounded_theory_report.text
    assert "Effective proposition P4b" in grounded_theory_report.text
    assert "Interactive theory graph" in grounded_theory_report.text
    assert "Follow one explanation from interviews to a real case result" in (
        grounded_theory_report.text
    )
    assert "Internal reference" in grounded_theory_report.text
    assert "The new case did not confirm or reject the disclosure-burden explanation." in (
        grounded_theory_report.text
    )
    assert "Read the case result and evidence" in grounded_theory_report.text
    assert 'href="#effective-P5"' in grounded_theory_report.text
    assert 'data-focus-proposition="P5"' in grounded_theory_report.text
    assert 'href="#evidence-P5"' in grounded_theory_report.text
    assert 'href="#theory-testing-P5"' in grounded_theory_report.text
    assert 'href="#p5-new-case-result"' in grounded_theory_report.text
    assert 'href="#p5-second-model-review"' in grounded_theory_report.text
    assert "Did a second model agree with the case result?" in grounded_theory_report.text
    assert "They do not show the dated decisions" in grounded_theory_report.text
    assert "It did not independently retrieve the original sources" in grounded_theory_report.text
    assert "openrouter/deepseek/deepseek-v4-flash" in grounded_theory_report.text
    assert "P5 · p5-v1" in grounded_theory_report.text
    assert "What did a new case add to the disclosure-burden explanation?" in (
        grounded_theory_report.text
    )
    assert "Result: not enough to confirm or reject the disclosure-burden explanation." in (
        grounded_theory_report.text
    )
    assert "Keep the disclosure-burden explanation as an unconfirmed candidate." in (
        grounded_theory_report.text
    )
    assert "Why the Process Tracing conclusion is withheld" in grounded_theory_report.text
    assert "0.278535" not in grounded_theory_report.text
    assert "Integrated theory" in grounded_theory_report.text
    assert "Show category links" in grounded_theory_report.text
    assert "Category relationships" in grounded_theory_report.text
    assert "intentionally omitted from that relationship-only view" in (
        grounded_theory_report.text
    )
    assert "Eight typed category links" in grounded_theory_report.text
    assert "Conceptual follow-up only—not an estimated SEM" in grounded_theory_report.text
    assert "From qualitative theory to a candidate quantitative design" in grounded_theory_report.text
    assert "From theory to testing" in grounded_theory_report.text
    assert "Within-case process tracing" in grounded_theory_report.text
    assert "Longitudinal multilevel choice model" in grounded_theory_report.text
    assert "Exploratory appraisal supported; independent test not supported" in grounded_theory_report.text
    assert "One-year OSF deposit delay" in grounded_theory_report.text
    assert "Evidence needed for an authentic test" in grounded_theory_report.text
    assert "Cross-case comparison of the current interviews" in grounded_theory_report.text
    assert "Partial pathway instance" in grounded_theory_report.text
    assert "Contrasting outcome" in grounded_theory_report.text
    assert 'href="#fitness-case-a18-required-archive-minimum-compliance"' in (
        grounded_theory_report.text
    )
    assert "Inspect semantic structure and quantitative translation" in grounded_theory_report.text
    assert "Authoritative wording coverage" in grounded_theory_report.text
    assert "meaning units cover all" in grounded_theory_report.text
    assert "Predicate contract" in grounded_theory_report.text
    assert "New hypothesis-generation register" in grounded_theory_report.text
    assert "Not established by an accepted qualitative proposition" in grounded_theory_report.text
    assert grounded_theory_report.text.count("← Candidate grounded theory") == 3
    assert grounded_theory_report.text.count("Next: Sourced findings") == 2
    theory_view_data = client.get("/public/example/data/theory-view")
    assert theory_view_data.status_code == 200
    assert [
        item["effective_id"]
        for item in theory_view_data.json()["effective_propositions"]
    ] == ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6"]
    assert (
        len(theory_view_data.json()["effective_propositions"][3]["evidence_assessments"])
        == 55
    )
    theory_model_data = client.get("/public/example/data/theory-model")
    assert theory_model_data.status_code == 200
    theory_model_payload = theory_model_data.json()
    assert theory_model_payload["schema_version"] == 3
    assert theory_model_payload["theory_version_id"] == "open-science-theory-v1"
    assert [item["effective_id"] for item in theory_model_payload["propositions"]] == [
        "P1", "P2", "P3", "P4a", "P4b", "P5", "P6"
    ]
    assert theory_model_payload["propositions"][0]["relation_type"] == "constitutive"
    assert theory_model_payload["propositions"][0]["modality"] == "unspecified"
    p1_root = next(
        item
        for item in theory_model_payload["propositions"][0]["components"]
        if item["component_id"]
        == theory_model_payload["propositions"][0]["root_component_id"]
    )
    assert p1_root["scope"]["claim_status"] == "within_candidate_account"
    p6 = next(
        item
        for item in theory_model_payload["propositions"]
        if item["effective_id"] == "P6"
    )
    c2 = next(
        item
        for item in p6["category_bindings"]
        if item["category_name"] == "Terminological and audience boundary work"
    )
    assert c2["binding_coverage"] == "partial"
    assert c2["concept_feature_ref"]["feature_id"] == "audience-specific-presentation"
    assert len(theory_model_payload["predicate_signatures"]) == 8
    p3 = next(
        item
        for item in theory_model_payload["propositions"]
        if item["effective_id"] == "P3"
    )
    p3_sequence = next(
        item
        for item in p3["components"]
        if item["component_id"] == "p3-pathway-group"
    )
    assert p3_sequence["minimum_satisfied"] == 2
    assert p3_sequence["inference_policy"] == "ordered_transition_only"
    assert "".join(item["wording_span"] for item in p3["meaning_units"]) == (
        p3["authoritative_statement"]
    )
    assert p6["configurational_form"] == "descriptive_bundle"
    p6_bundle = next(
        item
        for item in p6["components"]
        if item["component_id"] == "p6-condition-group"
    )
    assert p6_bundle["operator"] == "descriptive_bundle"
    assert p6_bundle["minimum_satisfied"] is None
    assert len(
        theory_model_payload["quantitative_specification"]["candidate_paths"]
    ) == 6
    assert len(
        theory_model_payload["quantitative_specification"][
            "hypothesis_generation_register"
        ]
    ) == 1
    assert theory_model_payload["propositions"][0]["projection"]["semantic_compatibility"] == "refuse"
    assert theory_model_payload["quantitative_specification"]["verdict"] == "conceptual_follow_up_only"
    theory_test_return_data = client.get(
        "/public/example/data/p5-theory-test-return"
    )
    assert theory_test_return_data.status_code == 200
    theory_test_return_payload = theory_test_return_data.json()
    assert theory_test_return_payload["target"]["proposition_id"] == "P5"
    assert theory_test_return_payload["target"]["theory_version"] == "p5-v1"
    assert theory_test_return_payload["method_appraisal"]["target_status"] == (
        "indeterminate"
    )
    assert theory_test_return_payload["method_appraisal"]["publication_gate"][
        "status"
    ] == "blocked"
    assert theory_test_return_payload["theory_update"]["disposition"] == (
        "retain_unconfirmed"
    )
    second_review = client.get("/public/example/data/p5-second-model-review")
    assert second_review.status_code == 200
    assert second_review.json()["source_return_id"] == theory_test_return_payload["return_id"]
    assert second_review.json()["review"]["verdict"] == "retain_unconfirmed"
    testing = theory_model_payload["theory_testing_comparison"]
    assert testing["proposition_id"] == "P5"
    assert [item["method_id"] for item in testing["method_designs"]] == [
        "process_tracing",
        "longitudinal_multilevel_model",
    ]
    source_fitness = testing["process_tracing_source_fitness"]
    assert source_fitness["disposition"] == "exploratory_appraisal_supported"
    assert source_fitness["source_exposure"] == "same_corpus_generated_p5"
    assert source_fitness["independent_test_supported"] is False
    assert source_fitness["process_tracing_execution_supported"] is False
    assert [item["case_id"] for item in source_fitness["candidate_case_narratives"]] == [
        "a18-required-archive-minimum-compliance",
        "a23-one-year-osf-delay",
        "a21-early-sharing-contrast",
    ]
    assert [
        item["comparison_role"]
        for item in source_fitness["candidate_case_narratives"]
    ] == [
        "partial_pathway_instance",
        "partial_pathway_instance",
        "contrasting_outcome",
    ]
    assert source_fitness["candidate_case_narratives"][2]["reported_outcome"].startswith(
        "The participant reports routinely sharing"
    )
    assert testing["recommended_first_design"] == "process_tracing"
    theory_graph_data = client.get("/public/example/data/theory-graph")
    assert theory_graph_data.status_code == 200
    theory_graph_payload = theory_graph_data.json()
    assert len(theory_graph_payload["nodes"]) == 79
    assert len(theory_graph_payload["edges"]) == 95
    assert len(
        [item for item in theory_graph_payload["nodes"] if item["node_type"] == "theory"]
    ) == 1
    assert [
        item["proposition_id"]
        for item in theory_graph_payload["nodes"]
        if item["node_type"] == "proposition"
    ] == ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6"]
    assert any(
        item["component_type"] == "relation"
        and item["proposition_id"] == "P5"
        and item["role"] == "mechanism"
        for item in theory_graph_payload["nodes"]
    )
    assert len(
        [
            item
            for item in theory_graph_payload["edges"]
            if item["edge_type"] == "category_binding"
        ]
    ) == 17
    assert len(
        [
            item
            for item in theory_graph_payload["edges"]
            if item["edge_type"] == "theory_proposition"
        ]
    ) == 7
    audience_boundary = next(
        item
        for item in theory_graph_payload["nodes"]
        if item["label"] == "Terminological and audience boundary work"
    )
    assert audience_boundary["integration_status"] == "partial_semantic_only"
    assert audience_boundary["connected_proposition_ids"] == ["P6"]
    assert audience_boundary["semantic_binding_types"] == ["qualifier_bound"]
    assert audience_boundary["semantic_binding_coverages"] == ["partial"]
    assert audience_boundary["typed_relationship_ids"] == []
    theory_data = client.get("/public/example/data/theory")
    assert theory_data.status_code == 200
    assert len(theory_data.json()["categories"]) == 6
    assert len(theory_data.json()["relationships"]) == 6
    assert len(theory_data.json()["propositions"]) == 4
    theory_development_data = client.get("/public/example/data/theory-development")
    assert theory_development_data.status_code == 200
    theory_development_payload = theory_development_data.json()
    assert theory_development_payload["method_status"] == (
        "five_interview_integrated_gt_prototype"
    )
    full_corpus_development = client.get(
        "/public/example/data/theory-development/full-corpus"
    )
    assert full_corpus_development.status_code == 200
    full_corpus_payload = full_corpus_development.json()
    assert full_corpus_payload["method_status"] == "full_corpus_iterative_gt_development"
    assert len(full_corpus_payload["document_names_in_order"]) == 25
    assert len(full_corpus_payload["iteration_history"]) == 5
    assert theory_development_payload["run"]["model_name"] == "codex/gpt-5.6-luna"
    assert theory_development_payload["run"]["reasoning_effort"] == "medium"
    assert len(theory_development_payload["incidents"]) == 12
    assert len(theory_development_payload["comparisons"]) == 8
    assert len(theory_development_payload["categories"]) == 7
    assert theory_development_payload["schema_version"] == 2
    assert all(
        item["appraisal"] is not None
        for item in theory_development_payload["propositions"]
    )
    assert {
        item["appraisal"]["revision_action"]
        for item in theory_development_payload["propositions"]
    } == {"retain", "narrow"}
    theory_quality_data = client.get("/public/example/data/theory-quality-audit")
    assert theory_quality_data.status_code == 200
    theory_quality_payload = theory_quality_data.json()
    assert len(theory_quality_payload["propositions"]) == 4
    revisions = [
        item["proposed_revision"]
        for item in theory_quality_payload["propositions"]
        if item["proposed_revision"] is not None
    ]
    assert len(revisions) == 1
    assert revisions[0]["run"]["model_name"] == "codex/gpt-5.6-luna"
    assert revisions[0]["run"]["reasoning_effort"] == "medium"
    findings_html = client.get("/public/example/findings").text
    assert findings_html.count("← Grounded-theory report") == 2
    graphs_html = client.get("/public/example/graphs").text
    analytic_relationship_html = graphs_html.split('data-panel="codes"', 1)[1].split(
        'data-panel="entities"', 1
    )[0]
    assert "Occurrence not yet source-audited" not in analytic_relationship_html
    assert "Compare all audited relationships" in graphs_html
    assert 'id="analytic-graph"' in graphs_html
    assert "Every arrow is annotated" in graphs_html
    assert "never remove annotations" in graphs_html
    assert 'id="analytic-rq-filter"' in graphs_html
    assert 'id="analytic-role-filter"' in graphs_html
    assert "Complete relationship evidence" in graphs_html
    assert client.get("/public/example/data/report").status_code == 200
    assert client.get("/public/example/report.md").status_code == 200

    previous_manifest = (package / "public_example.json").read_bytes()
    previous_report = (package / "research_report.json").read_bytes()
    replacement = report.model_copy(deep=True)
    replacement.sections[0].answer.text = "A replacement that must not partially publish."
    original_replace = Path.replace

    def fail_manifest_replace(path: Path, target: Path) -> Path:
        if path.name == ".public_example.json.tmp":
            raise OSError("simulated manifest replacement failure")
        return original_replace(path, target)

    with monkeypatch.context() as patcher:
        patcher.setattr(Path, "replace", fail_manifest_replace)
        with pytest.raises(OSError, match="simulated manifest"):
            write_public_research_report_package(package, replacement)
    assert (package / "public_example.json").read_bytes() == previous_manifest
    assert (package / "research_report.json").read_bytes() == previous_report

    (package / "research_report.json").write_bytes(
        (package / "research_report.json").read_bytes() + b"\n"
    )
    with pytest.raises(PublicExampleError, match="report hash mismatch"):
        load_public_research_report(package)


def test_legacy_public_example_does_not_advertise_unavailable_report(tmp_path) -> None:
    source = tmp_path / "source.json"
    source.write_text(_demo_state().model_dump_json(), encoding="utf-8")
    package = tmp_path / "example"
    write_public_example_package(source, package)
    assert verify_public_example(package).report_available is False
    assert 'href="/public/example/report"' not in render_public_example(
        title="Legacy example",
        documents=1,
        codes=1,
        applications=1,
        comparison_available=False,
    )


def test_public_example_rejects_replacing_decisions_with_narrow_excerpts(tmp_path) -> None:
    state = _demo_state()
    state.config.extra["narrow_evidence_run"] = {
        "positive_target_count": len(state.code_applications) - 1,
        "span_count": len(state.code_applications),
    }
    source = tmp_path / "source.json"
    source.write_text(state.model_dump_json(), encoding="utf-8")
    output = tmp_path / "example"
    write_public_example_package(source, output)

    with pytest.raises(ValueError, match="one full-context application"):
        verify_public_example(output)


def test_ask_corpus_keeps_get_fallback_and_reports_long_request_progress(
    monkeypatch,
) -> None:
    html = render_public_cross_case_knowledge(
        CrossCaseKnowledgeRead(
            position_count=0,
            case_count=1,
            code_count=1,
            relationship_audit_model_name="test-model",
            relationship_audit_reasoning_effort="low",
            positions=[],
            codes=[
                KnowledgeCodeSummary(
                    code_id="code-1",
                    code_name="Example code",
                    position_count=0,
                    case_count=0,
                )
            ],
            relationships=[],
        )
    )

    assert 'method="get" action="/public/example/knowledge"' in html
    assert "data-ask-corpus-form" in html
    assert "<script>\n(()=>{" in html
    assert 'id="ask-corpus-status"' in html
    assert 'role="status" aria-live="polite"' in html
    assert 'id="ask-corpus-error"' in html
    assert 'role="alert"' in html
    assert "This can take about 90 seconds." in html
    assert "window.setTimeout(()=>controller.abort(),100000)" in html
    assert "payload.detail" in html
    assert "document.write(html)" in html
    assert "existingAnswer.scrollIntoView" in html

    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    unavailable = client.get(
        "/public/example/knowledge",
        params={"question": "How does awareness become practice?"},
    )
    assert unavailable.status_code == 503
    assert unavailable.json()["detail"] == "Guest analysis is not enabled on this server"


def test_public_example_page_and_read_models(monkeypatch, tmp_path) -> None:
    source = tmp_path / "source.json"
    state = _demo_state()
    state.last_run_analytic_goal = freeze_analytic_goal(
        AnalyticGoal(
            analytic_profile="qualitative_content_analysis",
            research_questions=["What helps participants?"],
            intended_use="descriptive_mapping",
            requested_outputs=["themes", "sourced_writeup"],
        ),
        trace_id="qualitative_coding/test/public-example",
    )
    state.corpus_scope = CorpusScope(
        phenomenon="Public example experience",
        population="Released participants",
        sampling_frame="Public interview collection",
    )
    source.write_text(state.model_dump_json(), encoding="utf-8")
    package = tmp_path / "example"
    write_public_example_package(source, package)
    monkeypatch.setenv("QC_PUBLIC_EXAMPLE_DIR", str(package))
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    overview = client.get("/public/example")
    assert "Review in order" in overview.text
    assert 'href="/public/example/research"' in overview.text
    assert 'href="/public/example/matrix"' in overview.text
    assert 'href="/public/example/findings"' in overview.text
    matrix = client.get("/public/example/matrix")
    assert matrix.status_code == 200
    assert "Code and evidence explorer" in matrix.text
    research = client.get("/public/example/research")
    assert research.status_code == 200
    assert "Research goal" in research.text
    assert "Research questions" in research.text
    assert "Analysis configuration" in research.text
    assert "Requested outputs" in research.text
    assert "Participants" in research.text
    assert "Sourced findings" not in research.text
    assert research.text.count("Next: Code and evidence explorer") == 2
    findings = client.get("/public/example/findings")
    assert findings.status_code == 200
    assert "Sourced findings" in findings.text
    assert "Research questions" not in findings.text
    assert findings.text.count("Next: Advanced insights") == 2
    assert "Complete evidence audit" not in findings.text
    legacy_writeup = client.get("/public/example/writeup")
    assert "Research goal and corpus" in legacy_writeup.text
    first_code_id = _demo_state().codebook.codes[0].id
    evidence = client.get(f"/public/example/codes/{first_code_id}")
    assert evidence.status_code == 200
    assert "participant evidence passages" in evidence.text
    assert client.get("/public/example/data/matrix").status_code == 200


def test_packaged_example_exposes_source_role_corrected_analysis(
    monkeypatch,
) -> None:
    package = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    verified = verify_public_example(package)
    assert verified.application_count == 991
    assert verified.coding_decision_count == 991
    assert verified.comparison_available is True
    source_role_audit = load_public_source_role_audit(package).source_role_projection
    assert source_role_audit.source_application_count == 1049
    assert source_role_audit.retained_application_count == 991
    assert source_role_audit.excluded_context_only_count == 58
    assert source_role_audit.mixed_application_count == 3
    with pytest.raises(PublicExampleError, match="comparison is not installed"):
        load_public_comparison(package)
    qualitative_comparison = load_public_qualitative_comparison(package)
    assert len(qualitative_comparison.judges) == 1
    assert {judge.overall_result for judge in qualitative_comparison.judges} == {
        "tradeoff"
    }

    monkeypatch.setenv("QC_PUBLIC_EXAMPLE_DIR", str(package))
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    overview = client.get("/public/example")
    assert "Compare both analyses" in overview.text
    assert "A01" in overview.text
    assert 'href="/public/example/cases"' in overview.text
    profiles = load_public_case_profiles(package)
    assert len(profiles.profiles) == 25
    assert {profile.document_id for profile in profiles.profiles} == {
        f"open-science-interview-a{number:02d}" for number in range(2, 27)
    }
    cases = client.get("/public/example/cases")
    assert cases.status_code == 200
    assert cases.text.count('class="case-card"') == 25
    assert "Open Science interview A02" in cases.text
    assert "How participant types differ" in cases.text
    assert "Positions and disagreements" in cases.text
    assert "When should linguistic research data and materials be made openly available?" in cases.text
    assert "every code-relevant case was assigned to a position" in cases.text
    assert "Data affordances versus situated constraints" in cases.text
    assert "Every grouping and contrast is tied to exact interview evidence" in cases.text
    typology = load_public_participant_typology(package)
    assert len(typology.dimensions) == 2
    assert len(typology.contrasts) == 4
    assert len(typology.position_maps) == 4
    assert typology.position_map_coverage_mode == "complete_terminal"
    assert all(len(item.positions) >= 2 for item in typology.position_maps)
    assert all(not item.unclassified_document_ids for item in typology.position_maps)
    assert all(
        item.eligible_document_count
        == len(
            {
                member.document_id
                for position in item.positions
                for member in position.members
            }
        )
        + item.excluded_document_count
        + len(item.unclassified_document_ids)
        for item in typology.position_maps
    )
    typology_data = client.get("/public/example/data/participant-types")
    assert typology_data.status_code == 200
    assert len(typology_data.json()["dimensions"]) == 2
    assert len(typology_data.json()["position_maps"]) == 4
    assert typology_data.json()["position_map_coverage_mode"] == "complete_terminal"
    case_detail = client.get("/public/example/cases/open-science-interview-a02")
    assert case_detail.status_code == 200
    assert "Case overview" in case_detail.text
    assert "Positions and experiences" in case_detail.text
    assert "Tensions and qualifications" in case_detail.text
    assert "Supporting passage 1" in case_detail.text
    assert "democratically accessible research" in case_detail.text
    cases_data = client.get("/public/example/data/cases")
    assert cases_data.status_code == 200
    assert len(cases_data.json()["profiles"]) == 25
    insights = client.get("/public/example/insights")
    assert insights.status_code == 200
    assert "1,139" in insights.text
    assert "Limits on specific code interpretations" in insights.text
    assert "Cross-cutting patterns" in insights.text
    assert "Broadly represented topic" in insights.text
    assert "appears in 19 of 25 interviews" in insights.text
    assert "Consensus code" not in insights.text
    assert "Observed count:" not in insights.text
    assert '<p class="insight-summary"><strong>' not in insights.text
    features = client.get("/public/example/data/features")
    assert features.status_code == 200
    assert features.json()["schema_version"] == 3
    assert len(features.json()["patterns"]) == 42
    assert len(features.json()["negative_cases"]) == 5
    assert all(case["target_claims"] for case in features.json()["negative_cases"])
    assert all(case["passage_count"] == 1 for case in features.json()["negative_cases"])
    first_relationship = features.json()["code_relationships"][0]
    assert first_relationship["relationship_label"]
    assert first_relationship["analytic_role"] in {
        "mechanism",
        "qualification",
        "tension",
        "contextual_variation",
    }
    assert first_relationship["research_question_indices"]
    assert first_relationship["selection_reason"]
    assert len(first_relationship["evidence_excerpts"]) == 1
    assert first_relationship["source_evidence_count"] > 0
    assert len(features.json()["entity_nodes"]) == 18
    assert len(features.json()["entity_relationships"]) == 26
    assert all(
        edge["source_evidence_count"] > 0
        and edge["source_document_count"] > 0
        and edge["evidence_excerpts"]
        for edge in features.json()["entity_relationships"]
    )
    audit = client.get("/public/example/data/evidence-audit")
    assert audit.status_code == 200
    assert len(audit.json()["propositions"]) == 12
    findings = client.get("/public/example/findings")
    assert findings.text.count('class="audit-card"') == 7
    assert "Participants commonly characterized open science" in findings.text
    assert 'class="audit-index">Finding 1</span><span class="audit-title"><h2>' in findings.text
    assert 'aria-label="Finding contents"' in findings.text
    assert 'class="audit-card" id="audit-finding-0" open' in findings.text
    assert "Evidence basis and supporting codes" in findings.text
    assert "72</strong> candidate passages reviewed" in findings.text
    assert "95</strong> candidate passages reviewed" in findings.text
    assert "selected supporting passages" in findings.text
    assert "Open full supporting passage 1" in findings.text
    assert "#evidence-" in findings.text
    assert "Direct support" in findings.text
    assert "Adds a condition" in findings.text
    assert "Points against" in findings.text
    assert "Other reviewed" in findings.text
    assert "Corpus basis for“" not in findings.text
    assert "Corpus basis for “" in findings.text
    assert "View the complete evidence audit" in findings.text
    detail = client.get("/public/example/evidence-audit/finding:0")
    assert detail.status_code == 200
    assert "Complete evidence audit" in detail.text
    assert "Direct support —" in detail.text
    assert "Adds a condition —" in detail.text
    assert "Other reviewed —" in detail.text
    assert "Counterevidence candidate" in detail.text
    assert 'id="evidence-' in detail.text
    assert "decodeURIComponent(location.hash.slice(1))" in detail.text
    matrix = client.get("/public/example/matrix")
    assert matrix.status_code == 200
    assert "Code hierarchy" in matrix.text
    assert 'class="hierarchy-tree"' in matrix.text
    graphs = client.get("/public/example/graphs")
    assert graphs.status_code == 200
    assert "Relationships and mechanisms" in graphs.text
    assert "How analytic concepts connect" in graphs.text
    assert "Complete pathway evidence" in graphs.text
    assert "Counterexamples remain beside the specific interpretations" in graphs.text
    assert 'data-panel="tensions"' not in graphs.text
    assert "source-linked pathways" in graphs.text
    assert "exact passages across" in graphs.text
    assert "Why the analysis proposed this link" in graphs.text
    assert "Why this belongs in the core" in graphs.text
    assert "Evidence selected by the relationship analysis" in graphs.text
    assert "Occurrence not yet source-audited" not in graphs.text
    assert f'id="relationship-{first_relationship["edge_id"]}"' in graphs.text
    assert "lack of awareness constrains implementation" in graphs.text
    assert "coded passages</small>" in graphs.text
    assert "not an exhaustive named-entity inventory" in graphs.text
    assert "18 selected research-setting concepts" in graphs.text
    assert "26 source-linked pathways" in graphs.text
    assert 'id="analytic-graph"' in graphs.text
    assert 'id="analytic-graph-detail"' in graphs.text
    assert "/public/example/data/analytic-relationship-graph" in graphs.text
    assert 'aria-label="Analytic role colors"' in graphs.text
    assert "Every arrow is annotated" in graphs.text
    assert "'source-label':'data(label)'" in graphs.text
    assert 'class="tension-summary"><strong>' not in graphs.text
    assert "Claim graph" not in graphs.text
    assert client.get("/public/assets/cytoscape-3.30.4.min.js").status_code == 200
    comparison_page = client.get("/public/example/comparison")
    assert comparison_page.status_code == 200
    assert "gpt-5.6-luna found a stable tradeoff" in comparison_page.text
    assert "same order-stable tradeoff" in comparison_page.text
    assert "Stable tradeoff" in comparison_page.text
    assert "Compare by research question" in comparison_page.text
    comparison_data = client.get("/public/example/data/comparison")
    assert comparison_data.status_code == 200
    assert (
        comparison_data.json()["comparison_id"]
        == "open-science-qualitative-manuscript-v2-scorecards"
    )
    assert len(comparison_data.json()["judges"]) == 1


def test_packaged_manuscript_baseline_is_hash_bound(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    baseline = package / "analysis_manuscript_baseline.json"
    baseline_hash = hashlib.sha256(baseline.read_bytes()).hexdigest()
    current = AnalysisManuscriptPackage.model_validate_json(
        (package / "analysis_manuscript.json").read_bytes()
    )
    revised = current.model_copy(
        update={
            "schema_version": 2,
            "baseline_manuscript_sha256": baseline_hash,
        }
    )
    write_public_analysis_manuscript_package(package, revised)
    baseline.write_bytes(baseline.read_bytes() + b"\n")

    with pytest.raises(PublicExampleError, match="baseline hash mismatch"):
        load_public_analysis_manuscript_baseline(package)
    with pytest.raises(PublicExampleError, match="baseline hash mismatch"):
        verify_public_example(package)


def test_rewriting_report_invalidates_bound_manuscript_and_comparison(
    tmp_path,
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    report = ResearchReportPackage.model_validate_json(
        (package / "research_report.json").read_bytes()
    )
    report.sections[0].answer.text = (
        "A deliberately changed report answer that invalidates downstream artifacts."
    )

    write_public_research_report_package(package, report)

    manifest = PublicExampleManifest.model_validate_json(
        (package / "public_example.json").read_bytes()
    )
    assert manifest.schema_version == 6
    assert manifest.analysis_manuscript_path is None
    assert manifest.analysis_manuscript_sha256 is None
    assert manifest.qualitative_comparison_path is None
    assert manifest.qualitative_comparison_sha256 is None
    assert verify_public_example(package).comparison_available is False


def test_detached_report_lineage_can_install_fresh_baseline_then_revision(
    tmp_path,
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    report = ResearchReportPackage.model_validate_json(
        (package / "research_report.json").read_bytes()
    )
    report.sections[0].answer.text = (
        "A changed report answer that requires a new manuscript lineage."
    )
    write_public_research_report_package(package, report)
    manifest = PublicExampleManifest.model_validate_json(
        (package / "public_example.json").read_bytes()
    )

    old_manuscript = AnalysisManuscriptPackage.model_validate_json(
        (package / "analysis_manuscript.json").read_bytes()
    )
    baseline = old_manuscript.model_copy(
        update={
            "schema_version": 1,
            "research_report_sha256": manifest.research_report_sha256,
            "baseline_manuscript_sha256": None,
        }
    )
    write_public_analysis_manuscript_package(
        package, baseline, reset_baseline=True
    )
    baseline_bytes = (package / "analysis_manuscript_baseline.json").read_bytes()
    assert baseline_bytes == (package / "analysis_manuscript.json").read_bytes()

    revised = baseline.model_copy(
        update={
            "schema_version": 2,
            "baseline_manuscript_sha256": hashlib.sha256(baseline_bytes).hexdigest(),
        }
    )
    write_public_analysis_manuscript_package(package, revised)

    final_manifest = PublicExampleManifest.model_validate_json(
        (package / "public_example.json").read_bytes()
    )
    assert final_manifest.schema_version == 7
    assert final_manifest.analysis_manuscript_sha256 is not None
    assert (package / "analysis_manuscript_baseline.json").read_bytes() == baseline_bytes
    assert load_public_analysis_manuscript_baseline(package).revision == "baseline"


def test_baseline_reset_rejects_an_attached_manuscript_lineage(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    manuscript = AnalysisManuscriptPackage.model_validate_json(
        (package / "analysis_manuscript_baseline.json").read_bytes()
    )

    with pytest.raises(PublicExampleError, match="detached manuscript lineage"):
        write_public_analysis_manuscript_package(
            package, manuscript, reset_baseline=True
        )


def test_public_evidence_audit_fails_closed_on_artifact_drift(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    audit_path = package / "evidence_audit.json"
    audit_path.write_bytes(audit_path.read_bytes() + b"\n")

    with pytest.raises(PublicExampleError, match="hash mismatch"):
        load_public_evidence_audit(package)


def test_public_case_profiles_fail_closed_on_artifact_drift(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    profile_path = package / "case_profiles.json"
    profile_path.write_bytes(profile_path.read_bytes() + b"\n")

    with pytest.raises(PublicExampleError, match="hash mismatch"):
        load_public_case_profiles(package)


def test_public_position_map_rejects_cross_case_evidence(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    typology_path = package / "participant_typology.json"
    payload = json.loads(typology_path.read_text())
    positions = payload["proposal"]["position_maps"][0]["positions"]
    first_member = positions[0]["members"][0]
    other_member = next(
        member
        for position in positions
        for member in position["members"]
        if member["document_id"] != first_member["document_id"]
    )
    first_member["evidence_application_ids"] = [
        other_member["evidence_application_ids"][0]
    ]
    typology_payload = (
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    typology_path.write_bytes(typology_payload)
    manifest_path = package / "public_example.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["participant_typology_sha256"] = hashlib.sha256(
        typology_payload
    ).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )

    with pytest.raises(PublicExampleError, match="belongs to another case"):
        load_public_participant_typology(package)


def test_complete_public_position_map_rejects_unclassified_cases(tmp_path) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    typology_path = package / "participant_typology.json"
    payload = json.loads(typology_path.read_text())
    payload["position_map_coverage_mode"] = "complete_terminal"
    payload["proposal"]["position_maps"][0]["positions"][0]["members"].pop()
    typology_payload = (
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    ).encode()
    typology_path.write_bytes(typology_payload)
    manifest_path = package / "public_example.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["participant_typology_sha256"] = hashlib.sha256(
        typology_payload
    ).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )

    with pytest.raises(PublicExampleError, match="leaves code-relevant cases"):
        load_public_participant_typology(package)


def test_public_analytic_depth_rejects_cross_case_trajectory_evidence(
    tmp_path,
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "open-science"
    shutil.copytree(source, package)
    depth_path = package / "analytic_depth.json"
    payload = json.loads(depth_path.read_text())
    trajectory = payload["proposal"]["trajectories"][0]
    _, state = load_public_example(package)
    other = next(
        item
        for item in state.code_applications
        if item.doc_id != trajectory["document_id"]
    )
    trajectory["stages"][0]["evidence_application_ids"] = [other.id]
    depth_payload = (json.dumps(payload, ensure_ascii=False, indent=2) + "\n").encode()
    depth_path.write_bytes(depth_payload)
    manifest_path = package / "public_example.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["analytic_depth_sha256"] = hashlib.sha256(depth_payload).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n"
    )

    with pytest.raises(PublicExampleError, match="undeclared case"):
        load_public_analytic_depth(package)


def test_public_sourced_analysis_escapes_goal_and_scope_text() -> None:
    state = _demo_state()
    state.last_run_analytic_goal = freeze_analytic_goal(
        AnalyticGoal(
            analytic_profile="qualitative_content_analysis",
            research_questions=["What does <script>alert('goal')</script> mean?"],
            intended_use="descriptive_mapping",
            requested_outputs=["themes"],
        ),
        trace_id="qualitative_coding/test/public-writeup-escaping",
    )
    state.corpus_scope = CorpusScope(
        phenomenon="A <b>bounded</b> phenomenon",
        population='<img src=x onerror="alert(\'scope\')">',
        sampling_frame="Released interviews",
    )

    html = render_sourced_analysis(project_sourced_writeup(state), home_path="/")

    assert "<script>" not in html
    assert "<img src=x" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img src=x" in html


def test_public_guest_intake_is_simple_isolated_and_bounded(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._process_public_guest_analysis = AsyncMock()
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    first_browser = TestClient(server._app)

    start = first_browser.get("/public/start")
    assert start.status_code == 200
    assert "Research questions" in start.text
    assert "Analysis design" in start.text
    assert "Corpus scope" in start.text
    assert "Requested outputs" in start.text
    assert ".docx" in start.text
    assert "/public/analyses/upload" in start.text
    assert "model" not in start.text.lower()
    assert "budget" not in start.text.lower()
    created = first_browser.post(
        "/public/analyses",
        json=_guest_payload(),
    )
    assert created.status_code == 201
    project_id = created.json()["project_id"]
    assert "qc_guest=" in created.headers["set-cookie"]
    assert "HttpOnly" in created.headers["set-cookie"]
    assert first_browser.get(f"/public/analyses/{project_id}").status_code == 200
    view = first_browser.get(f"/public/analyses/{project_id}/view")
    assert view.status_code == 200
    assert "How does context shape that account?" in view.text
    assert "Preserve variation by participant role." in view.text
    assert "Uploaded interviews selected by the researcher" in view.text
    assert "Do not infer population prevalence." in view.text
    server._process_public_guest_analysis.assert_awaited_once()

    session_id = first_browser.cookies.get("qc_guest")
    assert session_id
    store = GuestSessionStore(tmp_path / "guests", PublicDemoPolicy())
    created_state = store.project_store(session_id).load(project_id)
    completed_state = _demo_state()
    completed_state.id = project_id
    completed_state.config = created_state.config
    completed_state.corpus_scope = created_state.corpus_scope
    completed_state.last_run_analytic_goal = created_state.last_run_analytic_goal
    completed_state.pipeline_status = PipelineStatus.COMPLETED
    store.project_store(session_id).save(completed_state)
    code_id = completed_state.codebook.codes[0].id

    guest_pages = (
        first_browser.get(f"/public/analyses/{project_id}/view"),
        first_browser.get(f"/public/analyses/{project_id}/matrix"),
        first_browser.get(f"/public/analyses/{project_id}/codes/{code_id}"),
        first_browser.get(f"/public/analyses/{project_id}/writeup"),
    )
    assert all(page.status_code == 200 for page in guest_pages)
    assert all("/public/example" not in page.text for page in guest_pages)
    assert (
        f'href="/public/analyses/{project_id}/writeup"'
        in guest_pages[1].text
    )
    assert (
        f'href="/public/analyses/{project_id}/matrix"'
        in guest_pages[3].text
    )

    second_browser = TestClient(server._app)
    assert second_browser.get(f"/public/analyses/{project_id}").status_code == 404


def test_public_guest_upload_extracts_documents_before_persistence(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._process_public_guest_analysis = AsyncMock()
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)
    configuration = _guest_payload()
    configuration.pop("documents")

    created = client.post(
        "/public/analyses/upload",
        data={"configuration": json.dumps(configuration)},
        files=[
            (
                "documents",
                ("interview.md", b"# Interview\n\nParticipant: trust mattered.", "text/markdown"),
            )
        ],
    )

    assert created.status_code == 201
    session_id = client.cookies.get("qc_guest")
    assert session_id
    store = GuestSessionStore(tmp_path / "guests", PublicDemoPolicy())
    state = store.project_store(session_id).load(created.json()["project_id"])
    assert state.corpus.documents[0].name == "interview.md"
    assert "Participant: trust mattered." in state.corpus.documents[0].content
    assert state.corpus.documents[0].metadata["source_format"] == "md"
    assert len(state.corpus.documents[0].metadata["source_sha256"]) == 64
    assert state.corpus.documents[0].metadata["character_count"] == 41
    server._process_public_guest_analysis.assert_awaited_once()


def test_public_guest_upload_rejects_unsupported_document_before_persistence(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._process_public_guest_analysis = AsyncMock()
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)
    configuration = _guest_payload()
    configuration.pop("documents")

    response = client.post(
        "/public/analyses/upload",
        data={"configuration": json.dumps(configuration)},
        files={"documents": ("legacy.doc", b"old word", "application/msword")},
    )

    assert response.status_code == 422
    assert "Unsupported document type" in response.json()["detail"]
    assert not list((tmp_path / "guests").glob("*/projects/*.json"))
    server._process_public_guest_analysis.assert_not_awaited()


def test_public_guest_rejects_oversized_input_before_persistence(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_MAX_CHARS", "10")
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    response = client.post(
        "/public/analyses",
        json=_guest_payload(name="long.txt", content="eleven chars"),
    )
    assert response.status_code == 422
    assert not list((tmp_path / "guests").glob("*/projects/*.json"))


def test_public_guest_rejects_large_http_body_before_json_parsing(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    response = client.post(
        "/public/analyses",
        content=b'{"documents":"' + (b"x" * (1024 * 1024)) + b'"}',
        headers={"content-type": "application/json", "content-length": "1"},
    )

    assert response.status_code == 413
    assert response.json()["detail"] == (
        "Guest analysis request exceeds the public body limit"
    )
    assert not list((tmp_path / "guests").glob("*/projects/*.json"))


def test_public_guest_rejects_single_document_case_comparison() -> None:
    payload = _guest_payload()
    payload["analytic_goal"]["requested_outputs"].append("case_comparison")

    with pytest.raises(ValueError, match="at least two documents"):
        GuestAnalysisCreateRequest.model_validate(payload)


def test_public_guest_rejects_visitor_execution_overrides_before_dispatch(
    monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    monkeypatch.setenv("QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "true")
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._process_public_guest_analysis = AsyncMock()
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    payload = _guest_payload(name="note.txt", content="Some source text.")
    payload.update({"model_name": "visitor/model", "max_budget": 100})
    response = client.post("/public/analyses", json=payload)
    assert response.status_code == 422
    server._process_public_guest_analysis.assert_not_awaited()
    assert not list((tmp_path / "guests").glob("*/projects/*.json"))


def test_public_guest_analysis_fails_closed_until_explicitly_enabled(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QC_PUBLIC_GUEST_DIR", str(tmp_path / "guests"))
    server = QCAPIServer(config={"public_demo_enabled": True, "enable_docs": False})
    server._app = FastAPI(docs_url=None)
    server._register_public_demo_endpoints()
    client = TestClient(server._app)

    assert client.get("/public/start").status_code == 503
    home = client.get("/").text
    assert 'href="/public/start"' not in home
    assert "Explore the examples; uploads are not enabled here" in home
    assert "Read-only demo" in home


@pytest.mark.asyncio
async def test_guest_runner_uses_only_server_owned_execution_policy(
    monkeypatch, tmp_path
) -> None:
    store = GuestSessionStore(tmp_path / "guests", PublicDemoPolicy())
    session = store.get_or_create(None)
    analysis = store.create_analysis(
        session.session_id,
        GuestAnalysisCreateRequest(
            **_guest_payload(name="note.txt", content="A useful short note."),
        ),
    )
    observed = {}

    class FakePipeline:
        async def run(self, state, context):
            observed["context"] = context
            state.pipeline_status = PipelineStatus.COMPLETED
            return state

    # mock-ok: the live-provider canary covers transport; this test isolates custody.
    monkeypatch.setattr(
        "qc_clean.core.pipeline.pipeline_factory.create_pipeline",
        lambda **_kwargs: FakePipeline(),
    )
    result = await run_guest_analysis(
        store,
        session.session_id,
        analysis.project_id,
        PublicDemoPolicy(),
    )

    context = observed["context"]
    assert result.pipeline_status == PipelineStatus.COMPLETED
    assert context.model_name == "openrouter/deepseek/deepseek-v4-flash"
    assert context.reasoning_effort == "none"
    assert context.max_budget == 0.50
    assert context.exhaustive_coding is True
    assert context.narrow_evidence_coding is True
    assert context.narrow_evidence_checkpoint_file.endswith(".narrow_evidence.json")
    assert context.disconfirmation_candidates_per_claim == 2
    assert context.llm_max_retries == 1
    assert context.llm_max_output_tokens == 4_000
    assert context.require_native_json_schema is True
    assert context.trace_id.startswith("qualitative_coding/public-demo/")
    assert context.observability_content_policy.mode == "metadata_only"
    assert context.openrouter_route_policy.data_collection == "deny"
    assert context.openrouter_route_policy.zero_data_retention is True
    call_options = context.llm_call_options("thematic_coding")
    assert call_options["observability_content_policy"].mode == "metadata_only"
    assert call_options["openrouter_route_policy"].zero_data_retention is True


def test_public_policy_is_server_owned_and_capped(monkeypatch) -> None:
    assert PublicDemoPolicy().model_name == "openrouter/deepseek/deepseek-v4-flash"
    monkeypatch.setenv("QC_PUBLIC_RUN_CAP_USD", "0.51")
    with pytest.raises(ValueError):
        PublicDemoPolicy.from_environment()


def test_guest_budget_ledger_reserves_worst_case_atomically(tmp_path) -> None:
    ledger = GuestBudgetLedger(tmp_path / "budget.sqlite3")
    policy = PublicDemoPolicy(
        max_budget_usd=0.50,
        global_daily_budget_usd=1.00,
        max_runs_per_session=2,
    )
    first = ledger.reserve("project-a", "session-a", policy)
    assert first.reserved_cents == 50
    assert ledger.reserve("project-a", "session-a", policy) == first
    assert ledger.reserve("project-b", "session-a", policy).reserved_cents == 50
    with pytest.raises(ValueError, match="analysis limit"):
        ledger.reserve("project-c", "session-a", policy)
    with pytest.raises(ValueError, match="daily analysis limit"):
        ledger.reserve("project-c", "session-b", policy)


def test_guest_budget_ledger_holds_daily_cap_under_concurrency(tmp_path) -> None:
    ledger = GuestBudgetLedger(tmp_path / "budget.sqlite3")
    policy = PublicDemoPolicy(
        max_budget_usd=0.50,
        global_daily_budget_usd=1.00,
        max_runs_per_session=2,
    )

    def attempt(index: int) -> bool:
        try:
            ledger.reserve(f"project-{index}", f"session-{index}", policy)
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=10) as executor:
        accepted = list(executor.map(attempt, range(10)))
    assert sum(accepted) == 2


def test_guest_budget_ledger_fails_closed_when_db_unreadable(tmp_path, monkeypatch) -> None:
    """A cost-cap check that cannot verify the guest-budget ledger must
    refuse the spend, not silently admit it. Regression test for the class
    of bug found in the 2026-08-18 llm_observability.db corruption incident:
    reserve() must never let an sqlite3.Error fall through to an admitted
    guest run."""
    ledger = GuestBudgetLedger(tmp_path / "budget.sqlite3")
    policy = PublicDemoPolicy(
        max_budget_usd=0.50,
        global_daily_budget_usd=1.00,
        max_runs_per_session=2,
    )

    def _boom(self):
        raise sqlite3.DatabaseError("database disk image is malformed")

    monkeypatch.setattr(GuestBudgetLedger, "_connect", _boom)

    with pytest.raises(PublicExampleError, match="cannot be verified"):
        ledger.reserve("project-a", "session-a", policy)


def test_guest_request_rate_limiter_hashes_identity_and_blocks_window(tmp_path) -> None:
    database = tmp_path / "requests.sqlite3"
    limiter = GuestRequestRateLimiter(database, "a" * 32)
    policy = PublicDemoPolicy(max_attempts_per_ip_window=2)
    now = datetime(2026, 7, 28, tzinfo=UTC)

    limiter.admit("203.0.113.8", policy, now=now)
    limiter.admit("203.0.113.8", policy, now=now + timedelta(minutes=1))
    with pytest.raises(ValueError, match="request limit"):
        limiter.admit("203.0.113.8", policy, now=now + timedelta(minutes=2))

    with sqlite3.connect(database) as connection:
        stored = connection.execute(
            "SELECT client_hash FROM guest_request_attempts"
        ).fetchall()
    assert stored
    assert all(value[0] != "203.0.113.8" for value in stored)

    limiter.admit("203.0.113.8", policy, now=now + timedelta(minutes=61))


def test_guest_session_is_opaque_bounded_and_expirable(tmp_path) -> None:
    policy = PublicDemoPolicy(max_runs_per_session=1)
    store = GuestSessionStore(tmp_path, policy)
    session = store.get_or_create(None)
    assert store.get_or_create(session.session_id).session_id == session.session_id
    assert store.consume_run(session.session_id).run_count == 1
    with pytest.raises(ValueError, match="limit"):
        store.consume_run(session.session_id)

    expired = session.model_copy(
        update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
    )
    store._save(expired)
    store.cleanup_expired()
    assert not (tmp_path / session.session_id).exists()
    with pytest.raises(ValueError, match="expired"):
        store.read_analysis(session.session_id, "missing")

    mismatched = store.get_or_create(None)
    metadata = tmp_path / mismatched.session_id / "session.json"
    metadata.write_text(
        mismatched.model_copy(update={"session_id": "different-session"}).model_dump_json(),
        encoding="utf-8",
    )
    GuestSessionStore(tmp_path, policy)
    assert not metadata.parent.exists()


def test_guest_project_is_session_owned_and_input_bounded(tmp_path) -> None:
    store = GuestSessionStore(tmp_path, PublicDemoPolicy(max_source_characters=10))
    session = store.get_or_create(None)
    goal = AnalyticGoal(analytic_profile="qualitative_content_analysis", research_questions=["What matters?"], intended_use="descriptive_mapping", requested_outputs=["codebook"])
    scope = CorpusScope(phenomenon="A bounded topic")
    project = store.create_project(session.session_id, documents=[Document(id="a", name="note.txt", content="short")], goal=goal, corpus_scope=scope)
    assert project.config.model_name == "openrouter/deepseek/deepseek-v4-flash"
    assert project.corpus_scope == scope
    with pytest.raises(ValueError, match="input limit"):
        store.create_project(session.session_id, documents=[Document(id="b", name="long.txt", content="too long for public")], goal=goal, corpus_scope=scope)


def test_guest_project_maps_grounded_theory_profile_to_grounded_pipeline(tmp_path) -> None:
    store = GuestSessionStore(tmp_path, PublicDemoPolicy())
    session = store.get_or_create(None)
    goal = AnalyticGoal(
        analytic_profile="grounded_theory_inspired",
        research_questions=["How does a process develop?"],
        intended_use="theory_generation",
        requested_outputs=["themes", "claims"],
    )
    project = store.create_project(
        session.session_id,
        documents=[Document(id="a", name="note.txt", content="short")],
        goal=goal,
        corpus_scope=CorpusScope(phenomenon="A developing process"),
    )

    assert project.config.methodology == Methodology.GROUNDED_THEORY


def test_code_evidence_bolds_only_model_selected_exact_emphasis() -> None:
    state = _demo_state()
    application = state.code_applications[0]
    application.quote_text = "Context before decisive evidence after."
    application.start_char = 100
    application.end_char = 139
    phrase = "decisive evidence"
    phrase_start = application.quote_text.index(phrase)
    application.emphasis = [
        EvidenceEmphasis(
            start_char=application.start_char + phrase_start,
            end_char=application.start_char + phrase_start + len(phrase),
            exact_text=phrase,
            exact_hash=hashlib.sha256(phrase.encode()).hexdigest(),
        )
    ]

    evidence = render_code_evidence(
        state,
        application.code_id,
        offset=0,
        page_size=25,
        matrix_path="/matrix",
        evidence_path="/evidence",
    )

    assert '<strong class="evidence-emphasis">decisive evidence</strong>' in evidence
    assert "Context before " in evidence
    assert " after." in evidence


def test_code_evidence_separates_preceding_interviewer_context() -> None:
    state = _demo_state()
    application = state.code_applications[0]
    application.quote_text = "The participant answer."
    application.start_char = 30
    application.end_char = 53
    application.speaker = "Interviewee 02"
    state.segments = [
        Segment(
            id="question",
            doc_id=application.doc_id,
            index=0,
            start_char=13,
            end_char=29,
            speaker="Interviewer",
            text="Why is that?",
        ),
        Segment(
            id="answer",
            doc_id=application.doc_id,
            index=1,
            start_char=30,
            end_char=53,
            speaker="Interviewee 02",
            text="The participant answer.",
        ),
    ]

    evidence = render_code_evidence(
        state,
        application.code_id,
        offset=0,
        page_size=25,
        matrix_path="/matrix",
        evidence_path="/evidence",
    )

    assert "Interviewer · context only" in evidence
    assert "Why is that?" in evidence
    assert "Interviewee 02 · primary evidence" in evidence


def test_public_example_describes_full_context_evidence_records() -> None:
    overview = render_public_example(
        title="Example",
        documents=25,
        codes=34,
        applications=1049,
        coding_decisions=1049,
        comparison_available=True,
    )

    assert "1,049</strong> evidence-linked code decisions" in overview
    assert "complete source unit" in overview


def test_public_renderers_escape_analysis_and_source_text() -> None:
    state = _demo_state()
    application = state.code_applications[0]
    code = next(item for item in state.codebook.codes if item.id == application.code_id)
    code.name = "<script>alert('code')</script>"
    application.quote_text = '<img src=x onerror="alert(1)">'

    evidence = render_code_evidence(
        state,
        code.id,
        offset=0,
        page_size=25,
        matrix_path="/matrix",
        evidence_path="/evidence",
    )
    overview = render_public_example(
        title="<script>alert('title')</script>",
        documents=1,
        codes=1,
        applications=1,
        comparison_available=False,
    )

    assert "<script>alert" not in evidence
    assert "<img src=x" not in evidence
    assert "&lt;script&gt;" in evidence
    assert "&lt;img src=x" in evidence
    assert "<script>alert" not in overview


def test_ask_corpus_catalog_aggregates_redundant_case_positions() -> None:
    root = Path(__file__).parents[1] / "public_demo_assets" / "open_science"
    depth = load_public_analytic_depth(root)
    typology = load_public_participant_typology(root)
    assert depth is not None
    assert typology is not None

    objects, allowed, _ = _catalog(depth, typology)
    position_objects = [
        item for item in objects if item["type"] == "participant_position_group"
    ]

    assert len(position_objects) == sum(
        len(position_map.positions) for position_map in typology.position_maps
    )
    assert all("interview(s)" in str(item["statement"]) for item in position_objects)
    assert all(allowed[str(item["object_id"])] for item in position_objects)
    assert len(objects) < 100


@pytest.mark.asyncio
async def test_ask_corpus_resolves_only_source_bound_evidence(monkeypatch) -> None:
    root = Path(__file__).parents[1] / "public_demo_assets" / "open_science"
    _, state = load_public_example(root)
    depth = load_public_analytic_depth(root)
    typology = load_public_participant_typology(root)
    assert depth is not None
    assert typology is not None
    evidence_id = depth.concept_boundaries[0].facets[0].evidence[0].application_id
    evidence_ordinal = next(
        index
        for index, application in enumerate(state.code_applications, start=1)
        if application.id == evidence_id
    )
    object_id = "o0001"
    proposal = CorpusAnswerProposal(
        answer=SupportedCorpusAnswer(
            kind="supported",
            summary="Open Science is broader than access alone.",
            claims=[
                CorpusAnswerClaim(
                    statement="Participants also emphasized inspectable research process.",
                    basis_object_ids=[object_id],
                )
            ],
        )
    )
    # mock-ok: the live-provider canary covers transport; this test isolates ownership.
    monkeypatch.setattr(
        "qc_clean.core.corpus_question.acall_llm_structured",
        AsyncMock(return_value=(proposal, object())),
    )

    answer = await answer_corpus_question(
        state=state,
        depth=depth,
        typology=typology,
        request=CorpusQuestionRequest(
            question="How is Open Science distinguished from access?"
        ),
        model_name="openrouter/deepseek/deepseek-v4-flash",
    )

    assert answer.kind == "supported"
    assert answer.claims[0].evidence[0].application_id == evidence_id
    assert answer.claims[0].evidence[0].quote_text


@pytest.mark.asyncio
async def test_ask_corpus_rejects_unknown_analytic_objects(monkeypatch) -> None:
    root = Path(__file__).parents[1] / "public_demo_assets" / "open_science"
    _, state = load_public_example(root)
    depth = load_public_analytic_depth(root)
    typology = load_public_participant_typology(root)
    assert depth is not None
    assert typology is not None
    proposal = CorpusAnswerProposal(
        answer=SupportedCorpusAnswer(
            kind="supported",
            summary="Unsupported answer.",
            claims=[
                CorpusAnswerClaim(
                    statement="This citation is outside the selected analytic object.",
                    basis_object_ids=["o9999"],
                )
            ],
        )
    )
    monkeypatch.setattr(
        "qc_clean.core.corpus_question.acall_llm_structured",
        AsyncMock(return_value=(proposal, object())),
    )

    with pytest.raises(ValueError, match="unknown analytic objects"):
        await answer_corpus_question(
            state=state,
            depth=depth,
            typology=typology,
            request=CorpusQuestionRequest(question="What does the corpus say?"),
            model_name="openrouter/deepseek/deepseek-v4-flash",
        )
