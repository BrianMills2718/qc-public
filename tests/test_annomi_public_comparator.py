from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.annomi_public_comparator import (
    FULL_FIELDS,
    SIMPLE_FIELDS,
    build_annomi_public_comparator,
    write_annomi_public_comparator_bundle,
)
from qc_clean.core.d3_gold import validate_d3_gold_set_payload
from scripts import build_annomi_public_comparator as build_script


def _source_row(transcript_id: str, *, speaker: str = "therapist") -> dict[str, str]:
    return {
        "transcript_id": transcript_id,
        "mi_quality": "high",
        "video_title": f"Video {transcript_id}",
        "video_url": f"https://example.test/{transcript_id}",
        "topic": "fixture topic",
        "utterance_id": "0",
        "interlocutor": speaker,
        "timestamp": "00:00",
        "utterance_text": f"Fixture utterance {transcript_id}.",
        "main_therapist_behaviour": "question" if speaker == "therapist" else "n/a",
        "client_talk_type": "neutral" if speaker == "client" else "n/a",
    }


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _fixture_pair(tmp_path: Path) -> tuple[Path, Path]:
    simple_rows = []
    full_rows = []
    for transcript_number in range(1, 8):
        speaker = "therapist" if transcript_number % 2 else "client"
        simple = _source_row(str(transcript_number), speaker=speaker)
        simple_rows.append(simple)
        for annotator in range(10):
            full_rows.append(
                {
                    **simple,
                    "annotator_id": str(annotator),
                    "therapist_input_exists": "False" if speaker == "therapist" else "n/a",
                    "therapist_input_subtype": "n/a",
                    "reflection_exists": "False" if speaker == "therapist" else "n/a",
                    "reflection_subtype": "n/a",
                    "question_exists": "True" if speaker == "therapist" else "n/a",
                    "question_subtype": "open" if speaker == "therapist" else "n/a",
                }
            )
    full = tmp_path / "AnnoMI-full.csv"
    simple = tmp_path / "AnnoMI-simple.csv"
    _write_csv(full, FULL_FIELDS, full_rows)
    _write_csv(simple, SIMPLE_FIELDS, simple_rows)
    return full, simple


def _single_rater_fixture_pair(tmp_path: Path) -> tuple[Path, Path]:
    simple_rows = []
    full_rows = []
    for transcript_number in (11, 12):
        speaker = "therapist" if transcript_number == 11 else "client"
        simple = _source_row(str(transcript_number), speaker=speaker)
        simple_rows.append(simple)
        full_rows.append(
            {
                **simple,
                "annotator_id": str(transcript_number - 10),
                "therapist_input_exists": (
                    "False" if speaker == "therapist" else "n/a"
                ),
                "therapist_input_subtype": "n/a",
                "reflection_exists": "False" if speaker == "therapist" else "n/a",
                "reflection_subtype": "n/a",
                "question_exists": "True" if speaker == "therapist" else "n/a",
                "question_subtype": "open" if speaker == "therapist" else "n/a",
            }
        )
    full = tmp_path / "AnnoMI-full.csv"
    simple = tmp_path / "AnnoMI-simple.csv"
    _write_csv(full, FULL_FIELDS, full_rows)
    _write_csv(simple, SIMPLE_FIELDS, simple_rows)
    return full, simple


def test_build_annomi_public_comparator_has_stable_anchored_gold(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)

    bundle = build_annomi_public_comparator(full, simple)
    package = validate_d3_gold_set_payload(bundle.d3_gold)

    assert package.split == "public_comparator"
    assert package.adjudication.coder_count == 10
    assert package.prompt_frozen is False
    assert package.contamination_checked is False
    assert len(bundle.corpus) == 7
    assert len(bundle.segments) == 7
    assert len(package.application_gold) == 7
    assert len(bundle.codebook["codes"]) == 7
    vote_metadata = package.adjudication.human_human_agreement[
        "unit_vote_metadata"
    ]
    assert len(vote_metadata) == 7
    assert all(row["rater_count"] == 10 for row in vote_metadata)
    assert all(row["selected_label_vote_count"] == 10 for row in vote_metadata)
    assert all(row["runner_up_vote_count"] == 0 for row in vote_metadata)
    assert all(row["vote_margin"] == 10 for row in vote_metadata)
    for anchor in package.application_gold:
        document = next(row for row in bundle.corpus if row["id"] == anchor.doc_id)
        assert document["content"][anchor.start_char : anchor.end_char] == anchor.quote_text


def test_build_annomi_public_comparator_accepts_published_resolution_of_modal_tie(
    tmp_path: Path,
) -> None:
    full, simple = _fixture_pair(tmp_path)
    rows = list(csv.DictReader(full.open(encoding="utf-8")))
    for index, row in enumerate(rows[:10]):
        row["main_therapist_behaviour"] = "question" if index < 5 else "reflection"
    _write_csv(full, FULL_FIELDS, rows)

    bundle = build_annomi_public_comparator(full, simple)

    assert bundle.source_manifest["selection"]["modal_tie_counts"] == {
        "main_therapist_behaviour": 1
    }
    assert bundle.d3_gold["adjudication"]["human_human_agreement"][
        "modal_tie_counts"
    ] == {"main_therapist_behaviour": 1, "total": 1}
    tied = bundle.d3_gold["adjudication"]["human_human_agreement"][
        "unit_vote_metadata"
    ][0]
    assert tied["selected_label_vote_count"] == 5
    assert tied["runner_up_vote_count"] == 5
    assert tied["modal_label_count"] == 2
    assert tied["vote_margin"] == 0


