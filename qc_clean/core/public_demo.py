"""Read-only, hash-bound public example support for the guest demo."""

from __future__ import annotations

import hashlib
import gzip
import hmac
import json
import logging
import os
import secrets
import shutil
import sqlite3
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, model_validator

from llm_client import ObservabilityContentPolicy, OpenRouterRoutePolicyV1
from qc_clean.core.analysis_projection import project_matrix
from qc_clean.core.analysis_manuscript import (
    AnalysisManuscriptPackage,
    AnalysisManuscriptRead,
    compile_manuscript_source_catalog,
    project_analysis_manuscript,
)
from qc_clean.core.goal_aware_evaluation import (
    CommonRenderedAnalysis,
    EvaluationReadout,
    GoalAwareEvaluationProtocol,
)
from qc_clean.core.manuscript_comparison import QualitativeManuscriptComparison
from qc_clean.core.sourced_writeup import project_sourced_writeup
from qc_clean.core.proposition_evidence_audit import (
    EvidenceAuditPackage,
    EvidenceAuditRead,
    project_evidence_audit,
)
from qc_clean.core.relationship_evidence_audit import (
    RelationshipAuditPackage,
    RelationshipEvidenceAuditPackageRead,
    project_relationship_evidence_audit,
)
from qc_clean.core.public_relationship_core import (
    PublicRelationshipCorePackage,
    project_public_relationship_core,
)
from qc_clean.core.public_entity_pathways import (
    PublicEntityPathwayPackage,
    PublicEntityPathwaysRead,
    project_public_entity_pathways,
)
from qc_clean.core.participant_typology import (
    ParticipantTypologyPackage,
    ParticipantTypologyRead,
    project_participant_typology,
)
from qc_clean.core.analytic_depth import (
    AnalyticDepthPackage,
    AnalyticDepthRead,
    project_analytic_depth,
)
from qc_clean.core.candidate_grounded_theory import (
    CandidateGroundedTheoryPackage,
    CandidateGroundedTheoryRead,
    project_candidate_grounded_theory,
)
from qc_clean.core.grounded_theory_development import (
    GroundedTheoryDevelopmentPackage,
    GroundedTheoryDevelopmentRead,
    GroundedTheoryTheoryModelRead,
    GroundedTheoryTheoryViewPackage,
    GroundedTheoryTheoryViewRead,
    project_grounded_theory_development,
    project_grounded_theory_theory_model,
    project_grounded_theory_theory_view,
)
from qc_clean.core.process_tracing_theory_test_return import (
    ProcessTracingTheoryTestReturnRead,
)
from qc_clean.core.theory_quality_audit import (
    TheoryQualityAuditPackage,
    TheoryQualityAuditRead,
    project_theory_quality_audit,
)
from qc_clean.core.case_profiles import (
    CaseProfileReferencePruneAudit,
    CaseProfilePackage,
    CaseProfilesRead,
    project_case_profiles,
)
from qc_clean.core.source_roles import SourceRoleProjectionAudit
from qc_clean.core.research_report import (
    ResearchReportPackage,
    ResearchReportRead,
    project_research_report,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import (
    AnalyticGoal,
    Corpus,
    CorpusScope,
    Document,
    Methodology,
    ProjectConfig,
    ProjectState,
)


_logger = logging.getLogger(__name__)


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


PUBLIC_DEMO_MODEL = "openrouter/deepseek/deepseek-v4-flash"


class PublicDemoPolicy(_StrictModel):
    """Server-owned limits for anonymous runs; never populated from browser input."""

    model_name: Literal[PUBLIC_DEMO_MODEL] = PUBLIC_DEMO_MODEL
    max_documents: int = Field(default=3, ge=1, le=3)
    max_source_characters: int = Field(default=30_000, ge=1, le=30_000)
    max_budget_usd: float = Field(default=0.50, gt=0, le=0.50)
    global_daily_budget_usd: float = Field(default=20.00, gt=0, le=20.00)
    max_runs_per_session: int = Field(default=2, ge=1, le=2)
    max_attempts_per_ip_window: int = Field(default=5, ge=1, le=10)
    ip_rate_window_minutes: int = Field(default=60, ge=15, le=1440)
    session_ttl_minutes: int = Field(default=120, ge=15, le=240)
    live_analysis_enabled: bool = False

    @model_validator(mode="after")
    def validate_budget_backstop(self) -> "PublicDemoPolicy":
        if self.global_daily_budget_usd < self.max_budget_usd:
            raise ValueError("Global daily budget must cover at least one bounded run")
        return self

    @classmethod
    def from_environment(cls) -> "PublicDemoPolicy":
        """Read bounded operator knobs; reject invalid or expanded public limits."""
        values = {
            "max_documents": int(os.getenv("QC_PUBLIC_MAX_DOCUMENTS", "3")),
            "max_source_characters": int(os.getenv("QC_PUBLIC_MAX_CHARS", "30000")),
            "max_budget_usd": float(os.getenv("QC_PUBLIC_RUN_CAP_USD", "0.50")),
            "global_daily_budget_usd": float(
                os.getenv("QC_PUBLIC_DAILY_CAP_USD", "20.00")
            ),
            "max_runs_per_session": int(os.getenv("QC_PUBLIC_MAX_RUNS", "2")),
            "max_attempts_per_ip_window": int(
                os.getenv("QC_PUBLIC_MAX_IP_ATTEMPTS", "5")
            ),
            "ip_rate_window_minutes": int(
                os.getenv("QC_PUBLIC_IP_WINDOW_MINUTES", "60")
            ),
            "session_ttl_minutes": int(os.getenv("QC_PUBLIC_SESSION_TTL_MINUTES", "120")),
            "live_analysis_enabled": os.getenv(
                "QC_PUBLIC_LIVE_ANALYSIS_ENABLED", "false"
            ),
        }
        return cls(**values)


class GuestSession(_StrictModel):
    session_id: str = Field(min_length=32, max_length=128)
    created_at: datetime
    expires_at: datetime
    run_count: int = Field(default=0, ge=0)


class GuestDocumentInput(_StrictModel):
    name: str = Field(min_length=1, max_length=160)
    content: str = Field(min_length=1)
    source_format: str | None = None
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    byte_count: int | None = Field(default=None, ge=1)
    character_count: int | None = Field(default=None, ge=1)
    page_count: int | None = Field(default=None, ge=1)
    warnings: list[str] = Field(default_factory=list)


class GuestCorpusScope(CorpusScope):
    """Strict public-input projection of the canonical corpus-scope contract."""

    model_config = ConfigDict(extra="forbid")


class GuestAnalysisCreateRequest(_StrictModel):
    documents: list[GuestDocumentInput] = Field(min_length=1, max_length=3)
    analytic_goal: AnalyticGoal
    corpus_scope: GuestCorpusScope

    @model_validator(mode="after")
    def validate_public_research_configuration(self) -> "GuestAnalysisCreateRequest":
        goal = self.analytic_goal
        scope = self.corpus_scope
        if "case_comparison" in goal.requested_outputs and len(self.documents) < 2:
            raise ValueError("Case comparison requires at least two documents")
        if len(goal.research_questions) > 5:
            raise ValueError("Guest analysis accepts at most five research questions")
        if any(len(item) > 500 for item in goal.research_questions):
            raise ValueError("Each research question must be at most 500 characters")
        if len(goal.non_claims) > 10 or any(len(item) > 500 for item in goal.non_claims):
            raise ValueError("Guest analysis accepts at most ten 500-character limits")
        if len(goal.interpretive_focus) > 1_000:
            raise ValueError("Interpretive focus must be at most 1,000 characters")
        if len(scope.inclusion_criteria) > 10 or len(scope.exclusion_criteria) > 10:
            raise ValueError("Corpus scope accepts at most ten inclusion and exclusion criteria")
        scope_strings = [
            scope.phenomenon,
            scope.population,
            scope.sampling_frame,
            scope.notes,
            *scope.inclusion_criteria,
            *scope.exclusion_criteria,
        ]
        if any(len(item) > 1_000 for item in scope_strings):
            raise ValueError("Each corpus-scope field must be at most 1,000 characters")
        return self


class GuestAnalysisRead(_StrictModel):
    project_id: str
    status: Literal["pending", "running", "failed", "completed"]
    document_count: int = Field(ge=1)
    total_characters: int = Field(ge=1)
    code_count: int = Field(ge=0)
    application_count: int = Field(ge=0)
    expires_at: datetime
    analytic_goal: AnalyticGoal
    corpus_scope: GuestCorpusScope


class GuestBudgetReservation(_StrictModel):
    project_id: str
    reserved_cents: int = Field(ge=1)
    utc_day: str


class GuestBudgetLedger:
    """Atomically reserve worst-case public spend without retaining source text."""

    def __init__(self, database_path: Path):
        self.database_path = database_path.resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS guest_budget_reservations (
                    project_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    utc_day TEXT NOT NULL,
                    reserved_cents INTEGER NOT NULL CHECK (reserved_cents > 0),
                    created_at TEXT NOT NULL
                )
                """
            )

    def reserve(self, project_id: str, session_id: str, policy: PublicDemoPolicy) -> GuestBudgetReservation:
        try:
            return self._reserve(project_id, session_id, policy)
        except PublicExampleError:
            raise
        except sqlite3.Error as error:
            # A cost-cap check that cannot verify the guest-budget ledger
            # (e.g. the ledger file is unreadable or corrupted) must refuse
            # the spend, not silently admit it. Turn an sqlite3.Error into
            # an explicit, loud rejection instead of letting it propagate as
            # an unhandled exception (which would still block the request,
            # but without a clear, logged, fail-closed signal).
            _logger.error(
                "guest budget ledger unavailable; refusing guest analysis "
                "(project_id=%s session_id=%s): %s",
                project_id,
                session_id,
                error,
            )
            raise PublicExampleError(
                "Guest analysis budget cannot be verified right now"
            ) from error

    def _reserve(self, project_id: str, session_id: str, policy: PublicDemoPolicy) -> GuestBudgetReservation:
        reserved_cents = _dollars_to_cents(policy.max_budget_usd)
        daily_cap_cents = _dollars_to_cents(policy.global_daily_budget_usd)
        utc_day = datetime.now(UTC).date().isoformat()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                """
                SELECT reserved_cents, utc_day
                FROM guest_budget_reservations
                WHERE project_id = ?
                """,
                (project_id,),
            ).fetchone()
            if existing is not None:
                return GuestBudgetReservation(
                    project_id=project_id,
                    reserved_cents=existing[0],
                    utc_day=existing[1],
                )
            session_runs = connection.execute(
                """
                SELECT COUNT(*)
                FROM guest_budget_reservations
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()[0]
            if session_runs >= policy.max_runs_per_session:
                raise PublicExampleError("Guest-session analysis limit reached")
            reserved_today = connection.execute(
                """
                SELECT COALESCE(SUM(reserved_cents), 0)
                FROM guest_budget_reservations
                WHERE utc_day = ?
                """,
                (utc_day,),
            ).fetchone()[0]
            if reserved_today + reserved_cents > daily_cap_cents:
                raise PublicExampleError("Public demo daily analysis limit reached")
            connection.execute(
                """
                INSERT INTO guest_budget_reservations (
                    project_id, session_id, utc_day, reserved_cents, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    project_id,
                    session_id,
                    utc_day,
                    reserved_cents,
                    datetime.now(UTC).isoformat(),
                ),
            )
        return GuestBudgetReservation(
            project_id=project_id,
            reserved_cents=reserved_cents,
            utc_day=utc_day,
        )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path, timeout=10)


class GuestRequestRateLimiter:
    """Persist bounded attempt counts without retaining raw client addresses."""

    def __init__(self, database_path: Path, secret: str):
        if len(secret) < 32:
            raise PublicExampleError("Public rate-limit secret is missing or too short")
        self.database_path = database_path.resolve()
        self.secret = secret.encode("utf-8")
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS guest_request_attempts (
                    client_hash TEXT NOT NULL,
                    attempted_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS guest_request_attempts_lookup
                ON guest_request_attempts (client_hash, attempted_at)
                """
            )

    def admit(
        self,
        client_identifier: str,
        policy: PublicDemoPolicy,
        *,
        now: datetime | None = None,
    ) -> None:
        instant = now or datetime.now(UTC)
        window_start = instant - timedelta(minutes=policy.ip_rate_window_minutes)
        client_hash = hmac.new(
            self.secret,
            client_identifier.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()
        with self._connect() as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                "DELETE FROM guest_request_attempts WHERE attempted_at < ?",
                (window_start.isoformat(),),
            )
            attempt_count = connection.execute(
                """
                SELECT COUNT(*) FROM guest_request_attempts
                WHERE client_hash = ? AND attempted_at >= ?
                """,
                (client_hash, window_start.isoformat()),
            ).fetchone()[0]
            if attempt_count >= policy.max_attempts_per_ip_window:
                raise PublicExampleError("Public demo request limit reached; try later")
            connection.execute(
                """
                INSERT INTO guest_request_attempts (client_hash, attempted_at)
                VALUES (?, ?)
                """,
                (client_hash, instant.isoformat()),
            )

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.database_path, timeout=10)


