from __future__ import annotations

import csv
import hashlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

import qc_cli
from qc_clean.core.xai_fungi_transfer_adapter import (
    CODEBOOK_FIELDS,
    CONTEXT_COLUMNS,
    PROBLEM_FIELDS,
    QUESTION_FIELDS,
    SLIDE_FIELDS,
    SUMMARY_FIELDS,
    TRANSCRIPT_FIELDS,
    XAIFungiTransferBundle,
    build_xai_fungi_transfer_bundle,
    verify_xai_fungi_transfer_bundle,
    write_xai_fungi_transfer_bundle,
)
from scripts import (
    build_xai_fungi_transfer_adapter as build_script,
    verify_xai_fungi_transfer_adapter as verify_script,
)


def _md5(path: Path) -> str:
    return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - release checksum


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _fixture(
    tmp_path: Path,
) -> tuple[Path, dict[str, str], dict[str, int]]:
    root = tmp_path / "source"
    root.mkdir(parents=True)
    _write_csv(
        root / "CODEBOOK.csv",
        CODEBOOK_FIELDS,
        [
            {"code": "trust", "memo": "Trust in explanations"},
            {"code": "trust > evidence", "memo": "Evidence supporting trust"},
        ],
    )
    slides = [
        {
            "slide_id": f"__S{index}__",
            "maxqda_theme": theme,
            "slide_name": f"slide-{index}",
            "comment": "",
        }
        for index, theme in enumerate(CONTEXT_COLUMNS, start=1)
    ]
    _write_csv(root / "SLIDES.csv", SLIDE_FIELDS, slides)
    _write_csv(
        root / "QUESTIONS.csv",
        QUESTION_FIELDS,
        [
            {
                "question_id": "__Q1__",
                "related_slide_id": "__S1__",
                "question": "Pytanie",
                "question_en": "Question",
            }
        ],
    )
    problem = {field: "value" for field in PROBLEM_FIELDS}
    problem["problem_id"] = "__P1__"
    _write_csv(root / "PROBLEMS.csv", PROBLEM_FIELDS, [problem])
    summary_rows = [
        {
            "code": "trust",
            **{
                theme: ("1" if theme == CONTEXT_COLUMNS[0] else "0")
                for theme in CONTEXT_COLUMNS
            },
            "participant_id": "A",
        },
        {
            "code": "trust > evidence",
            **{theme: "0" for theme in CONTEXT_COLUMNS},
            "participant_id": "A",
        },
        {
            "code": "trust",
            **{
                theme: ("2" if theme == CONTEXT_COLUMNS[1] else "0")
                for theme in CONTEXT_COLUMNS
            },
            "participant_id": "B",
        },
    ]
    _write_csv(root / "MAXQDA_SUMMARY.csv", SUMMARY_FIELDS, summary_rows)
    duplicate = {
        "speaker_id": "A",
        "slide_id": "__S1__",
        "question_id": "__Q1__",
        "problem_id": "__P1__",
        "text": "same released row",
    }
    archive_rows = {
        "A.csv": [
            duplicate,
            dict(duplicate),
            {
                "speaker_id": "I",
                "slide_id": "__S00__",
                "question_id": "",
                "problem_id": "",
                "text": " ",
            },
        ],
        "B.csv": [
            {
                "speaker_id": "I",
                "slide_id": "__S2__",
                "question_id": "",
                "problem_id": "",
                "text": "prompt",
            },
            {
                "speaker_id": "B",
                "slide_id": "__S2__",
                "question_id": "",
                "problem_id": "",
                "text": "response",
            },
        ],
    }
    with zipfile.ZipFile(root / "TRANSCRIPTS.zip", "w") as archive:
        for member, rows in archive_rows.items():
            from io import StringIO

            stream = StringIO(newline="")
            writer = csv.DictWriter(stream, fieldnames=TRANSCRIPT_FIELDS)
            writer.writeheader()
            writer.writerows(rows)
            archive.writestr(member, stream.getvalue().encode("utf-8-sig"))
    checksums = {path.name: _md5(path) for path in root.iterdir()}
    counts = {
        "source_file_count": 6,
        "transcript_member_count": 2,
        "transcript_row_count": 5,
        "document_count": 2,
        "segment_count": 4,
        "blank_row_exclusion_count": 1,
        "participant_count": 2,
        "speaker_count": 3,
        "duplicate_row_occurrence_count": 1,
        "human_code_count": 2,
        "aggregate_row_count": 3,
        "explicit_zero_row_count": 1,
        "nonzero_row_count": 2,
        "total_occurrence_count": 3,
        "context_count": 10,
        "slide_row_count": 10,
        "question_row_count": 1,
        "problem_row_count": 1,
    }
    return root, checksums, counts


