"""Deterministic CounselChat MITI public-comparator construction."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from qc_clean.core.d3_gold import validate_d3_gold_set_payload


COUNSELCHAT_REPOSITORY_COMMIT = "ced27c305c06cc587109c76f66b504efd1c06d05"
COUNSELCHAT_CSV_SHA256 = (
    "2e7593b4cc61124405e3ba6f73afb989ba341ad580381ecb80b8c3d6a957ca9b"
)
SELECTION_SALT = "qc-plan259-v1"
FROZEN_SAMPLE_SIZE = 50
FROZEN_DIALOG_IDS_SHA256 = (
    "bf652acaca455252fcba6fb36c4f0d5687c72e055aa8641103229570d062a6a1"
)

SOURCE_FIELDS = (
    "dialog_id",
    "turn_count",
    "turn",
    "author",
    "text",
    "ann1",
    "ann2",
    "stage I agreed label",
    "judge 1 annotation",
    "stage II agreed label",
    "judge 2 annotation",
    "final agreed label",
)

LABEL_MAP = {
    "Open Question": "question",
    "Closed Question": "question",
    "Simple Reflection": "reflection",
    "Complex Reflection": "reflection",
    "Give Information": "therapist_input",
    "Advise with Permission": "therapist_input",
    "Advise without Permission": "therapist_input",
    "Direct": "therapist_input",
    "Warn": "therapist_input",
    "Affirm": "other",
    "Support": "other",
    "Emphasize Autonomy": "other",
    "Self-Disclose": "other",
    "Other": "other",
    "Confront": "other",
}
CONTEXT_ONLY_LABELS = frozenset({"", "-", "N/A"})
THERAPIST_LABELS = ("reflection", "question", "therapist_input", "other")
CLIENT_LABELS = ("change", "neutral", "sustain")


@dataclass(frozen=True)
class CounselChatMITIPublicComparatorBundle:
    """Serializable outputs from a verified CounselChat MITI CSV."""

    corpus: list[dict[str, Any]]
    codebook: dict[str, Any]
    segments: list[dict[str, Any]]
    d3_gold: dict[str, Any]
    source_manifest: dict[str, Any]


def build_counselchat_miti_public_comparator(
    csv_path: Path | str,
    *,
    expected_csv_sha256: str | None = None,
    sample_size: int = FROZEN_SAMPLE_SIZE,
) -> CounselChatMITIPublicComparatorBundle:
    """Build the label-blind, hash-selected CounselChat public comparator."""
    path = Path(csv_path)
    source_hash = _sha256_file(path)
    if (
        expected_csv_sha256 is not None
        and source_hash.lower() != expected_csv_sha256.lower()
    ):
        raise ValueError(
            f"MI Dataset.csv SHA-256 mismatch: expected {expected_csv_sha256}, found {source_hash}"
        )
    rows = _read_csv(path)
    counselchat_ids = {
        row["dialog_id"]
        for row in rows
        if _source_prefix(row["dialog_id"]) == "counsel_chat"
    }
    if sample_size < 1 or sample_size > len(counselchat_ids):
        raise ValueError(
            f"CounselChat sample_size must be between 1 and {len(counselchat_ids)}"
        )
    selected_ids = sorted(
        counselchat_ids,
        key=lambda value: hashlib.sha256(
            f"{SELECTION_SALT}|{value}".encode()
        ).hexdigest(),
    )[:sample_size]
    selected_id_hash = _sha256_jsonable(selected_ids)
    if (
        sample_size == FROZEN_SAMPLE_SIZE
        and selected_id_hash != FROZEN_DIALOG_IDS_SHA256
    ):
        raise ValueError(
            "CounselChat frozen dialogue selection drift: "
            f"expected {FROZEN_DIALOG_IDS_SHA256}, found {selected_id_hash}"
        )

    selected = [row for row in rows if row["dialog_id"] in set(selected_ids)]
    by_dialog: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in selected:
        by_dialog[row["dialog_id"]].append(row)
    if set(by_dialog) != set(selected_ids):
        raise ValueError(
            "CounselChat frozen selection is missing one or more dialogues"
        )

    documents: list[dict[str, Any]] = []
    segments: list[dict[str, Any]] = []
    applications: list[dict[str, Any]] = []
    author_counts: Counter[str] = Counter()
    role_counts: Counter[str] = Counter()
    mapped_counts: Counter[str] = Counter()

    # Preserve the registered hash order, and source row order within each dialogue.
    for dialog_id in selected_ids:
        dialog_rows = by_dialog[dialog_id]
        _validate_dialogue(dialog_id, dialog_rows)
        suffix = _dialog_suffix(dialog_id)
        doc_id = f"counselchat-dialog-{suffix}"
        content_parts: list[str] = []
        cursor = 0
        for index, row in enumerate(dialog_rows):
            author = row["author"]
            speaker = "client" if author == "speaker" else "therapist"
            final_label = row["final agreed label"].strip()
            if author == "speaker":
                if final_label not in CONTEXT_ONLY_LABELS:
                    raise ValueError(
                        f"CounselChat speaker row has unexpected final label {final_label!r} "
                        f"in {dialog_id}"
                    )
                evaluation_role = "context_only"
                mapped_label = None
            else:
                if final_label in CONTEXT_ONLY_LABELS:
                    evaluation_role = "context_only"
                    mapped_label = None
                else:
                    mapped_label = LABEL_MAP.get(final_label)
                    if mapped_label is None:
                        raise ValueError(
                            f"Unexpected CounselChat final label {final_label!r} in {dialog_id}"
                        )
                    evaluation_role = "evaluation"

            prefix = f"{speaker}: "
            text = row["text"]
            if not text:
                raise ValueError(f"CounselChat row has empty text in {dialog_id}")
            if index:
                content_parts.append("\n")
                cursor += 1
            start_char = cursor + len(prefix)
            end_char = start_char + len(text)
            line = prefix + text
            content_parts.append(line)
            cursor += len(line)

            segment_id = f"counselchat-{suffix}-row-{index:03d}"
            segment = {
                "id": segment_id,
                "doc_id": doc_id,
                "index": index,
                "start_char": start_char,
                "end_char": end_char,
                "speaker": speaker,
                "text": text,
                "decision": "coded"
                if evaluation_role == "evaluation"
                else "context_only",
                "evaluation_role": evaluation_role,
            }
            segments.append(segment)
            if mapped_label is not None:
                applications.append(
                    {
                        "code_id": f"annomi.main_therapist_behaviour.{mapped_label}",
                        "doc_id": doc_id,
                        "start_char": start_char,
                        "end_char": end_char,
                        "segment_id": segment_id,
                        "quote_text": text,
                    }
                )
                mapped_counts[mapped_label] += 1
            author_counts[author] += 1
            role_counts[evaluation_role] += 1

        documents.append(
            {
                "id": doc_id,
                "name": f"CounselChat dialogue {suffix}",
                "content": "".join(content_parts),
                "metadata": {
                    "source_dataset": "COLING 2022 Motivational Interviewing Dataset",
                    "source_dialog_id": dialog_id,
                    "source_prefix": "counsel_chat",
                    "annotation_scope": "staged_two_annotator_resolution_with_judges",
                },
            }
        )

    if not applications:
        raise ValueError(
            "CounselChat selected sample contains no mapped evaluation units"
        )
    corpus_hash = _sha256_jsonable(documents)
    d3_gold = validate_d3_gold_set_payload(
        {
            "schema_version": 1,
            "gold_set_id": "counselchat-miti-plan259-public-comparator-v1",
            "dataset_name": "CounselChat MITI mapped public comparator",
            "split": "public_comparator",
            "corpus_sha256": corpus_hash,
            "project_state_sha256": None,
            "prompt_frozen": True,
            "contamination_checked": False,
            "adjudication": {
                "coder_count": 2,
                "adjudicator": "Published staged agreement plus two judge rounds",
                "protocol": (
                    "Two counseling-trained annotators labeled each unit; unresolved labels "
                    "passed through up to two judge stages until a final agreed label."
                ),
                "human_human_agreement": {
                    "metric_scope": "published_corpus_level_not_selected_unit_votes",
                    "counselchat_stage_1_kappa": 0.3059,
                    "counselchat_stage_2_kappa": 0.5029,
                    "counselchat_stage_3_kappa": 0.5193,
                    "status": "per_unit_vote_metadata_not_available",
                },
                "notes": (
                    "Public professional written counseling responses, not MI sessions. "
                    "Final MITI labels are coarsely mapped to the AnnoMI therapist codebook; "
                    "public-model contamination is not ruled out."
                ),
            },
            "application_gold": applications,
        }
    ).model_dump(mode="json")

    manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.counselchat_miti_public_comparator_source",
        "source": {
            "repository_url": "https://github.com/anuradha1992/Motivational-Interviewing-Dataset",
            "paper_url": "https://aclanthology.org/2022.coling-1.293/",
            "repository_commit": COUNSELCHAT_REPOSITORY_COMMIT,
            "csv_sha256": source_hash,
            "rights": "CC BY-NC-SA 3.0",
        },
        "selection": {
            "rule": f"sort SHA-256({SELECTION_SALT}|dialog_id), take first {sample_size}",
            "source_prefix": "counsel_chat",
            "dialog_ids": selected_ids,
            "dialog_ids_sha256": selected_id_hash,
            "dialogue_count": len(selected_ids),
            "source_row_count": len(selected),
            "author_counts": dict(sorted(author_counts.items())),
            "evaluation_role_counts": dict(sorted(role_counts.items())),
            "mapped_label_counts": dict(sorted(mapped_counts.items())),
        },
        "mapping": {
            "final_label_to_annomi_therapist_label": dict(sorted(LABEL_MAP.items())),
            "context_only_final_labels": sorted(CONTEXT_ONLY_LABELS),
            "speaker_rows": "context_only",
        },
        "outputs": {
            "corpus_sha256": corpus_hash,
            "code_count": len(THERAPIST_LABELS) + len(CLIENT_LABELS),
            "segment_count": len(segments),
            "application_gold_count": len(applications),
            "split": "public_comparator",
        },
        "caveats": [
            "Public source; model-training contamination is not ruled out.",
            "Professional written responses to mental-health questions, not MI sessions.",
            "MITI-to-AnnoMI label mapping is coarse and diagnostic.",
            "Published kappa values are corpus-level, not selected-unit vote metadata.",
            "No expert-parity, methodological-validity, superiority, or SOTA claim.",
        ],
    }
    return CounselChatMITIPublicComparatorBundle(
        corpus=documents,
        codebook=_codebook_payload(),
        segments=segments,
        d3_gold=d3_gold,
        source_manifest=manifest,
    )


def write_counselchat_miti_public_comparator_bundle(
    bundle: CounselChatMITIPublicComparatorBundle, output_dir: Path | str
) -> dict[str, Any]:
    """Write a new deterministic comparator bundle without overwriting."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"CounselChat comparator output already exists: {root}")
    root.mkdir(parents=True)
    payloads = {
        "corpus.json": bundle.corpus,
        "codebook.json": bundle.codebook,
        "segments.json": bundle.segments,
        "d3_gold.json": bundle.d3_gold,
        "source_manifest.json": bundle.source_manifest,
    }
    hashes = {}
    for name, payload in payloads.items():
        encoded = _json_bytes(payload)
        (root / name).write_bytes(encoded)
        hashes[name] = hashlib.sha256(encoded).hexdigest()
    return {
        "output_dir": str(root),
        "files": hashes,
        "corpus_sha256": bundle.d3_gold["corpus_sha256"],
        "application_gold_count": len(bundle.d3_gold["application_gold"]),
    }


