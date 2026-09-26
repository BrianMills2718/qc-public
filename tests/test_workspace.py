from __future__ import annotations

import asyncio
import json
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.core.pipeline.pipeline_engine import (
    PipelineContext,
    persist_pipeline_context,
)
from qc_clean.schemas.domain import (
    AnalysisPhaseResult,
    Document,
    Methodology,
    PipelineStatus,
    ProjectState,
)
from qc_clean.core.workspace import (
    WORKSPACE_CORPUS_PRESETS,
    WorkspaceProjectConfiguration,
    create_workspace_preset_project,
    clear_resolved_workspace_run_warnings,
    project_workspace_read,
    workspace_thematic_discovery_settings,
)
from qc_clean.plugins.api.api_server import QCAPIServer
from scripts.seed_reviewer_demo import seed


def _configuration() -> dict:
    return {
        "name": "Interview study",
        "analytic_goal": {
            "analytic_profile": "qualitative_content_analysis",
            "category_development": "hybrid",
            "research_questions": ["What helped participants adopt the practice?"],
            "intended_use": "descriptive_mapping",
            "requested_outputs": ["codebook", "themes", "claims", "sourced_writeup"],
            "interpretive_focus": "Preserve differences between participants.",
            "non_claims": [],
        },
        "corpus_scope": {
            "phenomenon": "Adoption experiences",
            "population": "Interview participants",
            "sampling_frame": "Uploaded research interviews",
            "inclusion_criteria": ["Uploaded interview"],
            "exclusion_criteria": [],
            "notes": "Interpret within the uploaded corpus.",
        },
    }


def _workspace_client(monkeypatch, tmp_path) -> tuple[QCAPIServer, TestClient]:
    monkeypatch.setenv("QC_PROJECTS_DIR", str(tmp_path / "projects"))
    server = QCAPIServer(config={"enable_docs": False})
    server._start_workspace_pipeline = Mock()
    server._app = FastAPI(docs_url=None)
    server._register_default_endpoints()
    return server, TestClient(server._app)


def test_workspace_upload_persists_project_and_starts_pipeline(monkeypatch, tmp_path) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)

    response = client.post(
        "/workspace/projects/upload",
        data={"configuration": json.dumps(_configuration())},
        files=[
            (
                "documents",
                ("interview.md", b"# Interview\n\nParticipant: shared tools helped.", "text/markdown"),
            )
        ],
    )

    assert response.status_code == 201
    project = response.json()
    assert project["name"] == "Interview study"
    assert project["document_count"] == 1
    project_id = project["project_id"]
    state = ProjectStore().load(project_id)
    assert state.config.extra["workspace"] is True
    assert state.config.model_justification is not None
    assert state.corpus.documents[0].metadata["source_format"] == "md"
    assert len(state.corpus.documents[0].metadata["content_sha256"]) == 64
    server._start_workspace_pipeline.assert_called_once_with(project_id)

    read = client.get(f"/workspace/projects/{project_id}")
    assert read.status_code == 200
    assert read.json()["project_id"] == project_id
    page = client.get(f"/workspace/{project_id}")
    assert page.status_code == 200
    assert "Interview study" in page.text
    assert "Analysis progress" in page.text


def test_workspace_listing_skips_unreadable_project_with_a_visible_warning(
    monkeypatch, tmp_path, caplog
) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)

    response = client.post(
        "/workspace/projects/upload",
        data={"configuration": json.dumps(_configuration())},
        files=[
            (
                "documents",
                ("interview.md", b"# Interview\n\nParticipant: shared tools helped.", "text/markdown"),
            )
        ],
    )
    assert response.status_code == 201

    # A project file that is valid JSON (so it appears in the on-disk
    # summary) but fails full ProjectState validation on load, simulating
    # schema drift or a partial write on a project this same browser
    # created (so it's in this browser's own visible-projects list, not
    # just an arbitrary file that was never this visitor's to see).
    store = ProjectStore()
    (store.projects_dir / "bogus-project.json").write_text(
        json.dumps({"id": "bogus-project", "name": "Broken", "codebook": "not-a-codebook"}),
        encoding="utf-8",
    )
    existing_cookie = client.cookies.get("qc_workspace_projects", "")
    client.cookies.set(
        "qc_workspace_projects",
        f"{existing_cookie},bogus-project" if existing_cookie else "bogus-project",
    )

    with caplog.at_level("WARNING"):
        page = client.get("/workspace/new")
    assert page.status_code == 200
    assert "Interview study" in page.text
    assert any(
        "bogus-project" in record.message for record in caplog.records
    ), "an unreadable project must log a visible warning, not vanish silently"