def _dollars_to_cents(value: float) -> int:
    cents = Decimal(str(value)) * 100
    if cents != cents.to_integral_value():
        raise PublicExampleError("Public budget limits must use whole cents")
    return int(cents)


async def run_guest_analysis(
    store: "GuestSessionStore",
    session_id: str,
    project_id: str,
    policy: PublicDemoPolicy,
) -> ProjectState:
    """Run one already-reserved guest project through the fixed public pipeline."""
    from qc_clean.core.pipeline.pipeline_engine import PipelineContext
    from qc_clean.core.pipeline.pipeline_factory import create_pipeline
    from qc_clean.schemas.domain import PipelineStatus

    project_store = store.project_store(session_id)
    state = project_store.load(project_id)

    async def save_callback(updated: ProjectState) -> None:
        project_store.save(updated)

    pipeline = create_pipeline(
        methodology=state.config.methodology.value,
        on_stage_complete=save_callback,
        enable_human_review=False,
        enable_abductive_synthesis=False,
    )
    checkpoint = (
        project_store.projects_dir
        / ".checkpoints"
        / f"{state.id}.thematic_coverage.json"
    )
    narrow_checkpoint = (
        project_store.projects_dir
        / ".checkpoints"
        / f"{state.id}.narrow_evidence.json"
    )
    context = PipelineContext(
        model_name=policy.model_name,
        reasoning_effort="none",
        trace_id=f"qualitative_coding/public-demo/{state.id}/{uuid4().hex}",
        exhaustive_coding=True,
        exhaustive_checkpoint_file=str(checkpoint),
        narrow_evidence_coding=True,
        narrow_evidence_checkpoint_file=str(narrow_checkpoint),
        disconfirmation_candidates_per_claim=2,
        llm_timeout_seconds=60,
        llm_max_retries=1,
        llm_max_output_tokens=4_000,
        require_native_json_schema=True,
        openrouter_route_policy=OpenRouterRoutePolicyV1(
            data_collection="deny",
            zero_data_retention=True,
            allow_provider_fallbacks=True,
        ),
        observability_content_policy=ObservabilityContentPolicy(
            mode="metadata_only"
        ),
        max_budget=policy.max_budget_usd,
        budget_reservation=0.01,
    )
    try:
        result = await pipeline.run(state, context)
    except Exception:
        state.pipeline_status = PipelineStatus.FAILED
        project_store.save(state)
        raise
    project_store.save(result)
    return result


class GuestSessionStore:
    """Small file-backed lifecycle store; raw documents live in per-session roots."""

    def __init__(self, root: Path, policy: PublicDemoPolicy):
        self.root, self.policy = root.resolve(), policy
        self.root.mkdir(parents=True, exist_ok=True)
        self.cleanup_expired()

    def get_or_create(self, session_id: str | None) -> GuestSession:
        self.cleanup_expired()
        if session_id:
            existing = self._load(session_id)
            if existing is not None:
                return existing
        now = datetime.now(UTC)
        session = GuestSession(
            session_id=secrets.token_urlsafe(32),
            created_at=now,
            expires_at=now + timedelta(minutes=self.policy.session_ttl_minutes),
        )
        self._save(session)
        return session

    def consume_run(self, session_id: str) -> GuestSession:
        session = self._require_live(session_id)
        if session.run_count >= self.policy.max_runs_per_session:
            raise PublicExampleError("Guest-session analysis limit reached")
        updated = session.model_copy(update={"run_count": session.run_count + 1})
        self._save(updated)
        return updated

    def cleanup_expired(self) -> int:
        now = datetime.now(UTC)
        removed = 0
        for meta in self.root.glob("*/session.json"):
            try:
                session = GuestSession.model_validate_json(meta.read_bytes())
            except ValueError:
                shutil.rmtree(meta.parent)
                removed += 1
                continue
            if session.session_id != meta.parent.name:
                shutil.rmtree(meta.parent)
                removed += 1
                continue
            if session.expires_at <= now:
                shutil.rmtree(meta.parent)
                removed += 1
        return removed

    def _require_live(self, session_id: str) -> GuestSession:
        session = self._load(session_id)
        if session is None:
            raise PublicExampleError("Guest session is unavailable or expired")
        if session.expires_at <= datetime.now(UTC):
            shutil.rmtree(self.root / session_id)
            raise PublicExampleError("Guest session is unavailable or expired")
        return session

    def _load(self, session_id: str) -> GuestSession | None:
        if not session_id or "/" in session_id or "\\" in session_id:
            return None
        path = self.root / session_id / "session.json"
        if not path.is_file():
            return None
        try:
            session = GuestSession.model_validate_json(path.read_bytes())
        except ValueError:
            return None
        return session if session.session_id == session_id else None

    def _save(self, session: GuestSession) -> None:
        directory = self.root / session.session_id
        directory.mkdir(mode=0o700, exist_ok=True)
        (directory / "session.json").write_text(
            session.model_dump_json(), encoding="utf-8"
        )

    def create_project(
        self,
        session_id: str,
        *,
        documents: list[Document],
        goal: AnalyticGoal,
        corpus_scope: CorpusScope,
    ) -> ProjectState:
        self._require_live(session_id)
        if not documents or len(documents) > self.policy.max_documents:
            raise PublicExampleError(
                "Guest analysis must contain the allowed number of documents"
            )
        if (
            sum(len(document.content) for document in documents)
            > self.policy.max_source_characters
        ):
            raise PublicExampleError("Guest analysis exceeds the public input limit")
        project = ProjectState(
            id=f"guest-{secrets.token_hex(12)}",
            name="Guest qualitative analysis",
            corpus=Corpus(documents=documents),
            corpus_scope=corpus_scope.model_copy(deep=True),
            config=ProjectConfig(
                methodology=(
                    Methodology.GROUNDED_THEORY
                    if goal.analytic_profile == "grounded_theory_inspired"
                    else Methodology.DEFAULT
                ),
                analytic_goal=goal,
                model_name=self.policy.model_name,
                extra={"public_demo": True, "coding_mode": "open"},
            ),
        )
        self.project_store(session_id).save(project)
        return project

    def create_analysis(
        self, session_id: str, request: GuestAnalysisCreateRequest
    ) -> GuestAnalysisRead:
        session = self._require_live(session_id)
        documents = [
            Document(
                id=f"document-{index}",
                name=document.name,
                content=document.content,
                metadata=document.model_dump(
                    exclude={"name", "content"}, exclude_none=True
                ),
            )
            for index, document in enumerate(request.documents, start=1)
        ]
        project = self.create_project(
            session_id,
            documents=documents,
            goal=request.analytic_goal.model_copy(deep=True),
            corpus_scope=request.corpus_scope.model_copy(deep=True),
        )
        return self._analysis_read(project, session)

    def read_analysis(self, session_id: str, project_id: str) -> GuestAnalysisRead:
        session = self._require_live(session_id)
        try:
            project = self.project_store(session_id).load(project_id)
        except FileNotFoundError as error:
            raise PublicExampleError("Guest analysis was not found in this session") from error
        return self._analysis_read(project, session)

    def project_store(self, session_id: str) -> ProjectStore:
        self._require_live(session_id)
        return ProjectStore(self.root / session_id / "projects")

    @staticmethod
    def _analysis_read(
        project: ProjectState, session: GuestSession
    ) -> GuestAnalysisRead:
        goal = (
            project.last_run_analytic_goal.goal
            if project.last_run_analytic_goal is not None
            else project.config.analytic_goal
        )
        if goal is None or project.corpus_scope is None:
            raise PublicExampleError(
                "Guest analysis is missing its run-governing research configuration"
            )
        return GuestAnalysisRead(
            project_id=project.id,
            status=project.pipeline_status.value,
            document_count=len(project.corpus.documents),
            total_characters=sum(
                len(document.content) for document in project.corpus.documents
            ),
            code_count=len(project.codebook.codes),
            application_count=len(project.code_applications),
            expires_at=session.expires_at,
            analytic_goal=goal,
            corpus_scope=GuestCorpusScope.model_validate(
                project.corpus_scope.model_dump(mode="json")
            ),
        )


