from __future__ import annotations

import hashlib
import json
import sys
from dataclasses import replace
from pathlib import Path

import pytest

import qc_cli
from qc_clean.core.transfer_unit_projection import (
    ProjectionPackage,
    build_transfer_discovery_prompt,
    build_xai_fungi_transfer_preflight,
    project_participant_turn_units,
    select_participant_discovery_sample,
    verify_xai_fungi_transfer_preflight,
    write_xai_fungi_transfer_preflight,
)
from qc_clean.core.xai_fungi_transfer_adapter import (
    AtomicSourceExclusion,
    AtomicSourceMap,
    AtomicSourceUnit,
    BundleManifest,
    SourceManifest,
)
from qc_clean.schemas.domain import (
    Codebook,
    Corpus,
    CorpusScope,
    Document,
    ProjectConfig,
    ProjectState,
    Provenance,
    Segment,
)
from scripts import (
    preflight_xai_fungi_transfer as preflight_script,
    verify_xai_fungi_transfer_preflight as verify_script,
)


def _sha(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _json_bytes(value) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")


def _logical_sha(value) -> str:
    return _sha(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    )


def _state_and_atomic() -> tuple[ProjectState, AtomicSourceMap]:
    source_rows = {
        "A.csv": [
            (2, "I", "question"),
            (3, "P", "one"),
            (4, "P", "two"),
            (5, "P", "abcdef"),
            (6, "I", "follow"),
            (7, "P", "answer"),
            (8, "I", None),
            (9, "P", "after blank"),
        ],
        "B.csv": [
            (2, "I", "q1"),
            (3, "Q", "alpha"),
            (4, "I", "q2"),
            (5, "Q", "beta"),
            (6, "I", "q3"),
            (7, "Q", "gamma"),
        ],
    }
    documents: list[Document] = []
    segments: list[Segment] = []
    units: list[AtomicSourceUnit] = []
    exclusions: list[AtomicSourceExclusion] = []
    for member, rows in source_rows.items():
        doc_id = f"doc-{member[0].lower()}"
        content_parts: list[str] = []
        cursor = 0
        index = 0
        participants = ["P"] if member == "A.csv" else ["Q"]
        for row_number, speaker, text in rows:
            if text is None:
                exclusions.append(
                    AtomicSourceExclusion(
                        id=f"exclude-{member}-{row_number}",
                        archive_member=member,
                        csv_row_number=row_number,
                        reason="blank_text",
                        speaker_id=speaker,
                        slide_id="",
                        question_id="",
                        problem_id="",
                    )
                )
                continue
            if content_parts:
                content_parts.append("\n")
                cursor += 1
            start = cursor
            content_parts.append(text)
            cursor += len(text)
            segment_id = f"segment-{member}-{row_number}"
            segments.append(
                Segment(
                    id=segment_id,
                    doc_id=doc_id,
                    index=index,
                    start_char=start,
                    end_char=cursor,
                    speaker=speaker,
                    text=text,
                )
            )
            units.append(
                AtomicSourceUnit(
                    id=f"unit-{member}-{row_number}",
                    archive_member=member,
                    csv_row_number=row_number,
                    doc_id=doc_id,
                    segment_id=segment_id,
                    segment_index=index,
                    start_char=start,
                    end_char=cursor,
                    speaker_id=speaker,
                    slide_id="",
                    question_id="",
                    problem_id="",
                    text_sha256=_sha(text.encode()),
                )
            )
            index += 1
        documents.append(
            Document(
                id=doc_id,
                name=member,
                content="".join(content_parts),
                detected_speakers=["I", *participants],
                metadata={
                    "source_archive_member": member,
                    "source_participant_ids": participants,
                    "human_analysis_present_in_state": False,
                },
            )
        )
    state = ProjectState(
        id="fixture-transfer-source",
        name="fixture",
        created_at="2026-07-23T00:00:00+00:00",
        updated_at="2026-07-23T00:00:00+00:00",
        config=ProjectConfig(
            methodology="default",
            model_name="none",
            created_at="2026-07-23T00:00:00+00:00",
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(),
        codebook=Codebook(
            methodology="default",
            created_by=Provenance.SYSTEM,
            created_at="2026-07-23T00:00:00+00:00",
        ),
        segments=segments,
    )
    state_payload = state.model_dump(mode="json")
    atomic = AtomicSourceMap(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_atomic_source_map",
        project_id=state.id,
        project_state_sha256=_logical_sha(state_payload),
        units=units,
        exclusions=exclusions,
    )
    return state, atomic


def _source_bundle(tmp_path: Path, *, omit_merge_review_default: bool = False) -> Path:
    state, atomic = _state_and_atomic()
    root = tmp_path / "source-bundle"
    (root / "projects").mkdir(parents=True)
    state_payload = state.model_dump(mode="json")
    if omit_merge_review_default:
        state_payload.pop("codebook_seed_merge_reviews")
        atomic = atomic.model_copy(
            update={"project_state_sha256": _logical_sha(state_payload)}
        )
    atomic_payload = atomic.model_dump(mode="json")
    state_bytes = _json_bytes(state_payload)
    atomic_bytes = _json_bytes(atomic_payload)
    state_path = root / f"projects/{state.id}.json"
    atomic_path = root / "atomic_source_map.json"
    state_path.write_bytes(state_bytes)
    atomic_path.write_bytes(atomic_bytes)
    source = SourceManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_source",
        zenodo_record="fixture",
        article_doi="fixture",
        dataset_rights="CC BY 4.0",
        article_rights="CC BY-NC-ND 4.0",
        files=[],
        counts={
            "source_file_count": 1,
            "transcript_member_count": 2,
            "transcript_row_count": 14,
            "document_count": 2,
            "segment_count": 13,
            "blank_row_exclusion_count": 1,
            "participant_count": 2,
            "speaker_count": 3,
            "duplicate_row_occurrence_count": 0,
            "slide_row_count": 1,
            "question_row_count": 1,
            "problem_row_count": 1,
        },
        identifier_ambiguities=[],
        unresolved_slide_references=[],
        outputs={
            "project_id": state.id,
            "project_state_sha256": _logical_sha(state_payload),
            "corpus_sha256": _logical_sha(state.corpus.model_dump(mode="json")),
            "atomic_source_map_sha256": _logical_sha(atomic_payload),
            "human_analysis_sha256": "0" * 64,
            "human_analysis_present_in_state": False,
            "pipeline_has_run": False,
        },
        caveats=[],
    ).model_dump(mode="json")
    source_bytes = _json_bytes(source)
    (root / "source_manifest.json").write_bytes(source_bytes)
    # Invalid UTF-8 is deliberate: the source-only preflight must never open it.
    human_bytes = b"\xffnot-opened"
    (root / "human_analysis.json").write_bytes(human_bytes)
    manifest = BundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_bundle",
        project_id=state.id,
        files={
            f"projects/{state.id}.json": _sha(state_bytes),
            "atomic_source_map.json": _sha(atomic_bytes),
            "source_manifest.json": _sha(source_bytes),
            "human_analysis.json": _sha(human_bytes),
        },
    )
    (root / "bundle_manifest.json").write_bytes(
        _json_bytes(manifest.model_dump(mode="json"))
    )
    return root