def test_workspace_listing_is_scoped_to_the_browser_that_created_it(
    monkeypatch, tmp_path
) -> None:
    server, owner_client = _workspace_client(monkeypatch, tmp_path)

    response = owner_client.post(
        "/workspace/projects/upload",
        data={"configuration": json.dumps(_configuration())},
        files=[
            (
                "documents",
                ("interview.md", b"# Interview\n\nParticipant: shared tools helped.", "text/markdown"),
            )
        ],
    )
    assert response.status_code == 201

    owner_page = owner_client.get("/workspace/new")
    assert "Interview study" in owner_page.text

    # A second, unrelated visitor to this same shared, no-login instance
    # must not see the first visitor's project on a fresh cookie jar.
    stranger_client = TestClient(server._app)
    stranger_page = stranger_client.get("/workspace/new")
    assert "Interview study" not in stranger_page.text
    assert "No saved projects yet." in stranger_page.text

    stranger_home = stranger_client.get("/workspace")
    assert "Interview study" not in stranger_home.text


def test_workspace_upload_rejects_unreadable_document_before_project_creation(
    monkeypatch, tmp_path
) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)

    response = client.post(
        "/workspace/projects/upload",
        data={"configuration": json.dumps(_configuration())},
        files={"documents": ("legacy.doc", b"legacy", "application/msword")},
    )

    assert response.status_code == 422
    assert "Unsupported document type" in response.json()["detail"]
    assert ProjectStore().list_projects() == []
    server._start_workspace_pipeline.assert_not_called()


def test_workspace_upload_rejects_blank_project_name(monkeypatch, tmp_path) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)
    configuration = _configuration()
    configuration["name"] = "   "

    response = client.post(
        "/workspace/projects/upload",
        data={"configuration": json.dumps(configuration)},
        files={"documents": ("interview.txt", b"Participant: yes.", "text/plain")},
    )

    assert response.status_code == 422
    assert "Project name" in response.json()["detail"]
    assert ProjectStore().list_projects() == []
    server._start_workspace_pipeline.assert_not_called()


