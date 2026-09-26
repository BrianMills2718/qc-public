from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

import pytest

import qc_cli

from qc_clean.core.open_science_interview_comparator import (
    CSV_FILENAME,
    CSV_FIELDS,
    OpenScienceInterviewComparatorBundle,
    build_open_science_interview_comparator,
    verify_open_science_interview_comparator_bundle,
    write_open_science_interview_comparator_bundle,
)
from scripts import (
    build_open_science_interview_comparator as build_script,
    verify_open_science_interview_comparator as verify_script,
)


TRANSCRIPT_IDS = ("A02", "A03")


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - official checksum


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=CSV_FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)


def _row(
    filename: str,
    category: str,
    selection: str,
    *,
    start: str = "10",
    end: str = "20",
) -> dict[str, str]:
    return {
        "file": filename,
        "code category": category,
        "created by": "fixture coder",
        "created at": "2025-01-01T00:00:00+00:00",
        "last update": "",
        "start pos": start,
        "end pos": end,
        "selection": selection,
    }


def _fixture(tmp_path: Path) -> tuple[Path, Path, dict[str, str], dict[str, int]]:
    source = tmp_path / "source"
    source.mkdir(parents=True)
    (source / "A02.txt").write_text(
        'Interviewer: “Open   science”—works.\nA02: repeated target.\nA02: repeated target.',
        encoding="utf-8",
    )
    (source / "A03.txt").write_text(
        "Interviewer: A unique second passage.", encoding="utf-8"
    )
    rows = [
        _row("A02.txt", "openness", '"Open science"-works.'),
        _row("A02.txt", "practice", '"Open science"-works.'),
        _row("A02.txt", "ambiguous", "repeated target."),
        _row("A03.txt", "missing", "not in the transcript"),
    ]
    _write_csv(source / CSV_FILENAME, rows)

    checksums = {f"{value}.txt": _md5(source / f"{value}.txt") for value in TRANSCRIPT_IDS}
    metadata = {
        "doi": "10.5281/zenodo.fixture",
        "files": [
            *[
                {
                    "key": filename,
                    "checksum": f"md5:{checksum}",
                    "size": (source / filename).stat().st_size,
                }
                for filename, checksum in checksums.items()
            ],
            {
                "key": CSV_FILENAME,
                "checksum": f"md5:{_md5(source / CSV_FILENAME)}",
                "size": (source / CSV_FILENAME).stat().st_size,
            },
        ],
    }
    metadata_path = tmp_path / "metadata.json"
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    counts = {
        "document_count": 2,
        "input_annotation_count": 4,
        "human_category_count": 4,
        "accepted_application_count": 2,
        "exclusion_count": 2,
    }
    return source, metadata_path, checksums, counts


def _build_fixture(tmp_path: Path):
    source, metadata, checksums, counts = _fixture(tmp_path)
    return build_open_science_interview_comparator(
        source,
        metadata,
        expected_metadata_sha256=_sha256(metadata),
        expected_csv_md5=_md5(source / CSV_FILENAME),
        expected_transcript_md5s=checksums,
        transcript_ids=TRANSCRIPT_IDS,
        expected_doi="10.5281/zenodo.fixture",
        expected_counts=counts,
    )


def test_build_has_exact_anchors_multicode_and_source_gold_separation(
    tmp_path: Path,
) -> None:
    bundle = _build_fixture(tmp_path)

    assert len(bundle.project_state["corpus"]["documents"]) == 2
    assert bundle.project_state["codebook"]["codes"] == []
    assert bundle.project_state["code_applications"] == []
    assert bundle.project_state["claims"] == []
    state_text = json.dumps(bundle.project_state, sort_keys=True)
    assert "openness" not in state_text
    assert "practice" not in state_text

    package = bundle.human_analysis
    assert package["counts"] == {
        "accepted_application_count": 2,
        "document_count": 2,
        "exclusion_count": 2,
        "human_category_count": 4,
        "input_annotation_count": 4,
    }
    applications = package["applications"]
    assert applications[0]["start_char"] == applications[1]["start_char"]
    assert applications[0]["end_char"] == applications[1]["end_char"]
    assert applications[0]["code_id"] != applications[1]["code_id"]
    document = bundle.project_state["corpus"]["documents"][0]
    for application in applications:
        assert (
            document["content"][application["start_char"] : application["end_char"]]
            == application["quote_text"]
        )
    assert {row["reason"] for row in package["exclusions"]} == {
        "non_unique_or_missing_normalized_match"
    }
    assert all("selection" not in row for row in package["exclusions"])