def _build_fixture(tmp_path: Path) -> XAIFungiTransferBundle:
    root, checksums, counts = _fixture(tmp_path)
    return build_xai_fungi_transfer_bundle(
        root,
        expected_md5s=checksums,
        expected_counts=counts,
        expected_slide_ambiguities={},
        expected_question_ambiguities={},
        expected_unresolved_slide_references=("__S00__",),
    )


def test_build_preserves_rows_and_separates_aggregate_analysis(tmp_path: Path) -> None:
    bundle = _build_fixture(tmp_path)
    state = bundle.project_state
    atomic = bundle.atomic_source_map
    human = bundle.human_analysis

    assert len(state["corpus"]["documents"]) == 2
    assert len(state["segments"]) == 4
    assert len(atomic["units"]) == 4
    assert len(atomic["exclusions"]) == 1
    duplicate_units = [
        row for row in atomic["units"] if row["archive_member"] == "A.csv"
    ]
    assert [row["csv_row_number"] for row in duplicate_units] == [2, 3]
    assert duplicate_units[0]["text_sha256"] == duplicate_units[1]["text_sha256"]
    assert duplicate_units[0]["segment_id"] != duplicate_units[1]["segment_id"]
    assert state["codebook"]["codes"] == []
    assert state["code_applications"] == []
    assert state["claims"] == []
    assert state["memos"] == []

    assert human["counts"]["aggregate_row_count"] == 3
    assert human["counts"]["explicit_zero_row_count"] == 1
    pairs = {(row["participant_id"], row["code_id"]) for row in human["aggregate_rows"]}
    child_id = next(
        row["id"] for row in human["human_codes"] if row["path"] == "trust > evidence"
    )
    assert ("B", child_id) not in pairs
    assert sum(row["total_occurrences"] for row in human["aggregate_rows"]) == 3
    state_json = json.dumps(state, sort_keys=True)
    assert "Trust in explanations" not in state_json
    assert "participant_code_context_aggregate_counts" not in state_json