class PublicExampleManifest(_StrictModel):
    schema_version: Literal[3, 4, 5, 6, 7, 8] = 3
    example_id: Literal["open-science-goal-aware"] = "open-science-goal-aware"
    title: str = Field(min_length=1)
    source_basis: Literal["public_open_science_interviews"]
    state_path: Literal["project_state.json", "project_state.json.gz"] = (
        "project_state.json.gz"
    )
    state_encoding: Literal["identity", "gzip"] = "gzip"
    state_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_url: Literal["https://zenodo.org/records/17630137"] = (
        "https://zenodo.org/records/17630137"
    )
    version_doi: Literal["10.5281/zenodo.17630137"] = "10.5281/zenodo.17630137"
    dataset_creator: Literal["Elen Le Foll"] = "Elen Le Foll"
    dataset_license: Literal["CC BY-SA 4.0"] = "CC BY-SA 4.0"
    derivative_license: Literal["CC BY-SA 4.0"] = "CC BY-SA 4.0"
    license_url: Literal[
        "https://creativecommons.org/licenses/by-sa/4.0/"
    ] = "https://creativecommons.org/licenses/by-sa/4.0/"
    claim_boundary: list[str] = Field(min_length=1)
    comparison_path: Literal["public_comparison.json"] | None = None
    comparison_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    evidence_audit_path: Literal["evidence_audit.json"] | None = None
    evidence_audit_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    case_profiles_path: Literal["case_profiles.json"] | None = None
    case_profiles_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    research_report_path: Literal["research_report.json"] | None = None
    research_report_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    relationship_evidence_audit_path: Literal[
        "relationship_evidence_audit.json"
    ] | None = None
    relationship_evidence_audit_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    relationship_core_path: Literal["relationship_core.json"] | None = None
    relationship_core_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    analysis_manuscript_path: Literal["analysis_manuscript.json"] | None = None
    analysis_manuscript_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    qualitative_comparison_path: Literal[
        "qualitative_manuscript_comparison.json"
    ] | None = None
    qualitative_comparison_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    source_role_audit_path: Literal["source_role_audit.json"] | None = None
    source_role_audit_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    entity_pathways_path: Literal["entity_pathways.json"] | None = None
    entity_pathways_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    participant_typology_path: Literal["participant_typology.json"] | None = None
    participant_typology_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    analytic_depth_path: Literal["analytic_depth.json"] | None = None
    analytic_depth_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    candidate_grounded_theory_path: Literal["candidate_grounded_theory.json"] | None = None
    candidate_grounded_theory_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    theory_quality_audit_path: Literal["theory_quality_audit.json"] | None = None
    theory_quality_audit_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    grounded_theory_development_path: Literal[
        "grounded_theory_development.json"
    ] | None = None
    grounded_theory_development_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    grounded_theory_full_corpus_path: Literal[
        "grounded_theory_full_corpus.json"
    ] | None = None
    grounded_theory_full_corpus_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )
    p5_theory_test_return_path: Literal[
        "p5_theory_test_return_v1.json"
    ] | None = None
    p5_theory_test_return_sha256: str | None = Field(
        default=None, pattern=r"^[0-9a-f]{64}$"
    )

    @model_validator(mode="after")
    def validate_state_encoding(self) -> "PublicExampleManifest":
        expected = "gzip" if self.state_path.endswith(".gz") else "identity"
        if self.state_encoding != expected:
            raise ValueError("Public example state path and encoding disagree")
        if (self.comparison_path is None) != (self.comparison_sha256 is None):
            raise ValueError(
                "Public example comparison path and hash must be supplied together"
            )
        if (self.evidence_audit_path is None) != (self.evidence_audit_sha256 is None):
            raise ValueError(
                "Public example evidence-audit path and hash must be supplied together"
            )
        if (self.case_profiles_path is None) != (self.case_profiles_sha256 is None):
            raise ValueError(
                "Public example case-profile path and hash must be supplied together"
            )
        if (self.research_report_path is None) != (self.research_report_sha256 is None):
            raise ValueError(
                "Public example research-report path and hash must be supplied together"
            )
        if (self.relationship_evidence_audit_path is None) != (
            self.relationship_evidence_audit_sha256 is None
        ):
            raise ValueError(
                "Public example relationship-audit path and hash must be supplied together"
            )
        if (self.relationship_core_path is None) != (
            self.relationship_core_sha256 is None
        ):
            raise ValueError(
                "Public example relationship-core path and hash must be supplied together"
            )
        if (self.analysis_manuscript_path is None) != (
            self.analysis_manuscript_sha256 is None
        ):
            raise ValueError(
                "Public example manuscript path and hash must be supplied together"
            )
        if (self.qualitative_comparison_path is None) != (
            self.qualitative_comparison_sha256 is None
        ):
            raise ValueError(
                "Public qualitative comparison path and hash must be supplied together"
            )
        if (
            self.qualitative_comparison_path is not None
            and self.schema_version != 8
        ):
            raise ValueError(
                "Public qualitative comparison requires manifest schema version 8"
            )
        if (self.source_role_audit_path is None) != (self.source_role_audit_sha256 is None):
            raise ValueError(
                "Public example source-role audit path and hash must be supplied together"
            )
        if (self.entity_pathways_path is None) != (
            self.entity_pathways_sha256 is None
        ):
            raise ValueError(
                "Public example entity-pathways path and hash must be supplied together"
            )
        if (self.participant_typology_path is None) != (
            self.participant_typology_sha256 is None
        ):
            raise ValueError(
                "Public participant-typology path and hash must be supplied together"
            )
        if (self.analytic_depth_path is None) != (
            self.analytic_depth_sha256 is None
        ):
            raise ValueError(
                "Public analytic-depth path and hash must be supplied together"
            )
        if (self.candidate_grounded_theory_path is None) != (
            self.candidate_grounded_theory_sha256 is None
        ):
            raise ValueError(
                "Public candidate-theory path and hash must be supplied together"
            )
        if (self.theory_quality_audit_path is None) != (
            self.theory_quality_audit_sha256 is None
        ):
            raise ValueError(
                "Public theory-quality-audit path and hash must be supplied together"
            )
        if (
            self.theory_quality_audit_path is not None
            and self.candidate_grounded_theory_path is None
        ):
            raise ValueError("Public theory-quality audit requires the candidate theory")
        if (self.grounded_theory_development_path is None) != (
            self.grounded_theory_development_sha256 is None
        ):
            raise ValueError(
                "Public grounded-theory development path and hash must be supplied together"
            )
        if (self.grounded_theory_full_corpus_path is None) != (
            self.grounded_theory_full_corpus_sha256 is None
        ):
            raise ValueError(
                "Public full-corpus grounded-theory path and hash must be supplied together"
            )
        if (self.p5_theory_test_return_path is None) != (
            self.p5_theory_test_return_sha256 is None
        ):
            raise ValueError(
                "Public P5 theory-test return path and hash must be supplied together"
            )
        if (
            self.p5_theory_test_return_path is not None
            and self.grounded_theory_full_corpus_path is None
        ):
            raise ValueError(
                "Public P5 theory-test return requires the full-corpus grounded theory"
            )
        if self.schema_version == 4 and self.evidence_audit_path is None:
            raise ValueError("Public example manifest v4 requires an evidence audit")
        if self.schema_version == 5 and (
            self.evidence_audit_path is None
            or self.case_profiles_path is None
            or self.research_report_path is None
        ):
            raise ValueError(
                "Public example manifest v5 requires evidence audit, case profiles, and research report"
            )
        if self.schema_version == 6 and (
            self.evidence_audit_path is None
            or self.case_profiles_path is None
            or self.research_report_path is None
            or self.relationship_core_path is None
        ):
            raise ValueError(
                "Public example manifest v6 requires evidence audit, case profiles, "
                "research report, and relationship core"
            )
        if self.schema_version == 7 and (
            self.evidence_audit_path is None
            or self.case_profiles_path is None
            or self.research_report_path is None
            or self.relationship_core_path is None
            or self.analysis_manuscript_path is None
        ):
            raise ValueError(
                "Public example manifest v7 requires evidence audit, case profiles, "
                "research report, relationship core, and analysis manuscript"
            )
        if self.schema_version == 8 and (
            self.evidence_audit_path is None
            or self.case_profiles_path is None
            or self.research_report_path is None
            or self.relationship_core_path is None
            or self.analysis_manuscript_path is None
            or self.qualitative_comparison_path is None
        ):
            raise ValueError(
                "Public example manifest v8 requires all v7 analysis artifacts "
                "and the qualitative manuscript comparison"
            )
        return self


class PublicSourceRoleAuditPackage(_StrictModel):
    schema_version: Literal[1] = 1
    source_role_projection: SourceRoleProjectionAudit
    case_profile_reference_pruning: CaseProfileReferencePruneAudit


class PublicCodeNode(_StrictModel):
    code_id: str
    name: str
    description: str
    parent_id: str | None
    level: int
    application_count: int = Field(ge=0)


class PublicGraphEdge(_StrictModel):
    edge_id: str
    source_id: str
    target_id: str
    relationship_type: str
    relationship_label: str = ""
    analytic_role: str | None = None
    research_question_indices: list[int] = Field(default_factory=list)
    selection_reason: str = ""
    strength: float | None = None
    explanation: str = ""
    evidence_excerpts: list[str] = Field(default_factory=list)
    source_evidence_count: int = Field(default=0, ge=0)
    source_document_count: int = Field(default=0, ge=0)
    conditions: list[str] = Field(default_factory=list)
    consequences: list[str] = Field(default_factory=list)
    evidence_application_ids: list[str] = Field(default_factory=list)


class PublicEntityNode(_StrictModel):
    entity_id: str
    name: str
    entity_type: str
    description: str


class PublicClaimNode(_StrictModel):
    claim_id: str
    text: str
    kind: str
    source_stage: str


class PublicLegacyRelationshipReference(_StrictModel):
    relationship_id: str
    source_code_name: str
    target_code_name: str
    relationship_type: str


class PublicPatternRead(_StrictModel):
    pattern_id: str
    pattern_kind: str
    summary: str
    count: int = Field(ge=0)
    total: int = Field(ge=0)
    strength: float | None
    code_ids: list[str]


class PublicNegativeCaseRead(_StrictModel):
    claim_id: str
    text: str
    code_ids: list[str]
    document_ids: list[str]
    supporting_excerpts: list[str]
    target_claims: list[PublicClaimNode]
    passage_count: int = Field(ge=0)
    document_count: int = Field(ge=0)


class PublicAnalysisFeaturesRead(_StrictModel):
    schema_version: Literal[3] = 3
    project_name: str
    code_nodes: list[PublicCodeNode]
    hierarchy_edges: list[PublicGraphEdge]
    code_relationships: list[PublicGraphEdge]
    legacy_relationship_references: list[PublicLegacyRelationshipReference] = Field(
        default_factory=list
    )
    entity_nodes: list[PublicEntityNode]
    entity_relationships: list[PublicGraphEdge]
    claim_nodes: list[PublicClaimNode]
    claim_relationships: list[PublicGraphEdge]
    patterns: list[PublicPatternRead]
    negative_cases: list[PublicNegativeCaseRead]
    total_claims: int = Field(ge=0)


class PublicComparisonDimension(_StrictModel):
    dimension: str
    terra_result: Literal["super_analysis", "researcher_analysis", "mixed", "tie"]
    gemini_result: Literal["super_analysis", "researcher_analysis", "mixed", "tie"]


class PublicComparisonJudge(_StrictModel):
    judge_name: str
    controls_passed: list[str]
    presentations: int = Field(ge=1)
    overall_result: Literal["super_analysis", "researcher_analysis", "mixed", "tie"]


class PublicOpenScienceComparisonRead(_StrictModel):
    schema_version: Literal[1] = 1
    analytic_goal_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    research_questions: list[str] = Field(min_length=1)
    super_analysis: CommonRenderedAnalysis
    researcher_analysis: CommonRenderedAnalysis
    judges: list[PublicComparisonJudge] = Field(min_length=1)
    dimensions: list[PublicComparisonDimension] = Field(min_length=1)
    method: list[str] = Field(min_length=1)


class PublicExampleRead(_StrictModel):
    example_id: str
    title: str
    document_count: int = Field(ge=1)
    code_count: int = Field(ge=1)
    coding_decision_count: int = Field(ge=1)
    application_count: int = Field(ge=1)
    claim_boundary: list[str]
    comparison_available: bool
    case_profiles_available: bool
    report_available: bool
    relationship_audit_available: bool = False
    manuscript_available: bool = False
    candidate_theory_available: bool = False
    grounded_theory_report_available: bool = False
    report_coverage: Literal["partial", "complete"] | None = None


class PublicExampleError(ValueError):
    pass


def load_public_example(root: Path) -> tuple[PublicExampleManifest, ProjectState]:
    root = root.resolve()
    manifest_path = root / "public_example.json"
    if not manifest_path.is_file():
        raise PublicExampleError("Public Open Science example is not installed")
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except ValueError as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    state_path = (root / manifest.state_path).resolve()
    if not state_path.is_relative_to(root) or not state_path.is_file():
        raise PublicExampleError("Public example state is missing or escapes its package")
    encoded_state = state_path.read_bytes()
    if manifest.state_encoding == "gzip":
        try:
            state_bytes = gzip.decompress(encoded_state)
        except (OSError, EOFError) as error:
            raise PublicExampleError("Public example state gzip is invalid") from error
    else:
        state_bytes = encoded_state
    digest = hashlib.sha256(state_bytes).hexdigest()
    if digest != manifest.state_sha256:
        raise PublicExampleError("Public example state hash mismatch")
    try:
        state = ProjectState.model_validate_json(state_bytes)
    except ValueError as error:
        raise PublicExampleError(f"Public example state is invalid: {error}") from error
    return manifest, state


