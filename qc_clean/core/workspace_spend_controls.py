"""Sign-in-free spend controls for the publicly reachable workspace surface.

The workspace (`/workspace`) is a shared, no-login instance: anyone who can
reach the host can start a real analysis that spends money on OpenRouter.
Before this module the only ceiling was ``PipelineContext.max_budget`` (a
per-run cap), so a single visitor could start runs without limit.

These controls bound spend *without* asking anyone to sign in, which is the
standing rule for Brian's public demos:

* a per-visitor limit inside a rolling window, keyed on the caller's IP as
  Cloudflare reports it (``CF-Connecting-IP``) and stored only as an HMAC;
* a global daily reservation ledger, so all visitors together cannot exceed a
  day's budget;
* the existing per-run ``max_budget`` ceiling, now declared by policy instead
  of inherited from a default.

The ledger and rate-limiter mechanics are the ones already proven for the
guest demo (`qc_clean.core.public_demo`); only the policy ceilings differ,
because a workspace run analyses a whole corpus rather than three documents.
Every refusal is a plain sentence the browser shows in its status line.
"""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.public_demo import (
    GuestBudgetLedger,
    GuestRequestRateLimiter,
    PublicExampleError,
)

# Matches PipelineContext.max_budget's default; the workspace never exceeds it.
WORKSPACE_RUN_CAP_USD = 5.00
WORKSPACE_DAILY_CAP_USD = 15.00


class WorkspaceSpendLimitError(RuntimeError):
    """A public workspace request was refused by a spend control."""


class WorkspaceSpendPolicy(BaseModel):
    """Server-owned ceilings for the public workspace; never read from a browser."""

    model_config = ConfigDict(extra="forbid")

    live_analysis_enabled: bool = True
    max_budget_usd: float = Field(default=WORKSPACE_RUN_CAP_USD, gt=0, le=WORKSPACE_RUN_CAP_USD)
    global_daily_budget_usd: float = Field(
        default=WORKSPACE_DAILY_CAP_USD, gt=0, le=WORKSPACE_DAILY_CAP_USD
    )
    max_runs_per_session: int = Field(default=3, ge=1, le=5)
    max_attempts_per_ip_window: int = Field(default=3, ge=1, le=10)
    ip_rate_window_minutes: int = Field(default=60, ge=15, le=1440)

    @model_validator(mode="after")
    def validate_budget_backstop(self) -> "WorkspaceSpendPolicy":
        if self.global_daily_budget_usd < self.max_budget_usd:
            raise ValueError("Global daily budget must cover at least one bounded run")
        return self

    @classmethod
    def from_environment(cls) -> "WorkspaceSpendPolicy":
        return cls(
            live_analysis_enabled=_flag("QC_WORKSPACE_LIVE_ANALYSIS_ENABLED", True),
            max_budget_usd=float(
                os.getenv("QC_WORKSPACE_RUN_CAP_USD", str(WORKSPACE_RUN_CAP_USD))
            ),
            global_daily_budget_usd=float(
                os.getenv("QC_WORKSPACE_DAILY_CAP_USD", str(WORKSPACE_DAILY_CAP_USD))
            ),
            max_runs_per_session=int(os.getenv("QC_WORKSPACE_MAX_RUNS", "3")),
            max_attempts_per_ip_window=int(
                os.getenv("QC_WORKSPACE_MAX_IP_ATTEMPTS", "3")
            ),
            ip_rate_window_minutes=int(
                os.getenv("QC_WORKSPACE_IP_WINDOW_MINUTES", "60")
            ),
        )


def _flag(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    lowered = raw.strip().lower()
    if lowered not in {"true", "false"}:
        raise ValueError(f"{name} must be 'true' or 'false', got {raw!r}")
    return lowered == "true"


# Plain sentences; these reach a visitor with no account and no way to raise a
# limit, so they say what happened and when it clears.
RATE_LIMITED_MESSAGE = (
    "This public demo limits how many analyses one visitor can start per hour, "
    "so it cannot start another one for you right now. Nothing needs to be "
    "signed into — the limit clears within the hour."
)
DAILY_CAP_MESSAGE = (
    "This public demo has used its analysis budget for today, so it cannot "
    "start another run until the budget resets at 00:00 UTC. Everything "
    "already analysed stays readable, and no sign-in is involved."
)
SESSION_CAP_MESSAGE = (
    "This browser has already started the maximum number of analyses this "
    "public demo allows. Existing projects stay readable."
)
UNAVAILABLE_MESSAGE = (
    "Live analysis is switched off on this server right now. Completed "
    "projects and the published example are still readable."
)


class WorkspaceSpendControls:
    """Per-visitor and global run limits backed by SQLite files on the data volume."""

    def __init__(self, root: Path, policy: WorkspaceSpendPolicy, rate_secret: str):
        self.root = Path(root).resolve()
        self.policy = policy
        self.root.mkdir(parents=True, exist_ok=True)
        self._ledger = GuestBudgetLedger(self.root / "workspace_budget.sqlite3")
        self._limiter = GuestRequestRateLimiter(
            self.root / "workspace_requests.sqlite3", rate_secret
        )

    def require_live_analysis(self) -> None:
        if not self.policy.live_analysis_enabled:
            raise WorkspaceSpendLimitError(UNAVAILABLE_MESSAGE)

    def admit(self, client_identifier: str) -> None:
        """Refuse a visitor who already started too many runs in the window."""
        try:
            self._limiter.admit(client_identifier, self.policy)
        except PublicExampleError as error:
            raise WorkspaceSpendLimitError(RATE_LIMITED_MESSAGE) from error

    def reserve(self, project_id: str, session_id: str) -> None:
        """Reserve this run's worst-case cost against the day's shared budget."""
        try:
            self._ledger.reserve(project_id, session_id, self.policy)
        except PublicExampleError as error:
            message = str(error)
            if "session" in message.lower():
                raise WorkspaceSpendLimitError(SESSION_CAP_MESSAGE) from error
            raise WorkspaceSpendLimitError(DAILY_CAP_MESSAGE) from error

    def usage(self) -> dict:
        """Today's reservations and window attempts, for a public limits endpoint."""
        utc_day = datetime.now(UTC).date().isoformat()
        window_start = (
            datetime.now(UTC)
            - timedelta(minutes=self.policy.ip_rate_window_minutes)
        ).isoformat()
        with sqlite3.connect(self._ledger.database_path, timeout=10) as connection:
            reserved_cents, runs_today = connection.execute(
                """
                SELECT COALESCE(SUM(reserved_cents), 0), COUNT(*)
                FROM guest_budget_reservations WHERE utc_day = ?
                """,
                (utc_day,),
            ).fetchone()
        with sqlite3.connect(self._limiter.database_path, timeout=10) as connection:
            attempts = connection.execute(
                "SELECT COUNT(*) FROM guest_request_attempts WHERE attempted_at >= ?",
                (window_start,),
            ).fetchone()[0]
        return {
            "utc_day": utc_day,
            "runs_started_today": runs_today,
            "reserved_today_usd": round(reserved_cents / 100, 2),
            "daily_budget_usd": self.policy.global_daily_budget_usd,
            "run_budget_usd": self.policy.max_budget_usd,
            "runs_per_visitor_per_window": self.policy.max_attempts_per_ip_window,
            "visitor_window_minutes": self.policy.ip_rate_window_minutes,
            "attempts_in_window_all_visitors": attempts,
            "sign_in_required": False,
        }