def test_write_verify_no_overwrite_and_reproducible(tmp_path: Path) -> None:
    bundle = _build_fixture(tmp_path)
    first = tmp_path / "first"
    second = tmp_path / "second"
    first_report = write_xai_fungi_transfer_bundle(bundle, first)
    second_report = write_xai_fungi_transfer_bundle(bundle, second)
    assert first_report["files"] == second_report["files"]
    assert verify_xai_fungi_transfer_bundle(first)["status"] == "ok"
    with pytest.raises(ValueError, match="already exists"):
        write_xai_fungi_transfer_bundle(bundle, first)

    human_path = first / "human_analysis.json"
    human_path.write_text(
        human_path.read_text(encoding="utf-8") + " ", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_xai_fungi_transfer_bundle(first)


@pytest.mark.parametrize(
    "mutation", ["hash", "extra", "encoding", "header", "traversal", "duplicate_member"]
)
def test_malformed_sources_fail_closed(tmp_path: Path, mutation: str) -> None:
    root, checksums, counts = _fixture(tmp_path)
    if mutation == "hash":
        checksums["CODEBOOK.csv"] = "0" * 32
    elif mutation == "extra":
        (root / "unexpected.csv").write_text("x", encoding="utf-8")
    elif mutation == "encoding":
        (root / "CODEBOOK.csv").write_bytes(b"\xff\xfe")
        checksums["CODEBOOK.csv"] = _md5(root / "CODEBOOK.csv")
    elif mutation == "header":
        (root / "CODEBOOK.csv").write_text("wrong,header\n1,2\n", encoding="utf-8")
        checksums["CODEBOOK.csv"] = _md5(root / "CODEBOOK.csv")
    else:
        source_zip = root / "TRANSCRIPTS.zip"
        with zipfile.ZipFile(source_zip, "a") as archive:
            if mutation == "traversal":
                archive.writestr(
                    "../escape.csv", "speaker_id,slide_id,question_id,problem_id,text\n"
                )
            else:
                with pytest.warns(UserWarning, match="Duplicate name"):
                    archive.writestr(
                        "A.csv",
                        "speaker_id,slide_id,question_id,problem_id,text\nA,,,,duplicate member",
                    )
        checksums["TRANSCRIPTS.zip"] = _md5(source_zip)

    with pytest.raises(ValueError):
        build_xai_fungi_transfer_bundle(
            root,
            expected_md5s=checksums,
            expected_counts=counts,
            expected_slide_ambiguities={},
            expected_question_ambiguities={},
            expected_unresolved_slide_references=("__S00__",),
        )


def test_ambiguity_and_aggregate_drift_fail_closed(tmp_path: Path) -> None:
    root, checksums, counts = _fixture(tmp_path)
    with pytest.raises(ValueError, match="ambiguity drift"):
        build_xai_fungi_transfer_bundle(
            root,
            expected_md5s=checksums,
            expected_counts=counts,
            expected_slide_ambiguities={"__S1__": ("wrong",)},
            expected_question_ambiguities={},
            expected_unresolved_slide_references=("__S00__",),
        )

    summary = root / "MAXQDA_SUMMARY.csv"
    text = summary.read_text(encoding="utf-8-sig").replace(",0,A\n", ",00,A\n", 1)
    summary.write_text(text, encoding="utf-8-sig")
    checksums["MAXQDA_SUMMARY.csv"] = _md5(summary)
    with pytest.raises(ValueError, match="canonical integer"):
        build_xai_fungi_transfer_bundle(
            root,
            expected_md5s=checksums,
            expected_counts=counts,
            expected_slide_ambiguities={},
            expected_question_ambiguities={},
            expected_unresolved_slide_references=("__S00__",),
        )


def test_nested_schema_and_round_trip_tampering_fail(tmp_path: Path) -> None:
    bundle = _build_fixture(tmp_path)
    human = json.loads(json.dumps(bundle.human_analysis))
    human["process"]["unexpected"] = True
    malformed = XAIFungiTransferBundle(
        project_state=bundle.project_state,
        atomic_source_map=bundle.atomic_source_map,
        human_analysis=human,
        source_manifest=bundle.source_manifest,
    )
    with pytest.raises(ValueError, match="unexpected"):
        write_xai_fungi_transfer_bundle(malformed, tmp_path / "malformed")

    atomic = json.loads(json.dumps(bundle.atomic_source_map))
    atomic["units"][0]["start_char"] += 1
    malformed = XAIFungiTransferBundle(
        project_state=bundle.project_state,
        atomic_source_map=atomic,
        human_analysis=bundle.human_analysis,
        source_manifest=bundle.source_manifest,
    )
    with pytest.raises(ValueError):
        write_xai_fungi_transfer_bundle(malformed, tmp_path / "bad-round-trip")


def test_scripts_report_errors(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        build_script,
        "build_xai_fungi_transfer_bundle",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("frozen failure")),
    )
    assert build_script.main(["source", "output"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "error",
        "error": "frozen failure",
    }
    monkeypatch.setattr(
        verify_script,
        "verify_xai_fungi_transfer_bundle",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("tampered")),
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
            ["build-xai-fungi-transfer-adapter", "source", "output"],
            ["source", "output"],
        ),
        (
            verify_script,
            ["verify-xai-fungi-transfer-adapter", "bundle"],
            ["bundle"],
        ),
    ],
)
def test_qc_cli_surfaces_forward_exact_arguments(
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
    root = Path("docs/benchmarks/xai_fungi_transfer_adapter_2026_07_23")
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["selection"] == {
        "transcript_member_count": 38,
        "transcript_row_count": 14835,
        "document_count": 38,
        "segment_count": 14834,
        "blank_row_exclusion_count": 1,
        "participant_count": 39,
        "speaker_count": 44,
        "same_member_duplicate_row_occurrence_count": 380,
    }
    assert summary["human_analysis"]["aggregate_row_count"] == 2886
    assert summary["human_analysis"]["total_occurrence_count"] == 7600
    assert summary["outputs"]["bundle_verifier_passed"] is True
    assert summary["outputs"]["three_clean_builds_byte_identical"] is True
    assert summary["outputs"]["pipeline_has_run"] is False
    assert all(value is False for value in summary["claims"].values())
    assert summary["release"]["classification"] == "aggregate_only"
    assert all(
        value is False
        for key, value in summary["release"].items()
        if key != "classification"
    )


def test_committed_record_contains_no_unit_level_artifacts() -> None:
    root = Path("docs/benchmarks/xai_fungi_transfer_adapter_2026_07_23")
    assert {path.name for path in root.iterdir()} == {"README.md", "run_summary.json"}
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    keys: set[str] = set()

    def collect_keys(value):
        if isinstance(value, dict):
            keys.update(value)
            for child in value.values():
                collect_keys(child)
        elif isinstance(value, list):
            for child in value:
                collect_keys(child)

    collect_keys(summary)
    assert not (
        {
            "text",
            "quote_text",
            "units",
            "aggregate_rows",
            "human_codes",
            "speaker_id",
            "participant_id",
        }
        & keys
    )