def test_preflight_preserves_hash_of_legacy_persisted_state_payload(tmp_path: Path) -> None:
    source = _source_bundle(tmp_path, omit_merge_review_default=True)

    build = build_xai_fungi_transfer_preflight(source)

    assert build.projection["source_project_state_sha256"] == _logical_sha(
        json.loads(
            (source / "projects" / "fixture-transfer-source.json").read_text(
                encoding="utf-8"
            )
        )
    )


def test_projection_groups_caps_context_and_preserves_blank_boundary() -> None:
    state, atomic = _state_and_atomic()
    projected = project_participant_turn_units(
        state,
        atomic,
        participant_ids=("P", "Q"),
        max_primary_chars=8,
        max_preceding_context_chars=3,
        max_continuation_context_chars=3,
    )
    assert projected.counts.participant_atomic_row_count == 8
    assert projected.counts.interviewer_atomic_row_count == 5
    assert projected.counts.blank_exclusion_count == 1
    assert len(projected.units) == 7
    assert sum(len(record.source_unit_ids) for record in projected.records) == 8
    assert (
        len(
            {
                source_id
                for record in projected.records
                for source_id in record.source_unit_ids
            }
        )
        == 8
    )

    p_units = [unit for unit in projected.units if unit.speaker == "P"]
    assert [unit.primary_text for unit in p_units] == [
        "one\ntwo",
        "abcdef",
        "answer",
        "after blank",
    ]
    assert p_units[0].context[0].text == "question"  # single-row cap overflow
    assert p_units[0].context[0].relationship == "eliciting_context"
    assert p_units[1].context[-1].text == "two"
    assert p_units[1].context[-1].relationship == "precedes_same_turn"
    assert p_units[2].context[0].text == "follow"
    assert p_units[3].context == ()  # excluded blank interviewer row remains a boundary

    documents = {doc.id: doc for doc in state.corpus.documents}
    for unit in projected.units:
        assert (
            documents[unit.doc_id].content[unit.start_char : unit.end_char]
            == unit.primary_text
        )