def _read_csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if tuple(reader.fieldnames or ()) != SOURCE_FIELDS:
                raise ValueError(
                    f"Unexpected {path.name} schema: {tuple(reader.fieldnames or ())!r}"
                )
            rows = list(reader)
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    if not rows:
        raise ValueError(f"{path.name} contains no rows")
    return rows


def _validate_dialogue(dialog_id: str, rows: list[dict[str, str]]) -> None:
    if _source_prefix(dialog_id) != "counsel_chat":
        raise ValueError(f"Selected non-CounselChat dialogue {dialog_id!r}")
    if not rows:
        raise ValueError(f"CounselChat dialogue {dialog_id!r} has no rows")
    turn_counts = {row["turn_count"] for row in rows}
    if turn_counts != {"2"}:
        raise ValueError(
            f"CounselChat dialogue {dialog_id!r} has unexpected turn_count"
        )
    seen_speaker = 0
    for index, row in enumerate(rows):
        if row["dialog_id"] != dialog_id:
            raise ValueError("CounselChat dialogue grouping mismatch")
        author = row["author"]
        if author not in {"speaker", "listener"}:
            raise ValueError(f"Unexpected CounselChat author {author!r} in {dialog_id}")
        expected_turn = "1" if author == "speaker" else "2"
        if row["turn"] != expected_turn:
            raise ValueError(
                f"CounselChat author/turn mismatch in {dialog_id} row {index}"
            )
        if author == "speaker":
            seen_speaker += 1
            if index != 0:
                raise ValueError(f"CounselChat speaker row is not first in {dialog_id}")
    if seen_speaker != 1:
        raise ValueError(
            f"CounselChat dialogue {dialog_id} must have exactly one speaker row"
        )


def _source_prefix(dialog_id: str) -> str:
    return dialog_id.split("|", 1)[0].strip()


def _dialog_suffix(dialog_id: str) -> str:
    if "|" not in dialog_id:
        raise ValueError(f"Unexpected CounselChat dialog_id {dialog_id!r}")
    suffix = dialog_id.split("|", 1)[1].strip()
    if not suffix.isdigit():
        raise ValueError(f"CounselChat dialog suffix must be numeric: {dialog_id!r}")
    return suffix


def _codebook_payload() -> dict[str, Any]:
    codes = []
    for field, labels in (
        ("main_therapist_behaviour", THERAPIST_LABELS),
        ("client_talk_type", CLIENT_LABELS),
    ):
        for label in labels:
            codes.append(
                {
                    "id": f"annomi.{field}.{label}",
                    "name": label.replace("_", " "),
                    "annotation_field": field,
                    "source": "AnnoMI annotation scheme; CounselChat MITI labels mapped",
                }
            )
    return {
        "schema_version": 1,
        "dataset_name": "CounselChat MITI mapped to AnnoMI",
        "coding_mode": "fixed_deductive_public_comparator",
        "codes": codes,
    }


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc


def _sha256_jsonable(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode()
    ).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode()
