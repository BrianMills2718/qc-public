#!/usr/bin/env python3
"""Download, verify, and prepare the fixed Open Science demo sample."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_demo import (
    DEMO_TRANSCRIPT_IDS,
    prepare_open_science_demo,
)
from qc_clean.core.open_science_interview_comparator import (
    CSV_FILENAME,
    CSV_MD5,
    TRANSCRIPT_MD5S,
    ZENODO_VERSION_DOI,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.schemas.domain import ProjectState
from scripts.build_reviewer_demo import build_reviewer_demo


RECORD_URL = "https://zenodo.org/api/records/17630137"


def _download(url: str, destination: Path) -> None:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "qualitative-coding-open-science-demo/1"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        with destination.open("wb") as handle:
            shutil.copyfileobj(response, handle)


def _require_digest(path: Path, algorithm: str, expected: str) -> None:
    digest = hashlib.new(algorithm, path.read_bytes()).hexdigest()
    if digest != expected:
        raise ValueError(
            f"{path.name} {algorithm.upper()} drift: expected {expected}, got {digest}"
        )


def install_integrated_reviewer_demo(
    output: Path,
    projects_dir: Path,
) -> ProjectState:
    """Build and install the deterministic advanced-workflow fixture."""
    reviewer_manifest = build_reviewer_demo(output / "reviewer_demo")
    reviewer_state = ProjectState.model_validate_json(
        Path(reviewer_manifest["project_state"]).read_bytes()
    )
    ProjectStore(projects_dir).save(reviewer_state)
    return reviewer_state


def prepare(output: Path) -> None:
    projects_dir = output / "projects"
    comparison_dir = output / "comparison"
    downloads_dir = output / "downloads"
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="qc-open-science-demo-") as temporary:
        staging = Path(temporary)
        live_metadata = staging / "zenodo-17630137-live.json"
        metadata = staging / "zenodo-17630137.json"
        _download(RECORD_URL, live_metadata)
        payload = json.loads(live_metadata.read_text(encoding="utf-8"))
        if payload.get("doi") != ZENODO_VERSION_DOI:
            raise ValueError(
                f"Zenodo DOI drift: expected {ZENODO_VERSION_DOI}, got {payload.get('doi')}"
            )
        files = {item["key"]: item for item in payload["files"]}
        selected = [f"{value}.txt" for value in DEMO_TRANSCRIPT_IDS] + [CSV_FILENAME]
        canonical_files = []
        for filename in selected:
            if filename not in files:
                raise ValueError(f"Zenodo record is missing required file: {filename}")
            expected_md5 = CSV_MD5 if filename == CSV_FILENAME else TRANSCRIPT_MD5S[filename]
            if files[filename].get("checksum") != f"md5:{expected_md5}":
                raise ValueError(f"Zenodo metadata checksum drift for {filename}")
            canonical_files.append(
                {
                    "key": filename,
                    "checksum": files[filename]["checksum"],
                    "size": files[filename]["size"],
                }
            )
        metadata.write_text(
            json.dumps(
                {"doi": ZENODO_VERSION_DOI, "files": canonical_files},
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ),
            encoding="utf-8",
        )
        metadata_sha256 = hashlib.sha256(metadata.read_bytes()).hexdigest()
        source_dir = staging / "source"
        source_dir.mkdir()
        for filename in selected:
            target = source_dir / filename
            _download(files[filename]["links"]["self"], target)
            expected_md5 = CSV_MD5 if filename == CSV_FILENAME else TRANSCRIPT_MD5S[filename]
            _require_digest(target, "md5", expected_md5)

        downloads_dir.mkdir(parents=True, exist_ok=True)
        for path in [metadata, *sorted(source_dir.iterdir())]:
            shutil.copy2(path, downloads_dir / path.name)
        manifest = prepare_open_science_demo(
            source_dir,
            metadata,
            expected_metadata_sha256=metadata_sha256,
            store=ProjectStore(projects_dir),
            demo_dir=comparison_dir,
        )
    install_integrated_reviewer_demo(output, projects_dir)
    print(f"Prepared {manifest.project_id}")
    print(f"  documents: {len(manifest.transcript_ids)}")
    print(f"  segments: {manifest.segment_count}")
    print(
        "  human comparison applications (separate): "
        f"{manifest.human_application_count}"
    )
    print(f"  projects: {projects_dir}")
    print(f"  comparison: {comparison_dir}")
    print("  integrated fixture: reviewer-demo")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("test_output/open_science_demo"),
    )
    args = parser.parse_args()
    prepare(args.output.resolve())


if __name__ == "__main__":
    main()
