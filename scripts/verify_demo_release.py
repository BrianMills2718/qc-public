#!/usr/bin/env python3
"""Cold-start, mutate, reset, restart, and browser-verify the local demo."""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import platform
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.demo_release import verify_demo_release
from qc_clean.core.persistence.project_store import ProjectStore
from scripts.prepare_demo_release import prepare
from scripts.verify_analysis_workspace_ui import verify as verify_workspace


DEFAULT_OUTPUT = Path("test_output/demo_release_verification")
SECRET_ENV_NAMES = (
    "OPENROUTER_API_KEY",
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
)


@dataclass
class RunningDemo:
    process: subprocess.Popen
    log_handle: BinaryIO
    readiness_seconds: float


def _free_port() -> int:
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        return int(server.getsockname()[1])


def _start_server(
    output_dir: Path,
    *,
    port: int,
    log_path: Path,
) -> RunningDemo:
    environment = os.environ.copy()
    for name in SECRET_ENV_NAMES:
        environment.pop(name, None)
    environment.update(
        {
            "QC_PROJECTS_DIR": str((output_dir / "projects").resolve()),
            "SERVER_HOST": "127.0.0.1",
            "SERVER_PORT": str(port),
            "BACKGROUND_PROCESSING_ENABLED": "false",
            "PYTHONPATH": str(REPO_ROOT),
        }
    )
    log_handle = log_path.open("ab")
    started = time.perf_counter()
    process = subprocess.Popen(
        [sys.executable, "start_server.py"],
        cwd=REPO_ROOT,
        env=environment,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
    )
    deadline = started + 15
    health_url = f"http://127.0.0.1:{port}/health"
    while time.perf_counter() < deadline:
        if process.poll() is not None:
            log_handle.flush()
            failure_log = log_path.read_text(encoding="utf-8")
            log_handle.close()
            raise RuntimeError(f"Demo server exited during startup:\n{failure_log}")
        try:
            with urllib.request.urlopen(health_url, timeout=0.5) as response:
                if response.status == 200:
                    readiness_seconds = time.perf_counter() - started
                    if readiness_seconds > 15:
                        raise RuntimeError(
                            f"Demo server readiness exceeded 15 seconds: "
                            f"{readiness_seconds:.3f}"
                        )
                    return RunningDemo(process, log_handle, readiness_seconds)
        except OSError:
            time.sleep(0.1)
    process.send_signal(signal.SIGINT)
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
    log_handle.close()
    raise RuntimeError("Demo server did not become healthy within 15 seconds")


def _stop_server(running: RunningDemo) -> None:
    if running.process.poll() is None:
        running.process.send_signal(signal.SIGINT)
        try:
            running.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            running.process.kill()
            running.process.wait(timeout=5)
    running.log_handle.close()


def _assert_demo_redirect(port: int) -> None:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    connection.request("GET", "/demo")
    response = connection.getresponse()
    response.read()
    connection.close()
    if response.status != 307:
        raise AssertionError(f"/demo returned {response.status}, expected 307")
    if response.getheader("location") != "/graph/reviewer-demo?view=walkthrough":
        raise AssertionError("/demo redirect target drifted")


def _read_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.loads(response.read())


def _source_revision() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def verify_release(output_dir: Path) -> dict:
    root = output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)
    prepare(root)
    initial = verify_demo_release(root)
    port = _free_port()
    log_path = root / "server.log"
    log_path.write_text("", encoding="utf-8")
    first_server = _start_server(root, port=port, log_path=log_path)
    try:
        _assert_demo_redirect(port)
        browser_result = verify_workspace(
            f"http://127.0.0.1:{port}/graph/reviewer-demo?view=walkthrough",
            root / "browser",
        )
        mutated = ProjectStore(root / "projects").load("reviewer-demo")
        if mutated.analysis_subject_configuration is None:
            raise AssertionError("Browser flow removed analysis-subject configuration")
        if mutated.analysis_subject_configuration.cases[0].label != "Avery reviewed":
            raise AssertionError("Browser flow did not persist its case-label mutation")
    finally:
        _stop_server(first_server)

    prepare(root)
    reset = verify_demo_release(root)
    restored = ProjectStore(root / "projects").load("reviewer-demo")
    if restored.analysis_subject_configuration is None:
        raise AssertionError("Reset project lacks analysis-subject configuration")
    if restored.analysis_subject_configuration.cases[0].label != "Avery":
        raise AssertionError("Demo reset did not restore the canonical Avery label")
    if restored.saved_evidence_queries:
        raise AssertionError("Demo reset retained saved query state")

    second_port = _free_port()
    second_server = _start_server(
        root,
        port=second_port,
        log_path=log_path,
    )
    try:
        _assert_demo_redirect(second_port)
        subjects = _read_json(
            f"http://127.0.0.1:{second_port}/projects/reviewer-demo/analysis-subjects"
        )
        avery = next(
            item
            for item in subjects["configuration"]["cases"]
            if item["id"] == "case-avery"
        )
        if avery["label"] != "Avery":
            raise AssertionError("Restarted API did not read the reset state")
    finally:
        _stop_server(second_server)

    server_log = log_path.read_text(encoding="utf-8")
    unexplained = [
        line
        for line in server_log.splitlines()
        if "ERROR" in line or "Traceback" in line
    ]
    if unexplained:
        raise AssertionError("Demo server log contains errors:\n" + "\n".join(unexplained))

    report = {
        "schema_version": 1,
        "status": "passed",
        "capability_id": "qualitative_coding.local_demo",
        "profile": "ui_action",
        "observed_at": datetime.now(timezone.utc).isoformat(),
        "source_revision": _source_revision(),
        "target_environment": {
            "kind": "local_process",
            "platform": platform.platform(),
            "python": platform.python_version(),
            "browser": browser_result["browser"],
        },
        "graph_asset_sha256": hashlib.sha256(
            (
                REPO_ROOT
                / "qc_clean/plugins/api/vendor/cytoscape-3.30.4.min.js"
            ).read_bytes()
        ).hexdigest(),
        "reproduction_command": (
            f"make verify-demo-release OUTPUT={output_dir}"
        ),
        "credential_free": True,
        "network_required": False,
        "browser_network_policy": browser_result["network_policy"],
        "entry_path": "/demo",
        "initial_verification": initial.model_dump(mode="json"),
        "reset_verification": reset.model_dump(mode="json"),
        "first_server_readiness_seconds": round(
            first_server.readiness_seconds, 6
        ),
        "second_server_readiness_seconds": round(
            second_server.readiness_seconds, 6
        ),
        "first_interactive_seconds": browser_result["initial_load_seconds"],
        "desktop_viewport": browser_result["desktop_viewport"],
        "mobile_viewport": browser_result["mobile_viewport"],
        "browser_artifacts": browser_result["artifacts"],
        "server_log": str(log_path),
    }
    report_path = root / "verification_report.json"
    report_path.write_text(
        json.dumps(report, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    print(json.dumps(verify_release(args.output), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