def test_build_annomi_public_comparator_rejects_nonmodal_simple_label(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)
    rows = list(csv.DictReader(simple.open(encoding="utf-8")))
    rows[0]["main_therapist_behaviour"] = "reflection"
    _write_csv(simple, SIMPLE_FIELDS, rows)

    with pytest.raises(ValueError, match="not a modal ten-rater label"):
        build_annomi_public_comparator(full, simple)


def test_build_annomi_public_comparator_rejects_duplicate_simple_unit(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)
    rows = list(csv.DictReader(simple.open(encoding="utf-8")))
    rows.append(dict(rows[0]))
    _write_csv(simple, SIMPLE_FIELDS, rows)

    with pytest.raises(ValueError, match="Duplicate AnnoMI-simple.csv utterance key"):
        build_annomi_public_comparator(full, simple)


def test_build_annomi_public_comparator_rejects_source_hash_drift(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)

    with pytest.raises(ValueError, match="AnnoMI-full.csv SHA-256 mismatch"):
        build_annomi_public_comparator(
            full,
            simple,
            expected_full_sha256="0" * 64,
        )


def test_write_annomi_public_comparator_bundle_is_reproducible_and_no_overwrite(
    tmp_path: Path,
) -> None:
    full, simple = _fixture_pair(tmp_path)
    bundle = build_annomi_public_comparator(full, simple)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_report = write_annomi_public_comparator_bundle(bundle, first)
    second_report = write_annomi_public_comparator_bundle(bundle, second)

    assert first_report["files"] == second_report["files"]
    assert first_report["corpus_sha256"] == bundle.d3_gold["corpus_sha256"]
    assert hashlib.sha256((first / "d3_gold.json").read_bytes()).hexdigest() == first_report[
        "files"
    ]["d3_gold.json"]
    with pytest.raises(ValueError, match="output already exists"):
        write_annomi_public_comparator_bundle(bundle, first)


def test_default_ten_rater_fixture_bytes_remain_frozen(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)
    bundle = build_annomi_public_comparator(full, simple)

    report = write_annomi_public_comparator_bundle(bundle, tmp_path / "frozen")

    assert report["files"] == {
        "corpus.json": "8fed23995e981c6656e4f35a6ac96c235c78ccc45076abeca8e1e699015c0ee9",
        "codebook.json": "43f639933ca25cbb245a64d5495aca21e694ff47fccb7b754ad21dff088f1571",
        "segments.json": "4e1727aa259928f26aa97b957784aba2c02aa718ba0a485bfda3b9f4de33778c",
        "d3_gold.json": "a9bbf9c5bcecfe42eeff005b043858680eaede76b7ca46177112780c0a47b283",
        "source_manifest.json": "346663c563793aad9f37711b0c7397e31e949f5b0122eb284f13c4152321fb1e",
    }


def test_explicit_single_rater_selection_preserves_provenance(tmp_path: Path) -> None:
    full, simple = _single_rater_fixture_pair(tmp_path)

    bundle = build_annomi_public_comparator(
        full,
        simple,
        transcript_ids=["12", "11"],
    )
    package = validate_d3_gold_set_payload(bundle.d3_gold)

    assert package.gold_set_id == "annomi-plan258-disjoint-dialogue-public-comparator-v1"
    assert package.split == "public_comparator"
    assert package.prompt_frozen is True
    assert package.contamination_checked is False
    assert package.adjudication.coder_count == 1
    agreement = package.adjudication.human_human_agreement
    assert agreement["status"] == "not_available"
    assert "unit_vote_metadata" not in agreement
    assert bundle.source_manifest["selection"]["transcript_ids"] == ["11", "12"]
    assert bundle.source_manifest["selection"]["annotator_count"] == 1
    assert [row["metadata"]["annotation_scope"] for row in bundle.corpus] == [
        "single_published_human_annotator",
        "single_published_human_annotator",
    ]
    for anchor in package.application_gold:
        document = next(row for row in bundle.corpus if row["id"] == anchor.doc_id)
        assert document["content"][anchor.start_char : anchor.end_char] == anchor.quote_text


def test_explicit_selection_rejects_multi_rater_dialogue(tmp_path: Path) -> None:
    full, simple = _fixture_pair(tmp_path)

    with pytest.raises(ValueError, match="must have exactly one annotator"):
        build_annomi_public_comparator(full, simple, transcript_ids=["1"])


def test_build_script_forwards_explicit_transcript_ids(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    full, simple = _single_rater_fixture_pair(tmp_path)
    output = tmp_path / "selected"
    monkeypatch.setattr(
        build_script,
        "ANNOMI_FULL_SHA256",
        hashlib.sha256(full.read_bytes()).hexdigest(),
    )
    monkeypatch.setattr(
        build_script,
        "ANNOMI_SIMPLE_SHA256",
        hashlib.sha256(simple.read_bytes()).hexdigest(),
    )

    status = build_script.main(
        [
            str(full),
            str(simple),
            str(output),
            "--transcript-id",
            "12",
            "--transcript-id",
            "11",
        ]
    )

    assert status == 0
    manifest = json.loads((output / "source_manifest.json").read_text())
    assert manifest["selection"]["transcript_ids"] == ["11", "12"]
