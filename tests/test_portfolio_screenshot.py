"""Integrity checks for the committed synthetic review UI screenshot."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import struct


REPO_ROOT = Path(__file__).resolve().parents[1]
SIDECAR_PATH = (
    REPO_ROOT
    / "docs"
    / "portfolio"
    / "screenshots"
    / "reviewer_demo_review_ui.json"
)
ABDUCTIVE_SIDECAR_PATH = (
    REPO_ROOT
    / "docs"
    / "portfolio"
    / "screenshots"
    / "reviewer_demo_abductive_candidates.json"
)


def test_reviewer_demo_screenshot_provenance_is_bound() -> None:
    metadata = json.loads(SIDECAR_PATH.read_text(encoding="utf-8"))
    screenshot_path = SIDECAR_PATH.parent / metadata["screenshot_file"]
    project_state_path = (SIDECAR_PATH.parent / metadata["project_state_file"]).resolve()
    screenshot = screenshot_path.read_bytes()
    project_state = project_state_path.read_bytes()

    assert set(metadata) == {
        "schema_version",
        "package_type",
        "screenshot_file",
        "screenshot_sha256",
        "screenshot_size_bytes",
        "width_px",
        "height_px",
        "captured_at",
        "route",
        "project_id",
        "project_state_file",
        "project_state_sha256",
        "capture",
        "visible_checks",
        "caveats",
    }
    assert metadata["schema_version"] == 1
    assert metadata["package_type"] == "qualitative_coding.portfolio_ui_screenshot"
    assert metadata["project_id"] == "reviewer-demo"
    assert metadata["route"] == "http://127.0.0.1:8002/review/reviewer-demo"
    assert hashlib.sha256(screenshot).hexdigest() == metadata["screenshot_sha256"]
    assert len(screenshot) == metadata["screenshot_size_bytes"]
    assert hashlib.sha256(project_state).hexdigest() == metadata["project_state_sha256"]
    assert screenshot[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", screenshot[16:24])
    assert (width, height) == (metadata["width_px"], metadata["height_px"])
    assert metadata["capture"] == {
        "browser": "Google Chrome",
        "browser_version": "150.0.7871.130",
        "mode": "headless=new",
        "device_scale_factor": 1,
        "hide_scrollbars": True,
        "viewport": "1440x1200",
    }
    assert "Start here" in metadata["visible_checks"]
    assert any("synthetic fixture" in caveat for caveat in metadata["caveats"])
    assert any("not model-quality" in caveat for caveat in metadata["caveats"])


def test_abductive_candidate_screenshot_provenance_is_bound() -> None:
    metadata = json.loads(ABDUCTIVE_SIDECAR_PATH.read_text(encoding="utf-8"))
    screenshot_path = ABDUCTIVE_SIDECAR_PATH.parent / metadata["screenshot_file"]
    project_state_path = (
        ABDUCTIVE_SIDECAR_PATH.parent / metadata["project_state_file"]
    ).resolve()
    screenshot = screenshot_path.read_bytes()
    project_state = project_state_path.read_bytes()

    assert set(metadata) == {
        "schema_version",
        "package_type",
        "screenshot_file",
        "screenshot_sha256",
        "screenshot_size_bytes",
        "width_px",
        "height_px",
        "captured_at",
        "route",
        "project_id",
        "review_mode",
        "project_state_file",
        "project_state_sha256",
        "capture",
        "visible_checks",
        "caveats",
    }
    assert metadata["schema_version"] == 1
    assert metadata["package_type"] == "qualitative_coding.portfolio_ui_screenshot"
    assert metadata["project_id"] == "reviewer-demo"
    assert metadata["review_mode"] == "abductive_candidates"
    assert metadata["route"] == "http://127.0.0.1:8010/review/reviewer-demo"
    assert hashlib.sha256(screenshot).hexdigest() == metadata["screenshot_sha256"]
    assert len(screenshot) == metadata["screenshot_size_bytes"]
    assert hashlib.sha256(project_state).hexdigest() == metadata["project_state_sha256"]
    assert screenshot[:8] == b"\x89PNG\r\n\x1a\n"
    width, height = struct.unpack(">II", screenshot[16:24])
    assert (width, height) == (metadata["width_px"], metadata["height_px"])
    assert metadata["capture"] == {
        "browser": "Google Chrome",
        "browser_version": "150.0.7871.130",
        "mode": "headless=new",
        "device_scale_factor": 1,
        "requested_window": "1440x1400",
        "captured_viewport": "1424x1305",
        "activation": "Chrome DevTools Protocol button click",
    }
    assert "Abductive Candidates" in metadata["visible_checks"]
    assert "Mechanism" in metadata["visible_checks"]
    assert "Rival explanations" in metadata["visible_checks"]
    assert "Observable implications" in metadata["visible_checks"]
    assert "Evidence gaps" in metadata["visible_checks"]
    assert any("synthetic fixture" in caveat for caveat in metadata["caveats"])
    assert any("not candidate-quality" in caveat for caveat in metadata["caveats"])
