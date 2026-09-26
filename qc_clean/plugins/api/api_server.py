#!/usr/bin/env python3
"""
QC API Server - Simplified API Server for GT Analysis

Provides REST API and WebSocket functionality for the API plugin.
"""

import asyncio
import json
import logging
import os
import secrets
import threading
from pathlib import Path
from typing import Dict, Any, List, Literal, Optional
from datetime import datetime

from qc_clean.core.config import DEFAULT_CORS_ORIGINS


logger = logging.getLogger(__name__)

PUBLIC_GUEST_MAX_REQUEST_BYTES = 96 * 1024

# The persisted, documented Open Science pilot project (25 interviews, seven
# completed stages) that "Explore the completed analysis" shows a first-time
# visitor. See docs/PUBLIC_DEMO_OPERATIONS.md and
# docs/HISTORICAL_EVIDENCE_LEDGER.md. Not reproducibly seeded like
# reviewer-demo; it persists only on the standalone workspace's data volume.
OPEN_SCIENCE_PILOT_PROJECT_ID = "1e50b623-1598-40aa-884a-abcbb56df01f"

# The precomputed interview-comparator project (generated manuscript plus a
# blind-judge comparison against the human study author's own coding). Reads
# its manuscript/comparison JSON directly from public_demo_assets/open_science
# via load_public_analysis_manuscript/load_public_qualitative_comparison; the
# ProjectStore copy only exists so /graph/{id} resolves and existing tabs work.
OPEN_SCIENCE_COMPARATOR_PROJECT_ID = "open-science-interview-comparator-v1"
_OPEN_SCIENCE_COMPARATOR_ASSETS = (
    Path(__file__).resolve().parents[3] / "public_demo_assets" / "open_science"
)


class PublicGuestRequestBodyLimitMiddleware:
    """Reject oversized guest-analysis bodies before FastAPI parses JSON."""

    def __init__(self, app: Any, *, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: dict, receive: Any, send: Any) -> None:
        if (
            scope.get("type") != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/public/analyses"
        ):
            await self.app(scope, receive, send)
            return

        headers = {
            key.lower(): value
            for key, value in scope.get("headers", [])
        }
        raw_content_length = headers.get(b"content-length")
        if raw_content_length is not None:
            try:
                content_length = int(raw_content_length)
            except ValueError:
                content_length = None
            if content_length is not None and content_length > self.max_bytes:
                await self._reject(send)
                return

        buffered: list[dict] = []
        received_bytes = 0
        while True:
            message = await receive()
            buffered.append(message)
            if message.get("type") == "http.request":
                received_bytes += len(message.get("body", b""))
                if received_bytes > self.max_bytes:
                    await self._reject(send)
                    return
                if not message.get("more_body", False):
                    break
            elif message.get("type") == "http.disconnect":
                break

        index = 0

        async def replay_receive() -> dict:
            nonlocal index
            if index < len(buffered):
                message = buffered[index]
                index += 1
                return message
            return {"type": "http.disconnect"}

        await self.app(scope, replay_receive, send)

    @staticmethod
    async def _reject(send: Any) -> None:
        body = b'{"detail":"Guest analysis request exceeds the public body limit"}'
        await send(
            {
                "type": "http.response.start",
                "status": 413,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"content-length", str(len(body)).encode("ascii")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})