def public_example_read(root: Path) -> PublicExampleRead:
    manifest, state = load_public_example(root)
    narrow_report = state.config.extra.get("narrow_evidence_run", {})
    source_role_projection = state.config.extra.get("source_role_projection", {})
    coding_decision_count = int(source_role_projection.get(
        "retained_application_count",
        narrow_report.get("positive_target_count", len(state.code_applications)),
    ))
    if (
        "positive_target_count" in narrow_report
        and coding_decision_count != len(state.code_applications)
    ):
        raise PublicExampleError(
            "Public example must retain one full-context application per "
            "frozen coding decision"
        )
    report = (
        load_public_research_report(root, state)
        if manifest.research_report_path is not None
        else None
    )
    return PublicExampleRead(
        example_id=manifest.example_id,
        title=manifest.title,
        document_count=len(state.corpus.documents),
        code_count=len([code for code in state.codebook.codes if not code.deprecated]),
        coding_decision_count=coding_decision_count,
        application_count=len(state.code_applications),
        claim_boundary=manifest.claim_boundary,
        comparison_available=(
            manifest.qualitative_comparison_path is not None
            or manifest.comparison_path is not None
        ),
        case_profiles_available=manifest.case_profiles_path is not None,
        report_available=manifest.research_report_path is not None,
        relationship_audit_available=(
            manifest.relationship_core_path is not None
            or manifest.relationship_evidence_audit_path is not None
        ),
        manuscript_available=manifest.analysis_manuscript_path is not None,
        candidate_theory_available=(
            manifest.candidate_grounded_theory_path is not None
        ),
        grounded_theory_report_available=(
            manifest.grounded_theory_full_corpus_path is not None
        ),
        report_coverage=report.coverage if report is not None else None,
    )


def project_public_analysis_features(
    state: ProjectState,
    relationship_audit: RelationshipEvidenceAuditPackageRead | None = None,
    entity_pathways: PublicEntityPathwaysRead | None = None,
) -> PublicAnalysisFeaturesRead:
    """Project the advanced public analysis without exposing the complete project state."""
    application_counts: dict[str, int] = {}
    for application in state.code_applications:
        application_counts[application.code_id] = (
            application_counts.get(application.code_id, 0) + 1
        )
    code_nodes = [
        PublicCodeNode(
            code_id=code.id,
            name=code.name,
            description=code.description,
            parent_id=code.parent_id,
            level=code.level,
            application_count=application_counts.get(code.id, 0),
        )
        for code in state.codebook.codes
        if not code.deprecated
    ]
    active_code_ids = {code.code_id for code in code_nodes}
    applications_by_id = {
        application.id: application for application in state.code_applications
    }
    hierarchy_edges = [
        PublicGraphEdge(
            edge_id=f"hierarchy:{code.parent_id}:{code.code_id}",
            source_id=code.parent_id,
            target_id=code.code_id,
            relationship_type="contains",
        )
        for code in code_nodes
        if code.parent_id in active_code_ids
    ]
    if relationship_audit is not None:
        code_relationships = [
            PublicGraphEdge(
                edge_id=relationship.relationship_id,
                source_id=relationship.source_code_id,
                target_id=relationship.target_code_id,
                relationship_type=relationship.relationship_type,
                relationship_label=relationship.relationship_label,
                analytic_role=relationship.analytic_role,
                research_question_indices=relationship.research_question_indices,
                selection_reason=relationship.selection_reason,
                explanation=" ".join(relationship.evidence_summaries[:2]),
                evidence_excerpts=list(relationship.evidence_summaries),
                source_evidence_count=relationship.supporting_passage_count,
                source_document_count=relationship.supporting_document_count,
                conditions=list(relationship.conditions),
                consequences=list(relationship.consequences),
            )
            for relationship in relationship_audit.relationships
            if relationship.source_code_id in active_code_ids
            and relationship.target_code_id in active_code_ids
        ]
        active_code_names = {code.code_id: code.name for code in code_nodes}
        legacy_relationship_references = [
            PublicLegacyRelationshipReference(
                relationship_id=relationship.id,
                source_code_name=active_code_names[relationship.source_code_id],
                target_code_name=active_code_names[relationship.target_code_id],
                relationship_type=relationship.relationship_type,
            )
            for relationship in state.code_relationships
            if relationship.source_code_id in active_code_ids
            and relationship.target_code_id in active_code_ids
        ]
    else:
        code_relationships = [
            PublicGraphEdge(
                edge_id=relationship.id,
                source_id=relationship.source_code_id,
                target_id=relationship.target_code_id,
                relationship_type=relationship.relationship_type,
                relationship_label=relationship.relationship_type.replace("_", " "),
                strength=relationship.strength,
                explanation=" ".join(relationship.evidence[:2]),
                evidence_excerpts=list(relationship.evidence),
                source_evidence_count=len(relationship.evidence_application_ids),
                source_document_count=len(
                    {
                        applications_by_id[application_id].doc_id
                        for application_id in relationship.evidence_application_ids
                        if application_id in applications_by_id
                    }
                ),
                conditions=list(relationship.conditions),
                consequences=list(relationship.consequences),
            )
            for relationship in state.code_relationships
            if relationship.source_code_id in active_code_ids
            and relationship.target_code_id in active_code_ids
        ]
        legacy_relationship_references = []
    if entity_pathways is not None:
        entity_nodes = [
            PublicEntityNode(
                entity_id=entity.entity_id,
                name=entity.name,
                entity_type=entity.entity_type,
                description=entity.description,
            )
            for entity in entity_pathways.nodes
        ]
        entity_relationships = [
            PublicGraphEdge(
                edge_id=pathway.pathway_id,
                source_id=pathway.source_id,
                target_id=pathway.target_id,
                relationship_type=pathway.relationship_type,
                relationship_label=pathway.relationship_type.replace("_", " "),
                explanation=pathway.proposition,
                evidence_excerpts=[
                    f"{item.document_name}"
                    + (f" · {item.speaker}" if item.speaker else "")
                    + f": {item.quote_text}"
                    for item in pathway.evidence
                ],
                source_evidence_count=len(pathway.evidence),
                source_document_count=pathway.document_count,
                evidence_application_ids=[
                    item.application_id for item in pathway.evidence
                ],
            )
            for pathway in entity_pathways.pathways
        ]
    else:
        entity_nodes = [
            PublicEntityNode(
                entity_id=entity.id,
                name=entity.name,
                entity_type=entity.entity_type,
                description=entity.description,
            )
            for entity in state.entities
        ]
        entity_ids = {entity.entity_id for entity in entity_nodes}
        entity_relationships = [
            PublicGraphEdge(
                edge_id=relationship.id,
                source_id=relationship.entity_1_id,
                target_id=relationship.entity_2_id,
                relationship_type=relationship.relationship_type,
                strength=relationship.strength,
                explanation=" ".join(relationship.supporting_evidence[:2]),
                evidence_excerpts=list(relationship.supporting_evidence),
            )
            for relationship in state.entity_relationships
            if relationship.entity_1_id in entity_ids
            and relationship.entity_2_id in entity_ids
        ]
    related_claim_ids = {
        claim_id
        for relationship in state.claim_relationships
        for claim_id in (relationship.source_claim_id, relationship.target_claim_id)
    }
    claim_nodes = [
        PublicClaimNode(
            claim_id=claim.id,
            text=claim.claim_text,
            kind=claim.claim_kind.value,
            source_stage=claim.source_stage,
        )
        for claim in state.claims
        if claim.id in related_claim_ids
    ]
    available_claim_ids = {claim.claim_id for claim in claim_nodes}
    claim_relationships = [
        PublicGraphEdge(
            edge_id=relationship.id,
            source_id=relationship.source_claim_id,
            target_id=relationship.target_claim_id,
            relationship_type=relationship.relationship_type,
            explanation=relationship.rationale,
        )
        for relationship in state.claim_relationships
        if relationship.source_claim_id in available_claim_ids
        and relationship.target_claim_id in available_claim_ids
    ]
    patterns = [
        PublicPatternRead(
            pattern_id=pattern.id,
            pattern_kind=pattern.pattern_kind.value,
            summary=pattern.summary,
            count=pattern.count,
            total=pattern.total,
            strength=pattern.strength,
            code_ids=list(pattern.code_ids),
        )
        for pattern in state.observed_patterns
    ]
    all_claims_by_id = {claim.id: claim for claim in state.claims}
    negative_cases = [
        PublicNegativeCaseRead(
            claim_id=claim.id,
            text=claim.claim_text,
            code_ids=list(claim.scope.code_ids),
            document_ids=list(claim.scope.doc_ids),
            supporting_excerpts=[
                anchor.quote_text
                for anchor in [*claim.contrary_anchors, *claim.supporting_anchors]
                if anchor.quote_text
            ],
            target_claims=[
                PublicClaimNode(
                    claim_id=target.id,
                    text=target.claim_text,
                    kind=target.claim_kind.value,
                    source_stage=target.source_stage,
                )
                for claim_id in claim.scope.claim_ids
                if (target := all_claims_by_id.get(claim_id)) is not None
            ],
            passage_count=len(
                [
                    anchor
                    for anchor in [*claim.contrary_anchors, *claim.supporting_anchors]
                    if anchor.quote_text
                ]
            ),
            document_count=len(
                {
                    anchor.doc_id
                    for anchor in [*claim.contrary_anchors, *claim.supporting_anchors]
                    if anchor.quote_text
                }
            ),
        )
        for claim in state.claims
        if claim.claim_kind.value == "negative_case"
    ]
    return PublicAnalysisFeaturesRead(
        project_name=state.name,
        code_nodes=code_nodes,
        hierarchy_edges=hierarchy_edges,
        code_relationships=code_relationships,
        legacy_relationship_references=legacy_relationship_references,
        entity_nodes=entity_nodes,
        entity_relationships=entity_relationships,
        claim_nodes=claim_nodes,
        claim_relationships=claim_relationships,
        patterns=patterns,
        negative_cases=negative_cases,
        total_claims=len(state.claims),
    )


def load_public_comparison(
    root: Path, state: ProjectState | None = None
) -> PublicOpenScienceComparisonRead:
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.comparison_path or not manifest.comparison_sha256:
        raise PublicExampleError("Public comparison is not installed")
    comparison_path = (root / manifest.comparison_path).resolve()
    if not comparison_path.is_relative_to(root) or not comparison_path.is_file():
        raise PublicExampleError("Public comparison is missing or escapes its package")
    payload = comparison_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.comparison_sha256:
        raise PublicExampleError("Public comparison hash mismatch")
    try:
        comparison = PublicOpenScienceComparisonRead.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(f"Public comparison is invalid: {error}") from error
    resolved_state = state or load_public_example(root)[1]
    goal = resolved_state.last_run_analytic_goal
    if goal is None or comparison.analytic_goal_sha256 != goal.goal_sha256:
        raise PublicExampleError("Public comparison analytic goal does not match the example")
    return comparison


