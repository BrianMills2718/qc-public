"""Deterministic AnnoMI ten-rater public-comparator construction."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

from qc_clean.core.d3_gold import validate_d3_gold_set_payload


ANNOMI_REPOSITORY_COMMIT = "42936645ec3857a9c84ab296a36a3c34b779ef49"
ANNOMI_FULL_SHA256 = "3b60fec5e9d83cbb18ade0e412fb9afaef3b81724748a5d715f844bdd7432c9f"
ANNOMI_SIMPLE_SHA256 = "b178db3b0b9858a0fa4ed670dabeccd63e975ba67e141d7ae16f2e8214f78e61"
EXPECTED_ANNOTATOR_IDS = frozenset(str(value) for value in range(10))
EXPECTED_COMMON_TRANSCRIPT_COUNT = 7

FULL_FIELDS = (
    "mi_quality",
    "transcript_id",
    "video_title",
    "video_url",
    "topic",
    "utterance_id",
    "interlocutor",
    "timestamp",
    "utterance_text",
    "annotator_id",
    "therapist_input_exists",
    "therapist_input_subtype",
    "reflection_exists",
    "reflection_subtype",
    "question_exists",
    "question_subtype",
    "main_therapist_behaviour",
    "client_talk_type",
)
SIMPLE_FIELDS = (
    "transcript_id",
    "mi_quality",
    "video_title",
    "video_url",
    "topic",
    "utterance_id",
    "interlocutor",
    "timestamp",
    "utterance_text",
    "main_therapist_behaviour",
    "client_talk_type",
)

THERAPIST_LABELS = ("reflection", "question", "therapist_input", "other")
CLIENT_LABELS = ("change", "neutral", "sustain")


@dataclass(frozen=True)
class AnnoMIPublicComparatorBundle:
    """Serializable outputs from a verified AnnoMI CSV pair."""

    corpus: list[dict[str, Any]]
    codebook: dict[str, Any]
    segments: list[dict[str, Any]]
    d3_gold: dict[str, Any]
    source_manifest: dict[str, Any]


def build_annomi_public_comparator(
    full_csv: Path | str,
    simple_csv: Path | str,
    *,
    expected_full_sha256: str | None = None,
    expected_simple_sha256: str | None = None,
    transcript_ids: Sequence[str] | None = None,
) -> AnnoMIPublicComparatorBundle:
    """Build a D3 public comparator from ten-rater or explicit single-rater dialogues."""
    full_path = Path(full_csv)
    simple_path = Path(simple_csv)
    full_hash = _sha256_file(full_path)
    simple_hash = _sha256_file(simple_path)
    _require_expected_hash(full_hash, expected_full_sha256, "AnnoMI-full.csv")
    _require_expected_hash(simple_hash, expected_simple_sha256, "AnnoMI-simple.csv")

    full_rows = _read_csv(full_path, FULL_FIELDS)
    simple_rows = _read_csv(simple_path, SIMPLE_FIELDS)
    simple_units = _unique_simple_units(simple_rows)
    single_rater_mode = transcript_ids is not None
    if single_rater_mode:
        selected_ids = _validated_explicit_transcript_ids(transcript_ids)
        full_units = _validated_single_rater_units(
            full_rows,
            simple_units,
            selected_ids,
        )
    else:
        selected_ids = _common_transcript_ids(full_rows)
        full_units = _validated_full_units(full_rows, selected_ids)

    documents: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    applications: list[dict[str, Any]] = []
    tie_counts = Counter()
    unanimous_counts = Counter()
    speaker_counts = Counter()
    unit_vote_metadata: list[dict[str, Any]] = []

    for transcript_id in sorted(selected_ids, key=_numeric_id):
        doc_id = f"annomi-transcript-{transcript_id}"
        content_parts: list[str] = []
        cursor = 0
        transcript_keys = sorted(
            (key for key in full_units if key[0] == transcript_id),
            key=lambda key: _numeric_id(key[1]),
        )
        if not transcript_keys:
            raise ValueError(f"AnnoMI selected transcript {transcript_id} has no utterances")

        first = full_units[transcript_keys[0]][0]
        for index, key in enumerate(transcript_keys):
            raw_rater_rows = full_units[key]
            simple = simple_units.get(key)
            if simple is None:
                raise ValueError(f"AnnoMI-simple.csv is missing common utterance {key}")
            _require_source_identity(raw_rater_rows[0], simple, key)

            speaker = simple["interlocutor"]
            label_field, allowed_labels = _label_contract_for_speaker(speaker, key)
            label = simple[label_field]
            if label not in allowed_labels:
                raise ValueError(
                    f"AnnoMI simple label {label!r} is invalid for {label_field} at {key}"
                )
            votes = Counter(row[label_field] for row in raw_rater_rows)
            max_votes = max(votes.values())
            modal_labels = sorted(value for value, count in votes.items() if count == max_votes)
            if label not in modal_labels:
                raise ValueError(
                    f"AnnoMI simple label {label!r} is not a modal ten-rater label at {key}"
                )
            if len(modal_labels) > 1:
                tie_counts[label_field] += 1
            if len(votes) == 1:
                unanimous_counts[label_field] += 1

            prefix = f"{speaker}: "
            utterance_text = simple["utterance_text"]
            line = prefix + utterance_text
            if index:
                content_parts.append("\n")
                cursor += 1
            start_char = cursor + len(prefix)
            end_char = start_char + len(utterance_text)
            content_parts.append(line)
            cursor += len(line)

            segment_id = f"annomi-{transcript_id}-utterance-{key[1]}"
            segments.append(
                {
                    "id": segment_id,
                    "doc_id": doc_id,
                    "index": index,
                    "start_char": start_char,
                    "end_char": end_char,
                    "speaker": speaker,
                    "text": utterance_text,
                    "decision": "coded",
                }
            )
            applications.append(
                {
                    "code_id": _code_id(label_field, label),
                    "doc_id": doc_id,
                    "start_char": start_char,
                    "end_char": end_char,
                    "segment_id": segment_id,
                    "quote_text": utterance_text,
                }
            )
            ranked_vote_counts = sorted(votes.values(), reverse=True)
            runner_up_votes = (
                ranked_vote_counts[1] if len(ranked_vote_counts) > 1 else 0
            )
            unit_vote_metadata.append(
                {
                    "unit_key": f"{doc_id}|{start_char}:{end_char}",
                    "annotation_field": label_field,
                    "rater_count": len(raw_rater_rows),
                    "selected_label_vote_count": max_votes,
                    "runner_up_vote_count": runner_up_votes,
                    "modal_label_count": len(modal_labels),
                    "vote_margin": max_votes - runner_up_votes,
                }
            )
            speaker_counts[speaker] += 1

        documents.append(
            {
                "id": doc_id,
                "name": f"AnnoMI transcript {transcript_id}",
                "content": "".join(content_parts),
                "metadata": {
                    "source_dataset": "AnnoMI",
                    "source_transcript_id": transcript_id,
                    "mi_quality": first["mi_quality"],
                    "annotation_scope": (
                        "single_published_human_annotator"
                        if single_rater_mode
                        else "ten_independent_expert_raters_author_majority_vote"
                    ),
                },
            }
        )

    corpus_hash = _sha256_jsonable(documents)
    total_units = len(segments)
    if total_units != len(applications):
        raise ValueError("AnnoMI adapter internal error: segment/application counts differ")

    if single_rater_mode:
        agreement_summary = {
            "metric_scope": "single_rater_label_provenance_no_agreement_estimate",
            "rater_count": 1,
            "status": "not_available",
            "reason": "One published human label per selected dialogue cannot estimate agreement.",
        }
    else:
        agreement_summary = {
            "metric_scope": "exact_unanimous_unit_rate_from_ten_raw_annotations",
            "modal_tie_counts": {
                **dict(sorted(tie_counts.items())),
                "total": sum(tie_counts.values()),
            },
            "unit_vote_metadata": unit_vote_metadata,
            "main_therapist_behaviour": {
                "unanimous_units": unanimous_counts["main_therapist_behaviour"],
                "applicable_units": speaker_counts["therapist"],
            },
            "client_talk_type": {
                "unanimous_units": unanimous_counts["client_talk_type"],
                "applicable_units": speaker_counts["client"],
            },
        }
        for field in ("main_therapist_behaviour", "client_talk_type"):
            value = agreement_summary[field]
            value["rate"] = round(
                value["unanimous_units"] / value["applicable_units"], 6
            )

    if single_rater_mode:
        gold_set_id = "annomi-plan258-disjoint-dialogue-public-comparator-v1"
        dataset_name = "AnnoMI disjoint single-rater dialogues"
        coder_count = 1
        adjudicator = "None; published AnnoMI single-rater labels"
        protocol = (
            "One experienced MI practitioner annotated each selected dialogue; "
            "the published simplified label matches that raw annotation."
        )
        notes = (
            "Unseen-dialogue public comparator only. The selected dialogues are disjoint "
            "from prompt development, but the source is publicly available and may be "
            "present in model training data. Single-rater labels do not estimate human "
            "agreement. Dialogues are human-performed demonstrations, not clinical sessions."
        )
    else:
        gold_set_id = "annomi-ten-rater-public-comparator-v1"
        dataset_name = "AnnoMI ten-rater dialogues"
        coder_count = 10
        adjudicator = "AnnoMI authors' published majority-vote aggregation"
        protocol = (
            "Ten experienced MI practitioners independently annotated seven common "
            "dialogues; the dataset authors released raw labels and a majority-voted view."
        )
        notes = (
            "Public comparator only. The source is publicly available and may be present "
            "in model training data. Modal ties retain the label published by the AnnoMI "
            "authors. Dialogues are human-performed demonstrations, not clinical sessions."
        )

    d3_gold = {
        "schema_version": 1,
        "gold_set_id": gold_set_id,
        "dataset_name": dataset_name,
        "split": "public_comparator",
        "corpus_sha256": corpus_hash,
        "project_state_sha256": None,
        "prompt_frozen": single_rater_mode,
        "contamination_checked": False,
        "adjudication": {
            "coder_count": coder_count,
            "adjudicator": adjudicator,
            "protocol": protocol,
            "human_human_agreement": agreement_summary,
            "notes": notes,
        },
        "application_gold": applications,
    }
    validated_gold = validate_d3_gold_set_payload(d3_gold).model_dump(mode="json")

    source_manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.annomi_public_comparator_source",
        "source": {
            "repository_url": "https://github.com/uccollab/AnnoMI",
            "paper_doi": "10.3390/fi15030110",
            "repository_commit": ANNOMI_REPOSITORY_COMMIT,
            "full_csv_sha256": full_hash,
            "simple_csv_sha256": simple_hash,
            "rights": "Public Domain License stated by the associated paper",
        },
        "selection": {
            "rule": (
                "explicit transcript IDs with exactly one published annotator each"
                if single_rater_mode
                else "all and only transcripts with annotator IDs 0 through 9"
            ),
            "transcript_ids": sorted(selected_ids, key=_numeric_id),
            "transcript_count": len(selected_ids),
            "utterance_count": total_units,
            "annotator_count": coder_count,
            "speaker_counts": dict(sorted(speaker_counts.items())),
            "modal_tie_counts": dict(sorted(tie_counts.items())),
            "agreement_summary": agreement_summary,
        },
        "outputs": {
            "corpus_sha256": corpus_hash,
            "code_count": len(THERAPIST_LABELS) + len(CLIENT_LABELS),
            "segment_count": len(segments),
            "application_gold_count": len(applications),
            "split": "public_comparator",
        },
        "caveats": [
            "Public source; not held out and contamination is not ruled out.",
            "Human-performed motivational-interviewing demonstrations, not clinical sessions.",
            *(
                ["Single-rater labels do not estimate human agreement or adjudicated truth."]
                if single_rater_mode
                else []
            ),
            "No D7 contrary-evidence labels are present.",
            "Adapter output is not a QC model score or expert-parity result.",
        ],
    }
    return AnnoMIPublicComparatorBundle(
        corpus=documents,
        codebook=_codebook_payload(),
        segments=segments,
        d3_gold=validated_gold,
        source_manifest=source_manifest,
    )


def write_annomi_public_comparator_bundle(
    bundle: AnnoMIPublicComparatorBundle,
    output_dir: Path | str,
) -> dict[str, Any]:
    """Write a new deterministic bundle directory without overwriting files."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"AnnoMI comparator output already exists: {root}")
    root.mkdir(parents=True)
    payloads = {
        "corpus.json": bundle.corpus,
        "codebook.json": bundle.codebook,
        "segments.json": bundle.segments,
        "d3_gold.json": bundle.d3_gold,
        "source_manifest.json": bundle.source_manifest,
    }
    hashes: dict[str, str] = {}
    for name, payload in payloads.items():
        path = root / name
        encoded = _json_bytes(payload)
        path.write_bytes(encoded)
        hashes[name] = hashlib.sha256(encoded).hexdigest()
    return {
        "output_dir": str(root),
        "files": hashes,
        "corpus_sha256": bundle.d3_gold["corpus_sha256"],
        "application_gold_count": len(bundle.d3_gold["application_gold"]),
    }


