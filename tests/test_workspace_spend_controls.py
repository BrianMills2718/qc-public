"""Sign-in-free spend limits on the publicly reachable workspace surface.

These cover the thing that makes a no-login public workspace safe to run: one
visitor cannot start unlimited analyses, all visitors together cannot exceed a
day's budget, and a refused visitor is told plainly what happened.
"""

from __future__ import annotations

import secrets

import pytest

from qc_clean.core.workspace_spend_controls import (
    DAILY_CAP_MESSAGE,
    RATE_LIMITED_MESSAGE,
    SESSION_CAP_MESSAGE,
    UNAVAILABLE_MESSAGE,
    WORKSPACE_DAILY_CAP_USD,
    WORKSPACE_RUN_CAP_USD,
    WorkspaceSpendControls,
    WorkspaceSpendLimitError,
    WorkspaceSpendPolicy,
)

SECRET = secrets.token_urlsafe(48)


def _controls(tmp_path, **policy_overrides) -> WorkspaceSpendControls:
    policy = WorkspaceSpendPolicy(**policy_overrides)
    return WorkspaceSpendControls(tmp_path / "spend", policy, SECRET)


def test_policy_ceilings_cannot_be_raised_by_an_operator_env(monkeypatch) -> None:
    """Env knobs may lower the caps; nothing may raise them past the constants."""
    monkeypatch.setenv("QC_WORKSPACE_RUN_CAP_USD", "50.00")
    with pytest.raises(ValueError):
        WorkspaceSpendPolicy.from_environment()

    monkeypatch.setenv("QC_WORKSPACE_RUN_CAP_USD", "1.00")
    monkeypatch.setenv("QC_WORKSPACE_DAILY_CAP_USD", "999.00")
    with pytest.raises(ValueError):
        WorkspaceSpendPolicy.from_environment()

    monkeypatch.setenv("QC_WORKSPACE_DAILY_CAP_USD", "3.00")
    monkeypatch.setenv("QC_WORKSPACE_MAX_IP_ATTEMPTS", "2")
    policy = WorkspaceSpendPolicy.from_environment()
    assert policy.max_budget_usd == 1.00
    assert policy.global_daily_budget_usd == 3.00
    assert policy.max_attempts_per_ip_window == 2
    assert WorkspaceSpendPolicy().max_budget_usd == WORKSPACE_RUN_CAP_USD
    assert WorkspaceSpendPolicy().global_daily_budget_usd == WORKSPACE_DAILY_CAP_USD


def test_daily_budget_must_cover_one_run() -> None:
    with pytest.raises(ValueError):
        WorkspaceSpendPolicy(max_budget_usd=5.00, global_daily_budget_usd=1.00)


def test_one_visitor_is_refused_after_the_hourly_limit(tmp_path) -> None:
    controls = _controls(tmp_path, max_attempts_per_ip_window=2)

    controls.admit("203.0.113.7")
    controls.admit("203.0.113.7")
    with pytest.raises(WorkspaceSpendLimitError) as refusal:
        controls.admit("203.0.113.7")

    assert str(refusal.value) == RATE_LIMITED_MESSAGE
    # A different visitor is unaffected: the limit is per visitor, not global.
    controls.admit("198.51.100.4")


def test_visitor_addresses_are_never_stored_in_the_clear(tmp_path) -> None:
    controls = _controls(tmp_path)
    controls.admit("203.0.113.7")

    stored = (tmp_path / "spend" / "workspace_requests.sqlite3").read_bytes()
    assert b"203.0.113.7" not in stored


def test_all_visitors_together_cannot_exceed_the_daily_budget(tmp_path) -> None:
    controls = _controls(
        tmp_path, max_budget_usd=1.00, global_daily_budget_usd=2.00
    )

    controls.reserve("project-a", "session-1")
    controls.reserve("project-b", "session-2")
    with pytest.raises(WorkspaceSpendLimitError) as refusal:
        controls.reserve("project-c", "session-3")

    assert str(refusal.value) == DAILY_CAP_MESSAGE


def test_one_browser_is_refused_after_its_session_run_limit(tmp_path) -> None:
    controls = _controls(
        tmp_path,
        max_budget_usd=1.00,
        global_daily_budget_usd=15.00,
        max_runs_per_session=2,
    )

    controls.reserve("project-a", "session-1")
    controls.reserve("project-b", "session-1")
    with pytest.raises(WorkspaceSpendLimitError) as refusal:
        controls.reserve("project-c", "session-1")

    assert str(refusal.value) == SESSION_CAP_MESSAGE


def test_retrying_the_same_project_does_not_charge_the_day_twice(tmp_path) -> None:
    """Retry resumes an already-reserved run, so the day's budget is unchanged."""
    controls = _controls(
        tmp_path, max_budget_usd=1.00, global_daily_budget_usd=2.00
    )

    controls.reserve("project-a", "session-1")
    before = controls.usage()["reserved_today_usd"]
    controls.reserve("project-a", "session-1")

    assert controls.usage()["reserved_today_usd"] == before
    # The day still has room for the one other run its budget allows.
    controls.reserve("project-b", "session-2")


def test_live_analysis_can_be_switched_off_with_a_plain_message(tmp_path) -> None:
    controls = _controls(tmp_path, live_analysis_enabled=False)

    with pytest.raises(WorkspaceSpendLimitError) as refusal:
        controls.require_live_analysis()

    assert str(refusal.value) == UNAVAILABLE_MESSAGE


def test_refusal_messages_name_no_sign_in_step(tmp_path) -> None:
    """A public demo must never answer a cap by telling someone to log in."""
    for message in (
        RATE_LIMITED_MESSAGE,
        DAILY_CAP_MESSAGE,
        SESSION_CAP_MESSAGE,
        UNAVAILABLE_MESSAGE,
    ):
        lowered = message.lower()
        assert "log in" not in lowered
        assert "sign up" not in lowered
        assert "account" not in lowered
        assert "password" not in lowered


def test_usage_reports_today_without_requiring_a_sign_in(tmp_path) -> None:
    controls = _controls(tmp_path, max_budget_usd=1.00)
    controls.admit("203.0.113.7")
    controls.reserve("project-a", "session-1")

    usage = controls.usage()

    assert usage["runs_started_today"] == 1
    assert usage["reserved_today_usd"] == 1.00
    assert usage["attempts_in_window_all_visitors"] == 1
    assert usage["sign_in_required"] is False


def test_a_missing_rate_secret_refuses_to_start(tmp_path) -> None:
    """Fail loudly rather than serve an uncapped public analysis button."""
    with pytest.raises(Exception):
        WorkspaceSpendControls(tmp_path / "spend", WorkspaceSpendPolicy(), "short")
