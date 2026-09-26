from __future__ import annotations

from dataclasses import dataclass

import pytest

from scripts.verify_public_demo_ui import _wait_for_live_analysis


@dataclass
class _Response:
    payload: dict[str, str]
    ok: bool = True
    status: int = 200

    def json(self) -> dict[str, str]:
        return self.payload


class _Request:
    def __init__(self, statuses: list[str]) -> None:
        self._statuses = iter(statuses)
        self.urls: list[str] = []

    def get(self, url: str) -> _Response:
        self.urls.append(url)
        return _Response({"status": next(self._statuses)})


class _Page:
    def __init__(self, statuses: list[str]) -> None:
        self.context = type("Context", (), {"request": _Request(statuses)})()
        self.waits: list[int] = []

    def wait_for_timeout(self, milliseconds: int) -> None:
        self.waits.append(milliseconds)


def test_live_verifier_polls_json_until_completion() -> None:
    page = _Page(["pending", "running", "completed"])

    _wait_for_live_analysis(
        page, "https://demo.example/public/analyses/guest-1", poll_interval_ms=7
    )

    assert page.context.request.urls == [
        "https://demo.example/public/analyses/guest-1"
    ] * 3
    assert page.waits == [7, 7]


def test_live_verifier_fails_loud_on_terminal_failure() -> None:
    page = _Page(["failed"])

    with pytest.raises(AssertionError, match="canary failed"):
        _wait_for_live_analysis(page, "https://demo.example/status")