def _read_csv(path: Path, expected_fields: tuple[str, ...]) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != expected_fields:
                raise ValueError(
                    f"Unexpected {path.name} schema: {tuple(reader.fieldnames or ())!r}"
                )
            rows = list(reader)
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    if not rows:
        raise ValueError(f"{path.name} contains no rows")
    return rows


def _common_transcript_ids(rows: list[dict[str, str]]) -> set[str]:
    annotators: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        annotators[row["transcript_id"]].add(row["annotator_id"])
    common = {transcript_id for transcript_id, ids in annotators.items() if ids == EXPECTED_ANNOTATOR_IDS}
    if len(common) != EXPECTED_COMMON_TRANSCRIPT_COUNT:
        raise ValueError(
            "Expected exactly seven AnnoMI transcripts with annotators 0 through 9; "
            f"found {sorted(common, key=_numeric_id)}"
        )
    return common


def _validated_full_units(
    rows: list[dict[str, str]], common_ids: set[str]
) -> dict[tuple[str, str], list[dict[str, str]]]:
    units: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    for row in rows:
        if row["transcript_id"] in common_ids:
            units[(row["transcript_id"], row["utterance_id"])].append(row)
    for key, unit_rows in units.items():
        ids = [row["annotator_id"] for row in unit_rows]
        if len(unit_rows) != 10 or set(ids) != EXPECTED_ANNOTATOR_IDS or len(set(ids)) != 10:
            raise ValueError(f"AnnoMI common utterance {key} does not have ten unique raters")
        for field in (
            "mi_quality",
            "video_title",
            "video_url",
            "topic",
            "interlocutor",
            "timestamp",
            "utterance_text",
        ):
            if len({row[field] for row in unit_rows}) != 1:
                raise ValueError(f"AnnoMI common utterance {key} differs across raters in {field}")
    return dict(units)


