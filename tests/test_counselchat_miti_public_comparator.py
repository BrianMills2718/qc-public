from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.counselchat_miti_public_comparator import (
    SOURCE_FIELDS,
    build_counselchat_miti_public_comparator,
    write_counselchat_miti_public_comparator_bundle,
)
from qc_clean.core.d3_gold import validate_d3_gold_set_payload


def _row(
    dialog_id: str,
    *,
    author: str,
    text: str,
    label: str,
) -> dict[str, str]:
    return {
        "dialog_id": dialog_id,
        "turn_count": "2",
        "turn": "1" if author == "speaker" else "2",
        "author": author,
        "text": text,
        "ann1": label,
        "ann2": label,
        "stage I agreed label": label,
        "judge 1 annotation": "-",
        "stage II agreed label": label,
        "judge 2 annotation": "-",
        "final agreed label": label,
    }


def _fixture_csv(tmp_path: Path) -> Path:
    rows = []
    labels = [
        "Open Question",
        "Simple Reflection",
        "Give Information",
        "Support",
    ]
    for number in (1, 2, 3):
        dialog_id = f"counsel_chat |\N{NO-BREAK SPACE}{number}"
        rows.append(
            _row(dialog_id, author="speaker", text=f"Concern {number}", label="N/A")
        )
        rows.append(
            _row(
                dialog_id,
                author="listener",
                text=f"Response {number}a",
                label=labels[number - 1],
            )
        )
        rows.append(
            _row(
                dialog_id,
                author="listener",
                text=f"Response {number}b",
                label="-" if number == 1 else labels[number],
            )
        )
    rows.extend(
        [
            _row("reddit | 1", author="speaker", text="Reddit prompt", label="N/A"),
            _row("reddit | 1", author="listener", text="Reddit reply", label="Other"),
        ]
    )
    path = tmp_path / "MI Dataset.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    return path


def test_adapter_selects_label_blind_and_builds_exact_anchored_gold(
    tmp_path: Path,
) -> None:
    source = _fixture_csv(tmp_path)
    bundle = build_counselchat_miti_public_comparator(source, sample_size=2)
    gold = validate_d3_gold_set_payload(bundle.d3_gold)

    all_ids = [f"counsel_chat |\N{NO-BREAK SPACE}{number}" for number in (1, 2, 3)]
    expected_ids = sorted(
        all_ids,
        key=lambda value: hashlib.sha256(f"qc-plan259-v1|{value}".encode()).hexdigest(),
    )[:2]
    assert bundle.source_manifest["selection"]["dialog_ids"] == expected_ids
    assert len(bundle.corpus) == 2
    assert all(
        doc["metadata"]["source_prefix"] == "counsel_chat" for doc in bundle.corpus
    )
    assert len(bundle.segments) == 6
    assert gold.prompt_frozen is True
    assert gold.contamination_checked is False
    assert gold.adjudication.coder_count == 2
    evaluation_ids = {
        segment["id"]
        for segment in bundle.segments
        if segment["evaluation_role"] == "evaluation"
    }
    assert {anchor.segment_id for anchor in gold.application_gold} == evaluation_ids
    assert all(
        segment["speaker"] == "therapist"
        for segment in bundle.segments
        if segment["evaluation_role"] == "evaluation"
    )
    for anchor in gold.application_gold:
        document = next(doc for doc in bundle.corpus if doc["id"] == anchor.doc_id)
        assert (
            document["content"][anchor.start_char : anchor.end_char]
            == anchor.quote_text
        )


def test_adapter_maps_all_frozen_label_groups(tmp_path: Path) -> None:
    source = _fixture_csv(tmp_path)
    bundle = build_counselchat_miti_public_comparator(source, sample_size=3)

    codes = {row["code_id"] for row in bundle.d3_gold["application_gold"]}
    assert codes == {
        "annomi.main_therapist_behaviour.other",
        "annomi.main_therapist_behaviour.question",
        "annomi.main_therapist_behaviour.reflection",
        "annomi.main_therapist_behaviour.therapist_input",
    }
    assert any(
        segment["evaluation_role"] == "context_only" for segment in bundle.segments
    )


def test_adapter_rejects_schema_hash_author_and_label_drift(tmp_path: Path) -> None:
    source = _fixture_csv(tmp_path)
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        build_counselchat_miti_public_comparator(
            source, expected_csv_sha256="0" * 64, sample_size=2
        )

    rows = list(csv.DictReader(source.open(encoding="utf-8")))
    rows[1]["author"] = "coach"
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Unexpected CounselChat author"):
        build_counselchat_miti_public_comparator(source, sample_size=3)

    rows[1]["author"] = "listener"
    rows[1]["final agreed label"] = "Novel Label"
    with source.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=SOURCE_FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="Unexpected CounselChat final label"):
        build_counselchat_miti_public_comparator(source, sample_size=3)


def test_adapter_is_reproducible_and_refuses_overwrite(tmp_path: Path) -> None:
    source = _fixture_csv(tmp_path)
    bundle = build_counselchat_miti_public_comparator(source, sample_size=2)
    first = tmp_path / "first"
    second = tmp_path / "second"

    first_report = write_counselchat_miti_public_comparator_bundle(bundle, first)
    second_report = write_counselchat_miti_public_comparator_bundle(bundle, second)

    assert first_report["files"] == second_report["files"]
    assert (
        json.loads((first / "source_manifest.json").read_text())["selection"][
            "source_prefix"
        ]
        == "counsel_chat"
    )
    with pytest.raises(ValueError, match="output already exists"):
        write_counselchat_miti_public_comparator_bundle(bundle, first)