class QCAPIServer:
    """Simplified API Server for QC Clean architecture"""
    
    def __init__(self, config: Dict[str, Any]):
        self.config = config
        self.is_running = False
        self.background_processing_enabled = config.get('background_processing_enabled', False)
        self.active_jobs: Dict[str, Dict[str, Any]] = {}
        self.open_science_demo_running = False
        self.open_science_demo_error: Optional[str] = None
        self.endpoints: List[Dict[str, Any]] = []
        self._logger = logging.getLogger(f"{__name__}.QCAPIServer")
        self._server = None
        self._app = None
    
    async def start_server(self, host: str, port: int) -> bool:
        """Start the API server"""
        try:
            # Check if FastAPI is available
            from fastapi import FastAPI
            from fastapi.middleware.cors import CORSMiddleware
            import uvicorn
            
            public_demo_enabled = self.config.get("public_demo_enabled", False)

            # Create FastAPI app. Public mode never exposes generated API docs.
            self._app = FastAPI(
                title="QC Clean API",
                description="REST API for Grounded Theory analysis",
                version="1.0.0",
                docs_url=(
                    None
                    if public_demo_enabled
                    else "/docs" if self.config.get("enable_docs", True) else None
                ),
            )
            
            # Add CORS middleware
            self._app.add_middleware(
                CORSMiddleware,
                allow_origins=self.config.get('cors_origins', DEFAULT_CORS_ORIGINS),
                # No cookie/credential auth is used; keeping this False prevents a
                # widened CORS_ORIGINS (e.g. "*") from reflecting credentialed
                # cross-origin reads.
                allow_credentials=False,
                allow_methods=["*"],
                allow_headers=["*"],
            )
            
            # The legacy static mockups are an internal-only surface.
            if not public_demo_enabled:
                from fastapi.staticfiles import StaticFiles
                import os

                ui_path = os.path.join(
                    os.path.dirname(
                        os.path.dirname(
                            os.path.dirname(os.path.dirname(__file__))
                        )
                    ),
                    "UI_planning",
                    "mockups",
                )
                if os.path.exists(ui_path):
                    self._app.mount("/ui", StaticFiles(directory=ui_path), name="ui")
                    self._logger.info("Static files mounted at /ui from %s", ui_path)
                else:
                    self._logger.warning("UI path not found: %s", ui_path)
            
            # Public mode intentionally mounts a narrow, read-only router rather
            # than exposing the internal project/review API without authentication.
            if public_demo_enabled:
                self._register_public_demo_endpoints()
            else:
                self._reconcile_interrupted_workspace_projects()
                self._register_default_endpoints()
            
            # Start server
            self._logger.info(f"Starting FastAPI server on {host}:{port}")
            
            try:
                # Create uvicorn server configuration
                config = uvicorn.Config(
                    app=self._app,
                    host=host,
                    port=port,
                    log_level="info",
                    access_log=True
                )
                server = uvicorn.Server(config)
                
                # Store server reference for shutdown
                self._server = server
                self.is_running = True
                
                # Start server (this will block until server stops)
                self._logger.info("HTTP server starting...")
                await server.serve()
                
                return True
                
            except ImportError:
                self._logger.error("uvicorn not available. Install with: pip install uvicorn")
                return False
            except Exception as e:
                self._logger.error(f"Failed to start HTTP server: {e}")
                return False
            
        except Exception as e:
            self._logger.error(f"Failed to start server: {e}")
            return False
    
    def stop_server(self) -> bool:
        """Stop the API server"""
        try:
            self._logger.info("Stopping API server...")
            
            if self._server:
                # Stop the actual server if running
                self._server.should_exit = True
                if hasattr(self._server, 'force_exit'):
                    self._server.force_exit = True
            
            self.is_running = False
            self._logger.info("API server stopped")
            return True
            
        except Exception as e:
            self._logger.error(f"Error stopping server: {e}")
            return False

    def _reconcile_interrupted_workspace_projects(self) -> None:
        """Expose restart-interrupted workspace runs as browser-retryable failures."""
        from qc_clean.core.persistence.project_store import ProjectStore
        from qc_clean.core.workspace import clear_resolved_workspace_run_warnings
        from qc_clean.schemas.domain import PipelineStatus

        store = ProjectStore()
        for summary in store.list_projects():
            state = store.load(summary["id"])
            if (
                state.config.extra.get("workspace")
                and state.pipeline_status == PipelineStatus.COMPLETED
            ):
                previous_warnings = list(state.data_warnings)
                clear_resolved_workspace_run_warnings(state)
                if state.data_warnings != previous_warnings:
                    store.save(state)
                    self._logger.info(
                        "Cleared resolved run alerts for workspace project %s",
                        state.id,
                    )
                continue
            if (
                state.pipeline_status != PipelineStatus.RUNNING
                or not state.config.extra.get("workspace")
            ):
                continue
            interruption = (
                "Analysis was interrupted by a server restart. Retry from the "
                "last persisted phase."
            )
            for phase in reversed(state.phase_results):
                if phase.status == PipelineStatus.RUNNING:
                    phase.status = PipelineStatus.FAILED
                    phase.completed_at = datetime.now().isoformat()
                    phase.error_message = interruption
                    break
            state.pipeline_status = PipelineStatus.FAILED
            if interruption not in state.data_warnings:
                state.data_warnings.append(interruption)
            store.save(state)
            self._logger.warning(
                "Marked restart-interrupted workspace project %s retryable",
                state.id,
            )

    def _register_public_demo_endpoints(self) -> None:
        """Register the isolated public-demo surface."""
        if not self._app:
            return
        import os
        from fastapi import (
            BackgroundTasks,
            Cookie,
            File,
            Form,
            HTTPException,
            Query,
            Request,
            Response,
            UploadFile,
            status,
        )
        from fastapi.responses import (
            FileResponse,
            HTMLResponse,
            PlainTextResponse,
            RedirectResponse,
        )
        from qc_clean.core.analysis_projection import project_matrix
        from qc_clean.core.cross_case_knowledge import (
            project_analytic_relationship_graph,
            project_cross_case_knowledge,
        )
        from qc_clean.core.corpus_question import (
            CorpusQuestionError,
            CorpusQuestionRequest,
            answer_corpus_question,
        )
        from qc_clean.core.grounded_theory_development import (
            project_grounded_theory_theory_graph,
        )
        from qc_clean.core.public_demo import (
            GuestAnalysisCreateRequest,
            GuestAnalysisRead,
            GuestBudgetLedger,
            GuestRequestRateLimiter,
            GuestSessionStore,
            PublicDemoPolicy,
            PublicExampleError,
            load_public_comparison,
            load_public_qualitative_comparison,
            load_public_case_profiles,
            load_public_participant_typology,
            load_public_analytic_depth,
            load_public_candidate_grounded_theory,
            load_public_grounded_theory_development,
            load_public_grounded_theory_full_corpus,
            load_public_grounded_theory_theory_model,
            load_public_grounded_theory_theory_view,
            load_public_p5_theory_test_return,
            load_public_p5_second_model_review,
            load_public_theory_quality_audit,
            load_public_entity_pathways,
            load_public_evidence_audit,
            load_public_example,
            load_public_analysis_manuscript,
            load_public_analysis_manuscript_baseline,
            load_public_research_report,
            load_public_relationship_evidence_audit,
            project_public_analysis_features,
            public_example_read,
        )
        from qc_clean.core.ingestion import (
            DocumentIngestionError,
            ingest_document_bytes,
        )
        from starlette.concurrency import run_in_threadpool
        from qc_clean.core.sourced_writeup import project_sourced_writeup
        from qc_clean.core.theory_entman_seam import load_pinned_entman_seam
        from qc_clean.core.theory_entman_deductive import (
            load_pinned_entman_deductive_example,
        )
        from qc_clean.core.theory_brumaire_roundtrip import (
            load_pinned_brumaire_roundtrip,
        )
        from qc_clean.plugins.api.public_demo_ui import (
            render_guest_analysis,
            render_guest_start,
            render_analysis_matrix,
            render_code_evidence,
            render_public_demo_home,
            render_public_entman_theory_seam,
            render_public_entman_deductive_example,
            render_public_brumaire_roundtrip,
            render_public_example,
            render_public_graphs,
            render_public_evidence_audit_detail,
            render_public_insights,
            render_public_comparison,
            render_public_qualitative_comparison,
            render_public_case_profile,
            render_public_case_profiles,
            render_public_cross_case_knowledge,
            render_public_candidate_grounded_theory,
            render_public_grounded_theory_report,
            render_public_relationship_evidence_audit,
            render_public_research_context,
            render_public_research_report,
            render_public_analysis_manuscript,
            render_public_sourced_findings,
            render_sourced_analysis,
        )

        example_root = os.environ.get("QC_PUBLIC_EXAMPLE_DIR")
        guest_root = os.environ.get("QC_PUBLIC_GUEST_DIR")
        guest_policy = PublicDemoPolicy.from_environment()
        if not getattr(self._app.state, "public_guest_body_limit_installed", False):
            self._app.add_middleware(
                PublicGuestRequestBodyLimitMiddleware,
                max_bytes=PUBLIC_GUEST_MAX_REQUEST_BYTES,
            )
            self._app.state.public_guest_body_limit_installed = True

        def read_example():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            return public_example_read(Path(example_root))

        def load_example_state():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            return load_public_example(Path(example_root))[1]

        def load_example_evidence_audit():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            manifest, state = load_public_example(Path(example_root))
            if manifest.evidence_audit_path is None:
                return None
            return load_public_evidence_audit(Path(example_root), state)

        def require_example_evidence_audit():
            audit = load_example_evidence_audit()
            if audit is None:
                raise PublicExampleError("Public evidence audit is not installed")
            return audit

        def require_example_case_profiles():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            return load_public_case_profiles(Path(example_root), load_example_state())

        def load_example_participant_typology():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            manifest, state = load_public_example(Path(example_root))
            if manifest.participant_typology_path is None:
                return None
            return load_public_participant_typology(Path(example_root), state)

        def load_example_analytic_depth():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            manifest, state = load_public_example(Path(example_root))
            if manifest.analytic_depth_path is None:
                return None
            return load_public_analytic_depth(Path(example_root), state)

        def require_example_relationship_evidence_audit():
            if not example_root:
                raise PublicExampleError("Public Open Science example is not installed")
            return load_public_relationship_evidence_audit(
                Path(example_root), load_example_state()
            )

        def project_example_features():
            state = load_example_state()
            example = read_example()
            relationship_audit = (
                load_public_relationship_evidence_audit(Path(example_root), state)
                if example.relationship_audit_available
                else None
            )
            manifest, _ = load_public_example(Path(example_root))
            entity_pathways = (
                load_public_entity_pathways(Path(example_root), state)
                if manifest.entity_pathways_path
                else None
            )
            return project_public_analysis_features(
                state, relationship_audit, entity_pathways
            )

        def require_example_cross_case_knowledge():
            state = load_example_state()
            return project_cross_case_knowledge(
                state,
                load_public_case_profiles(Path(example_root), state),
                load_public_relationship_evidence_audit(Path(example_root), state),
            )

        def guest_store() -> GuestSessionStore:
            if not guest_root:
                raise PublicExampleError("Guest analysis is not enabled on this server")
            return GuestSessionStore(Path(guest_root), guest_policy)

        def budget_ledger() -> GuestBudgetLedger:
            if not guest_root:
                raise PublicExampleError("Guest analysis is not enabled on this server")
            return GuestBudgetLedger(Path(guest_root) / "guest_budget.sqlite3")

        def rate_limiter() -> GuestRequestRateLimiter:
            if not guest_root:
                raise PublicExampleError("Guest analysis is not enabled on this server")
            return GuestRequestRateLimiter(
                Path(guest_root) / "guest_requests.sqlite3",
                os.environ.get("QC_PUBLIC_RATE_SECRET", ""),
            )

        def client_identifier(request: Request) -> str:
            if self.config.get("public_trust_forwarded_for", False):
                forwarded = request.headers.get("x-forwarded-for", "")
                if forwarded:
                    return forwarded.split(",", 1)[0].strip()
            return request.client.host if request.client else "unknown-client"

        def require_live_analysis() -> None:
            if not guest_policy.live_analysis_enabled:
                raise PublicExampleError("Guest analysis is not enabled on this server")

        def require_session(session_id: str | None) -> str:
            if not session_id:
                raise PublicExampleError("Guest analysis was not found in this session")
            return session_id

        @self._app.get("/health")
        async def public_health_check():
            return {"status": "healthy", "mode": "public_demo"}

        @self._app.get("/public", include_in_schema=False)
        async def public_demo_stable_entry():
            return RedirectResponse(url="/", status_code=status.HTTP_307_TEMPORARY_REDIRECT)

        @self._app.get("/", response_class=HTMLResponse)
        async def public_demo_home():
            try:
                example = read_example()
                available = True
                comparison_available = example.comparison_available
            except PublicExampleError:
                available = False
                comparison_available = False
            return HTMLResponse(
                render_public_demo_home(
                    example_available=available,
                    example_comparison_available=comparison_available,
                    guest_analysis_available=(
                        bool(guest_root) and guest_policy.live_analysis_enabled
                    ),
                )
            )

        @self._app.get("/public/theory/entman", response_class=HTMLResponse)
        async def public_entman_theory_seam():
            return HTMLResponse(render_public_entman_theory_seam(load_pinned_entman_seam()))

        @self._app.get("/public/theory/entman/data")
        async def public_entman_theory_seam_data():
            return load_pinned_entman_seam()

        @self._app.get(
            "/public/theory/brumaire-roundtrip", response_class=HTMLResponse
        )
        async def public_brumaire_roundtrip():
            return HTMLResponse(
                render_public_brumaire_roundtrip(load_pinned_brumaire_roundtrip())
            )

        @self._app.get("/public/theory/brumaire-roundtrip/data")
        async def public_brumaire_roundtrip_data():
            return load_pinned_brumaire_roundtrip()

        @self._app.get(
            "/public/theory/entman/deductive-example", response_class=HTMLResponse
        )
        async def public_entman_deductive_example():
            return HTMLResponse(
                render_public_entman_deductive_example(
                    load_pinned_entman_deductive_example()
                )
            )

        @self._app.get("/public/theory/entman/deductive-example/data")
        async def public_entman_deductive_example_data():
            return load_pinned_entman_deductive_example()

        @self._app.get("/public/example")
        async def public_example():
            try:
                example = read_example()
                return HTMLResponse(
                    render_public_example(
                        title=example.title,
                        documents=example.document_count,
                        codes=example.code_count,
                        coding_decisions=example.coding_decision_count,
                        applications=example.application_count,
                        comparison_available=example.comparison_available,
                        case_profiles_available=example.case_profiles_available,
                        report_available=example.report_available,
                        report_coverage=example.report_coverage,
                        knowledge_available=example.relationship_audit_available,
                        manuscript_available=example.manuscript_available,
                        candidate_theory_available=example.candidate_theory_available,
                        grounded_theory_report_available=(
                            example.grounded_theory_report_available
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/assets/cytoscape-3.30.4.min.js",
            include_in_schema=False,
        )
        async def public_cytoscape_asset():
            return FileResponse(
                Path(__file__).with_name("vendor") / "cytoscape-3.30.4.min.js",
                media_type="text/javascript",
            )

        @self._app.get("/public/example/matrix", response_class=HTMLResponse)
        async def public_example_matrix():
            try:
                state = load_example_state()
                example = read_example()
                report_in_walkthrough = (
                    example.report_available and example.report_coverage == "complete"
                )
                return HTMLResponse(
                    render_analysis_matrix(
                        project_matrix(state),
                        code_path_prefix="/public/example/codes",
                        home_path="/public/example",
                        features=project_example_features(),
                        case_profiles_available=example.case_profiles_available,
                        previous=(
                            ("/public/example/paper", "Analysis paper")
                            if example.manuscript_available
                            else ("/public/example/report", "Research report")
                            if report_in_walkthrough
                            else ("/public/example/research", "Research goal")
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/writeup", response_class=HTMLResponse)
        async def public_example_writeup():
            try:
                example = read_example()
                return HTMLResponse(
                    render_public_research_context(
                        project_sourced_writeup(load_example_state()),
                        report_in_walkthrough=(
                            example.report_available
                            and example.report_coverage == "complete"
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/research", response_class=HTMLResponse)
        async def public_example_research():
            try:
                example = read_example()
                return HTMLResponse(
                    render_public_research_context(
                        project_sourced_writeup(load_example_state()),
                        report_in_walkthrough=(
                            example.report_available
                            and example.report_coverage == "complete"
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/findings", response_class=HTMLResponse)
        async def public_example_findings():
            try:
                return HTMLResponse(
                    render_public_sourced_findings(
                        project_sourced_writeup(load_example_state()),
                        load_example_evidence_audit(),
                        knowledge_available=read_example().relationship_audit_available,
                        candidate_theory_available=read_example().candidate_theory_available,
                        grounded_theory_report_available=(
                            read_example().grounded_theory_report_available
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/report", response_class=HTMLResponse)
        async def public_example_report():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                report = load_public_research_report(Path(example_root))
                example = read_example()
                return HTMLResponse(
                    render_public_research_report(
                        report,
                        report_in_walkthrough=report.coverage == "complete",
                        manuscript_available=example.manuscript_available,
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/paper", response_class=HTMLResponse)
        async def public_example_paper():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return HTMLResponse(
                    render_public_analysis_manuscript(
                        load_public_analysis_manuscript(Path(example_root))
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/paper.md", response_class=PlainTextResponse)
        async def public_example_paper_markdown():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                manuscript = load_public_analysis_manuscript(Path(example_root))
                return PlainTextResponse(
                    manuscript.markdown,
                    media_type="text/markdown; charset=utf-8",
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/paper/baseline", response_class=HTMLResponse)
        async def public_example_paper_baseline():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return HTMLResponse(
                    render_public_analysis_manuscript(
                        load_public_analysis_manuscript_baseline(Path(example_root)),
                        historical_baseline=True,
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/example/paper/baseline.md", response_class=PlainTextResponse
        )
        async def public_example_paper_baseline_markdown():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                manuscript = load_public_analysis_manuscript_baseline(Path(example_root))
                return PlainTextResponse(
                    manuscript.markdown,
                    media_type="text/markdown; charset=utf-8",
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/paper")
        async def public_example_paper_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_analysis_manuscript(Path(example_root))
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/paper/baseline")
        async def public_example_paper_baseline_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_analysis_manuscript_baseline(Path(example_root))
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/cases", response_class=HTMLResponse)
        async def public_example_cases():
            try:
                return HTMLResponse(
                    render_public_case_profiles(
                        require_example_case_profiles(),
                        knowledge_available=read_example().relationship_audit_available,
                        typology=load_example_participant_typology(),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/example/cases/{document_id}", response_class=HTMLResponse
        )
        async def public_example_case(document_id: str):
            try:
                profiles = require_example_case_profiles()
                profile = next(
                    (item for item in profiles.profiles if item.document_id == document_id),
                    None,
                )
                if profile is None:
                    raise ValueError(f"Case profile was not found: {document_id}")
                return HTMLResponse(
                    render_public_case_profile(
                        profile,
                        knowledge_available=read_example().relationship_audit_available,
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get("/public/example/insights", response_class=HTMLResponse)
        async def public_example_insights():
            try:
                return HTMLResponse(
                    render_public_insights(
                        project_example_features(),
                        load_example_evidence_audit(),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/example/evidence-audit/{proposition_id}",
            response_class=HTMLResponse,
        )
        async def public_example_evidence_audit_detail(proposition_id: str):
            try:
                return HTMLResponse(
                    render_public_evidence_audit_detail(
                        require_example_evidence_audit(), proposition_id
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get("/public/example/graphs", response_class=HTMLResponse)
        async def public_example_graphs():
            try:
                example = read_example()
                features = project_example_features()
                return HTMLResponse(
                    render_public_graphs(
                        features,
                        comparison_available=example.comparison_available,
                        relationship_audit=(
                            require_example_relationship_evidence_audit()
                            if example.relationship_audit_available
                            else None
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/knowledge", response_class=HTMLResponse)
        async def public_example_knowledge(
            code_id: str | None = Query(default=None),
            question: str | None = Query(default=None, min_length=5, max_length=500),
        ):
            try:
                corpus_answer = None
                if question:
                    require_live_analysis()
                    depth = load_example_analytic_depth()
                    typology = load_example_participant_typology()
                    if depth is None or typology is None:
                        raise PublicExampleError(
                            "Ask the corpus requires installed analytic depth"
                        )
                    corpus_answer = await answer_corpus_question(
                        state=load_example_state(),
                        depth=depth,
                        typology=typology,
                        request=CorpusQuestionRequest(question=question),
                        model_name=guest_policy.model_name,
                    )
                return HTMLResponse(
                    render_public_cross_case_knowledge(
                        require_example_cross_case_knowledge(),
                        analytic_depth=load_example_analytic_depth(),
                        corpus_answer=corpus_answer,
                        selected_code_id=code_id,
                        candidate_theory_available=read_example().candidate_theory_available,
                    )
                )
            except (PublicExampleError, CorpusQuestionError) as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except ValueError as error:
                if code_id and "Unknown cross-case code" in str(error):
                    raise HTTPException(status_code=404, detail=str(error)) from error
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/theory", response_class=HTMLResponse)
        async def public_example_candidate_theory():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return HTMLResponse(
                    render_public_candidate_grounded_theory(
                        load_public_candidate_grounded_theory(
                            Path(example_root), load_example_state()
                        ),
                        load_public_theory_quality_audit(
                            Path(example_root), load_example_state()
                        ),
                        load_public_grounded_theory_full_corpus(
                            Path(example_root), load_example_state()
                        )
                        or load_public_grounded_theory_development(
                            Path(example_root), load_example_state()
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory")
        async def public_example_candidate_theory_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_candidate_grounded_theory(
                    Path(example_root), load_example_state()
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/theory/report", response_class=HTMLResponse)
        async def public_example_grounded_theory_report():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                development = load_public_grounded_theory_full_corpus(
                    Path(example_root), load_example_state()
                )
                if development is None:
                    raise PublicExampleError(
                        "Public grounded-theory report is not installed"
                    )
                theory_view = load_public_grounded_theory_theory_view(
                    Path(example_root), load_example_state(), development
                )
                theory_model = load_public_grounded_theory_theory_model(
                    Path(example_root), load_example_state(), development, theory_view
                )
                theory_test_return = load_public_p5_theory_test_return(
                    Path(example_root), theory_model
                )
                second_review = (
                    load_public_p5_second_model_review(Path(example_root), theory_test_return)
                    if theory_test_return is not None
                    else None
                )
                return HTMLResponse(
                    render_public_grounded_theory_report(
                        development,
                        theory_view,
                        theory_model,
                        theory_test_return,
                        second_review,
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-view")
        async def public_example_grounded_theory_view_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_grounded_theory_theory_view(
                    Path(example_root), load_example_state()
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-graph")
        async def public_example_grounded_theory_graph_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                development = load_public_grounded_theory_full_corpus(
                    Path(example_root), load_example_state()
                )
                if development is None:
                    raise PublicExampleError(
                        "Public grounded-theory graph is not installed"
                    )
                theory_view = load_public_grounded_theory_theory_view(
                    Path(example_root), load_example_state(), development
                )
                return project_grounded_theory_theory_graph(development, theory_view)
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-model")
        async def public_example_grounded_theory_model_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_grounded_theory_theory_model(
                    Path(example_root), load_example_state()
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/p5-theory-test-return")
        async def public_example_p5_theory_test_return_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                theory_return = load_public_p5_theory_test_return(Path(example_root))
                if theory_return is None:
                    raise PublicExampleError("Public P5 theory-test return is not installed")
                return theory_return
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/p5-second-model-review")
        async def public_example_p5_second_model_review_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                theory_return = load_public_p5_theory_test_return(Path(example_root))
                if theory_return is None:
                    raise PublicExampleError("Public P5 theory-test return is not installed")
                return load_public_p5_second_model_review(Path(example_root), theory_return)
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-quality-audit")
        async def public_example_theory_quality_audit_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                audit = load_public_theory_quality_audit(
                    Path(example_root), load_example_state()
                )
                if audit is None:
                    raise PublicExampleError("Public theory-quality audit is not installed")
                return audit
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-development")
        async def public_example_theory_development_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                development = load_public_grounded_theory_development(
                    Path(example_root), load_example_state()
                )
                if development is None:
                    raise PublicExampleError(
                        "Public grounded-theory development artifact is not installed"
                    )
                return development
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/theory-development/full-corpus")
        async def public_example_full_corpus_theory_development_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                development = load_public_grounded_theory_full_corpus(
                    Path(example_root), load_example_state()
                )
                if development is None:
                    raise PublicExampleError(
                        "Public full-corpus grounded-theory artifact is not installed"
                    )
                return development
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/example/relationships/{relationship_id}",
            response_class=HTMLResponse,
        )
        async def public_example_relationship_audit(relationship_id: str):
            try:
                return HTMLResponse(
                    render_public_relationship_evidence_audit(
                        require_example_relationship_evidence_audit(), relationship_id
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get("/public/example/comparison", response_class=HTMLResponse)
        async def public_example_comparison():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                manifest, _ = load_public_example(Path(example_root))
                if manifest.qualitative_comparison_path is not None:
                    return HTMLResponse(
                        render_public_qualitative_comparison(
                            load_public_qualitative_comparison(Path(example_root))
                        )
                    )
                return HTMLResponse(
                    render_public_comparison(
                        load_public_comparison(Path(example_root))
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get(
            "/public/example/codes/{code_id}", response_class=HTMLResponse
        )
        async def public_example_code_evidence(
            code_id: str,
            offset: int = Query(default=0, ge=0),
        ):
            try:
                return HTMLResponse(
                    render_code_evidence(
                        load_example_state(),
                        code_id,
                        offset=offset,
                        page_size=25,
                        matrix_path="/public/example/matrix",
                        evidence_path=f"/public/example/codes/{code_id}",
                        following=(
                            "/public/example/cases",
                            "Interviewee profiles",
                        ) if read_example().case_profiles_available else (
                            "/public/example/findings",
                            "Sourced findings",
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get("/public/example/data/matrix")
        async def public_example_matrix_data():
            try:
                return project_matrix(load_example_state())
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/writeup")
        async def public_example_writeup_data():
            try:
                return project_sourced_writeup(load_example_state())
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/report")
        async def public_example_report_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return load_public_research_report(Path(example_root))
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/report.md", response_class=PlainTextResponse)
        async def public_example_report_markdown():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                return PlainTextResponse(
                    load_public_research_report(Path(example_root)).markdown,
                    media_type="text/markdown",
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/features")
        async def public_example_features_data():
            try:
                return project_example_features()
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/evidence-audit")
        async def public_example_evidence_audit_data():
            try:
                return require_example_evidence_audit()
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/cases")
        async def public_example_cases_data():
            try:
                return require_example_case_profiles()
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/participant-types")
        async def public_example_participant_types_data():
            try:
                typology = load_example_participant_typology()
                if typology is None:
                    raise PublicExampleError(
                        "Public participant typology is not installed"
                    )
                return typology
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/knowledge")
        async def public_example_knowledge_data():
            try:
                return require_example_cross_case_knowledge()
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/analytic-depth")
        async def public_example_analytic_depth_data():
            try:
                depth = load_example_analytic_depth()
                if depth is None:
                    raise PublicExampleError("Public analytic depth is not installed")
                return depth
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/analytic-relationship-graph")
        async def public_example_analytic_relationship_graph_data():
            try:
                return project_analytic_relationship_graph(
                    require_example_cross_case_knowledge()
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/relationship-audit")
        async def public_example_relationship_audit_data():
            try:
                return require_example_relationship_evidence_audit()
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/example/data/comparison")
        async def public_example_comparison_data():
            try:
                if not example_root:
                    raise PublicExampleError("Public Open Science example is not installed")
                manifest, _ = load_public_example(Path(example_root))
                if manifest.qualitative_comparison_path is not None:
                    return load_public_qualitative_comparison(Path(example_root))
                return load_public_comparison(Path(example_root))
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        @self._app.get("/public/start", response_class=HTMLResponse)
        async def public_guest_start():
            try:
                require_live_analysis()
                guest_store()
                return HTMLResponse(render_guest_start())
            except PublicExampleError as error:
                raise HTTPException(status_code=503, detail=str(error)) from error

        def accept_public_guest_analysis(
            payload: GuestAnalysisCreateRequest,
            background_tasks: BackgroundTasks,
            request: Request,
            response: Response,
            qc_guest: str | None,
        ) -> GuestAnalysisRead:
            require_live_analysis()
            rate_limiter().admit(client_identifier(request), guest_policy)
            store = guest_store()
            session = store.get_or_create(qc_guest)
            analysis = store.create_analysis(session.session_id, payload)
            try:
                budget_ledger().reserve(
                    analysis.project_id, session.session_id, guest_policy
                )
            except PublicExampleError:
                store.project_store(session.session_id).delete(analysis.project_id)
                raise
            store.consume_run(session.session_id)
            background_tasks.add_task(
                self._process_public_guest_analysis,
                guest_root,
                session.session_id,
                analysis.project_id,
                guest_policy,
            )
            response.set_cookie(
                "qc_guest",
                session.session_id,
                httponly=True,
                max_age=guest_policy.session_ttl_minutes * 60,
                path="/",
                samesite="lax",
                secure=bool(self.config.get("public_cookie_secure", False)),
            )
            return analysis

        @self._app.post(
            "/public/analyses",
            response_model=GuestAnalysisRead,
            status_code=status.HTTP_201_CREATED,
        )
        async def create_public_guest_analysis(
            payload: GuestAnalysisCreateRequest,
            background_tasks: BackgroundTasks,
            request: Request,
            response: Response,
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                return accept_public_guest_analysis(
                    payload, background_tasks, request, response, qc_guest
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error

        @self._app.post(
            "/public/analyses/upload",
            response_model=GuestAnalysisRead,
            status_code=status.HTTP_201_CREATED,
        )
        async def upload_public_guest_analysis(
            background_tasks: BackgroundTasks,
            request: Request,
            response: Response,
            configuration: str = Form(...),
            documents: list[UploadFile] = File(...),
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                if not 1 <= len(documents) <= guest_policy.max_documents:
                    raise DocumentIngestionError(
                        f"Choose one to {guest_policy.max_documents} documents"
                    )
                raw_documents = await asyncio.gather(
                    *(document.read() for document in documents)
                )
                ingested = await asyncio.gather(
                    *(
                        run_in_threadpool(
                            ingest_document_bytes,
                            document.filename or "",
                            raw_document,
                        )
                        for document, raw_document in zip(
                            documents, raw_documents, strict=True
                        )
                    )
                )
                configuration_payload = json.loads(configuration)
                if not isinstance(configuration_payload, dict):
                    raise ValueError("Analysis configuration must be a JSON object")
                configuration_payload["documents"] = [
                    document.model_dump()
                    for document in ingested
                ]
                payload = GuestAnalysisCreateRequest.model_validate(
                    configuration_payload
                )
                return accept_public_guest_analysis(
                    payload, background_tasks, request, response, qc_guest
                )
            except (DocumentIngestionError, json.JSONDecodeError, ValueError) as error:
                raise HTTPException(status_code=422, detail=str(error)) from error

        @self._app.get(
            "/public/analyses/{project_id}", response_model=GuestAnalysisRead
        )
        async def read_public_guest_analysis(
            project_id: str,
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                return guest_store().read_analysis(
                    require_session(qc_guest), project_id
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get(
            "/public/analyses/{project_id}/matrix", response_class=HTMLResponse
        )
        async def read_public_guest_matrix(
            project_id: str,
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                store = guest_store()
                session_id = require_session(qc_guest)
                store.read_analysis(session_id, project_id)
                state = store.project_store(session_id).load(project_id)
                return HTMLResponse(
                    render_analysis_matrix(
                        project_matrix(state),
                        code_path_prefix=f"/public/analyses/{project_id}/codes",
                        home_path=f"/public/analyses/{project_id}/view",
                        features=project_public_analysis_features(state),
                        previous=(
                            f"/public/analyses/{project_id}/view",
                            "Analysis overview",
                        ),
                        following=(
                            f"/public/analyses/{project_id}/writeup",
                            "Sourced analysis",
                        ),
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get(
            "/public/analyses/{project_id}/writeup", response_class=HTMLResponse
        )
        async def read_public_guest_writeup(
            project_id: str,
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                store = guest_store()
                session_id = require_session(qc_guest)
                store.read_analysis(session_id, project_id)
                return HTMLResponse(
                    render_sourced_analysis(
                        project_sourced_writeup(
                            store.project_store(session_id).load(project_id)
                        ),
                        home_path=f"/public/analyses/{project_id}/view",
                        matrix_path=f"/public/analyses/{project_id}/matrix",
                        following=None,
                    )
                )
            except PublicExampleError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get(
            "/public/analyses/{project_id}/codes/{code_id}",
            response_class=HTMLResponse,
        )
        async def read_public_guest_code_evidence(
            project_id: str,
            code_id: str,
            offset: int = Query(default=0, ge=0),
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                store = guest_store()
                session_id = require_session(qc_guest)
                store.read_analysis(session_id, project_id)
                return HTMLResponse(
                    render_code_evidence(
                        store.project_store(session_id).load(project_id),
                        code_id,
                        offset=offset,
                        page_size=25,
                        matrix_path=f"/public/analyses/{project_id}/matrix",
                        evidence_path=(
                            f"/public/analyses/{project_id}/codes/{code_id}"
                        ),
                        following=(
                            f"/public/analyses/{project_id}/writeup",
                            "Sourced analysis",
                        ),
                        overview_path=f"/public/analyses/{project_id}/view",
                    )
                )
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

        @self._app.get(
            "/public/analyses/{project_id}/view", response_class=HTMLResponse
        )
        async def view_public_guest_analysis(
            project_id: str,
            qc_guest: str | None = Cookie(default=None),
        ):
            try:
                analysis = guest_store().read_analysis(
                    require_session(qc_guest), project_id
                )
                return HTMLResponse(render_guest_analysis(analysis))
            except PublicExampleError as error:
                raise HTTPException(status_code=404, detail=str(error)) from error

    async def _process_public_guest_analysis(
        self,
        guest_root: str,
        session_id: str,
        project_id: str,
        policy,
    ) -> None:
        """Execute a reserved guest run and retain only temporary session state."""
        from qc_clean.core.public_demo import GuestSessionStore, run_guest_analysis

        try:
            await run_guest_analysis(
                GuestSessionStore(Path(guest_root), policy),
                session_id,
                project_id,
                policy,
            )
        except Exception as error:
            self._logger.error(
                "Public guest analysis failed for %s: error_type=%s",
                project_id,
                type(error).__name__,
            )

    def _workspace_spend_controls(self):
        """Build the public workspace's spend controls, or None when unconfigured.

        Controls are opt-in per deployment: a private laptop instance needs no
        per-visitor limits, while a publicly reachable one must not start
        without them. `QC_WORKSPACE_SPEND_CONTROLS=required` makes an
        unconfigured deployment fail loudly at startup instead of quietly
        serving an uncapped, publicly reachable analysis button.
        """
        from qc_clean.core.workspace_spend_controls import (
            WorkspaceSpendControls,
            WorkspaceSpendPolicy,
        )

        mode = os.getenv("QC_WORKSPACE_SPEND_CONTROLS", "off").strip().lower()
        if mode not in {"off", "on", "required"}:
            raise RuntimeError(
                "QC_WORKSPACE_SPEND_CONTROLS must be 'off', 'on', or 'required'"
            )
        if mode == "off":
            return None
        secret = os.getenv("QC_WORKSPACE_RATE_SECRET", "")
        root = os.getenv("QC_WORKSPACE_SPEND_DIR")
        if not root:
            projects_dir = Path(
                os.environ.get("QC_PROJECTS_DIR", str(Path.home() / ".qc_projects"))
            ).expanduser()
            root = str(projects_dir / ".spend_controls")
        try:
            controls = WorkspaceSpendControls(
                Path(root), WorkspaceSpendPolicy.from_environment(), secret
            )
        except Exception as error:
            if mode == "required":
                raise RuntimeError(
                    "Workspace spend controls are required but could not start: "
                    f"{error}"
                ) from error
            raise
        self._logger.info(
            "Workspace spend controls active: %s runs/visitor per %s min, "
            "$%.2f/run, $%.2f/day",
            controls.policy.max_attempts_per_ip_window,
            controls.policy.ip_rate_window_minutes,
            controls.policy.max_budget_usd,
            controls.policy.global_daily_budget_usd,
        )
        return controls

    def _register_default_endpoints(self) -> None:
        """Register default API endpoints"""
        if not self._app:
            return

        from fastapi import (
            BackgroundTasks,
            Cookie,
            File,
            Form,
            HTTPException,
            Query,
            Request,
            Response,
            UploadFile,
            status,
        )
        from fastapi.responses import HTMLResponse
        from starlette.concurrency import run_in_threadpool
        from qc_clean.core.workspace_spend_controls import WorkspaceSpendLimitError
        from qc_clean.core.analysis_projection import (
            AnalysisIdentityError,
            AnalysisIntegrityError,
            AnalysisQueryError,
            project_evidence_page,
            project_attention,
            project_matrix,
            project_theme_profile,
        )
        from qc_clean.schemas.visual_analysis import (
            AnalysisEvidencePage,
            AnalysisLayer,
            AnalysisMatrixRead,
            AnalysisAttentionRead,
            ThemeProfileRead,
            CooccurrenceRead,
            CooccurrenceEvidencePage,
            AssertedRelationshipEvidencePage,
            AssertedRelationshipsRead,
        )
        from qc_clean.schemas.saved_queries import (
            SavedEvidenceQuery,
            SavedEvidenceQueryCreateRequest,
            SavedEvidenceQueryDeleteRead,
            SavedEvidenceQueryListRead,
            SavedQueryResultRead,
        )
        from qc_clean.schemas.attribute_analysis import (
            AnalysisSubjectConfigurationRead,
            AnalysisSubjectConfigurationReplaceRequest,
            AttributeComparisonEvidencePage,
            AttributeComparisonEvidenceRequest,
            AttributeComparisonRead,
            AttributeComparisonRequest,
        )
        from qc_clean.schemas.sequence_analysis import SourceSequenceRead
        from qc_clean.schemas.sourced_writeup import SourcedWriteupRead
        from qc_clean.core.analysis_manuscript import AnalysisManuscriptRead
        from qc_clean.core.manuscript_comparison import QualitativeManuscriptComparison
        from pydantic import BaseModel, ConfigDict, Field, model_validator
        from qc_clean.core.claims import format_claim_anchor_details
        from qc_clean.schemas.domain import (
            AnalyticGoal,
            ClaimKind,
            CodebookPolicy,
            CodebookPresetRequest,
            CodebookProposalDecisionRequest,
            CodebookSeedRequest,
            CodebookSeedCompositionRequest,
            CodebookSeedMergeResolutionRequest,
            CodebookSeedMergeReviewCreateRequest,
            CodebookCsvImportRequest,
            CorpusScope,
            HumanCodingDecisionRequest,
            CalibrationRunRequest,
            AssistedCalibrationReviewRequest,
            MutuallyExclusiveGroupsRequest,
            ProjectState,
            ReviewAction,
        )
        from qc_clean.core.ingestion import (
            DocumentIngestionError,
            ingest_document_bytes,
        )
        from qc_clean.core.workspace import (
            WorkspaceProjectConfiguration,
            WorkspaceProjectRead,
            WorkspacePresetId,
            create_workspace_preset_project,
            create_workspace_project,
            project_workspace_read,
            WORKSPACE_CORPUS_PRESETS,
        )
        from qc_clean.plugins.api.workspace_ui import (
            render_workspace_home,
            render_workspace_methodology,
            render_workspace_project,
            render_workspace_start,
        )

        class EvidenceCollectionCreateRequest(BaseModel):
            model_config = ConfigDict(extra="forbid")
            name: str = Field(min_length=1)
            description: str = ""

        class EvidenceCollectionMemberCreateRequest(BaseModel):
            model_config = ConfigDict(extra="forbid")
            record_id: str = Field(min_length=1)

        class CollectionMemoCreateRequest(BaseModel):
            model_config = ConfigDict(extra="forbid")
            title: str = Field(min_length=1)
            content: str = Field(min_length=1)

        from qc_clean.core.open_science_demo import (
            OpenScienceComparisonRead,
            OpenScienceDemoRunRequest,
            OpenScienceDemoStatus,
            OpenScienceEvidenceRead,
            OpenScienceIntegratedWalkthroughRead,
        )
        
        # ----- Sign-in-free spend controls for the public workspace -----
        # /workspace is a shared, no-login instance, so the only thing standing
        # between a visitor and Brian's OpenRouter balance is this. Health
        # reports the state so an operator can see live analysis is on without
        # spending anything to find out.
        workspace_spend = self._workspace_spend_controls()

        def workspace_client_identifier(request: Request) -> str:
            # Cloudflare overwrites CF-Connecting-IP at its edge, so a visitor
            # cannot spoof it; every public request reaches this server through
            # the tunnel. X-Forwarded-For is only honoured when explicitly
            # trusted, and direct access falls back to the socket peer.
            if self.config.get("workspace_trust_proxy_ip", False):
                for header in ("cf-connecting-ip", "x-forwarded-for"):
                    value = request.headers.get(header, "")
                    if value:
                        return value.split(",", 1)[0].strip()
            return request.client.host if request.client else "unknown-client"

        _WORKSPACE_SESSION_COOKIE = "qc_workspace_session"

        def workspace_session_id(request: Request, response: Response) -> str:
            existing = request.cookies.get(_WORKSPACE_SESSION_COOKIE, "")
            if existing and len(existing) >= 16:
                return existing
            issued = secrets.token_urlsafe(32)
            response.set_cookie(
                _WORKSPACE_SESSION_COOKIE,
                issued,
                max_age=60 * 60 * 24 * 180,
                httponly=True,
                samesite="lax",
                path="/",
            )
            return issued

        def admit_workspace_run(
            request: Request, response: Response, project_id: str
        ) -> None:
            """Refuse a run that would break a per-visitor or daily limit."""
            if workspace_spend is None:
                return
            session_id = workspace_session_id(request, response)
            try:
                workspace_spend.require_live_analysis()
                workspace_spend.admit(workspace_client_identifier(request))
                workspace_spend.reserve(project_id, session_id)
            except WorkspaceSpendLimitError as error:
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail=str(error),
                ) from error

        # Health check endpoint
        @self._app.get("/health")
        async def health_check():
            payload = {
                "status": "healthy",
                "mode": "workspace",
                "timestamp": datetime.now().isoformat(),
                "server_version": "1.0.0",
                "live_analysis": (
                    workspace_spend.policy.live_analysis_enabled
                    if workspace_spend is not None
                    else True
                ),
                "spend_controls": workspace_spend is not None,
            }
            return payload

        @self._app.get("/", include_in_schema=False)
        async def workspace_root_entry():
            """Send the site's front door to the canonical workbench entry.

            Without this a visitor arriving at the public hostname gets a bare
            404, because `/` only ever existed on the narrow public_demo
            surface this deployment replaced.
            """
            from fastapi.responses import RedirectResponse

            return RedirectResponse(
                url="/workspace", status_code=status.HTTP_307_TEMPORARY_REDIRECT
            )

        @self._app.get("/workspace/limits")
        async def workspace_limits():
            """Today's public usage against the caps; no sign-in, nothing secret."""
            if workspace_spend is None:
                return {"spend_controls": False, "sign_in_required": False}
            return {"spend_controls": True, **workspace_spend.usage()}

        def load_workspace_project(project_id: str) -> WorkspaceProjectRead:
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                return project_workspace_read(ProjectStore().load(project_id))
            except FileNotFoundError as error:
                raise HTTPException(status_code=404, detail="Project not found") from error

        # "Continue a saved project" only ever shows projects this browser
        # created (tracked via a plain project-id list in this cookie), not
        # every project any visitor to this shared, no-login instance has
        # ever created — otherwise a fresh visitor lands on a list of
        # someone else's in-progress and failed test runs.
        _VISIBLE_PROJECTS_COOKIE = "qc_workspace_projects"
        _VISIBLE_PROJECTS_MAX = 30

        def _read_visible_project_ids(request: Request) -> set[str]:
            raw = request.cookies.get(_VISIBLE_PROJECTS_COOKIE, "")
            return {project_id for project_id in raw.split(",") if project_id}

        def _remember_visible_project(
            request: Request, response: Response, project_id: str
        ) -> None:
            raw = request.cookies.get(_VISIBLE_PROJECTS_COOKIE, "")
            ids = [pid for pid in raw.split(",") if pid and pid != project_id]
            ids.append(project_id)
            ids = ids[-_VISIBLE_PROJECTS_MAX:]
            response.set_cookie(
                _VISIBLE_PROJECTS_COOKIE,
                ",".join(ids),
                max_age=60 * 60 * 24 * 180,
                httponly=True,
                samesite="lax",
            )

        def list_workspace_projects(
            visible_ids: set[str] | None = None,
        ) -> list[WorkspaceProjectRead]:
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            projects: list[WorkspaceProjectRead] = []
            for summary in store.list_projects():
                project_id = summary.get("id")
                if visible_ids is not None and project_id not in visible_ids:
                    continue
                try:
                    projects.append(project_workspace_read(store.load(project_id)))
                except (FileNotFoundError, ValueError) as error:
                    logger.warning(
                        "Skipping unreadable project %s in workspace listing: %s",
                        project_id,
                        error,
                    )
                    continue
            return projects

        @self._app.get("/workspace", response_class=HTMLResponse)
        async def workspace_home(request: Request) -> HTMLResponse:
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            return HTMLResponse(
                render_workspace_home(
                    list_workspace_projects(_read_visible_project_ids(request)),
                    walkthrough_available=store.exists(OPEN_SCIENCE_PILOT_PROJECT_ID),
                )
            )

        @self._app.get("/workspace/new", response_class=HTMLResponse)
        async def workspace_start(request: Request) -> HTMLResponse:
            return HTMLResponse(
                render_workspace_start(
                    list_workspace_projects(_read_visible_project_ids(request)),
                    presets=WORKSPACE_CORPUS_PRESETS,
                )
            )

        @self._app.get("/workspace/methodology", response_class=HTMLResponse)
        async def workspace_methodology() -> HTMLResponse:
            return HTMLResponse(render_workspace_methodology())

        @self._app.get(
            "/workspace/walkthrough/your-analysis"
        )
        async def workspace_analysis_guide_redirect():
            from fastapi.responses import RedirectResponse

            return RedirectResponse(url="/workspace/new#before-you-start", status_code=307)

        @self._app.get("/workspace/walkthrough/completed")
        async def workspace_completed_walkthrough():
            from fastapi.responses import RedirectResponse

            return RedirectResponse(
                url=f"/graph/{OPEN_SCIENCE_PILOT_PROJECT_ID}?view=walkthrough",
                status_code=307,
            )

        class WorkspacePresetProjectRequest(BaseModel):
            model_config = ConfigDict(extra="forbid")

            preset_id: WorkspacePresetId
            configuration: WorkspaceProjectConfiguration

        @self._app.post(
            "/workspace/projects/upload",
            response_model=WorkspaceProjectRead,
            status_code=status.HTTP_201_CREATED,
        )
        async def create_workspace_project_upload(
            request: Request,
            response: Response,
            background_tasks: BackgroundTasks,
            configuration: str = Form(...),
            documents: list[UploadFile] = File(...),
        ) -> WorkspaceProjectRead:
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                raw_documents = await asyncio.gather(
                    *(document.read() for document in documents)
                )
                ingested = await asyncio.gather(
                    *(
                        run_in_threadpool(
                            ingest_document_bytes,
                            document.filename or "",
                            raw_document,
                        )
                        for document, raw_document in zip(
                            documents, raw_documents, strict=True
                        )
                    )
                )
                workspace_configuration = WorkspaceProjectConfiguration.model_validate_json(
                    configuration
                )
                state = create_workspace_project(workspace_configuration, ingested)
            except (DocumentIngestionError, ValueError) as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
            admit_workspace_run(request, response, state.id)
            store = ProjectStore()
            store.save(state)
            background_tasks.add_task(self._start_workspace_pipeline, state.id)
            _remember_visible_project(request, response, state.id)
            return project_workspace_read(state)

        @self._app.post(
            "/workspace/projects/preset",
            response_model=WorkspaceProjectRead,
            status_code=status.HTTP_201_CREATED,
        )
        async def create_workspace_project_preset(
            payload: WorkspacePresetProjectRequest,
            background_tasks: BackgroundTasks,
            request: Request,
            response: Response,
        ) -> WorkspaceProjectRead:
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = create_workspace_preset_project(
                    payload.configuration, payload.preset_id
                )
            except ValueError as error:
                raise HTTPException(status_code=422, detail=str(error)) from error
            admit_workspace_run(request, response, state.id)
            store = ProjectStore()
            store.save(state)
            background_tasks.add_task(self._start_workspace_pipeline, state.id)
            _remember_visible_project(request, response, state.id)
            return project_workspace_read(state)

        @self._app.get(
            "/workspace/projects/{project_id}", response_model=WorkspaceProjectRead
        )
        async def read_workspace_project(project_id: str) -> WorkspaceProjectRead:
            return load_workspace_project(project_id)

        @self._app.post(
            "/workspace/projects/{project_id}/retry",
            response_model=WorkspaceProjectRead,
            status_code=status.HTTP_202_ACCEPTED,
        )
        async def retry_workspace_project(
            project_id: str,
            background_tasks: BackgroundTasks,
            request: Request,
            response: Response,
        ) -> WorkspaceProjectRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.pipeline_engine import load_pipeline_context
            from qc_clean.core.workspace import workspace_retry_plan
            from qc_clean.schemas.domain import PipelineStatus

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError as error:
                raise HTTPException(status_code=404, detail="Project not found") from error
            try:
                retry_plan = workspace_retry_plan(state)
                load_pipeline_context(state, *retry_plan.required_context_fields)
            except (RuntimeError, ValueError) as error:
                raise HTTPException(status_code=409, detail=str(error)) from error
            # A retry resumes an already-reserved project, so the daily ledger
            # returns that same reservation rather than charging the day twice;
            # the per-visitor window still applies so retry cannot be a loop.
            admit_workspace_run(request, response, project_id)
            state.pipeline_status = PipelineStatus.RUNNING
            store.save(state)
            background_tasks.add_task(
                self._start_workspace_pipeline, project_id, retry_plan
            )
            return project_workspace_read(state)

        @self._app.get("/workspace/{project_id}", response_class=HTMLResponse)
        async def workspace_project(project_id: str) -> HTMLResponse:
            return HTMLResponse(render_workspace_project(load_workspace_project(project_id)))

        # ----- Real Open Science run-and-compare demo -----
        @self._app.get("/demo")
        async def canonical_demo_entry():
            from fastapi.responses import RedirectResponse

            return RedirectResponse(
                url="/graph/reviewer-demo?view=walkthrough",
                status_code=307,
            )

        @self._app.get(
            "/demo/assets/cytoscape-3.30.4.min.js",
            include_in_schema=False,
        )
        async def canonical_demo_cytoscape_asset():
            from fastapi.responses import FileResponse

            return FileResponse(
                Path(__file__).with_name("vendor")
                / "cytoscape-3.30.4.min.js",
                media_type="text/javascript",
            )

        @self._app.get("/demo/open-science")
        async def open_science_demo_page():
            from fastapi.responses import HTMLResponse
            from qc_clean.plugins.api.open_science_demo_ui import (
                render_open_science_demo_page,
            )

            return HTMLResponse(render_open_science_demo_page())

        @self._app.get(
            "/demo/open-science/status",
            response_model=OpenScienceDemoStatus,
        )
        async def get_open_science_demo_status() -> OpenScienceDemoStatus:
            from qc_clean.core.open_science_demo import open_science_demo_status

            status = open_science_demo_status(active_error=self.open_science_demo_error)
            if self.open_science_demo_running and status.status == "ready":
                status.status = "running"
            return status

        @self._app.get(
            "/demo/open-science/walkthrough",
            response_model=OpenScienceIntegratedWalkthroughRead,
        )
        async def get_open_science_integrated_walkthrough() -> OpenScienceIntegratedWalkthroughRead:
            from qc_clean.core.open_science_demo import (
                open_science_integrated_walkthrough,
            )

            return open_science_integrated_walkthrough()

        @self._app.post(
            "/demo/open-science/run",
            response_model=OpenScienceDemoStatus,
            status_code=202,
        )
        async def start_open_science_demo(
            body: OpenScienceDemoRunRequest,
            background_tasks: BackgroundTasks,
        ) -> OpenScienceDemoStatus:
            from qc_clean.core.open_science_demo import open_science_demo_status

            status = open_science_demo_status(active_error=self.open_science_demo_error)
            if status.status == "not_prepared":
                raise HTTPException(
                    status_code=409,
                    detail=(
                        "Open Science demo is not prepared. Run "
                        "`make open-science-demo`, then start the server with "
                        "QC_PROJECTS_DIR=test_output/open_science_demo/projects and "
                        "QC_OPEN_SCIENCE_DEMO_DIR=test_output/open_science_demo/comparison."
                    ),
                )
            if self.open_science_demo_running or status.status == "running":
                raise HTTPException(status_code=409, detail="Open Science demo is already running")
            if status.status == "completed":
                raise HTTPException(
                    status_code=409,
                    detail="Open Science demo already completed; prepare it again to rerun.",
                )
            if status.status == "failed":
                raise HTTPException(
                    status_code=409,
                    detail="Prepare the Open Science demo again before retrying a failed run.",
                )
            self.open_science_demo_running = True
            self.open_science_demo_error = None
            background_tasks.add_task(self._process_open_science_demo, body)
            status.status = "running"
            status.run_request = body
            return status

        @self._app.get(
            "/demo/open-science/comparison",
            response_model=OpenScienceComparisonRead,
        )
        async def get_open_science_demo_comparison() -> OpenScienceComparisonRead:
            from qc_clean.core.open_science_demo import open_science_demo_comparison

            try:
                return open_science_demo_comparison()
            except FileNotFoundError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except RuntimeError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc

        @self._app.get(
            "/demo/open-science/evidence/{side}/{record_id}",
            response_model=OpenScienceEvidenceRead,
        )
        async def get_open_science_demo_evidence(
            side: Literal["human", "system"],
            record_id: str,
        ) -> OpenScienceEvidenceRead:
            from qc_clean.core.open_science_demo import open_science_demo_evidence

            try:
                return open_science_demo_evidence(side, record_id)
            except (FileNotFoundError, KeyError) as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        
        # Job submission model
        class AnalysisRequest(BaseModel):
            interviews: List[Dict[str, Any]]
            config: Dict[str, Any] = Field(default_factory=dict)

            @model_validator(mode="after")
            def validate_analytic_goal_config(self):
                raw_goal = self.config.get("analytic_goal")
                if raw_goal is not None:
                    validated = AnalyticGoal.model_validate(raw_goal)
                    self.config = dict(self.config)
                    self.config["analytic_goal"] = validated.model_dump(mode="json")
                return self

        class ReviewDecisionRequest(BaseModel):
            """One human review decision submitted through the API."""

            model_config = ConfigDict(extra="forbid")

            target_type: str = Field(
                description="Review target type: code, code_application, codebook, or claim."
            )
            target_id: str = Field(description="Identifier of the reviewed target.")
            action: ReviewAction = Field(description="Review action to apply.")
            rationale: str = Field(default="", description="Optional decision rationale.")
            new_value: Optional[Dict[str, Any]] = Field(
                default=None,
                description="Optional replacement or merge/split payload for modifying decisions.",
            )

        class ReviewDecisionsRequest(BaseModel):
            """Batch of human review decisions."""

            model_config = ConfigDict(extra="forbid")

            decisions: List[ReviewDecisionRequest] = Field(
                default_factory=list,
                description="Review decisions to apply in order.",
            )

        class CorpusScopeRequest(BaseModel):
            """Partial corpus scope update request."""

            model_config = ConfigDict(extra="forbid")

            phenomenon: Optional[str] = Field(
                default=None,
                description="Phenomenon or topic the analysis is scoped to.",
            )
            population: Optional[str] = Field(
                default=None,
                description="Population or case universe claims may apply to.",
            )
            sampling_frame: Optional[str] = Field(
                default=None,
                description="How documents or participants were selected.",
            )
            inclusion_criteria: Optional[List[str]] = Field(
                default=None,
                description="Criteria that qualified documents or participants for inclusion.",
            )
            exclusion_criteria: Optional[List[str]] = Field(
                default=None,
                description="Criteria that ruled documents or participants out of scope.",
            )
            notes: Optional[str] = Field(
                default=None,
                description="Additional scope caveats or notes.",
            )

        def claim_review_row(claim) -> Dict[str, Any]:
            """Return one bounded claim row for API/browser review surfaces."""
            return {
                "id": claim.id,
                "kind": claim.claim_kind.value,
                "source_stage": claim.source_stage,
                "support_status": claim.support_status.value,
                "adjudication_status": claim.adjudication_status.value,
                "claim_text": claim.claim_text,
                "scope": claim.scope.model_dump(mode="json"),
                "origin_object_type": claim.origin_object_type,
                "origin_object_id": claim.origin_object_id,
                "supporting_anchors": len(claim.supporting_anchors),
                "contrary_anchors": len(claim.contrary_anchors),
                "supporting_anchor_details": format_claim_anchor_details(
                    claim.supporting_anchors
                ),
                "contrary_anchor_details": format_claim_anchor_details(
                    claim.contrary_anchors
                ),
                "revision_history_count": len(claim.revision_history),
                "created_by": claim.created_by.value,
                "created_at": claim.created_at,
            }

        def scope_payload(state: ProjectState) -> Dict[str, Any]:
            """Build a stable JSON payload for project corpus scope."""
            return {
                "project_id": state.id,
                "project": state.name,
                "is_set": state.corpus_scope is not None,
                "scope": (state.corpus_scope or CorpusScope()).model_dump(),
            }

        def analytic_goal_payload(state: ProjectState) -> Dict[str, Any]:
            """Build the active goal and separately frozen last-run receipt."""
            return {
                "project_id": state.id,
                "project": state.name,
                "active_goal": (
                    state.config.analytic_goal.model_dump(mode="json")
                    if state.config.analytic_goal is not None
                    else None
                ),
                "last_run_goal": (
                    state.last_run_analytic_goal.model_dump(mode="json")
                    if state.last_run_analytic_goal is not None
                    else None
                ),
            }
        
        # Analysis endpoint
        @self._app.post("/analyze")
        async def start_analysis(request: AnalysisRequest, background_tasks: BackgroundTasks):
            if not self.background_processing_enabled:
                raise HTTPException(status_code=503, detail="Background processing not enabled")
            
            # Create job ID
            import uuid
            job_id = f"job_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:6]}"
            
            # Store job info
            self.active_jobs[job_id] = {
                "id": job_id,
                "status": "pending",
                "created_at": datetime.now().isoformat(),
                "interviews_count": len(request.interviews),
                "config": request.config
            }
            
            # Add to background tasks (always run when background processing is enabled)
            if self.background_processing_enabled:
                background_tasks.add_task(
                    self._process_analysis,
                    job_id,
                    request.interviews,
                    request.config
                )
            
            return {
                "job_id": job_id,
                "status": "accepted",
                "message": "Analysis job queued for processing"
            }
        
        # Job status endpoint
        @self._app.get("/jobs/{job_id}")
        async def get_job_status(job_id: str):
            if job_id not in self.active_jobs:
                raise HTTPException(status_code=404, detail="Job not found")
            
            return self.active_jobs[job_id]
        
        # Results endpoint - get detailed analysis results
        @self._app.get("/results/{job_id}")
        async def get_analysis_results(job_id: str):
            if job_id not in self.active_jobs:
                raise HTTPException(status_code=404, detail="Job not found")
            
            job = self.active_jobs[job_id]
            if job["status"] != "completed":
                raise HTTPException(status_code=400, detail=f"Job status is {job['status']}, not completed")
            
            return {
                "job_id": job_id,
                "status": job["status"],
                "created_at": job["created_at"],
                "completed_at": job.get("completed_at"),
                "results": job.get("results", {})
            }
        
        # ----- Graph Visualization UI -----
        @self._app.get("/graph/{project_id}")
        async def graph_ui_page(project_id: str):
            """Serve the browser-based graph visualization UI."""
            from fastapi.responses import HTMLResponse
            from qc_clean.plugins.api.graph_ui import (
                render_graph_error_page,
                render_graph_page,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            if not store.exists(project_id):
                return HTMLResponse(
                    render_graph_error_page(
                        project_id,
                        f"Project not found: {project_id}",
                    ),
                    status_code=404,
                )
            return HTMLResponse(render_graph_page(project_id))

        @self._app.get(
            "/projects/{project_id}/analysis/matrix",
            response_model=AnalysisMatrixRead,
        )
        async def get_analysis_matrix(
            project_id: str,
            layer: AnalysisLayer = AnalysisLayer.MODEL,
        ) -> AnalysisMatrixRead:
            """Return direct code-by-document counts for one coding layer."""
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                return project_matrix(state, layer)
            except AnalysisIntegrityError as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/evidence",
            response_model=AnalysisEvidencePage,
        )
        async def get_analysis_evidence(
            project_id: str,
            code_id: str,
            document_id: str | None = None,
            layer: AnalysisLayer = AnalysisLayer.MODEL,
            limit: int = Query(default=50, ge=1, le=100),
            offset: int = Query(default=0, ge=0),
        ) -> AnalysisEvidencePage:
            """Return bounded, source-verifiable evidence for one matrix selection."""
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                return project_evidence_page(
                    state,
                    code_id=code_id,
                    document_id=document_id,
                    layer=layer,
                    limit=limit,
                    offset=offset,
                )
            except AnalysisIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            except AnalysisQueryError as error:
                raise HTTPException(status_code=422, detail=str(error))
            except AnalysisIntegrityError as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/sequence",
            response_model=SourceSequenceRead,
        )
        async def get_analysis_sequence(
            project_id: str,
            document_id: str,
            layer: AnalysisLayer = AnalysisLayer.MODEL,
            code_id: str | None = None,
            limit: int = Query(default=100, ge=1, le=100),
            offset: int = Query(default=0, ge=0),
        ) -> SourceSequenceRead:
            """Return direct applied records in exact source-character order."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.sequence_projection import (
                SourceSequenceIdentityError,
                SourceSequenceIntegrityError,
                SourceSequenceQueryError,
                project_source_sequence,
            )

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                return project_source_sequence(
                    state,
                    document_id=document_id,
                    layer=layer,
                    code_id=code_id,
                    limit=limit,
                    offset=offset,
                )
            except SourceSequenceIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            except SourceSequenceQueryError as error:
                raise HTTPException(status_code=422, detail=str(error))
            except SourceSequenceIntegrityError as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/sourced-writeup",
            response_model=SourcedWriteupRead,
        )
        async def get_sourced_writeup(project_id: str) -> SourcedWriteupRead:
            """Return a deterministic write-up with exact analytic quotations."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.sourced_writeup import (
                SourcedWriteupIntegrityError,
                SourcedWriteupUnavailableError,
                project_sourced_writeup,
            )

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                return project_sourced_writeup(state)
            except SourcedWriteupUnavailableError as error:
                raise HTTPException(status_code=422, detail=str(error))
            except SourcedWriteupIntegrityError as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/manuscript",
            response_model=AnalysisManuscriptRead,
        )
        async def get_analysis_manuscript(project_id: str) -> AnalysisManuscriptRead:
            """Return the precomputed analysis manuscript for the comparator project."""
            if project_id != OPEN_SCIENCE_COMPARATOR_PROJECT_ID:
                raise HTTPException(status_code=404, detail="No precomputed manuscript for this project")
            from qc_clean.core.public_demo import PublicExampleError, load_public_analysis_manuscript
            try:
                return load_public_analysis_manuscript(_OPEN_SCIENCE_COMPARATOR_ASSETS)
            except PublicExampleError as error:
                raise HTTPException(status_code=422, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/human-comparison",
            response_model=QualitativeManuscriptComparison,
        )
        async def get_human_comparison(project_id: str) -> QualitativeManuscriptComparison:
            """Return the precomputed human-vs-system qualitative manuscript comparison."""
            if project_id != OPEN_SCIENCE_COMPARATOR_PROJECT_ID:
                raise HTTPException(status_code=404, detail="No precomputed comparison for this project")
            from qc_clean.core.public_demo import PublicExampleError, load_public_qualitative_comparison
            try:
                return load_public_qualitative_comparison(_OPEN_SCIENCE_COMPARATOR_ASSETS)
            except PublicExampleError as error:
                raise HTTPException(status_code=422, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis-subjects",
            response_model=AnalysisSubjectConfigurationRead,
        )
        async def get_analysis_subjects(
            project_id: str,
        ) -> AnalysisSubjectConfigurationRead:
            """Return the current explicit case/document attribute configuration."""
            from qc_clean.core.attribute_analysis import (
                read_analysis_subject_configuration,
            )
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            return read_analysis_subject_configuration(state)

        @self._app.put(
            "/projects/{project_id}/analysis-subjects",
            response_model=AnalysisSubjectConfigurationRead,
        )
        async def put_analysis_subjects(
            project_id: str,
            request: AnalysisSubjectConfigurationReplaceRequest,
        ) -> AnalysisSubjectConfigurationRead:
            """Atomically persist one validated additive configuration replacement."""
            from qc_clean.core.attribute_analysis import (
                AttributeAnalysisConflictError,
                AttributeAnalysisIntegrityError,
                replace_analysis_subject_configuration,
            )
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                result = replace_analysis_subject_configuration(state, request)
            except (
                AttributeAnalysisConflictError,
                AttributeAnalysisIntegrityError,
            ) as error:
                raise HTTPException(status_code=409, detail=str(error))
            store.save(state)
            return result

        @self._app.post(
            "/projects/{project_id}/analysis/attribute-comparisons",
            response_model=AttributeComparisonRead,
        )
        async def post_attribute_comparison(
            project_id: str,
            request: AttributeComparisonRequest,
        ) -> AttributeComparisonRead:
            """Return one complete direct-code prevalence comparison."""
            from qc_clean.core.attribute_analysis import (
                AttributeAnalysisConflictError,
                AttributeAnalysisIdentityError,
                AttributeAnalysisIntegrityError,
                project_attribute_comparison,
            )
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                return project_attribute_comparison(state, request)
            except AttributeAnalysisIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            except (
                AttributeAnalysisConflictError,
                AttributeAnalysisIntegrityError,
            ) as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.post(
            "/projects/{project_id}/analysis/attribute-comparisons/evidence",
            response_model=AttributeComparisonEvidencePage,
        )
        async def post_attribute_comparison_evidence(
            project_id: str,
            request: AttributeComparisonEvidenceRequest,
        ) -> AttributeComparisonEvidencePage:
            """Return one bounded, source-verifiable comparison evidence page."""
            from qc_clean.core.attribute_analysis import (
                AttributeAnalysisConflictError,
                AttributeAnalysisIdentityError,
                AttributeAnalysisIntegrityError,
                AttributeAnalysisPageError,
                project_attribute_comparison_evidence,
            )
            from qc_clean.core.persistence.project_store import ProjectStore

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                return project_attribute_comparison_evidence(state, request)
            except AttributeAnalysisIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            except AttributeAnalysisPageError as error:
                raise HTTPException(status_code=422, detail=str(error))
            except (
                AttributeAnalysisConflictError,
                AttributeAnalysisIntegrityError,
            ) as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.get("/projects/{project_id}/analysis/themes/{code_id}", response_model=ThemeProfileRead)
        async def get_analysis_theme(project_id: str, code_id: str, layer: AnalysisLayer = AnalysisLayer.MODEL, evidence_limit: int = Query(default=50, ge=1, le=100), evidence_offset: int = Query(default=0, ge=0), section_limit: int = Query(default=50, ge=1, le=100)) -> ThemeProfileRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: return project_theme_profile(state, code_id=code_id, layer=layer, evidence_limit=evidence_limit, evidence_offset=evidence_offset, section_limit=section_limit)
            except AnalysisIdentityError as error: raise HTTPException(status_code=404, detail=str(error))
            except AnalysisQueryError as error: raise HTTPException(status_code=422, detail=str(error))
            except AnalysisIntegrityError as error: raise HTTPException(status_code=409, detail=str(error))

        @self._app.get("/projects/{project_id}/analysis/attention", response_model=AnalysisAttentionRead)
        async def get_analysis_attention(project_id: str, limit: int = Query(default=100, ge=1, le=100), offset: int = Query(default=0, ge=0)) -> AnalysisAttentionRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: return project_attention(state, limit=limit, offset=offset)
            except AnalysisQueryError as error: raise HTTPException(status_code=422, detail=str(error))
            except AnalysisIntegrityError as error: raise HTTPException(status_code=409, detail=str(error))

        @self._app.get("/projects/{project_id}/analysis/cooccurrence", response_model=CooccurrenceRead)
        async def get_segment_cooccurrence(project_id: str) -> CooccurrenceRead:
            from qc_clean.core.cooccurrence_projection import CooccurrenceIntegrityError, project_segment_cooccurrence
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: edges = project_segment_cooccurrence(state)
            except CooccurrenceIntegrityError as error: raise HTTPException(status_code=409, detail=str(error))
            warnings = [] if not state.stale_recode_required else [
                "The codebook changed after coding. Recode before treating these relationship results as current."
            ]
            return CooccurrenceRead(project_id=state.id, unit="canonical_segment", edges=edges, stale_recode_required=state.stale_recode_required, warnings=warnings)

        @self._app.get("/projects/{project_id}/analysis/cooccurrence/evidence", response_model=CooccurrenceEvidencePage)
        async def get_cooccurrence_evidence(project_id: str, left_code_id: str, right_code_id: str, limit: int = Query(default=50, ge=1, le=100), offset: int = Query(default=0, ge=0)) -> CooccurrenceEvidencePage:
            from qc_clean.core.cooccurrence_projection import CooccurrenceIntegrityError, project_cooccurrence_evidence_page
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: return CooccurrenceEvidencePage.model_validate(project_cooccurrence_evidence_page(state, left_code_id=left_code_id, right_code_id=right_code_id, limit=limit, offset=offset))
            except CooccurrenceIntegrityError as error:
                status = 404 if str(error).startswith("No derived") else 409
                raise HTTPException(status_code=status, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/code-relationships",
            response_model=AssertedRelationshipsRead,
        )
        async def get_asserted_code_relationships(project_id: str) -> AssertedRelationshipsRead:
            from qc_clean.core.cooccurrence_projection import (
                CooccurrenceIntegrityError,
                project_asserted_relationships,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: relationships = project_asserted_relationships(state)
            except CooccurrenceIntegrityError as error: raise HTTPException(status_code=409, detail=str(error))
            warnings = [] if not state.stale_recode_required else [
                "The codebook changed after coding. Recode before treating these relationship results as current."
            ]
            return AssertedRelationshipsRead(project_id=state.id, relationships=relationships, stale_recode_required=state.stale_recode_required, warnings=warnings)

        @self._app.get(
            "/projects/{project_id}/analysis/code-relationships/{relationship_id}/evidence",
            response_model=AssertedRelationshipEvidencePage,
        )
        async def get_asserted_code_relationship_evidence(
            project_id: str,
            relationship_id: str,
        ) -> AssertedRelationshipEvidencePage:
            from qc_clean.core.cooccurrence_projection import (
                CooccurrenceIntegrityError,
                project_asserted_relationship_evidence,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            try: state = ProjectStore().load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                return AssertedRelationshipEvidencePage.model_validate(
                    project_asserted_relationship_evidence(
                        state,
                        relationship_id=relationship_id,
                    )
                )
            except CooccurrenceIntegrityError as error:
                status = 404 if str(error).startswith("Unknown asserted") else 409
                raise HTTPException(status_code=status, detail=str(error))

        @self._app.get(
            "/projects/{project_id}/analysis/saved-queries",
            response_model=SavedEvidenceQueryListRead,
        )
        async def get_saved_evidence_queries(
            project_id: str,
        ) -> SavedEvidenceQueryListRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.saved_queries import list_saved_queries

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            return SavedEvidenceQueryListRead(
                project_id=state.id,
                items=list_saved_queries(state),
            )

        @self._app.post(
            "/projects/{project_id}/analysis/saved-queries",
            response_model=SavedEvidenceQuery,
            status_code=201,
        )
        async def create_saved_evidence_query(
            project_id: str,
            request: SavedEvidenceQueryCreateRequest,
        ) -> SavedEvidenceQuery:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.saved_queries import (
                SavedQueryConflictError,
                SavedQueryIdentityError,
                SavedQueryIntegrityError,
                SavedQueryStaleError,
                create_saved_query,
            )

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                query = create_saved_query(state, request)
            except (SavedQueryConflictError, SavedQueryIdentityError) as error:
                raise HTTPException(status_code=422, detail=str(error))
            except (SavedQueryIntegrityError, SavedQueryStaleError) as error:
                raise HTTPException(status_code=409, detail=str(error))
            store.save(state)
            return query

        @self._app.post(
            "/projects/{project_id}/analysis/saved-queries/{query_id}/run",
            response_model=SavedQueryResultRead,
        )
        async def rerun_saved_evidence_query(
            project_id: str,
            query_id: str,
            limit: int = Query(default=50, ge=1, le=100),
            offset: int = Query(default=0, ge=0),
        ) -> SavedQueryResultRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.saved_queries import (
                SavedQueryIdentityError,
                SavedQueryIntegrityError,
                SavedQueryPageError,
                SavedQueryStaleError,
                run_saved_query,
            )

            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                return run_saved_query(
                    state,
                    query_id,
                    limit=limit,
                    offset=offset,
                )
            except SavedQueryIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            except SavedQueryPageError as error:
                raise HTTPException(status_code=422, detail=str(error))
            except (SavedQueryIntegrityError, SavedQueryStaleError) as error:
                raise HTTPException(status_code=409, detail=str(error))

        @self._app.delete(
            "/projects/{project_id}/analysis/saved-queries/{query_id}",
            response_model=SavedEvidenceQueryDeleteRead,
        )
        async def delete_saved_evidence_query(
            project_id: str,
            query_id: str,
        ) -> SavedEvidenceQueryDeleteRead:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.saved_queries import (
                SavedQueryIdentityError,
                delete_saved_query,
            )

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(
                    status_code=404,
                    detail=f"Project not found: {project_id}",
                )
            try:
                delete_saved_query(state, query_id)
            except SavedQueryIdentityError as error:
                raise HTTPException(status_code=404, detail=str(error))
            store.save(state)
            return SavedEvidenceQueryDeleteRead(
                project_id=state.id,
                deleted_query_id=query_id,
            )

        @self._app.get("/projects/{project_id}/evidence-collections")
        async def list_evidence_collections(project_id: str, include_archived: bool = False):
            from qc_clean.core.evidence_collections import EvidenceCollectionError, verify_collection
            from qc_clean.core.persistence.project_store import ProjectStore
            try:
                state = ProjectStore().load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            collections = [item for item in state.evidence_collections if include_archived or not item.archived]
            try:
                for collection in collections:
                    verify_collection(state, collection)
            except EvidenceCollectionError as error:
                raise HTTPException(status_code=409, detail=str(error))
            return {
                "project_id": state.id,
                "items": [
                    {
                        **collection.model_dump(mode="json"),
                        "memos": [memo.model_dump(mode="json") for memo in state.collection_memos if memo.collection_id == collection.id],
                    }
                    for collection in collections
                ],
            }

        @self._app.post("/projects/{project_id}/evidence-collections", status_code=201)
        async def create_evidence_collection(project_id: str, request: EvidenceCollectionCreateRequest):
            from qc_clean.core.evidence_collections import EvidenceCollectionError, create_collection
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try: state = store.load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: collection = create_collection(state, name=request.name, description=request.description)
            except EvidenceCollectionError as error: raise HTTPException(status_code=422, detail=str(error))
            store.save(state)
            return collection.model_dump(mode="json")

        @self._app.post("/projects/{project_id}/evidence-collections/{collection_id}/members", status_code=201)
        async def add_evidence_collection_member(project_id: str, collection_id: str, request: EvidenceCollectionMemberCreateRequest):
            from qc_clean.core.evidence_collections import EvidenceCollectionError, add_member
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try: state = store.load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: member = add_member(state, collection_id=collection_id, record_id=request.record_id)
            except EvidenceCollectionError as error:
                status = 404 if str(error).startswith(("Unknown evidence collection", "Unknown model coding record")) else 409
                raise HTTPException(status_code=status, detail=str(error))
            store.save(state)
            return member.model_dump(mode="json")

        @self._app.post("/projects/{project_id}/evidence-collections/{collection_id}/memos", status_code=201)
        async def create_collection_memo(project_id: str, collection_id: str, request: CollectionMemoCreateRequest):
            from qc_clean.core.evidence_collections import EvidenceCollectionError, add_memo
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try: state = store.load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: memo = add_memo(state, collection_id=collection_id, title=request.title, content=request.content)
            except EvidenceCollectionError as error:
                status = 404 if str(error).startswith("Unknown evidence collection") else 409
                raise HTTPException(status_code=status, detail=str(error))
            store.save(state)
            return memo.model_dump(mode="json")

        @self._app.post("/projects/{project_id}/evidence-collections/{collection_id}/archive")
        async def archive_evidence_collection(project_id: str, collection_id: str):
            from qc_clean.core.evidence_collections import EvidenceCollectionError, archive_collection
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try: state = store.load(project_id)
            except FileNotFoundError: raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try: collection = archive_collection(state, collection_id)
            except EvidenceCollectionError as error: raise HTTPException(status_code=404, detail=str(error))
            store.save(state)
            return collection.model_dump(mode="json")

        @self._app.get("/projects/{project_id}/graph/codes")
        async def get_graph_codes(project_id: str):
            """Get code nodes and edges for graph visualization."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            nodes = []
            for code in state.codebook.codes:
                nodes.append({
                    "id": code.id,
                    "name": code.name,
                    "description": code.description,
                    "level": code.level,
                    "mention_count": code.mention_count,
                    "confidence": code.confidence,
                    "example_quotes": code.example_quotes[:3],
                    "parent_id": code.parent_id,
                })

            # Hierarchy edges from parent-child relationships
            hierarchy_edges = []
            code_ids = {c.id for c in state.codebook.codes}
            for code in state.codebook.codes:
                if code.parent_id and code.parent_id in code_ids:
                    hierarchy_edges.append({
                        "source": code.parent_id,
                        "target": code.id,
                    })

            # Relationship edges from code_relationships
            relationship_edges = []
            from qc_clean.core.cooccurrence_projection import (
                CooccurrenceIntegrityError,
                project_asserted_relationships,
            )
            try:
                asserted_relationships = project_asserted_relationships(state)
            except CooccurrenceIntegrityError as error:
                raise HTTPException(status_code=409, detail=str(error))
            for rel in asserted_relationships:
                relationship_edges.append({
                    "id": rel["relationship_id"],
                    "source": rel["source_code_id"],
                    "target": rel["target_code_id"],
                    "type": rel["relationship_type"],
                    "strength": rel["strength"],
                    "evidence_application_ids": rel["evidence_application_ids"],
                    "evidence_integrity": rel["evidence_integrity"],
                })

            response = {
                "project_name": state.name,
                "nodes": nodes,
                "hierarchy_edges": hierarchy_edges,
                "relationship_edges": relationship_edges,
                "stale_recode_required": state.stale_recode_required,
            }
            if not relationship_edges:
                response["empty_reason"] = (
                    "No supported code-to-code relationships were produced for this project yet."
                )
            if state.data_warnings:
                response["data_warnings"] = list(state.data_warnings)
            return response

        @self._app.get("/projects/{project_id}/graph/entities")
        async def get_graph_entities(project_id: str):
            """Get entity nodes and edges for graph visualization."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            nodes = []
            for ent in state.entities:
                nodes.append({
                    "id": ent.id,
                    "name": ent.name,
                    "type": ent.entity_type,
                    "description": ent.description,
                })

            edges = []
            for rel in state.entity_relationships:
                edges.append({
                    "source": rel.entity_1_id,
                    "target": rel.entity_2_id,
                    "type": rel.relationship_type,
                    "strength": rel.strength,
                })

            response = {
                "project_name": state.name,
                "nodes": nodes,
                "edges": edges,
            }
            if not edges:
                response["empty_reason"] = (
                    "No supported entity-to-entity relationships were produced for this project yet."
                )
            if state.data_warnings:
                response["data_warnings"] = list(state.data_warnings)
            return response

        @self._app.get("/projects/{project_id}/graph/claims")
        async def get_graph_claims(project_id: str):
            """Get claim nodes and claim-relationship edges for graph visualization."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            claim_lookup = {claim.id: claim for claim in state.claims}
            nodes = []
            for claim in state.claims:
                label = claim.claim_text
                if len(label) > 72:
                    label = label[:69] + "..."
                nodes.append({
                    "id": claim.id,
                    "label": label,
                    "claim_text": claim.claim_text,
                    "kind": claim.claim_kind.value,
                    "source_stage": claim.source_stage,
                    "support_status": claim.support_status.value,
                    "participant_names": list(claim.scope.participant_names),
                    "origin_object_type": claim.origin_object_type,
                })

            edges = []
            for relationship in state.claim_relationships:
                source_claim = claim_lookup.get(relationship.source_claim_id)
                target_claim = claim_lookup.get(relationship.target_claim_id)
                edges.append({
                    "id": relationship.id,
                    "source": relationship.source_claim_id,
                    "target": relationship.target_claim_id,
                    "source_label": (
                        source_claim.claim_text[:72] + "..."
                        if source_claim and len(source_claim.claim_text) > 72
                        else (source_claim.claim_text if source_claim else relationship.source_claim_id)
                    ),
                    "target_label": (
                        target_claim.claim_text[:72] + "..."
                        if target_claim and len(target_claim.claim_text) > 72
                        else (target_claim.claim_text if target_claim else relationship.target_claim_id)
                    ),
                    "source_claim_text": source_claim.claim_text if source_claim else "",
                    "target_claim_text": target_claim.claim_text if target_claim else "",
                    "type": relationship.relationship_type,
                    "rationale": relationship.rationale,
                })

            response = {
                "project_name": state.name,
                "nodes": nodes,
                "edges": edges,
            }
            if not edges:
                response["empty_reason"] = (
                    "No claim relationship edges were produced for this project yet."
                )
            if state.data_warnings:
                response["data_warnings"] = list(state.data_warnings)
            return response

        # ----- Review UI -----
        @self._app.get("/review/{project_id}")
        async def review_ui_page(project_id: str):
            """Serve the browser-based code review UI."""
            from fastapi.responses import HTMLResponse
            from qc_clean.plugins.api.review_ui import render_review_page
            # Validate project exists
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            if not store.exists(project_id):
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return HTMLResponse(render_review_page(project_id))

        # ----- Review API endpoints -----
        @self._app.get("/projects/{project_id}/manual-codings")
        async def get_manual_codings(project_id: str):
            """Return source, codebook, segments, and separate human decisions."""
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "active_codebook_version": state.codebook.version,
                "documents": [doc.model_dump(mode="json") for doc in state.corpus.documents],
                "codes": [code.model_dump(mode="json") for code in state.codebook.codes],
                "segments": [segment.model_dump(mode="json") for segment in state.segments],
                "decisions": [
                    decision.model_dump(mode="json")
                    for decision in state.human_coding_decisions
                ],
                "summary": {
                    "documents_count": state.corpus.num_documents,
                    "codes_count": len(state.codebook.codes),
                    "decisions_count": len(state.human_coding_decisions),
                },
            }

        @self._app.get("/projects/{project_id}/codebook/diff")
        async def get_codebook_diff(project_id: str, from_version: int):
            """Read a structural codebook version diff and stale-impact summary."""
            from qc_clean.core.codebook_diff import codebook_version_diff
            from qc_clean.core.persistence.project_store import ProjectStore
            try:
                return codebook_version_diff(ProjectStore().load(project_id), from_version)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc

        @self._app.put("/projects/{project_id}/codebook/mutually-exclusive-groups")
        async def put_mutually_exclusive_groups(
            project_id: str, body: MutuallyExclusiveGroupsRequest
        ):
            """Replace codebook-exclusive group configuration and mark recode impact."""
            from qc_clean.core.codebook_groups import set_mutually_exclusive_groups
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
                groups = set_mutually_exclusive_groups(state, body)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return {"codebook_version": state.codebook.version, "groups": groups, "stale_recode_required": state.stale_recode_required}

        @self._app.post("/projects/{project_id}/manual-codings")
        async def post_manual_coding(
            project_id: str, body: HumanCodingDecisionRequest
        ):
            """Persist one source-verified human coding decision."""
            from qc_clean.core.manual_coding import record_manual_coding
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = record_manual_coding(state, body)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/calibration-runs")
        async def post_calibration_run(project_id: str, body: CalibrationRunRequest):
            """Freeze a source/codebook/model-bound project-local calibration sample."""
            from qc_clean.core.calibration import freeze_calibration_run
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
                result = freeze_calibration_run(state, body)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/calibration-runs")
        async def get_calibration_runs(project_id: str):
            """List frozen calibration packets for the browser workbench."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "runs": [
                    {
                        "id": item.id, "name": item.name, "segment_ids": item.segment_ids,
                        "model_name": item.model_name, "blind_decision_ids": item.blind_decision_ids,
                        "assisted_reviews": item.assisted_reviews,
                        "assisted_opened_at": item.assisted_opened_at,
                    }
                    for item in state.calibration_runs
                ],
                "summary": {"runs_count": len(state.calibration_runs)},
            }

        @self._app.post("/projects/{project_id}/calibration-runs/{run_id}/open-assisted")
        async def post_open_assisted_calibration_review(project_id: str, run_id: str):
            """Explicitly close blind coding and reveal frozen model output."""
            from qc_clean.core.calibration import open_assisted_review
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
                result = open_assisted_review(state, run_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/calibration-runs/{run_id}/assisted-view")
        async def get_assisted_calibration_view(project_id: str, run_id: str):
            """Return frozen model applications only after the blind-to-assisted transition."""
            from qc_clean.core.calibration import get_calibration_run
            from qc_clean.core.persistence.project_store import ProjectStore
            try:
                run = get_calibration_run(ProjectStore().load(project_id), run_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            if run.assisted_opened_at is None:
                raise HTTPException(status_code=409, detail="Blind coding remains open; model output is hidden")
            return {"run_id": run.id, "model_applications": [item.model_dump(mode="json") for item in run.model_applications]}

        @self._app.post("/projects/{project_id}/calibration-runs/{run_id}/blind-decisions")
        async def post_blind_calibration_decision(
            project_id: str, run_id: str, body: HumanCodingDecisionRequest
        ):
            """Record blind human coding without returning frozen model output."""
            from qc_clean.core.calibration import record_blind_decision
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
                result = record_blind_decision(state, run_id, body)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/calibration-runs/{run_id}/assisted-reviews")
        async def post_assisted_calibration_review(
            project_id: str, run_id: str, body: AssistedCalibrationReviewRequest
        ):
            """Record one visible-model correction-burden action."""
            from qc_clean.core.calibration import record_assisted_review
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
                result = record_assisted_review(state, run_id, body)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/calibration-runs/{run_id}/readout")
        async def get_calibration_readout(project_id: str, run_id: str):
            """Read saved blind-fidelity and assisted-review outputs."""
            from qc_clean.core.calibration import calibration_readout
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                result = calibration_readout(store.load(project_id), run_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            return result

        @self._app.get("/projects/{project_id}/review/codes")
        async def get_review_codes(project_id: str):
            """Get codes with grouped applications for the review UI."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            # Build doc_id -> doc_name lookup
            doc_names = {doc.id: doc.name for doc in state.corpus.documents}

            # Group applications by code_id
            apps_by_code: Dict[str, list] = {}
            for app in state.code_applications:
                apps_by_code.setdefault(app.code_id, []).append({
                    "id": app.id,
                    "doc_name": doc_names.get(app.doc_id, app.doc_id),
                    "quote_text": app.quote_text,
                    "speaker": app.speaker,
                    "confidence": app.confidence,
                })

            codes = []
            for code in state.codebook.codes:
                codes.append({
                    "id": code.id,
                    "name": code.name,
                    "description": code.description,
                    "mention_count": code.mention_count,
                    "confidence": code.confidence,
                    "provenance": code.provenance.value,
                    "example_quotes": code.example_quotes,
                    "applications": apps_by_code.get(code.id, []),
                })

            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "codes": codes,
                "summary": {
                    "codes_count": len(state.codebook.codes),
                    "applications_count": len(state.code_applications),
                },
            }

        @self._app.get("/projects/{project_id}/review/claims")
        async def get_review_claims(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get analytic claims as review targets."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            rm = ReviewManager(state)
            bounded_limit = min(max(0, limit), 100)
            bounded_offset = max(0, offset)
            all_claims = rm.get_pending_claims()
            claims = [
                claim_review_row(claim)
                for claim in all_claims[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]

            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "claims": claims,
                "returned": len(claims),
                "total_claims": len(all_claims),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "summary": rm.get_review_summary().model_dump(mode="json"),
            }

        @self._app.get("/projects/{project_id}/review/negative-cases")
        async def get_review_negative_cases(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get negative-case claims as review targets."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            rm = ReviewManager(state)
            bounded_limit = min(max(0, limit), 100)
            bounded_offset = max(0, offset)
            all_negative_cases = [
                claim
                for claim in rm.get_pending_claims()
                if claim.claim_kind == ClaimKind.NEGATIVE_CASE
            ]
            negative_cases = [
                claim_review_row(claim)
                for claim in all_negative_cases[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]

            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "negative_cases": negative_cases,
                "returned": len(negative_cases),
                "total_negative_cases": len(all_negative_cases),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "summary": rm.get_review_summary().model_dump(mode="json"),
            }

        @self._app.get("/projects/{project_id}/review/relationships")
        async def get_review_relationships(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get code/entity relationships as review targets."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            rm = ReviewManager(state)
            bounded_limit = max(0, limit)
            bounded_offset = max(0, offset)
            all_relationships = rm.get_pending_relationships()
            relationships = all_relationships[
                bounded_offset : bounded_offset + bounded_limit
            ]

            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "relationships": relationships,
                "returned": len(relationships),
                "total_relationships": len(all_relationships),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "summary": rm.get_review_summary().model_dump(mode="json"),
            }

        @self._app.get("/projects/{project_id}/review/abductive-candidates")
        async def get_review_abductive_candidates(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get provisional abductive candidates as review targets."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            rm = ReviewManager(state)
            bounded_limit = min(max(0, limit), 100)
            bounded_offset = max(0, offset)
            all_candidates = rm.get_pending_abductive_candidates()
            candidates = all_candidates[
                bounded_offset : bounded_offset + bounded_limit
            ]

            return {
                "project_id": state.id,
                "project_name": state.name,
                "pipeline_status": state.pipeline_status.value,
                "abductive_candidates": candidates,
                "returned": len(candidates),
                "total_abductive_candidates": len(all_candidates),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "summary": rm.get_review_summary().model_dump(mode="json"),
                "caveat": (
                    "Abductive candidates are provisional hypotheses for review; "
                    "not causal proof or process-tracing results."
                ),
            }

        @self._app.get("/projects/{project_id}/review")
        async def get_review_items(project_id: str):
            """Get pending review items for a project."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            rm = ReviewManager(state)
            return rm.get_review_summary()

        @self._app.post("/projects/{project_id}/review/decisions")
        async def submit_review_decisions(project_id: str, body: ReviewDecisionsRequest):
            """Submit review decisions for a project (used by review UI)."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            from qc_clean.schemas.domain import HumanReviewDecision
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            rm = ReviewManager(state)
            decisions = [
                HumanReviewDecision(
                    target_type=d.target_type,
                    target_id=d.target_id,
                    action=d.action,
                    rationale=d.rationale,
                    new_value=d.new_value,
                )
                for d in body.decisions
            ]
            try:
                result = rm.apply_decisions(decisions)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            store.save(state)
            return {
                "applied": result["applied"],
                "codes_remaining": len(state.codebook.codes),
                "claims_count": len(state.claims),
                "relationships_count": (
                    len(state.code_relationships) + len(state.entity_relationships)
                ),
                "abductive_candidates_count": len(state.abductive_explanations),
                "can_resume": rm.can_resume(),
            }

        @self._app.post("/projects/{project_id}/review/approve-all")
        async def approve_all_codes(project_id: str):
            """Bulk approve all codes in the codebook."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            rm = ReviewManager(state)
            result = rm.approve_all_codes()
            store.save(state)
            return {
                "applied": result["applied"],
                "can_resume": rm.can_resume(),
            }

        @self._app.post("/projects/{project_id}/review")
        async def submit_review_legacy(project_id: str, body: ReviewDecisionsRequest):
            """Legacy review endpoint (kept for backward compat)."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            from qc_clean.schemas.domain import HumanReviewDecision
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            rm = ReviewManager(state)
            decisions = [
                HumanReviewDecision(
                    target_type=d.target_type,
                    target_id=d.target_id,
                    action=d.action,
                    rationale=d.rationale,
                    new_value=d.new_value,
                )
                for d in body.decisions
            ]
            try:
                result = rm.apply_decisions(decisions)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/resume")
        async def resume_pipeline(project_id: str, background_tasks: BackgroundTasks):
            """Resume pipeline after human review."""
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.review import ReviewManager
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            rm = ReviewManager(state)
            if not rm.can_resume():
                raise HTTPException(status_code=400, detail="Pipeline is not paused for review")
            resume_from = rm.prepare_for_resume()
            store.save(state)

            # Run remaining pipeline stages as a background task
            background_tasks.add_task(
                self._process_project_pipeline,
                project_id,
                resume_from,
            )
            return {"resumed_from": resume_from, "status": "running", "project_id": project_id}

        @self._app.get("/projects/{project_id}")
        async def get_project(project_id: str):
            """Get project status and summary."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return {
                "id": state.id,
                "name": state.name,
                "methodology": state.config.methodology.value,
                "pipeline_status": state.pipeline_status.value,
                "current_phase": state.current_phase,
                "documents": state.corpus.num_documents,
                "codes": len(state.codebook.codes),
                "applications": len(state.code_applications),
                "claims": len(state.claims),
                "phases": [
                    {"phase": pr.phase_name, "status": pr.status.value}
                    for pr in state.phase_results
                ],
                "updated_at": state.updated_at,
            }

        @self._app.get("/projects/{project_id}/scope")
        async def get_project_scope(project_id: str):
            """Get corpus scope for a project."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return scope_payload(state)

        @self._app.put("/projects/{project_id}/scope")
        async def put_project_scope(project_id: str, body: CorpusScopeRequest):
            """Update corpus scope for a project."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")

            current = state.corpus_scope or CorpusScope()
            updates = {
                key: value
                for key, value in body.model_dump(exclude_unset=True).items()
                if value is not None
            }
            state.corpus_scope = CorpusScope(
                phenomenon=updates.get("phenomenon", current.phenomenon),
                population=updates.get("population", current.population),
                sampling_frame=updates.get("sampling_frame", current.sampling_frame),
                inclusion_criteria=updates.get(
                    "inclusion_criteria",
                    list(current.inclusion_criteria),
                ),
                exclusion_criteria=updates.get(
                    "exclusion_criteria",
                    list(current.exclusion_criteria),
                ),
                notes=updates.get("notes", current.notes),
            )
            state.touch()
            store.save(state)
            return scope_payload(state)

        @self._app.get("/projects/{project_id}/analytic-goal")
        async def get_project_analytic_goal(project_id: str):
            """Get active analytic goal and the last frozen run-goal receipt."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return analytic_goal_payload(state)

        @self._app.put("/projects/{project_id}/analytic-goal")
        async def put_project_analytic_goal(project_id: str, body: AnalyticGoal):
            """Atomically replace the active analytic goal without rewriting run history."""
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            state.config.analytic_goal = body.model_copy(deep=True)
            state.touch()
            store.save(state)
            return analytic_goal_payload(state)

        @self._app.get("/projects/{project_id}/codebook/policy")
        async def get_codebook_policy(project_id: str):
            """Read effective policy and frozen active-codebook identity."""
            from qc_clean.core.codebook_policy import policy_read
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return policy_read(state)

        @self._app.put("/projects/{project_id}/codebook/policy")
        async def put_codebook_policy(project_id: str, body: CodebookPolicy):
            """Set strict policy without implicitly changing the codebook."""
            from qc_clean.core.codebook_policy import set_codebook_policy
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = set_codebook_policy(state, body)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/codebook/preset")
        async def post_codebook_preset(project_id: str, body: CodebookPresetRequest):
            """Apply a named policy preset to a new/empty project."""
            from qc_clean.core.codebook_policy import apply_codebook_preset
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = apply_codebook_preset(state, body.preset)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/codebook/seeds")
        async def post_codebook_seed(project_id: str, body: CodebookSeedRequest):
            """Activate one validated native codebook seed."""
            from qc_clean.core.codebook_policy import import_native_seed
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = import_native_seed(state, body)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/codebook/compose-native")
        async def post_compose_native_codebook(
            project_id: str, body: CodebookSeedCompositionRequest
        ):
            """Compose non-conflicting validated native/template seeds once."""
            from qc_clean.core.codebook_policy import compose_native_seeds
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = compose_native_seeds(state, body)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/codebook/seed-reviews")
        async def get_codebook_seed_reviews(project_id: str):
            """List persisted explicit seed-conflict reviews without mutation."""
            from qc_clean.core.codebook_policy import read_codebook_seed_merge_reviews
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return {
                "project_id": state.id,
                "items": read_codebook_seed_merge_reviews(state),
            }

        @self._app.post("/projects/{project_id}/codebook/seed-reviews")
        async def post_codebook_seed_review(
            project_id: str, body: CodebookSeedMergeReviewCreateRequest
        ):
            """Prepare one source-bound seed-conflict review without activation."""
            from qc_clean.core.codebook_policy import prepare_codebook_seed_merge_review
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = prepare_codebook_seed_merge_review(state, body)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post(
            "/projects/{project_id}/codebook/seed-reviews/{review_id}/items/{item_id}/decision"
        )
        async def post_codebook_seed_review_decision(
            project_id: str,
            review_id: str,
            item_id: str,
            body: CodebookSeedMergeResolutionRequest,
        ):
            """Persist one explicit resolution without activating the codebook."""
            from qc_clean.core.codebook_policy import resolve_codebook_seed_merge_item
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = resolve_codebook_seed_merge_item(state, review_id, item_id, body)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/codebook/seed-reviews/{review_id}/apply")
        async def post_apply_codebook_seed_review(project_id: str, review_id: str):
            """Atomically activate a fully resolved seed-conflict review."""
            from qc_clean.core.codebook_policy import apply_codebook_seed_merge_review
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = apply_codebook_seed_merge_review(state, review_id)
            except ValueError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.post("/projects/{project_id}/codebook/import-csv")
        async def post_import_csv_codebook(
            project_id: str, body: CodebookCsvImportRequest
        ):
            """Parse a strict CSV codebook and activate its native seed result."""
            from qc_clean.core.codebook_policy import csv_seed_request, import_native_seed
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = import_native_seed(state, csv_seed_request(body))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/codebook/proposals")
        async def get_codebook_proposals(project_id: str):
            """List inactive LLM code proposals alongside the active version."""
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            return {
                "project_id": state.id,
                "active_codebook_version": state.codebook.version,
                "stale_recode_required": state.stale_recode_required,
                "items": state.pending_codebook_proposals,
            }

        @self._app.post("/projects/{project_id}/codebook/proposals/{proposal_id}/decision")
        async def post_codebook_proposal_decision(
            project_id: str,
            proposal_id: str,
            body: CodebookProposalDecisionRequest,
        ):
            """Apply one explicit human decision to an inactive code proposal."""
            from qc_clean.core.codebook_policy import decide_codebook_proposal
            from qc_clean.core.persistence.project_store import ProjectStore

            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            try:
                result = decide_codebook_proposal(state, proposal_id, body)
            except ValueError as exc:
                status_code = 409 if "stale" in str(exc) else 422
                raise HTTPException(status_code=status_code, detail=str(exc)) from exc
            store.save(state)
            return result

        @self._app.get("/projects/{project_id}/claims")
        async def get_project_claims(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get claim-ledger summary and bounded claim rows for a project."""
            from qc_clean.core.claims import (
                summarize_claim_ledger,
                summarize_disconfirmation_coverage,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            max_rows = max(0, int(self.config.get("claim_ledger_api_max_rows", 100)))
            bounded_limit = min(max(0, limit), max_rows)
            bounded_offset = max(0, offset)
            rows = [
                {
                    "id": claim.id,
                    "kind": claim.claim_kind.value,
                    "source_stage": claim.source_stage,
                    "support_status": claim.support_status.value,
                    "adjudication_status": claim.adjudication_status.value,
                    "claim_text": claim.claim_text,
                    "scope": claim.scope.model_dump(mode="json"),
                    "origin_object_type": claim.origin_object_type,
                    "origin_object_id": claim.origin_object_id,
                    "supporting_anchors": len(claim.supporting_anchors),
                    "contrary_anchors": len(claim.contrary_anchors),
                    "supporting_anchor_details": format_claim_anchor_details(
                        claim.supporting_anchors
                    ),
                    "contrary_anchor_details": format_claim_anchor_details(
                        claim.contrary_anchors
                    ),
                }
                for claim in state.claims[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]
            return {
                "project": state.name,
                "claim_summary": summarize_claim_ledger(state),
                "disconfirmation_summary": summarize_disconfirmation_coverage(state),
                "returned": len(rows),
                "total_claims": len(state.claims),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "claims": rows,
            }

        @self._app.get("/projects/{project_id}/patterns")
        async def get_project_patterns(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get descriptive observed-pattern summary and bounded rows."""
            from qc_clean.core.patterns import (
                observed_pattern_row,
                summarize_observed_patterns,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            max_rows = max(0, int(self.config.get("observed_patterns_api_max_rows", 100)))
            bounded_limit = min(max(0, limit), max_rows)
            bounded_offset = max(0, offset)
            rows = [
                observed_pattern_row(pattern)
                for pattern in state.observed_patterns[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]
            return {
                "project": state.name,
                "pattern_summary": summarize_observed_patterns(state),
                "returned": len(rows),
                "total_patterns": len(state.observed_patterns),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "patterns": rows,
                "caveat": (
                    "Observed patterns are descriptive only; they are not "
                    "causal proof or abductive synthesis."
                ),
            }

        @self._app.get("/projects/{project_id}/abductive-explanations")
        async def get_project_abductive_explanations(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get provisional abductive candidate explanation rows."""
            from qc_clean.core.abductive import (
                abductive_candidate_row,
                summarize_abductive_candidates,
            )
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            max_rows = max(0, int(self.config.get("abductive_api_max_rows", 100)))
            bounded_limit = min(max(0, limit), max_rows)
            bounded_offset = max(0, offset)
            rows = [
                abductive_candidate_row(candidate)
                for candidate in state.abductive_explanations[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]
            return {
                "project": state.name,
                "candidate_summary": summarize_abductive_candidates(state),
                "returned": len(rows),
                "total_candidates": len(state.abductive_explanations),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "candidates": rows,
                "caveat": (
                    "Abductive candidate explanations are provisional hypotheses "
                    "only; they are not causal proof or process-tracing results."
                ),
            }

        @self._app.get("/projects/{project_id}/claim-relationships")
        async def get_project_claim_relationships(
            project_id: str,
            limit: int = 100,
            offset: int = 0,
        ):
            """Get first-class claim relationship rows."""
            from qc_clean.core.claims import summarize_claim_relationships
            from qc_clean.core.persistence.project_store import ProjectStore
            store = ProjectStore()
            try:
                state = store.load(project_id)
            except FileNotFoundError:
                raise HTTPException(status_code=404, detail=f"Project not found: {project_id}")
            max_rows = max(0, int(self.config.get("claim_relationship_api_max_rows", 100)))
            bounded_limit = min(max(0, limit), max_rows)
            bounded_offset = max(0, offset)
            claim_text_by_id = {claim.id: claim.claim_text for claim in state.claims}
            rows = [
                {
                    "id": relationship.id,
                    "source_stage": relationship.source_stage,
                    "relationship_type": relationship.relationship_type,
                    "source_claim_id": relationship.source_claim_id,
                    "target_claim_id": relationship.target_claim_id,
                    "source_claim_text": claim_text_by_id.get(
                        relationship.source_claim_id,
                        relationship.source_claim_id,
                    ),
                    "target_claim_text": claim_text_by_id.get(
                        relationship.target_claim_id,
                        relationship.target_claim_id,
                    ),
                    "rationale": relationship.rationale,
                }
                for relationship in state.claim_relationships[
                    bounded_offset : bounded_offset + bounded_limit
                ]
            ]
            return {
                "project": state.name,
                "claim_relationship_summary": summarize_claim_relationships(state),
                "returned": len(rows),
                "total_relationships": len(state.claim_relationships),
                "limit": bounded_limit,
                "offset": bounded_offset,
                "claim_relationships": rows,
                "caveat": (
                    "Claim relationships are deterministic analytic links over the "
                    "current claim ledger; they are not a full semantic stance graph."
                ),
            }

        self.endpoints = [
            {"method": "GET", "path": "/health", "description": "Health check"},
            {"method": "GET", "path": "/demo", "description": "Stable credential-free demo entry"},
            {"method": "GET", "path": "/demo/open-science", "description": "Open Science run-and-compare walkthrough"},
            {"method": "GET", "path": "/demo/open-science/status", "description": "Get Open Science demo status and observed usage"},
            {"method": "GET", "path": "/demo/open-science/walkthrough", "description": "Get the typed real-to-synthetic integrated demo path"},
            {"method": "POST", "path": "/demo/open-science/run", "description": "Run the prepared Open Science sample"},
            {"method": "GET", "path": "/demo/open-science/comparison", "description": "Compare completed model output with separate human coding"},
            {"method": "GET", "path": "/demo/open-science/evidence/{side}/{record_id}", "description": "Open exact human or system evidence"},
            {"method": "POST", "path": "/analyze", "description": "Start analysis"},
            {"method": "GET", "path": "/jobs/{job_id}", "description": "Get job status"},
            {"method": "GET", "path": "/projects/{project_id}", "description": "Get project status"},
            {"method": "GET", "path": "/projects/{project_id}/scope", "description": "Get corpus scope"},
            {"method": "PUT", "path": "/projects/{project_id}/scope", "description": "Update corpus scope"},
            {"method": "GET", "path": "/projects/{project_id}/analytic-goal", "description": "Get analytic goal"},
            {"method": "PUT", "path": "/projects/{project_id}/analytic-goal", "description": "Replace analytic goal"},
            {"method": "GET", "path": "/projects/{project_id}/claims", "description": "Get claim ledger"},
            {"method": "GET", "path": "/projects/{project_id}/claim-relationships", "description": "Get claim relationships"},
            {"method": "GET", "path": "/projects/{project_id}/patterns", "description": "Get observed patterns"},
            {"method": "GET", "path": "/projects/{project_id}/abductive-explanations", "description": "Get abductive candidate explanations"},
            {"method": "GET", "path": "/graph/{project_id}", "description": "Graph visualization UI"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/matrix", "description": "Direct code-by-document analysis matrix"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/evidence", "description": "Bounded source evidence for an analysis selection"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/themes/{code_id}", "description": "Identity-bound selected-theme profile"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/attention", "description": "Deterministic non-mutating review attention queue"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/sourced-writeup", "description": "Source-verified analytic write-up and Markdown"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/manuscript", "description": "Precomputed analysis manuscript for the Open Science comparator project"},
            {"method": "GET", "path": "/projects/{project_id}/analysis/human-comparison", "description": "Precomputed human-vs-system qualitative manuscript comparison"},
            {"method": "GET", "path": "/projects/{project_id}/graph/codes", "description": "Code graph data"},
            {"method": "GET", "path": "/projects/{project_id}/graph/entities", "description": "Entity graph data"},
            {"method": "GET", "path": "/projects/{project_id}/graph/claims", "description": "Claim graph data"},
            {"method": "GET", "path": "/review/{project_id}", "description": "Review UI page"},
            {"method": "GET", "path": "/projects/{project_id}/review/codes", "description": "Get codes for review UI"},
            {"method": "GET", "path": "/projects/{project_id}/review/claims", "description": "Get claims for review UI"},
            {"method": "GET", "path": "/projects/{project_id}/review/negative-cases", "description": "Get negative-case claims for review API"},
            {"method": "GET", "path": "/projects/{project_id}/review/relationships", "description": "Get relationships for review API"},
            {"method": "GET", "path": "/projects/{project_id}/review/abductive-candidates", "description": "Get abductive candidates for review API"},
            {"method": "GET", "path": "/projects/{project_id}/review", "description": "Get review summary"},
            {"method": "POST", "path": "/projects/{project_id}/review/decisions", "description": "Submit review decisions"},
            {"method": "POST", "path": "/projects/{project_id}/review/approve-all", "description": "Approve all codes"},
            {"method": "POST", "path": "/projects/{project_id}/review", "description": "Submit review (legacy)"},
            {"method": "POST", "path": "/projects/{project_id}/resume", "description": "Resume pipeline after review"},
        ]
    
    async def _process_project_pipeline(self, project_id: str, resume_from: str):
        """Run (or resume) the pipeline on a saved project as a background task."""
        try:
            from qc_clean.core.persistence.project_store import ProjectStore
            from qc_clean.core.pipeline.pipeline_factory import create_pipeline

            store = ProjectStore()
            state = store.load(project_id)

            async def save_callback(s):
                store.save(s)

            pipeline = create_pipeline(
                methodology=state.config.methodology.value,
                on_stage_complete=save_callback,
            )

            config = {"model_name": state.config.model_name}
            state = await pipeline.run(state, config, resume_from=resume_from)
            store.save(state)
            self._logger.info("Project pipeline completed for %s", project_id)

        except Exception as e:
            self._logger.error("Project pipeline failed for %s: %s", project_id, e)
            # Try to save failed state
            try:
                store = ProjectStore()
                state = store.load(project_id)
                from qc_clean.schemas.domain import PipelineStatus
                state.pipeline_status = PipelineStatus.FAILED
                store.save(state)
            except Exception as save_err:
                self._logger.error(
                    "Failed to save failed state for %s: %s", project_id, save_err
                )

    async def _process_workspace_pipeline(self, project_id: str, retry_plan=None) -> None:
        """Run a durable workspace project with persisted stage progress."""
        from qc_clean.core.persistence.project_store import ProjectStore
        from qc_clean.core.pipeline.pipeline_engine import (
            PipelineContext,
            load_pipeline_context,
        )
        from qc_clean.core.pipeline.pipeline_factory import create_pipeline
        from qc_clean.schemas.domain import PipelineStatus

        store = ProjectStore()
        try:
            state = store.load(project_id)

            async def save_callback(updated_state) -> None:
                store.save(updated_state)

            pipeline = create_pipeline(
                methodology=state.config.methodology.value,
                on_stage_started=save_callback,
                on_stage_complete=save_callback,
                enable_human_review=False,
                enable_abductive_synthesis=False,
            )
            checkpoint_dir = store.projects_dir / ".checkpoints"
            from qc_clean.core.workspace import (
                WORKSPACE_CORPUS_LLM_STAGES,
                WORKSPACE_CORPUS_LLM_MAX_OUTPUT_TOKENS,
                WORKSPACE_CORPUS_LLM_TIMEOUT_SECONDS,
                WORKSPACE_DOWNSTREAM_EVIDENCE_MAX_CHARS,
                WORKSPACE_LLM_TIMEOUT_SECONDS,
                WORKSPACE_NARROW_EVIDENCE_MAX_CONCURRENCY,
                WORKSPACE_PERSPECTIVE_MAX_CONCURRENCY,
                WORKSPACE_THEMATIC_DISCOVERY_MAX_CONCURRENCY,
                clear_resolved_workspace_run_warnings,
                workspace_thematic_discovery_settings,
            )

            discovery_strategy, discovery_max_chars = (
                workspace_thematic_discovery_settings(state)
            )
            resume_context = (
                load_pipeline_context(state, *retry_plan.required_context_fields)
                if retry_plan is not None
                else {}
            )
            # Declare the per-run ceiling from policy instead of inheriting
            # PipelineContext's default: on a publicly reachable instance the
            # cap that bounds one run must be the same number the operator set
            # and /workspace/limits publishes.
            from qc_clean.core.workspace_spend_controls import WorkspaceSpendPolicy

            run_budget = WorkspaceSpendPolicy.from_environment().max_budget_usd
            context = PipelineContext(
                model_name=state.config.model_name,
                model_justification=state.config.model_justification,
                max_budget=run_budget,
                trace_id=f"qualitative_coding/workspace/{state.id}",
                llm_timeout_seconds=WORKSPACE_LLM_TIMEOUT_SECONDS,
                llm_stage_timeout_seconds={
                    stage: WORKSPACE_CORPUS_LLM_TIMEOUT_SECONDS
                    for stage in WORKSPACE_CORPUS_LLM_STAGES
                },
                llm_stage_max_output_tokens={
                    stage: WORKSPACE_CORPUS_LLM_MAX_OUTPUT_TOKENS
                    for stage in WORKSPACE_CORPUS_LLM_STAGES
                },
                downstream_corpus_mode="grounded_evidence_digest",
                downstream_evidence_max_chars=(
                    WORKSPACE_DOWNSTREAM_EVIDENCE_MAX_CHARS
                ),
                perspective_max_concurrency=WORKSPACE_PERSPECTIVE_MAX_CONCURRENCY,
                exhaustive_coding=True,
                thematic_discovery_strategy=discovery_strategy,
                thematic_discovery_max_chars=discovery_max_chars,
                thematic_discovery_max_concurrency=(
                    WORKSPACE_THEMATIC_DISCOVERY_MAX_CONCURRENCY
                ),
                exhaustive_checkpoint_file=str(
                    checkpoint_dir / f"{state.id}.thematic_coverage.json"
                ),
                narrow_evidence_coding=True,
                narrow_evidence_max_concurrency=(
                    WORKSPACE_NARROW_EVIDENCE_MAX_CONCURRENCY
                ),
                narrow_evidence_checkpoint_file=str(
                    checkpoint_dir / f"{state.id}.narrow_evidence.json"
                ),
                **resume_context,
            )
            completed_state = await pipeline.run(
                    state,
                    context,
                    resume_from=(retry_plan.resume_from if retry_plan else None),
                )
            store.save(
                clear_resolved_workspace_run_warnings(completed_state)
            )
        except Exception as error:
            self._logger.exception("Workspace pipeline failed for %s", project_id)
            try:
                state = store.load(project_id)
                state.pipeline_status = PipelineStatus.FAILED
                state.data_warnings.append(f"Workspace analysis failed: {type(error).__name__}")
                store.save(state)
            except Exception:
                self._logger.exception("Could not persist workspace failure for %s", project_id)

    def _start_workspace_pipeline(self, project_id: str, retry_plan=None) -> None:
        """Start the long workspace run outside the request event loop."""
        thread = threading.Thread(
            target=lambda: asyncio.run(
                self._process_workspace_pipeline(project_id, retry_plan)
            ),
            name=f"qc-workspace-{project_id}",
            daemon=True,
        )
        thread.start()

    async def _process_open_science_demo(self, request):
        """Execute the bounded public-comparator run after the HTTP response."""
        try:
            from qc_clean.core.open_science_demo import run_open_science_demo

            await run_open_science_demo(request)
            self.open_science_demo_error = None
        except Exception as error:
            self.open_science_demo_error = str(error)
            self._logger.exception("Open Science demo failed")
        finally:
            self.open_science_demo_running = False

    async def _process_analysis(self, job_id: str, interviews: List[Dict[str, Any]], config: Dict[str, Any]):
        """Process qualitative coding analysis via the stage-based pipeline."""
        try:
            # Update job status
            self.active_jobs[job_id]["status"] = "processing"
            self.active_jobs[job_id]["started_at"] = datetime.now().isoformat()

            self._logger.info(f"Starting qualitative coding analysis for job {job_id} with {len(interviews)} interviews")

            import time
            start_time = time.time()

            # Run the pipeline
            from qc_clean.core.pipeline.pipeline_factory import create_pipeline
            from qc_clean.schemas.domain import AnalyticGoal, ProjectState

            methodology = config.get("methodology", "default")
            model_name = config.get(
                "model_name", "openrouter/deepseek/deepseek-v4-flash"
            )

            pipeline = create_pipeline(methodology=methodology)
            state = ProjectState(name=f"job_{job_id}")
            raw_goal = config.get("analytic_goal")
            if raw_goal is not None:
                state.config.analytic_goal = AnalyticGoal.model_validate(raw_goal)

            from qc_clean.core.pipeline.pipeline_engine import PipelineContext
            ctx = PipelineContext(
                interviews=interviews,
                model_name=model_name,
                trace_id=f"qualitative_coding/job/{job_id}",
            )

            state = await pipeline.run(state, ctx)

            # Build structured results from ProjectState (backward-compatible format)
            num_interviews = state.corpus.num_documents
            is_single_speaker = num_interviews == 1

            codes_identified = [
                {
                    "code": code.name,
                    "mention_count": code.mention_count,
                    "confidence": code.confidence,
                } for code in state.codebook.codes
            ]

            speakers_identified = []
            if state.perspective_analysis:
                speakers_identified = [
                    {
                        "name": p.name,
                        "role": p.role,
                        "perspective": p.perspective_summary,
                        "position_statements": list(p.position_statements),
                    } for p in state.perspective_analysis.participants
                ]

            key_relationships = [
                {
                    "entities": f"{ent_rel.entity_1_id} -> {ent_rel.entity_2_id}",
                    "type": ent_rel.relationship_type,
                    "strength": ent_rel.strength,
                } for ent_rel in state.entity_relationships
            ]

            recommendations = []
            key_themes = []
            if state.synthesis:
                recommendations = [
                    {
                        "title": rec.title,
                        "description": rec.description,
                        "priority": rec.priority,
                    } for rec in state.synthesis.recommendations
                ]
                key_themes = state.synthesis.key_findings

            processing_time = time.time() - start_time

            memos = [
                {
                    "type": m.memo_type,
                    "title": m.title,
                    "content": m.content,
                } for m in state.memos
            ]

            structured_results = {
                "analysis_summary": f"Analyzed {num_interviews} interview(s) using structured qualitative coding",
                "methodology": methodology,
                "total_interviews": num_interviews,
                "total_codes": len(state.codebook.codes),
                "single_speaker_mode": is_single_speaker,
                "codes_identified": codes_identified,
                "speakers_identified": speakers_identified,
                "key_relationships": key_relationships,
                "key_themes": key_themes,
                "recommendations": recommendations,
                "memos": memos,
                "processing_time_seconds": round(processing_time, 2),
                "model_used": model_name,
                "pipeline_phases": [
                    {"phase": pr.phase_name, "status": pr.status.value}
                    for pr in state.phase_results
                ],
            }

            if state.data_warnings:
                structured_results["data_warnings"] = state.data_warnings

            # Include GT-specific results when applicable
            if state.core_categories:
                structured_results["core_categories"] = [
                    {"name": cc.category_name, "definition": cc.definition}
                    for cc in state.core_categories
                ]
            if state.theoretical_model:
                structured_results["theoretical_model"] = {
                    "model_name": state.theoretical_model.model_name,
                    "theoretical_framework": state.theoretical_model.theoretical_framework,
                }

            # Update job with success
            self.active_jobs[job_id]["status"] = "completed"
            self.active_jobs[job_id]["results"] = structured_results
            self.active_jobs[job_id]["completed_at"] = datetime.now().isoformat()

            self._logger.info(f"Pipeline analysis completed successfully for job {job_id}")

        except Exception as e:
            # Update job with error
            self.active_jobs[job_id]["status"] = "failed"
            self.active_jobs[job_id]["error"] = str(e)
            self._logger.error(f"Analysis job {job_id} failed: {e}")
    
    def get_status(self) -> Dict[str, Any]:
        """Get server status"""
        return {
            "initialized": True,
            "running": self.is_running,
            "host": self.config.get('host', 'localhost'),
            "port": self.config.get('port', 8002),
            "background_processing": self.background_processing_enabled,
            "active_jobs": len(self.active_jobs),
            "endpoints_registered": len(self.endpoints)
        }
    
    def get_endpoints(self) -> List[Dict[str, Any]]:
        """Get list of registered endpoints"""
        return self.endpoints.copy()
    
    def cleanup(self) -> None:
        """Cleanup server resources"""
        self._logger.info("Cleaning up API server resources...")
        
        # Clear job tracking
        self.active_jobs.clear()
        
        # Clear endpoints
        self.endpoints.clear()
        
        self._app = None
        self._server = None