def _validated_explicit_transcript_ids(transcript_ids: Sequence[str]) -> set[str]:
    requested = [str(value) for value in transcript_ids]
    if not requested:
        raise ValueError("Explicit AnnoMI transcript selection must not be empty")
    if len(requested) != len(set(requested)):
        raise ValueError("Explicit AnnoMI transcript selection contains duplicates")
    for transcript_id in requested:
        _numeric_id(transcript_id)
    return set(requested)


def _validated_single_rater_units(
    rows: list[dict[str, str]],
    simple_units: dict[tuple[str, str], dict[str, str]],
    selected_ids: set[str],
) -> dict[tuple[str, str], list[dict[str, str]]]:
    units: dict[tuple[str, str], list[dict[str, str]]] = defaultdict(list)
    transcript_annotators: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        transcript_id = row["transcript_id"]
        if transcript_id in selected_ids:
            units[(transcript_id, row["utterance_id"])].append(row)
            transcript_annotators[transcript_id].add(row["annotator_id"])

    missing_transcripts = selected_ids - set(transcript_annotators)
    if missing_transcripts:
        raise ValueError(
            "Explicit AnnoMI transcript selection is missing from AnnoMI-full.csv: "
            f"{sorted(missing_transcripts, key=_numeric_id)}"
        )
    for transcript_id in selected_ids:
        annotators = transcript_annotators[transcript_id]
        if len(annotators) != 1:
            raise ValueError(
                f"AnnoMI selected transcript {transcript_id} must have exactly one annotator; "
                f"found {sorted(annotators, key=_numeric_id)}"
            )

    selected_simple_keys = {key for key in simple_units if key[0] in selected_ids}
    if set(units) != selected_simple_keys:
        sort_key = lambda key: (_numeric_id(key[0]), _numeric_id(key[1]))
        missing = sorted(selected_simple_keys - set(units), key=sort_key)
        extra = sorted(set(units) - selected_simple_keys, key=sort_key)
        raise ValueError(
            "AnnoMI selected full/simple utterance keys differ: "
            f"missing_full={missing}, extra_full={extra}"
        )
    for key, unit_rows in units.items():
        if len(unit_rows) != 1:
            raise ValueError(f"AnnoMI selected utterance {key} must have exactly one rater row")
    return dict(units)