def test_workspace_home_orients_people_to_two_primary_paths(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get("/workspace")

    assert response.status_code == 200
    assert "Turn qualitative evidence into inspectable analysis" in response.text
    assert "Explore a completed analysis" in response.text
    assert "Analyze your documents" in response.text
    assert 'href="/workspace/methodology"' in response.text
    assert 'href="/workspace/new"' in response.text
    assert "Walkthroughs" not in response.text
    assert "Your analysis guide" not in response.text
    assert "completed example is temporarily unavailable" in response.text


def test_workspace_start_preserves_upload_and_sample_paths(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get("/workspace/new")

    assert response.status_code == 200
    assert "Start with a sample corpus" in response.text
    assert "Open Science in linguistics — quick sample" in response.text
    assert "Open Science in linguistics — full corpus" in response.text
    assert "Scanned PDFs need OCR before upload" in response.text
    assert "Before you start" in response.text
    assert "What happens next?" in response.text
    assert "Questions before starting" in response.text
    assert 'class="help term-help"' in response.text
    document_input = response.text.split('id="documents"', 1)[1].split(">", 1)[0]
    assert "type=\"file\"" in document_input
    assert "required" not in document_input
    assert response.text.index("Start a new analysis") < response.text.index(
        "Continue a saved project"
    )


def test_workspace_start_offers_a_prominent_guided_tour(monkeypatch, tmp_path) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    response = client.get("/workspace/new")

    assert response.status_code == 200
    assert 'class="tour-hero"' in response.text
    assert "Take the guided tour" in response.text
    assert "onclick=\"startTour()\"" in response.text
    # The tour must come before the numbered flow recap, so it reads as the
    # primary way to get oriented rather than a footnote below it.
    assert response.text.index('class="tour-hero"') < response.text.index(
        'class="flow"'
    )
    script = response.text.rsplit("<script>", 1)[1].split("</script>", 1)[0]
    for selector in ("'.samples'", "'#documents'", "'#name'", "'#question'", "'#approach'", "'#submit'"):
        assert selector in script
    assert "function startTour()" in script
    assert "function endTour()" in script


def test_workspace_home_hides_walkthrough_without_the_open_science_pilot(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    installed = seed(tmp_path / "projects")

    response = client.get("/workspace")

    assert installed == ["reviewer-demo", "reviewer-demo-seed-merge"]
    assert response.status_code == 200
    assert 'href="/workspace/walkthrough/completed"' not in response.text
    assert "The completed example is temporarily unavailable" in response.text


def test_workspace_home_exposes_the_open_science_pilot_walkthrough(
    monkeypatch, tmp_path
) -> None:
    from qc_clean.plugins.api.api_server import OPEN_SCIENCE_PILOT_PROJECT_ID

    _, client = _workspace_client(monkeypatch, tmp_path)
    ProjectStore(tmp_path / "projects").save(
        ProjectState(id=OPEN_SCIENCE_PILOT_PROJECT_ID, name="Weekly pilot candidate")
    )

    response = client.get("/workspace")

    assert response.status_code == 200
    assert 'href="/workspace/walkthrough/completed"' in response.text
    assert "Explore the completed analysis" in response.text
    walkthrough = client.get("/workspace/walkthrough/completed", follow_redirects=False)
    assert walkthrough.status_code == 307
    assert (
        walkthrough.headers["location"]
        == f"/graph/{OPEN_SCIENCE_PILOT_PROJECT_ID}?view=walkthrough"
    )


def test_workspace_methodology_and_legacy_guide_route_are_reachable(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)

    methodology = client.get("/workspace/methodology")
    guide = client.get(
        "/workspace/walkthrough/your-analysis", follow_redirects=False
    )

    assert methodology.status_code == 200
    assert "Executive summary" in methodology.text
    assert "Choose an analysis approach" in methodology.text
    assert "Limits and non-claims" in methodology.text
    assert 'class="help term-help"' in methodology.text
    assert guide.status_code == 307
    assert guide.headers["location"] == "/workspace/new#before-you-start"


def test_seeded_walkthrough_preserves_existing_workspace_projects(tmp_path) -> None:
    store = ProjectStore(tmp_path / "projects")
    own_project = ProjectState(name="Keep this project")
    store.save(own_project)

    seed(tmp_path / "projects")

    assert store.load(own_project.id).name == "Keep this project"
    assert store.exists("reviewer-demo")


def test_workspace_preset_creates_a_durable_project_and_starts_pipeline(
    monkeypatch, tmp_path
) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)

    response = client.post(
        "/workspace/projects/preset",
        json={"preset_id": "open_science_quick", "configuration": _configuration()},
    )

    assert response.status_code == 201
    assert response.json()["document_count"] == 3
    server._start_workspace_pipeline.assert_called_once_with(response.json()["project_id"])


def test_workspace_open_science_preset_uses_released_source_documents() -> None:
    configuration = WorkspaceProjectConfiguration.model_validate(_configuration())

    project = create_workspace_preset_project(
        configuration, WORKSPACE_CORPUS_PRESETS[0].preset_id
    )

    assert project.config.extra["workspace_preset"] == "open_science_quick"
    assert project.config.extra["workspace_preset_license"] == "Released source corpus · CC BY-SA 4.0"
    assert project.corpus.num_documents == 3
    assert all(document.metadata["source_format"] == "txt" for document in project.corpus.documents)


def test_pending_workspace_refreshes_into_started_analysis(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Freshly uploaded study")
    ProjectStore().save(state)

    response = client.get(f"/workspace/{state.id}")

    assert response.status_code == 200
    assert '<meta http-equiv="refresh" content="3">' in response.text
    assert '<p class="status">Preparing</p>' in response.text
    assert "Starting analysis" in response.text


def test_workspace_reports_truthful_stage_and_elapsed_progress(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(
        name="Running interview study",
        created_at="2026-08-16T10:00:00",
        updated_at="2026-08-16T10:00:00",
    )
    state.pipeline_status = PipelineStatus.RUNNING
    state.current_phase = "perspective"
    state.add_phase_result(
        AnalysisPhaseResult(
            phase_name="ingest",
            status=PipelineStatus.COMPLETED,
            started_at="2026-08-16T10:00:01",
            completed_at="2026-08-16T10:00:03",
        )
    )
    state.add_phase_result(
        AnalysisPhaseResult(
            phase_name="perspective",
            status=PipelineStatus.RUNNING,
            started_at="2026-08-16T10:00:04",
        )
    )
    ProjectStore().save(state)

    read = client.get(f"/workspace/projects/{state.id}")
    page = client.get(f"/workspace/{state.id}")

    assert read.json()["completed_phase_count"] == 1
    assert read.json()["total_phase_count"] == 7
    assert read.json()["elapsed_seconds"] > 0
    assert read.json()["last_progress_at"] == "2026-08-16T10:00:04"
    assert "1 of 7 stages complete" in page.text
    assert "<dt>Elapsed</dt>" in page.text
    assert "<dt>Last phase update</dt><dd>2026-08-16T10:00:04</dd>" in page.text


def test_server_restart_marks_interrupted_workspace_retryable(
    monkeypatch, tmp_path
) -> None:
    server, _client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Interrupted interview study")
    state.config.extra["workspace"] = True
    state.pipeline_status = PipelineStatus.RUNNING
    state.current_phase = "perspective"
    state.add_phase_result(
        AnalysisPhaseResult(
            phase_name="perspective",
            status=PipelineStatus.RUNNING,
            started_at="2026-08-16T10:00:04",
        )
    )
    persist_pipeline_context(
        state, PipelineContext(phase1_json='{"codes": []}'), "phase1_json"
    )
    ProjectStore().save(state)

    server._reconcile_interrupted_workspace_projects()

    recovered = ProjectStore().load(state.id)
    assert recovered.pipeline_status == PipelineStatus.FAILED
    assert recovered.phase_results[-1].status == PipelineStatus.FAILED
    assert "server restart" in recovered.phase_results[-1].error_message
    assert project_workspace_read(recovered).retry_available is True


def test_server_restart_clears_resolved_alerts_from_completed_workspace(
    monkeypatch, tmp_path
) -> None:
    server, _client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Recovered interview study")
    state.config.extra["workspace"] = True
    state.pipeline_status = PipelineStatus.COMPLETED
    state.data_warnings = [
        "Workspace analysis failed: ValueError",
        "Thematic coding: retain this corpus warning.",
    ]
    ProjectStore().save(state)

    server._reconcile_interrupted_workspace_projects()

    recovered = ProjectStore().load(state.id)
    assert recovered.pipeline_status == PipelineStatus.COMPLETED
    assert recovered.data_warnings == [
        "Thematic coding: retain this corpus warning."
    ]


def test_workspace_partitions_representative_large_corpus_without_splitting() -> None:
    state = ProjectState(name="Large corpus")
    state.corpus.documents = [
        Document(id=str(index), name=str(index), content="x" * 70_000)
        for index in range(3)
    ]

    strategy, max_chars = workspace_thematic_discovery_settings(state)

    assert strategy == "partitioned_qca_consolidation"
    assert max_chars == 80_000


def test_completed_workspace_clears_only_resolved_run_alerts() -> None:
    state = ProjectState(name="Recovered corpus")
    state.pipeline_status = PipelineStatus.COMPLETED
    state.data_warnings = [
        "Workspace analysis failed: ValueError",
        "Analysis was interrupted by a server restart. Retry from the last persisted phase.",
        "Thematic coding: one source segment remains uncoded.",
    ]

    result = clear_resolved_workspace_run_warnings(state)

    assert result.data_warnings == [
        "Thematic coding: one source segment remains uncoded."
    ]


def test_workspace_worker_applies_representative_execution_profile(
    monkeypatch, tmp_path
) -> None:
    server, _client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Representative corpus")
    state.corpus.documents = [
        Document(id=str(index), name=str(index), content="x" * 70_000)
        for index in range(3)
    ]
    state.data_warnings = [
        "Workspace analysis failed: ValueError",
        "Thematic coding: preserve this data-quality warning.",
    ]
    ProjectStore().save(state)
    captured = {}

    class _Pipeline:
        async def run(self, current_state, context, *, resume_from=None):
            captured["context"] = context
            captured["resume_from"] = resume_from
            current_state.pipeline_status = PipelineStatus.COMPLETED
            return current_state

    monkeypatch.setattr(
        "qc_clean.core.pipeline.pipeline_factory.create_pipeline",
        lambda **_kwargs: _Pipeline(),
    )

    asyncio.run(server._process_workspace_pipeline(state.id))

    context = captured["context"]
    assert context.thematic_discovery_strategy == "partitioned_qca_consolidation"
    assert context.thematic_discovery_max_chars == 80_000
    assert context.thematic_discovery_max_concurrency == 3
    assert context.thematic_application_max_concurrency == 3
    assert context.narrow_evidence_max_concurrency == 3
    assert context.llm_timeout_seconds == 120
    assert context.llm_stage_timeout_seconds == {
        "perspective": 300,
        "perspective_document": 300,
        "perspective_consolidation": 300,
        "relationship": 300,
        "synthesis": 300,
        "synthesis_repair": 300,
    }
    assert context.llm_stage_max_output_tokens == {
        "perspective": 16_000,
        "perspective_document": 16_000,
        "perspective_consolidation": 16_000,
        "relationship": 16_000,
        "synthesis": 16_000,
        "synthesis_repair": 16_000,
    }
    assert context.downstream_corpus_mode == "grounded_evidence_digest"
    assert context.downstream_evidence_max_chars == 50_000
    assert context.perspective_max_concurrency == 3
    assert captured["resume_from"] is None
    saved = ProjectStore().load(state.id)
    assert saved.data_warnings == [
        "Thematic coding: preserve this data-quality warning."
    ]


def test_completed_workspace_routes_people_to_readable_analysis_views(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Completed interview study")
    state.pipeline_status = PipelineStatus.COMPLETED
    ProjectStore().save(state)

    response = client.get(f"/workspace/{state.id}")

    assert response.status_code == 200
    assert "<dt>Current phase</dt><dd>Complete</dd>" in response.text
    assert f'/graph/{state.id}?view=matrix' in response.text
    assert f'/graph/{state.id}?view=writeup' in response.text
    assert f'href="/projects/{state.id}/analysis/' not in response.text


def test_failed_workspace_can_retry_from_the_browser(monkeypatch, tmp_path) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Retry interview study")
    state.pipeline_status = PipelineStatus.FAILED
    state.current_phase = "thematic_coding"
    state.add_phase_result(
        AnalysisPhaseResult(
            phase_name="thematic_coding",
            status=PipelineStatus.FAILED,
            error_message="Provider returned invalid structured evidence",
        )
    )
    ProjectStore().save(state)

    page = client.get(f"/workspace/{state.id}")
    response = client.post(f"/workspace/projects/{state.id}/retry")

    assert "Retry failed analysis" in page.text
    assert response.status_code == 202
    assert response.json()["pipeline_status"] == "running"
    saved = ProjectStore().load(state.id)
    assert saved.pipeline_status == PipelineStatus.RUNNING
    retry_plan = server._start_workspace_pipeline.call_args.args[1]
    assert retry_plan.resume_from is None
    assert retry_plan.required_context_fields == ()


def test_workspace_retry_rejects_nonfailed_project(monkeypatch, tmp_path) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Completed interview study")
    state.pipeline_status = PipelineStatus.COMPLETED
    ProjectStore().save(state)

    response = client.post(f"/workspace/projects/{state.id}/retry")

    assert response.status_code == 409
    assert "Only a failed analysis" in response.json()["detail"]
    server._start_workspace_pipeline.assert_not_called()


def test_workspace_retry_restores_context_after_a_later_failure(
    monkeypatch, tmp_path
) -> None:
    server, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Later failed interview study")
    state.pipeline_status = PipelineStatus.FAILED
    state.current_phase = "relationship"
    persist_pipeline_context(
        state,
        PipelineContext(phase1_json='{"codes": []}', phase2_json='{"people": []}'),
        "phase1_json",
        "phase2_json",
    )
    ProjectStore().save(state)

    response = client.post(f"/workspace/projects/{state.id}/retry")

    assert response.status_code == 202
    retry_plan = server._start_workspace_pipeline.call_args.args[1]
    assert retry_plan.resume_from == "perspective"
    assert retry_plan.required_context_fields == ("phase1_json", "phase2_json")


def test_grounded_theory_failure_explains_retry_unavailability(
    monkeypatch, tmp_path
) -> None:
    _, client = _workspace_client(monkeypatch, tmp_path)
    state = ProjectState(name="Grounded theory study")
    state.config.methodology = Methodology.GROUNDED_THEORY
    state.pipeline_status = PipelineStatus.FAILED
    state.current_phase = "gt_constant_comparison"
    ProjectStore().save(state)

    read = client.get(f"/workspace/projects/{state.id}")
    page = client.get(f"/workspace/{state.id}")

    assert read.json()["retry_available"] is False
    assert "not yet available for grounded-theory" in page.text
    assert "Retry failed analysis" not in page.text