def test_projection_rejects_unknown_participant_and_mapping_drift() -> None:
    state, atomic = _state_and_atomic()
    with pytest.raises(ValueError, match="Not every configured participant"):
        project_participant_turn_units(state, atomic, participant_ids=("missing",))

    malformed = atomic.model_copy(deep=True)
    malformed.units[0].start_char += 1
    with pytest.raises(ValueError, match="does not round-trip"):
        project_participant_turn_units(state, malformed, participant_ids=("P", "Q"))

    malformed_state = state.model_copy(deep=True)
    malformed_atomic = atomic.model_copy(deep=True)
    following = malformed_state.segments[1]
    following.start_char -= 1
    document = malformed_state.corpus.documents[0]
    following.text = document.content[following.start_char : following.end_char]
    malformed_atomic.units[1].start_char = following.start_char
    with pytest.raises(ValueError, match="overlap or source-order gap"):
        project_participant_turn_units(
            malformed_state, malformed_atomic, participant_ids=("P", "Q")
        )


def test_discovery_sample_prompt_and_ceiling_are_deterministic() -> None:
    state, atomic = _state_and_atomic()
    projected = project_participant_turn_units(
        state,
        atomic,
        participant_ids=("P", "Q"),
        max_primary_chars=8,
    )
    units, items = select_participant_discovery_sample(projected)
    assert len(units) == 6
    assert {(item.participant_id, item.stratum) for item in items} == {
        ("P", "first"),
        ("P", "middle"),
        ("P", "last"),
        ("Q", "first"),
        ("Q", "middle"),
        ("Q", "last"),
    }
    prompt = build_transfer_discovery_prompt(units, character_ceiling=10_000)
    assert prompt == build_transfer_discovery_prompt(units, character_ceiling=10_000)
    assert "human codebook, which is not provided" in prompt
    with pytest.raises(ValueError, match="character ceiling"):
        build_transfer_discovery_prompt(units, character_ceiling=10)


def test_source_only_preflight_write_verify_and_no_overwrite(tmp_path: Path) -> None:
    source = _source_bundle(tmp_path)
    build = build_xai_fungi_transfer_preflight(
        source,
        max_primary_chars=8,
        max_preceding_context_chars=3,
        max_continuation_context_chars=3,
        discovery_character_ceiling=10_000,
        application_batch_size=3,
    )
    assert build.report["human_analysis_opened"] is False
    assert build.report["projection"]["primary_unit_count"] == 7
    assert build.report["application"]["batch_count"] == 3
    ProjectionPackage.model_validate(build.projection)

    first = tmp_path / "first"
    second = tmp_path / "second"
    first_report = write_xai_fungi_transfer_preflight(build, first)
    second_report = write_xai_fungi_transfer_preflight(build, second)
    assert first_report["files"] == second_report["files"]
    assert verify_xai_fungi_transfer_preflight(first, source)["status"] == "ok"
    with pytest.raises(ValueError, match="already exists"):
        write_xai_fungi_transfer_preflight(build, first)

    prompt_path = first / "discovery_prompt.txt"
    prompt_path.write_text(
        prompt_path.read_text(encoding="utf-8") + "x", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="hash mismatch"):
        verify_xai_fungi_transfer_preflight(first, source)