def _unique_simple_units(rows: list[dict[str, str]]) -> dict[tuple[str, str], dict[str, str]]:
    units: dict[tuple[str, str], dict[str, str]] = {}
    for row in rows:
        key = (row["transcript_id"], row["utterance_id"])
        if key in units:
            raise ValueError(f"Duplicate AnnoMI-simple.csv utterance key: {key}")
        units[key] = row
    return units


def _require_source_identity(
    full: dict[str, str], simple: dict[str, str], key: tuple[str, str]
) -> None:
    for field in (
        "mi_quality",
        "video_title",
        "video_url",
        "topic",
        "interlocutor",
        "timestamp",
        "utterance_text",
    ):
        if full[field] != simple[field]:
            raise ValueError(f"AnnoMI full/simple source mismatch at {key} in {field}")


def _label_contract_for_speaker(
    speaker: str, key: tuple[str, str]
) -> tuple[str, tuple[str, ...]]:
    if speaker == "therapist":
        return "main_therapist_behaviour", THERAPIST_LABELS
    if speaker == "client":
        return "client_talk_type", CLIENT_LABELS
    raise ValueError(f"Unexpected AnnoMI interlocutor {speaker!r} at {key}")


def _code_id(field: str, label: str) -> str:
    return f"annomi.{field}.{label}"


def _codebook_payload() -> dict[str, Any]:
    codes = []
    for field, labels in (
        ("main_therapist_behaviour", THERAPIST_LABELS),
        ("client_talk_type", CLIENT_LABELS),
    ):
        for label in labels:
            codes.append(
                {
                    "id": _code_id(field, label),
                    "name": label.replace("_", " "),
                    "annotation_field": field,
                    "source": "AnnoMI annotation scheme",
                }
            )
    return {
        "schema_version": 1,
        "dataset_name": "AnnoMI",
        "coding_mode": "fixed_deductive_public_comparator",
        "codes": codes,
    }


def _numeric_id(value: str) -> tuple[int, str]:
    try:
        return int(value), value
    except ValueError:
        raise ValueError(f"AnnoMI identifier must be numeric: {value!r}") from None


def _require_expected_hash(actual: str, expected: str | None, name: str) -> None:
    if expected is not None and actual.lower() != expected.lower():
        raise ValueError(f"{name} SHA-256 mismatch: expected {expected}, found {actual}")


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc


def _sha256_jsonable(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode(
            "utf-8"
        )
    ).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