def load_public_qualitative_comparison(
    root: Path, state: ProjectState | None = None
) -> QualitativeManuscriptComparison:
    """Load and validate the scope-matched manuscript comparison."""
    root = root.resolve()
    manifest = PublicExampleManifest.model_validate_json(
        (root / "public_example.json").read_bytes()
    )
    if (
        not manifest.qualitative_comparison_path
        or not manifest.qualitative_comparison_sha256
    ):
        raise PublicExampleError("Public qualitative comparison is not installed")
    path = (root / manifest.qualitative_comparison_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError(
            "Public qualitative comparison is missing or escapes its package"
        )
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.qualitative_comparison_sha256:
        raise PublicExampleError("Public qualitative comparison hash mismatch")
    try:
        comparison = QualitativeManuscriptComparison.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(
            f"Public qualitative comparison is invalid: {error}"
        ) from error
    resolved_state = state or load_public_example(root)[1]
    goal = resolved_state.last_run_analytic_goal
    if goal is None or comparison.research_questions != goal.goal.research_questions:
        raise PublicExampleError(
            "Public qualitative comparison questions do not match the example"
        )
    if comparison.system_manuscript_sha256 != manifest.analysis_manuscript_sha256:
        raise PublicExampleError(
            "Public qualitative comparison manuscript custody does not match"
        )
    return comparison


def load_public_case_profiles(
    root: Path, state: ProjectState | None = None
) -> CaseProfilesRead:
    """Load, hash-check, validate, and source-resolve public case profiles."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.case_profiles_path or not manifest.case_profiles_sha256:
        raise PublicExampleError("Public case profiles are not installed")
    profile_path = (root / manifest.case_profiles_path).resolve()
    if not profile_path.is_relative_to(root) or not profile_path.is_file():
        raise PublicExampleError("Public case profiles are missing or escape the package")
    payload = profile_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.case_profiles_sha256:
        raise PublicExampleError("Public case-profile hash mismatch")
    try:
        package = CaseProfilePackage.model_validate_json(payload)
        return project_case_profiles(package, state or load_public_example(root)[1])
    except ValueError as error:
        raise PublicExampleError(f"Public case profiles are invalid: {error}") from error


def load_public_entity_pathways(
    root: Path, state: ProjectState | None = None
) -> PublicEntityPathwaysRead:
    """Load the compact entity graph and resolve its exact source evidence."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.entity_pathways_path or not manifest.entity_pathways_sha256:
        raise PublicExampleError("Public entity pathways are not installed")
    path = (root / manifest.entity_pathways_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError("Public entity pathways are missing or escape the package")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.entity_pathways_sha256:
        raise PublicExampleError("Public entity pathways hash mismatch")
    try:
        package = PublicEntityPathwayPackage.model_validate_json(payload)
        if not manifest.case_profiles_sha256:
            raise ValueError("Entity pathways require case-profile custody")
        return project_public_entity_pathways(
            state or load_public_example(root)[1],
            package,
            source_state_sha256=manifest.state_sha256,
            case_profiles_sha256=manifest.case_profiles_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public entity pathways source custody failed: {error}"
        ) from error


def load_public_participant_typology(
    root: Path, state: ProjectState | None = None
) -> ParticipantTypologyRead:
    """Load and source-resolve participant types and cross-type contrasts."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if (
        not manifest.participant_typology_path
        or not manifest.participant_typology_sha256
    ):
        raise PublicExampleError("Public participant typology is not installed")
    path = (root / manifest.participant_typology_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError(
            "Public participant typology is missing or escapes the package"
        )
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.participant_typology_sha256:
        raise PublicExampleError("Public participant-typology hash mismatch")
    try:
        package = ParticipantTypologyPackage.model_validate_json(payload)
        if not manifest.case_profiles_sha256:
            raise ValueError("Participant typology requires case-profile custody")
        return project_participant_typology(
            state or load_public_example(root)[1],
            package,
            source_state_sha256=manifest.state_sha256,
            case_profiles_sha256=manifest.case_profiles_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public participant typology source custody failed: {error}"
        ) from error


def load_public_analytic_depth(
    root: Path, state: ProjectState | None = None
) -> AnalyticDepthRead:
    """Load and source-resolve public analytic-depth objects."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.analytic_depth_path or not manifest.analytic_depth_sha256:
        raise PublicExampleError("Public analytic depth is not installed")
    path = (root / manifest.analytic_depth_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError("Public analytic depth is missing or escapes the package")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.analytic_depth_sha256:
        raise PublicExampleError("Public analytic-depth hash mismatch")
    try:
        package = AnalyticDepthPackage.model_validate_json(payload)
        if not manifest.case_profiles_sha256:
            raise ValueError("Analytic depth requires case-profile custody")
        return project_analytic_depth(
            state or load_public_example(root)[1],
            package,
            source_state_sha256=manifest.state_sha256,
            case_profiles_sha256=manifest.case_profiles_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public analytic-depth source custody failed: {error}"
        ) from error


def load_public_candidate_grounded_theory(
    root: Path, state: ProjectState | None = None
) -> CandidateGroundedTheoryRead:
    """Load, hash-check, and source-resolve the candidate grounded theory."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if (
        not manifest.candidate_grounded_theory_path
        or not manifest.candidate_grounded_theory_sha256
    ):
        raise PublicExampleError("Public candidate grounded theory is not installed")
    path = (root / manifest.candidate_grounded_theory_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError("Public candidate theory is missing or escapes the package")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.candidate_grounded_theory_sha256:
        raise PublicExampleError("Public candidate-theory hash mismatch")
    if (
        not manifest.analytic_depth_sha256
        or not manifest.participant_typology_sha256
        or not manifest.relationship_core_sha256
        or not manifest.relationship_evidence_audit_sha256
    ):
        raise PublicExampleError("Public candidate theory is missing semantic dependencies")
    relationship_hash = hashlib.sha256(
        (
            manifest.relationship_core_sha256
            + manifest.relationship_evidence_audit_sha256
        ).encode()
    ).hexdigest()
    try:
        package = CandidateGroundedTheoryPackage.model_validate_json(payload)
        return project_candidate_grounded_theory(
            state or load_public_example(root)[1],
            package,
            source_state_sha256=manifest.state_sha256,
            analytic_depth_sha256=manifest.analytic_depth_sha256,
            participant_typology_sha256=manifest.participant_typology_sha256,
            relationship_audit_sha256=relationship_hash,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public candidate-theory source custody failed: {error}"
        ) from error


def load_public_grounded_theory_development(
    root: Path, state: ProjectState | None = None
) -> GroundedTheoryDevelopmentRead | None:
    """Load and source-resolve the optional five-interview GT development path."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if manifest.grounded_theory_development_path is None:
        return None
    if not manifest.grounded_theory_development_sha256:
        raise PublicExampleError("Public grounded-theory development is missing a hash")
    path = (root / manifest.grounded_theory_development_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError(
            "Public grounded-theory development is missing or escapes the package"
        )
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.grounded_theory_development_sha256:
        raise PublicExampleError("Public grounded-theory development hash mismatch")
    try:
        return project_grounded_theory_development(
            state or load_public_example(root)[1],
            GroundedTheoryDevelopmentPackage.model_validate_json(payload),
            source_state_sha256=manifest.state_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public grounded-theory development source custody failed: {error}"
        ) from error


def load_public_grounded_theory_full_corpus(
    root: Path, state: ProjectState | None = None
) -> GroundedTheoryDevelopmentRead | None:
    """Load and source-resolve the optional iterative full-corpus GT path."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if manifest.grounded_theory_full_corpus_path is None:
        return None
    if not manifest.grounded_theory_full_corpus_sha256:
        raise PublicExampleError("Public full-corpus grounded theory is missing a hash")
    path = (root / manifest.grounded_theory_full_corpus_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError(
            "Public full-corpus grounded theory is missing or escapes the package"
        )
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.grounded_theory_full_corpus_sha256:
        raise PublicExampleError("Public full-corpus grounded-theory hash mismatch")
    try:
        package = GroundedTheoryDevelopmentPackage.model_validate_json(payload)
        if package.schema_version != 3:
            raise ValueError("Full-corpus grounded theory must use schema v3")
        return project_grounded_theory_development(
            state or load_public_example(root)[1],
            package,
            source_state_sha256=manifest.state_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public full-corpus grounded-theory source custody failed: {error}"
        ) from error


def load_public_grounded_theory_theory_view(
    root: Path,
    state: ProjectState | None = None,
    development: GroundedTheoryDevelopmentRead | None = None,
) -> GroundedTheoryTheoryViewRead:
    """Load the version-bound researcher view over the full-corpus theory."""
    root = root.resolve()
    source_path = (root / "grounded_theory_full_corpus.json").resolve()
    view_path = (root / "grounded_theory_theory_view.json").resolve()
    if not source_path.is_relative_to(root) or not source_path.is_file():
        raise PublicExampleError("Public full-corpus grounded theory is not installed")
    if not view_path.is_relative_to(root) or not view_path.is_file():
        raise PublicExampleError("Public grounded-theory researcher view is not installed")
    source_sha256 = hashlib.sha256(source_path.read_bytes()).hexdigest()
    try:
        package = GroundedTheoryTheoryViewPackage.model_validate_json(
            view_path.read_bytes()
        )
        resolved_development = development or load_public_grounded_theory_full_corpus(
            root, state
        )
        if resolved_development is None:
            raise ValueError("Full-corpus grounded theory is not installed")
        return project_grounded_theory_theory_view(
            resolved_development,
            package,
            source_grounded_theory_sha256=source_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public grounded-theory researcher-view custody failed: {error}"
        ) from error


def load_public_grounded_theory_theory_model(
    root: Path,
    state: ProjectState | None = None,
    development: GroundedTheoryDevelopmentRead | None = None,
    theory_view: GroundedTheoryTheoryViewRead | None = None,
) -> GroundedTheoryTheoryModelRead:
    """Compile the accepted artifacts into the method-aware theory fixture."""
    resolved_development = development or load_public_grounded_theory_full_corpus(root, state)
    if resolved_development is None:
        raise PublicExampleError("Public full-corpus grounded theory is not installed")
    resolved_view = theory_view or load_public_grounded_theory_theory_view(
        root, state, resolved_development
    )
    try:
        return project_grounded_theory_theory_model(resolved_development, resolved_view)
    except ValueError as error:
        raise PublicExampleError(
            f"Public grounded-theory model projection failed: {error}"
        ) from error


class P5SecondModelAssessment(BaseModel):
    model_config = ConfigDict(extra="forbid")

    verdict: Literal["retain_unconfirmed", "confirm", "reject", "cannot_assess"]
    reason: str
    supported_observations: list[str]
    unsupported_inferences: list[str]
    next_evidence: list[str]


class P5SecondModelReview(BaseModel):
    """A second model's appraisal of the case packet, not of external sources."""

    model_config = ConfigDict(extra="forbid")

    schema_version: Literal[1]
    review_type: Literal["independent_second_model_check"]
    model: str
    source_return_id: str
    source_theory_sha256: str
    review: P5SecondModelAssessment
    cost_usd: float


_P5_SECOND_MODEL_REVIEW_SHA256 = (
    "0ad2e6d209c44b0a343b09e67aa8e9a60b7d4bd7de60bbd484b809ae17b2e609"
)


def load_public_p5_second_model_review(
    root: Path,
    theory_return: ProcessTracingTheoryTestReturnRead,
) -> P5SecondModelReview:
    """Load the frozen packet-only review and refuse a changed case return."""
    root = root.resolve()
    path = (root / "p5_second_model_review_v1.json").resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError("Public P5 second-model review is missing")
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != _P5_SECOND_MODEL_REVIEW_SHA256:
        raise PublicExampleError("Public P5 second-model review hash mismatch")
    try:
        review = P5SecondModelReview.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(f"Public P5 second-model review is invalid: {error}") from error
    if (
        review.source_return_id != theory_return.return_id
        or review.source_theory_sha256 != theory_return.target.theory_sha256
    ):
        raise PublicExampleError("Public P5 second-model review targets a different case")
    return review


def load_public_p5_theory_test_return(
    root: Path,
    theory_model: GroundedTheoryTheoryModelRead | None = None,
) -> ProcessTracingTheoryTestReturnRead | None:
    """Load the hash-bound PT return and bind it to the authoritative P5 wording."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if manifest.p5_theory_test_return_path is None:
        return None
    if manifest.p5_theory_test_return_sha256 is None:
        raise PublicExampleError("Public P5 theory-test return is missing a hash")
    path = (root / manifest.p5_theory_test_return_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise PublicExampleError(
            "Public P5 theory-test return is missing or escapes the package"
        )
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.p5_theory_test_return_sha256:
        raise PublicExampleError("Public P5 theory-test return hash mismatch")
    try:
        theory_return = ProcessTracingTheoryTestReturnRead.model_validate_json(payload)
        resolved_model = theory_model or load_public_grounded_theory_theory_model(root)
        p5 = next(
            item
            for item in resolved_model.propositions
            if item.effective_id == theory_return.target.proposition_id
        )
        if p5.proposition_version_id != theory_return.target.theory_version:
            raise ValueError("P5 version changed after the Process Tracing test")
        if p5.authoritative_statement != theory_return.target.authoritative_wording:
            raise ValueError("P5 wording changed after the Process Tracing test")
        return theory_return
    except (StopIteration, ValueError) as error:
        raise PublicExampleError(
            f"Public P5 theory-test return custody failed: {error}"
        ) from error


def load_public_theory_quality_audit(
    root: Path, state: ProjectState | None = None
) -> TheoryQualityAuditRead | None:
    """Load the optional, hash-bound evidence audit for the candidate theory."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if manifest.theory_quality_audit_path is None:
        return None
    if not manifest.theory_quality_audit_sha256:
        raise PublicExampleError("Public theory-quality audit is missing a hash")
    if not manifest.candidate_grounded_theory_path or not manifest.candidate_grounded_theory_sha256:
        raise PublicExampleError("Public theory-quality audit has no candidate-theory source")
    audit_path = (root / manifest.theory_quality_audit_path).resolve()
    theory_path = (root / manifest.candidate_grounded_theory_path).resolve()
    if (
        not audit_path.is_relative_to(root)
        or not theory_path.is_relative_to(root)
        or not audit_path.is_file()
        or not theory_path.is_file()
    ):
        raise PublicExampleError("Public theory-quality source escapes or is missing")
    if (
        hashlib.sha256(theory_path.read_bytes()).hexdigest()
        != manifest.candidate_grounded_theory_sha256
    ):
        raise PublicExampleError("Public theory-quality candidate-theory hash mismatch")
    payload = audit_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.theory_quality_audit_sha256:
        raise PublicExampleError("Public theory-quality-audit hash mismatch")
    try:
        return project_theory_quality_audit(
            state or load_public_example(root)[1],
            CandidateGroundedTheoryPackage.model_validate_json(theory_path.read_bytes()),
            TheoryQualityAuditPackage.model_validate_json(payload),
            source_state_sha256=manifest.state_sha256,
            source_candidate_theory_sha256=manifest.candidate_grounded_theory_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public theory-quality-audit source custody failed: {error}"
        ) from error


def load_public_source_role_audit(
    root: Path, state: ProjectState | None = None
) -> PublicSourceRoleAuditPackage:
    """Load and reconcile the structural primary-evidence accounting record."""
    root = root.resolve()
    try:
        manifest = PublicExampleManifest.model_validate_json(
            (root / "public_example.json").read_bytes()
        )
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.source_role_audit_path or not manifest.source_role_audit_sha256:
        raise PublicExampleError("Public source-role audit is not installed")
    audit_path = (root / manifest.source_role_audit_path).resolve()
    if not audit_path.is_relative_to(root) or not audit_path.is_file():
        raise PublicExampleError("Public source-role audit is missing or escapes the package")
    payload = audit_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.source_role_audit_sha256:
        raise PublicExampleError("Public source-role audit hash mismatch")
    try:
        package = PublicSourceRoleAuditPackage.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(f"Public source-role audit is invalid: {error}") from error
    resolved_state = state or load_public_example(root)[1]
    configured = resolved_state.config.extra.get("source_role_projection")
    if configured != package.source_role_projection.model_dump(mode="json"):
        raise PublicExampleError("Public source-role audit does not match project state")
    if package.source_role_projection.retained_application_count != len(
        resolved_state.code_applications
    ):
        raise PublicExampleError("Public source-role application count mismatch")
    if package.source_role_projection.projected_segment_count != len(
        resolved_state.segments
    ):
        raise PublicExampleError("Public source-role segment count mismatch")
    return package


def load_public_evidence_audit(
    root: Path, state: ProjectState | None = None
) -> EvidenceAuditRead:
    """Load, hash-check, and source-project the public semantic evidence audit."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.evidence_audit_path or not manifest.evidence_audit_sha256:
        raise PublicExampleError("Public evidence audit is not installed")
    audit_path = (root / manifest.evidence_audit_path).resolve()
    if not audit_path.is_relative_to(root) or not audit_path.is_file():
        raise PublicExampleError("Public evidence audit is missing or escapes its package")
    payload = audit_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.evidence_audit_sha256:
        raise PublicExampleError("Public evidence audit hash mismatch")
    try:
        package = EvidenceAuditPackage.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(f"Public evidence audit is invalid: {error}") from error
    if package.source_state_sha256 != manifest.state_sha256:
        raise PublicExampleError("Public evidence audit source-state hash mismatch")
    resolved_state = state or load_public_example(root)[1]
    try:
        return project_evidence_audit(resolved_state, package)
    except ValueError as error:
        raise PublicExampleError(f"Public evidence audit source custody failed: {error}") from error


def load_public_relationship_evidence_audit(
    root: Path, state: ProjectState | None = None
) -> RelationshipEvidenceAuditPackageRead:
    """Load, hash-check, and source-project the relationship evidence audit."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if manifest.relationship_core_path and manifest.relationship_core_sha256:
        core_path = (root / manifest.relationship_core_path).resolve()
        if not core_path.is_relative_to(root) or not core_path.is_file():
            raise PublicExampleError(
                "Public relationship core is missing or escapes its package"
            )
        payload = core_path.read_bytes()
        if hashlib.sha256(payload).hexdigest() != manifest.relationship_core_sha256:
            raise PublicExampleError("Public relationship core hash mismatch")
        try:
            package = PublicRelationshipCorePackage.model_validate_json(payload)
            return project_public_relationship_core(
                state or load_public_example(root)[1],
                package,
                source_state_sha256=manifest.state_sha256,
            )
        except ValueError as error:
            raise PublicExampleError(
                f"Public relationship core source custody failed: {error}"
            ) from error
    if (
        not manifest.relationship_evidence_audit_path
        or not manifest.relationship_evidence_audit_sha256
    ):
        raise PublicExampleError("Public relationship evidence audit is not installed")
    audit_path = (root / manifest.relationship_evidence_audit_path).resolve()
    if not audit_path.is_relative_to(root) or not audit_path.is_file():
        raise PublicExampleError(
            "Public relationship evidence audit is missing or escapes its package"
        )
    payload = audit_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.relationship_evidence_audit_sha256:
        raise PublicExampleError("Public relationship evidence audit hash mismatch")
    try:
        package = RelationshipAuditPackage.model_validate_json(payload)
    except ValueError as error:
        raise PublicExampleError(
            f"Public relationship evidence audit is invalid: {error}"
        ) from error
    if package.source_state_sha256 != manifest.state_sha256:
        raise PublicExampleError(
            "Public relationship evidence audit source-state hash mismatch"
        )
    try:
        return project_relationship_evidence_audit(
            state or load_public_example(root)[1], package
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public relationship evidence audit source custody failed: {error}"
        ) from error


def load_public_research_report(
    root: Path, state: ProjectState | None = None
) -> ResearchReportRead:
    """Load, hash-check, and source-project the public research report."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if not manifest.research_report_path or not manifest.research_report_sha256:
        raise PublicExampleError("Public research report is not installed")
    report_path = (root / manifest.research_report_path).resolve()
    if not report_path.is_relative_to(root) or not report_path.is_file():
        raise PublicExampleError("Public research report is missing or escapes the package")
    payload = report_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.research_report_sha256:
        raise PublicExampleError("Public research report hash mismatch")
    try:
        package = ResearchReportPackage.model_validate_json(payload)
        resolved_state = state or load_public_example(root)[1]
        return project_research_report(
            package,
            resolved_state,
            load_public_evidence_audit(root, resolved_state),
            load_public_case_profiles(root, resolved_state),
            source_state_sha256=manifest.state_sha256,
            evidence_audit_sha256=manifest.evidence_audit_sha256,
            case_profiles_sha256=manifest.case_profiles_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(f"Public research report is invalid: {error}") from error


def load_public_analysis_manuscript(
    root: Path, state: ProjectState | None = None
) -> AnalysisManuscriptRead:
    """Load, hash-check, and source-project the QC-only analysis manuscript."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    try:
        manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    except (OSError, ValueError) as error:
        raise PublicExampleError(f"Public example manifest is invalid: {error}") from error
    if (
        not manifest.analysis_manuscript_path
        or not manifest.analysis_manuscript_sha256
    ):
        raise PublicExampleError("Public analysis manuscript is not installed")
    if (
        not manifest.research_report_sha256
        or not manifest.relationship_core_sha256
    ):
        raise PublicExampleError(
            "Public analysis manuscript inputs are not installed"
        )
    manuscript_path = (root / manifest.analysis_manuscript_path).resolve()
    if not manuscript_path.is_relative_to(root) or not manuscript_path.is_file():
        raise PublicExampleError(
            "Public analysis manuscript is missing or escapes the package"
        )
    payload = manuscript_path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != manifest.analysis_manuscript_sha256:
        raise PublicExampleError("Public analysis manuscript hash mismatch")
    try:
        package = AnalysisManuscriptPackage.model_validate_json(payload)
        resolved_state = state or load_public_example(root)[1]
        goal_record = resolved_state.last_run_analytic_goal
        if goal_record is None:
            raise ValueError("Public analysis manuscript requires a frozen goal")
        catalog = compile_manuscript_source_catalog(
            load_public_research_report(root, resolved_state),
            load_public_relationship_evidence_audit(root, resolved_state),
            resolved_state,
            corpus_boundary=manifest.claim_boundary,
        )
        return project_analysis_manuscript(
            package,
            catalog,
            source_state_sha256=manifest.state_sha256,
            analytic_goal_sha256=goal_record.goal_sha256,
            research_report_sha256=manifest.research_report_sha256,
            relationship_core_sha256=manifest.relationship_core_sha256,
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public analysis manuscript is invalid: {error}"
        ) from error


def load_public_analysis_manuscript_baseline(
    root: Path, state: ProjectState | None = None
) -> AnalysisManuscriptRead:
    """Load the immutable pre-revision manuscript against the same source custody."""
    root = root.resolve()
    manifest = PublicExampleManifest.model_validate_json(
        (root / "public_example.json").read_bytes()
    )
    baseline_path = root / "analysis_manuscript_baseline.json"
    if not baseline_path.is_file():
        raise PublicExampleError("Public analysis manuscript baseline is not installed")
    try:
        current_path = root / (manifest.analysis_manuscript_path or "")
        if not current_path.is_file():
            raise ValueError("Current public analysis manuscript is not installed")
        current = AnalysisManuscriptPackage.model_validate_json(
            current_path.read_bytes()
        )
        if (
            current.schema_version != 2
            or current.baseline_manuscript_sha256 is None
        ):
            raise ValueError(
                "Current public analysis manuscript does not declare a baseline"
            )
        baseline_payload = baseline_path.read_bytes()
        if (
            hashlib.sha256(baseline_payload).hexdigest()
            != current.baseline_manuscript_sha256
        ):
            raise ValueError("Public analysis manuscript baseline hash mismatch")
        package = AnalysisManuscriptPackage.model_validate_json(
            baseline_payload
        )
        if package.schema_version != 1:
            raise ValueError("Frozen manuscript baseline must use schema version 1")
        resolved_state = state or load_public_example(root)[1]
        goal_record = resolved_state.last_run_analytic_goal
        if goal_record is None:
            raise ValueError("Public analysis manuscript requires a frozen goal")
        catalog = compile_manuscript_source_catalog(
            load_public_research_report(root, resolved_state),
            load_public_relationship_evidence_audit(root, resolved_state),
            resolved_state,
            corpus_boundary=manifest.claim_boundary,
        )
        return project_analysis_manuscript(
            package,
            catalog,
            source_state_sha256=manifest.state_sha256,
            analytic_goal_sha256=goal_record.goal_sha256,
            research_report_sha256=manifest.research_report_sha256 or "",
            relationship_core_sha256=manifest.relationship_core_sha256 or "",
        )
    except ValueError as error:
        raise PublicExampleError(
            f"Public analysis manuscript baseline is invalid: {error}"
        ) from error


def write_public_relationship_evidence_audit_package(
    root: Path, package: RelationshipAuditPackage
) -> RelationshipEvidenceAuditPackageRead:
    """Validate and atomically attach a relationship audit to a public package."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    if package.source_state_sha256 != manifest.state_sha256:
        raise PublicExampleError(
            "Relationship evidence audit source-state hash does not match the package"
        )
    state = load_public_example(root)[1]
    read = project_relationship_evidence_audit(state, package)
    audit_payload = (
        json.dumps(package.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    audit_path = root / "relationship_evidence_audit.json"
    previous_audit = audit_path.read_bytes() if audit_path.exists() else None
    previous_manifest = manifest_path.read_bytes()
    audit_temp = root / ".relationship_evidence_audit.json.tmp"
    manifest_temp = root / ".public_example.json.tmp"
    updated = manifest.model_copy(
        update={
            "relationship_evidence_audit_path": "relationship_evidence_audit.json",
            "relationship_evidence_audit_sha256": hashlib.sha256(
                audit_payload
            ).hexdigest(),
        }
    )
    try:
        audit_temp.write_bytes(audit_payload)
        manifest_temp.write_text(
            json.dumps(updated.model_dump(mode="json"), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        audit_temp.replace(audit_path)
        manifest_temp.replace(manifest_path)
    except Exception:
        rollback_manifest = root / ".public_example.json.rollback.tmp"
        rollback_manifest.write_bytes(previous_manifest)
        rollback_manifest.replace(manifest_path)
        if previous_audit is None:
            audit_path.unlink(missing_ok=True)
        else:
            rollback_audit = root / ".relationship_evidence_audit.json.rollback.tmp"
            rollback_audit.write_bytes(previous_audit)
            rollback_audit.replace(audit_path)
        audit_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
        raise
    return read


def write_public_relationship_core_package(
    root: Path, package: PublicRelationshipCorePackage
) -> RelationshipEvidenceAuditPackageRead:
    """Validate and atomically attach the audited core without mutating state."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    if package.source_state_sha256 != manifest.state_sha256:
        raise PublicExampleError(
            "Relationship core source-state hash does not match the package"
        )
    state = load_public_example(root)[1]
    read = project_public_relationship_core(
        state, package, source_state_sha256=manifest.state_sha256
    )
    payload = (
        json.dumps(package.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    destination = root / "relationship_core.json"
    previous_artifact = destination.read_bytes() if destination.exists() else None
    previous_manifest = manifest_path.read_bytes()
    artifact_temp = root / ".relationship_core.json.tmp"
    manifest_temp = root / ".public_example.json.tmp"
    artifact_sha256 = hashlib.sha256(payload).hexdigest()
    manuscript_still_bound = (
        manifest.schema_version in {7, 8}
        and manifest.relationship_core_sha256 == artifact_sha256
    )
    updated = manifest.model_copy(
        update={
            "schema_version": manifest.schema_version if manuscript_still_bound else 6,
            "relationship_core_path": "relationship_core.json",
            "relationship_core_sha256": artifact_sha256,
            "analysis_manuscript_path": (
                manifest.analysis_manuscript_path if manuscript_still_bound else None
            ),
            "analysis_manuscript_sha256": (
                manifest.analysis_manuscript_sha256 if manuscript_still_bound else None
            ),
            "qualitative_comparison_path": (
                manifest.qualitative_comparison_path if manuscript_still_bound else None
            ),
            "qualitative_comparison_sha256": (
                manifest.qualitative_comparison_sha256
                if manuscript_still_bound
                else None
            ),
        }
    )
    try:
        PublicExampleManifest.model_validate(updated.model_dump(mode="json"))
        artifact_temp.write_bytes(payload)
        manifest_temp.write_text(
            json.dumps(updated.model_dump(mode="json"), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        artifact_temp.replace(destination)
        manifest_temp.replace(manifest_path)
    except Exception:
        rollback_manifest = root / ".public_example.json.rollback.tmp"
        rollback_manifest.write_bytes(previous_manifest)
        rollback_manifest.replace(manifest_path)
        if previous_artifact is None:
            destination.unlink(missing_ok=True)
        else:
            rollback_artifact = root / ".relationship_core.json.rollback.tmp"
            rollback_artifact.write_bytes(previous_artifact)
            rollback_artifact.replace(destination)
        artifact_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
        raise
    return read


def write_public_analysis_manuscript_package(
    root: Path,
    package: AnalysisManuscriptPackage,
    *,
    reset_baseline: bool = False,
) -> AnalysisManuscriptRead:
    """Validate and atomically install one QC-only analysis manuscript."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    if (
        not manifest.research_report_sha256
        or not manifest.relationship_core_sha256
    ):
        raise PublicExampleError("Manuscript source artifacts are not installed")
    state = load_public_example(root)[1]
    goal_record = state.last_run_analytic_goal
    if goal_record is None:
        raise PublicExampleError("Manuscript requires a frozen analytic goal")
    catalog = compile_manuscript_source_catalog(
        load_public_research_report(root, state),
        load_public_relationship_evidence_audit(root, state),
        state,
        corpus_boundary=manifest.claim_boundary,
    )
    read = project_analysis_manuscript(
        package,
        catalog,
        source_state_sha256=manifest.state_sha256,
        analytic_goal_sha256=goal_record.goal_sha256,
        research_report_sha256=manifest.research_report_sha256,
        relationship_core_sha256=manifest.relationship_core_sha256,
    )
    payload = (
        json.dumps(package.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    destination = root / "analysis_manuscript.json"
    previous_artifact = destination.read_bytes() if destination.exists() else None
    baseline = root / "analysis_manuscript_baseline.json"
    previous_baseline = baseline.read_bytes() if baseline.exists() else None
    if reset_baseline:
        if package.schema_version != 1:
            raise PublicExampleError("Baseline reset requires a schema-v1 manuscript")
        if manifest.analysis_manuscript_sha256 is not None:
            raise PublicExampleError(
                "Baseline reset requires a detached manuscript lineage"
            )
    if package.schema_version == 2:
        if previous_artifact is None:
            raise PublicExampleError("Revised manuscript requires a current baseline")
        expected_baseline_hash = hashlib.sha256(
            previous_baseline or previous_artifact
        ).hexdigest()
        if package.baseline_manuscript_sha256 != expected_baseline_hash:
            raise PublicExampleError("Revised manuscript baseline hash mismatch")
    previous_manifest = manifest_path.read_bytes()
    artifact_temp = root / ".analysis_manuscript.json.tmp"
    baseline_temp = root / ".analysis_manuscript_baseline.json.tmp"
    manifest_temp = root / ".public_example.json.tmp"
    artifact_sha256 = hashlib.sha256(payload).hexdigest()
    comparison_still_bound = (
        manifest.schema_version == 8
        and manifest.analysis_manuscript_sha256 == artifact_sha256
    )
    updated = manifest.model_copy(
        update={
            "schema_version": 8 if comparison_still_bound else 7,
            "analysis_manuscript_path": "analysis_manuscript.json",
            "analysis_manuscript_sha256": artifact_sha256,
            "qualitative_comparison_path": (
                manifest.qualitative_comparison_path
                if comparison_still_bound
                else None
            ),
            "qualitative_comparison_sha256": (
                manifest.qualitative_comparison_sha256
                if comparison_still_bound
                else None
            ),
        }
    )
    try:
        PublicExampleManifest.model_validate(updated.model_dump(mode="json"))
        if reset_baseline:
            baseline_temp.write_bytes(payload)
        elif package.schema_version == 2 and previous_baseline is None:
            baseline_temp.write_bytes(previous_artifact)
        artifact_temp.write_bytes(payload)
        manifest_temp.write_text(
            json.dumps(updated.model_dump(mode="json"), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        if baseline_temp.exists():
            baseline_temp.replace(baseline)
        artifact_temp.replace(destination)
        manifest_temp.replace(manifest_path)
    except Exception:
        rollback_manifest = root / ".public_example.json.rollback.tmp"
        rollback_manifest.write_bytes(previous_manifest)
        rollback_manifest.replace(manifest_path)
        if previous_artifact is None:
            destination.unlink(missing_ok=True)
        else:
            rollback_artifact = root / ".analysis_manuscript.json.rollback.tmp"
            rollback_artifact.write_bytes(previous_artifact)
            rollback_artifact.replace(destination)
        if previous_baseline is None:
            baseline.unlink(missing_ok=True)
        else:
            rollback_baseline = root / ".analysis_manuscript_baseline.json.rollback.tmp"
            rollback_baseline.write_bytes(previous_baseline)
            rollback_baseline.replace(baseline)
        artifact_temp.unlink(missing_ok=True)
        baseline_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
        raise
    return read


def write_public_research_report_package(
    root: Path, package: ResearchReportPackage
) -> ResearchReportRead:
    """Validate and attach one report while preserving the prior valid package."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    state = load_public_example(root)[1]
    read = project_research_report(
        package,
        state,
        load_public_evidence_audit(root, state),
        load_public_case_profiles(root, state),
        source_state_sha256=manifest.state_sha256,
        evidence_audit_sha256=manifest.evidence_audit_sha256,
        case_profiles_sha256=manifest.case_profiles_sha256,
    )
    report_payload = (
        json.dumps(package.model_dump(mode="json"), indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    report_path = root / "research_report.json"
    previous_report = report_path.read_bytes() if report_path.exists() else None
    previous_manifest = manifest_path.read_bytes()
    report_temp = root / ".research_report.json.tmp"
    report_sha256 = hashlib.sha256(report_payload).hexdigest()
    manuscript_still_bound = (
        manifest.schema_version in {7, 8}
        and manifest.research_report_sha256 == report_sha256
    )
    retained_schema = (
        manifest.schema_version
        if manuscript_still_bound
        else 6
        if manifest.relationship_core_path is not None
        else 5
    )
    updated = manifest.model_copy(
        update={
            "schema_version": retained_schema,
            "research_report_path": "research_report.json",
            "research_report_sha256": report_sha256,
            "analysis_manuscript_path": (
                manifest.analysis_manuscript_path if manuscript_still_bound else None
            ),
            "analysis_manuscript_sha256": (
                manifest.analysis_manuscript_sha256 if manuscript_still_bound else None
            ),
            "qualitative_comparison_path": (
                manifest.qualitative_comparison_path if manuscript_still_bound else None
            ),
            "qualitative_comparison_sha256": (
                manifest.qualitative_comparison_sha256
                if manuscript_still_bound
                else None
            ),
        }
    )
    manifest_temp = root / ".public_example.json.tmp"
    try:
        report_temp.write_bytes(report_payload)
        manifest_temp.write_text(
            json.dumps(updated.model_dump(mode="json"), indent=2, sort_keys=True)
            + "\n",
            encoding="utf-8",
        )
        report_temp.replace(report_path)
        manifest_temp.replace(manifest_path)
    except Exception:
        rollback_manifest = root / ".public_example.json.rollback.tmp"
        rollback_manifest.write_bytes(previous_manifest)
        rollback_manifest.replace(manifest_path)
        if previous_report is None:
            report_path.unlink(missing_ok=True)
        else:
            rollback_report = root / ".research_report.json.rollback.tmp"
            rollback_report.write_bytes(previous_report)
            rollback_report.replace(report_path)
        report_temp.unlink(missing_ok=True)
        manifest_temp.unlink(missing_ok=True)
        raise
    return read


def write_public_comparison_package(
    root: Path,
    *,
    protocol_path: Path,
    super_analysis_path: Path,
    researcher_analysis_path: Path,
    terra_readout_path: Path,
    gemini_readout_path: Path,
) -> PublicOpenScienceComparisonRead:
    """Add a deterministic, public-safe comparison projection to an example package."""
    root = root.resolve()
    manifest_path = root / "public_example.json"
    manifest = PublicExampleManifest.model_validate_json(manifest_path.read_bytes())
    _, state = load_public_example(root)
    protocol = GoalAwareEvaluationProtocol.model_validate_json(
        protocol_path.read_bytes()
    )
    super_analysis = CommonRenderedAnalysis.model_validate_json(
        super_analysis_path.read_bytes()
    )
    researcher_analysis = CommonRenderedAnalysis.model_validate_json(
        researcher_analysis_path.read_bytes()
    )
    terra_label = "gpt-5.6-terra"
    gemini_label = "Gemini"
    readouts = {
        terra_label: EvaluationReadout.model_validate_json(terra_readout_path.read_bytes()),
        gemini_label: EvaluationReadout.model_validate_json(
            gemini_readout_path.read_bytes()
        ),
    }
    frozen_goal = state.last_run_analytic_goal
    if frozen_goal is None or protocol.analytic_goal_sha256 != frozen_goal.goal_sha256:
        raise PublicExampleError(
            "Comparison protocol analytic goal does not match the public example"
        )
    if protocol.analytic_goal.research_questions != frozen_goal.goal.research_questions:
        raise PublicExampleError(
            "Comparison protocol questions do not match the public example"
        )
    for judge_name, readout in readouts.items():
        if not readout.valid or readout.reconciled_overall != "system":
            raise PublicExampleError(
                f"{judge_name} comparison readout is not a valid system preference"
            )
        if set(readout.candidate_origins.values()) != {"system", "human"}:
            raise PublicExampleError(f"{judge_name} comparison custody is incomplete")

    dimension_rows = {}
    for judge_name, readout in readouts.items():
        for row in readout.reconciled_dimensions:
            dimension_rows.setdefault(row.dimension.value, {})[judge_name] = (
                _public_comparison_preference(row.reconciled)
            )
    if any(set(results) != set(readouts) for results in dimension_rows.values()):
        raise PublicExampleError("Comparison judges did not return the same dimensions")
    comparison = PublicOpenScienceComparisonRead(
        analytic_goal_sha256=protocol.analytic_goal_sha256,
        research_questions=list(protocol.analytic_goal.research_questions),
        super_analysis=super_analysis,
        researcher_analysis=researcher_analysis,
        judges=[
            PublicComparisonJudge(
                judge_name=judge_name,
                controls_passed=[
                    control.control_id for control in readout.controls if control.passed
                ],
                presentations=len(readout.orientation_responses),
                overall_result=_public_comparison_preference(
                    readout.reconciled_overall
                ),
            )
            for judge_name, readout in readouts.items()
        ],
        dimensions=[
            PublicComparisonDimension(
                dimension=dimension,
                terra_result=results[terra_label],
                gemini_result=results[gemini_label],
            )
            for dimension, results in dimension_rows.items()
        ],
        method=[
            "Both analyses used the same 25 released English-language interviews and the study's RQ1–RQ3.",
            "The original researcher coding and Super Qualitative Analysis coding were converted through the same output format before comparison.",
            "Origins were hidden while each judge reviewed the pair twice in each candidate order.",
            "Identity-permutation and unsupported-proposition controls passed in both orders before results were unblinded.",
        ],
    )
    comparison_path = root / "public_comparison.json"
    payload = (
        json.dumps(comparison.model_dump(mode="json"), indent=2, sort_keys=True)
        + "\n"
    ).encode("utf-8")
    comparison_path.write_bytes(payload)
    updated_manifest = manifest.model_copy(
        update={
            "comparison_path": "public_comparison.json",
            "comparison_sha256": hashlib.sha256(payload).hexdigest(),
        }
    )
    manifest_path.write_text(
        json.dumps(updated_manifest.model_dump(mode="json"), indent=2, sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    return comparison


def _public_comparison_preference(
    value: str,
) -> Literal["super_analysis", "researcher_analysis", "mixed", "tie"]:
    mapping = {
        "system": "super_analysis",
        "human": "researcher_analysis",
        "mixed": "mixed",
        "tie": "tie",
    }
    try:
        return mapping[value]
    except KeyError as error:
        raise PublicExampleError(
            f"Unsupported public comparison result: {value}"
        ) from error


def verify_public_example(root: Path) -> PublicExampleRead:
    """Prove that the release package can render its core read-only projections."""
    manifest, state = load_public_example(root)
    try:
        matrix = project_matrix(state)
        writeup = project_sourced_writeup(state)
    except ValueError as error:
        raise PublicExampleError(
            f"Public example cannot render its analysis projections: {error}"
        ) from error
    if matrix.totals.verified_count != len(state.code_applications):
        raise PublicExampleError("Public example has unaccounted source applications")
    if writeup.counts.sourced_sections < 1:
        raise PublicExampleError("Public example has no sourced write-up section")
    features = project_public_analysis_features(state)
    if not features.negative_cases or not features.patterns:
        raise PublicExampleError("Public example is missing advanced analytic results")
    if manifest.comparison_path is not None:
        load_public_comparison(root, state)
    if manifest.qualitative_comparison_path is not None:
        load_public_qualitative_comparison(root, state)
    if manifest.evidence_audit_path is not None:
        load_public_evidence_audit(root, state)
    if manifest.case_profiles_path is not None:
        load_public_case_profiles(root, state)
    if manifest.research_report_path is not None:
        load_public_research_report(root, state)
    if manifest.analysis_manuscript_path is not None:
        manuscript = load_public_analysis_manuscript(root, state)
        if manuscript.revision == "revised":
            load_public_analysis_manuscript_baseline(root, state)
    if manifest.relationship_evidence_audit_path is not None:
        load_public_relationship_evidence_audit(root, state)
    if manifest.source_role_audit_path is not None:
        load_public_source_role_audit(root, state)
    if manifest.entity_pathways_path is not None:
        load_public_entity_pathways(root, state)
    if manifest.participant_typology_path is not None:
        load_public_participant_typology(root, state)
    if manifest.analytic_depth_path is not None:
        load_public_analytic_depth(root, state)
    if manifest.candidate_grounded_theory_path is not None:
        load_public_candidate_grounded_theory(root, state)
    if manifest.grounded_theory_development_path is not None:
        load_public_grounded_theory_development(root, state)
    if manifest.grounded_theory_full_corpus_path is not None:
        full_corpus_development = load_public_grounded_theory_full_corpus(root, state)
        full_corpus_theory_view = load_public_grounded_theory_theory_view(
            root, state, full_corpus_development
        )
        full_corpus_theory_model = load_public_grounded_theory_theory_model(
            root, state, full_corpus_development, full_corpus_theory_view
        )
        if manifest.p5_theory_test_return_path is not None:
            load_public_p5_theory_test_return(root, full_corpus_theory_model)
    if manifest.theory_quality_audit_path is not None:
        load_public_theory_quality_audit(root, state)
    return public_example_read(root)


def write_public_example_package(
    source_state: Path,
    output: Path,
    *,
    comparison_source: Path | None = None,
) -> PublicExampleManifest:
    """Package an explicitly supplied public state; never discovers local ignored data."""
    if output.exists():
        raise PublicExampleError(f"Refusing to overwrite public example package: {output}")
    state = ProjectState.model_validate_json(source_state.read_bytes())
    if len(state.corpus.documents) < 1 or len(state.codebook.codes) < 1:
        raise PublicExampleError("Public example must contain documents and active codes")
    output.mkdir(parents=True)
    state_bytes = source_state.read_bytes()
    destination = output / "project_state.json.gz"
    with destination.open("wb") as stream:
        with gzip.GzipFile(filename="", mode="wb", fileobj=stream, mtime=0) as archive:
            archive.write(state_bytes)
    manifest = PublicExampleManifest(
        title="Open Science in Linguistics — completed Super Qualitative Analysis",
        source_basis="public_open_science_interviews",
        state_sha256=hashlib.sha256(state_bytes).hexdigest(),
        claim_boundary=[
            "The analysis covers the 25 released English-language interviews A02–A26.",
            "The article's survey responses are outside this interview-only analysis.",
        ],
    )
    if comparison_source is not None:
        comparison_payload = comparison_source.read_bytes()
        (output / "public_comparison.json").write_bytes(comparison_payload)
        manifest = manifest.model_copy(
            update={
                "comparison_path": "public_comparison.json",
                "comparison_sha256": hashlib.sha256(comparison_payload).hexdigest(),
            }
        )
    (output / "public_example.json").write_text(
        json.dumps(manifest.model_dump(mode="json"), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    (output / "ATTRIBUTION.md").write_text(
        "# Open Science example data and analysis\n\n"
        "This package contains a derivative analysis of **Semi-structured "
        "interviews with linguists about Open Science**, created by Elen Le Foll.\n\n"
        "- Source: https://zenodo.org/records/17630137\n"
        "- Version DOI: https://doi.org/10.5281/zenodo.17630137\n"
        "- Source license: CC BY-SA 4.0\n"
        "- This derivative data package license: CC BY-SA 4.0\n\n"
        "License: https://creativecommons.org/licenses/by-sa/4.0/\n\n"
        "The dataset README states that the transcripts were anonymized and that "
        "participants consented to publication of the anonymized transcripts in "
        "an open repository. The QC software remains under its own repository "
        "license; this notice applies to the bundled example data and analysis.\n",
        encoding="utf-8",
    )
    return manifest