def test_source_hash_drift_and_insufficient_discovery_strata_fail(
    tmp_path: Path,
) -> None:
    source = _source_bundle(tmp_path)
    state_path = source / "projects/fixture-transfer-source.json"
    state_path.write_text(
        state_path.read_text(encoding="utf-8") + " ", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="hash mismatch"):
        build_xai_fungi_transfer_preflight(source)

    state, atomic = _state_and_atomic()
    projected = project_participant_turn_units(
        state, atomic, participant_ids=("P", "Q"), max_primary_chars=100
    )
    projected = replace(
        projected,
        units=tuple(
            unit
            for index, unit in enumerate(projected.units)
            if not (unit.speaker == "Q" and index == len(projected.units) - 1)
        ),
    )
    with pytest.raises(ValueError, match="fewer than three"):
        select_participant_discovery_sample(projected)


def test_scripts_report_errors(monkeypatch, capsys) -> None:
    monkeypatch.setattr(
        preflight_script,
        "build_xai_fungi_transfer_preflight",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("frozen failure")),
    )
    assert preflight_script.main(["source", "output"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "error",
        "error": "frozen failure",
    }
    monkeypatch.setattr(
        verify_script,
        "verify_xai_fungi_transfer_preflight",
        lambda *args, **kwargs: (_ for _ in ()).throw(ValueError("tampered")),
    )
    assert verify_script.main(["preflight", "source"]) == 1
    assert json.loads(capsys.readouterr().out) == {
        "status": "error",
        "error": "tampered",
    }


@pytest.mark.parametrize(
    ("script_module", "command", "expected"),
    [
        (
            preflight_script,
            ["preflight-xai-fungi-transfer", "source", "output"],
            ["source", "output"],
        ),
        (
            verify_script,
            ["verify-xai-fungi-transfer-preflight", "preflight", "source"],
            ["preflight", "source"],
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


def test_committed_preflight_record_matches_verified_local_run() -> None:
    root = Path("docs/benchmarks/xai_fungi_transfer_unit_preflight_2026_07_23")
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["projection"]["participant_atomic_row_count"] == 11434
    assert summary["projection"]["interviewer_atomic_row_count"] == 3400
    assert summary["projection"]["primary_unit_count"] == 2273
    assert summary["projection"]["primary_character_count"] == 1204517
    assert summary["discovery"] == {
        "selection": "first_middle_last_per_participant",
        "sample_unit_count": 117,
        "represented_participant_count": 39,
        "primary_character_count": 60043,
        "context_character_count": 51015,
        "prompt_character_count": 140391,
        "prompt_sha256": "ae6d0481acbb6593e2ef8a390f2c1b87360568f3d0a953fd80f20c533a1bc2e5",
    }
    assert summary["application"]["batch_count"] == 95
    assert summary["source"]["human_analysis_opened"] is False
    assert summary["outputs"]["model_call_count"] == 0
    assert summary["outputs"]["paid_cost_usd"] == 0
    assert all(value is False for value in summary["claims"].values())


def test_committed_preflight_record_is_aggregate_only() -> None:
    root = Path("docs/benchmarks/xai_fungi_transfer_unit_preflight_2026_07_23")
    assert {path.name for path in root.iterdir()} == {"README.md", "run_summary.json"}
    summary = json.loads((root / "run_summary.json").read_text(encoding="utf-8"))
    assert summary["release"]["classification"] == "aggregate_only"
    assert all(
        value is False
        for key, value in summary["release"].items()
        if key != "classification"
    )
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
            "primary_text",
            "context_sources",
            "source_unit_ids",
            "discovery_sample",
            "participant_id",
            "speaker",
        }
        & keys
    )