def test_write_verify_no_overwrite_and_reproducible(tmp_path: Path) -> None:
    bundle = _build_fixture(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_report = write_open_science_interview_comparator_bundle(bundle, first)
    second_report = write_open_science_interview_comparator_bundle(bundle, second)

    assert first_report["files"] == second_report["files"]
    assert verify_open_science_interview_comparator_bundle(first)["status"] == "ok"
    assert verify_open_science_interview_comparator_bundle(second)["status"] == "ok"
    with pytest.raises(ValueError, match="already exists"):
        write_open_science_interview_comparator_bundle(bundle, first)


@pytest.mark.parametrize(
    "mutation", ["hash", "extra", "encoding", "header", "duplicate", "surplus"]
)
def test_malformed_inputs_fail_before_output(tmp_path: Path, mutation: str) -> None:
    source, metadata, checksums, counts = _fixture(tmp_path)
    expected_csv_md5 = _md5(source / CSV_FILENAME)
    if mutation == "hash":
        checksums["A02.txt"] = "0" * 32
    elif mutation == "extra":
        (source / "A04.txt").write_text("unexpected", encoding="utf-8")
    elif mutation == "encoding":
        (source / "A02.txt").write_bytes(b"\xff\xfe")
        checksums["A02.txt"] = _md5(source / "A02.txt")
    elif mutation == "header":
        (source / CSV_FILENAME).write_text("wrong;header\n1;2\n", encoding="utf-8")
        expected_csv_md5 = _md5(source / CSV_FILENAME)
    elif mutation == "duplicate":
        with (source / CSV_FILENAME).open("a", encoding="utf-8") as handle:
            handle.write(
                "A02.txt;openness;fixture coder;2025-01-01T00:00:00+00:00;;10;20;"
                '"""Open science""-works."\n'
            )
        expected_csv_md5 = _md5(source / CSV_FILENAME)
    elif mutation == "surplus":
        with (source / CSV_FILENAME).open("a", encoding="utf-8") as handle:
            handle.write("A02.txt;extra;fixture;date;;1;2;passage;surplus\n")
        expected_csv_md5 = _md5(source / CSV_FILENAME)

    with pytest.raises(ValueError):
        build_open_science_interview_comparator(
            source,
            metadata,
            expected_metadata_sha256=_sha256(metadata),
            expected_csv_md5=expected_csv_md5,
            expected_transcript_md5s=checksums,
            transcript_ids=TRANSCRIPT_IDS,
            expected_doi="10.5281/zenodo.fixture",
            expected_counts=counts,
        )


def test_count_drift_and_tampered_bundle_fail(tmp_path: Path) -> None:
    source, metadata, checksums, counts = _fixture(tmp_path)
    counts["accepted_application_count"] = 3
    with pytest.raises(ValueError, match="count drift"):
        build_open_science_interview_comparator(
            source,
            metadata,
            expected_metadata_sha256=_sha256(metadata),
            expected_csv_md5=_md5(source / CSV_FILENAME),
            expected_transcript_md5s=checksums,
            transcript_ids=TRANSCRIPT_IDS,
            expected_doi="10.5281/zenodo.fixture",
            expected_counts=counts,
        )

    output = tmp_path / "bundle"
    write_open_science_interview_comparator_bundle(_build_fixture(tmp_path / "other"), output)
    human_path = output / "human_analysis.json"
    human_path.write_text(human_path.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_open_science_interview_comparator_bundle(output)


def test_nested_package_schema_forbids_extras(tmp_path: Path) -> None:
    bundle = _build_fixture(tmp_path)
    human = json.loads(json.dumps(bundle.human_analysis))
    human["adjudication"]["unexpected"] = True
    malformed = OpenScienceInterviewComparatorBundle(
        project_state=bundle.project_state,
        human_analysis=human,
        source_manifest=bundle.source_manifest,
    )
    with pytest.raises(ValueError, match="unexpected"):
        write_open_science_interview_comparator_bundle(
            malformed, tmp_path / "malformed-bundle"
        )


def test_build_and_verify_scripts_report_errors(monkeypatch, capsys) -> None:
    def fail_build(*args, **kwargs):
        raise ValueError("frozen failure")

    monkeypatch.setattr(build_script, "build_open_science_interview_comparator", fail_build)
    assert build_script.main(["source", "metadata", "output"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "error",
        "error": "frozen failure",
    }

    monkeypatch.setattr(
        verify_script,
        "verify_open_science_interview_comparator_bundle",
        lambda path: (_ for _ in ()).throw(ValueError("tampered")),
    )
    assert verify_script.main(["bundle"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "error",
        "error": "tampered",
    }


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            build_script,
            ["build-open-science-interview-comparator", "source", "metadata", "output"],
            ["source", "metadata", "output"],
        ),
        (
            verify_script,
            ["verify-open-science-interview-comparator", "bundle"],
            ["bundle"],
        ),
    ],
)
def test_qc_cli_open_science_surfaces_forward_exact_arguments(
    monkeypatch, script_module, command, expected
) -> None:
    captured = {}

    def fake_main(argv):
        captured["argv"] = argv
        return 0

    monkeypatch.setattr(script_module, "main", fake_main)
    monkeypatch.setattr(sys, "argv", ["qc_cli.py", *command])
    assert qc_cli.main() == 0
    assert captured["argv"] == expected


def test_committed_aggregate_record_matches_verified_local_run() -> None:
    root = Path(
        "docs/benchmarks/open_science_interview_comparator_adapter_2026_07_22"
    )
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["selection"] == {
        "rule": "A02-A26 English transcripts; A01 excluded because it is German",
        "document_count": 25,
        "segment_count": 647,
        "input_annotation_count": 799,
        "human_category_count": 39,
        "accepted_application_count": 758,
        "exclusion_count": 41,
    }
    assert summary["outputs"]["bundle_verifier_passed"] is True
    assert summary["outputs"]["all_accepted_spans_round_trip"] is True
    assert summary["outputs"]["clean_rebuild_byte_identical"] is True
    assert summary["outputs"]["pipeline_has_run"] is False
    assert all(value is False for value in summary["claims"].values())
    assert summary["release"]["classification"] == "aggregate_only"
    assert all(
        value is False
        for key, value in summary["release"].items()
        if key != "classification"
    )


def test_committed_record_contains_no_unit_level_artifacts() -> None:
    root = Path(
        "docs/benchmarks/open_science_interview_comparator_adapter_2026_07_22"
    )
    assert {path.name for path in root.iterdir()} == {"README.md", "run_summary.json"}
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    keys = set()

    def collect_keys(value):
        if isinstance(value, dict):
            keys.update(value)
            for child in value.values():
                collect_keys(child)
        elif isinstance(value, list):
            for child in value:
                collect_keys(child)

    collect_keys(summary)
    assert not ({"quote_text", "human_codes", "applications", "exclusions"} & keys)
