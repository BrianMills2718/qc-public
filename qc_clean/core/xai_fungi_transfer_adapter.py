"""Strict XAI-FUNGI transfer-substrate adapter.

The adapter creates a source-only ``ProjectState`` from exact released CSV rows
and a separate package containing aggregate human thematic counts. It does not
run a model, infer passage labels, or claim that released rows are ideal coding
units.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import shutil
import stat
import tempfile
import zipfile
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Annotated, Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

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


ZENODO_RECORD = "15222484"
ARTICLE_DOI = "10.1038/s41597-025-05167-6"
PROJECT_ID = "xai-fungi-transfer-substrate-v1"
FROZEN_TIMESTAMP = "2026-07-23T00:00:00+00:00"
SOURCE_MD5S = {
    "CODEBOOK.csv": "b90cac76f0e5df3aabcb1478322830b9",
    "MAXQDA_SUMMARY.csv": "8cfd50bec23d6459c632cc475eb966ea",
    "PROBLEMS.csv": "78fdd4cb137fb233f6dff966c06bc374",
    "QUESTIONS.csv": "d871a460524b3e223c4adaabc32beed6",
    "SLIDES.csv": "a7e07e0c3942cd71057de7e70d4bf4c2",
    "TRANSCRIPTS.zip": "83396f076ebe16e00450c0d15e8281d1",
}
TRANSCRIPT_FIELDS = ("speaker_id", "slide_id", "question_id", "problem_id", "text")
CODEBOOK_FIELDS = ("code", "memo")
SLIDE_FIELDS = ("slide_id", "maxqda_theme", "slide_name", "comment")
QUESTION_FIELDS = ("question_id", "related_slide_id", "question", "question_en")
PROBLEM_FIELDS = (
    "problem_id",
    "średnica_kapelusza_cm",
    "kształt_kapelusza",
    "powierzchnia_kapelusza",
    "kolor_kapelusza",
    "zmienia_kolor_lub_puszcza_mleczko_w_reakcji_na_uszkodzenie",
    "sposób_przyrastania_blaszek_do_trzonu",
    "gęstość_blaszek",
    "kolor_blaszek",
    "wysokość_trzonu_cm",
    "szerokość_trzonu_mm",
    "podstawa_trzonu",
    "powierzchnia_trzonu",
    "kolor_trzonu",
    "typ_hymenoforu",
    "kolor_hymenoforu",
    "obecność_pierścienia",
    "typ_pierścienia",
    "kolor_zarodników",
    "siedlisko",
    "pora_roku",
    "model_class",
    "model_probability",
)
CONTEXT_COLUMNS = (
    "descriptive statistics",
    "counterfactual analysis",
    "anchor",
    "LIME",
    "waterfall",
    "bee swarm",
    "text slides",
    "box plots",
    "histograms",
    "distribution of features",
)
SUMMARY_FIELDS = ("code", *CONTEXT_COLUMNS, "participant_id")
KNOWN_SLIDE_AMBIGUITIES = {"__S11__": ("histograms", "text slides")}
KNOWN_QUESTION_AMBIGUITIES = {
    "__Q16__": ("__S13__", "__S14__"),
    "__Q17__": ("__S13__", "__S14__"),
}
KNOWN_UNRESOLVED_SLIDE_REFERENCES = ("__S00__", "__S88__", "__S99__")
OFFICIAL_EXPECTED_COUNTS = {
    "source_file_count": 6,
    "transcript_member_count": 38,
    "transcript_row_count": 14835,
    "document_count": 38,
    "segment_count": 14834,
    "blank_row_exclusion_count": 1,
    "participant_count": 39,
    "speaker_count": 44,
    "duplicate_row_occurrence_count": 380,
    "human_code_count": 82,
    "aggregate_row_count": 2886,
    "explicit_zero_row_count": 1456,
    "nonzero_row_count": 1430,
    "total_occurrence_count": 7600,
    "context_count": 10,
    "slide_row_count": 16,
    "question_row_count": 19,
    "problem_row_count": 3,
}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Md5 = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class AtomicSourceUnit(_StrictModel):
    id: str
    archive_member: str
    csv_row_number: int = Field(ge=2)
    doc_id: str
    segment_id: str
    segment_index: int = Field(ge=0)
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    speaker_id: str = Field(min_length=1)
    slide_id: str
    question_id: str
    problem_id: str
    text_sha256: Sha256


class AtomicSourceExclusion(_StrictModel):
    id: str
    archive_member: str
    csv_row_number: int = Field(ge=2)
    reason: Literal["blank_text"]
    speaker_id: str
    slide_id: str
    question_id: str
    problem_id: str


class AtomicSourceMap(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_atomic_source_map"]
    project_id: str
    project_state_sha256: Sha256
    units: list[AtomicSourceUnit]
    exclusions: list[AtomicSourceExclusion]


class HumanCode(_StrictModel):
    id: str
    path: str = Field(min_length=1)
    memo: str
    parent_id: str | None
    depth: int = Field(ge=1)


class AggregateHumanRow(_StrictModel):
    id: str
    participant_id: str = Field(min_length=1)
    code_id: str
    theme_counts: dict[str, int]
    total_occurrences: int = Field(ge=0)


class HumanProcess(_StrictModel):
    independent_code_generators: Literal[2]
    coordinated_coders: Literal[3]
    per_coder_labels: Literal["not_released"]
    human_human_agreement: Literal["not_available"]
    associated_article_doi: str


class HumanAnalysisCounts(_StrictModel):
    participant_count: int = Field(ge=1)
    human_code_count: int = Field(ge=1)
    aggregate_row_count: int = Field(ge=1)
    explicit_zero_row_count: int = Field(ge=0)
    nonzero_row_count: int = Field(ge=0)
    total_occurrence_count: int = Field(ge=0)
    context_count: int = Field(ge=1)


class HumanAnalysisPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_aggregate_human_analysis"]
    dataset_name: Literal["XAI-FUNGI"]
    split: Literal["public_transfer"]
    project_id: str
    project_state_sha256: Sha256
    corpus_sha256: Sha256
    outcome_granularity: Literal["participant_code_context_aggregate_counts"]
    context_columns: list[str]
    process: HumanProcess
    human_codes: list[HumanCode]
    aggregate_rows: list[AggregateHumanRow]
    counts: HumanAnalysisCounts
    caveats: list[str]


class SourceFileRecord(_StrictModel):
    filename: str
    md5: Md5
    sha256: Sha256
    byte_size: int = Field(gt=0)


class IdentifierAmbiguity(_StrictModel):
    source: Literal["SLIDES.csv", "QUESTIONS.csv"]
    identifier: str
    row_numbers: list[int]
    distinct_values: list[str]


class SourceCounts(_StrictModel):
    source_file_count: int = Field(ge=1)
    transcript_member_count: int = Field(ge=1)
    transcript_row_count: int = Field(ge=1)
    document_count: int = Field(ge=1)
    segment_count: int = Field(ge=1)
    blank_row_exclusion_count: int = Field(ge=0)
    participant_count: int = Field(ge=1)
    speaker_count: int = Field(ge=1)
    duplicate_row_occurrence_count: int = Field(ge=0)
    slide_row_count: int = Field(ge=1)
    question_row_count: int = Field(ge=1)
    problem_row_count: int = Field(ge=1)


class SourceOutputs(_StrictModel):
    project_id: str
    project_state_sha256: Sha256
    corpus_sha256: Sha256
    atomic_source_map_sha256: Sha256
    human_analysis_sha256: Sha256
    human_analysis_present_in_state: Literal[False]
    pipeline_has_run: Literal[False]


class SourceManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_transfer_source"]
    zenodo_record: str
    article_doi: str
    dataset_rights: Literal["CC BY 4.0"]
    article_rights: Literal["CC BY-NC-ND 4.0"]
    files: list[SourceFileRecord]
    counts: SourceCounts
    identifier_ambiguities: list[IdentifierAmbiguity]
    unresolved_slide_references: list[str]
    outputs: SourceOutputs
    caveats: list[str]


class BundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.xai_fungi_transfer_bundle"]
    project_id: str
    files: dict[str, Sha256]


@dataclass(frozen=True)
class XAIFungiTransferBundle:
    project_state: dict[str, Any]
    atomic_source_map: dict[str, Any]
    human_analysis: dict[str, Any]
    source_manifest: dict[str, Any]


def build_xai_fungi_transfer_bundle(
    source_dir: Path | str,
    *,
    expected_md5s: Mapping[str, str] = SOURCE_MD5S,
    expected_counts: Mapping[str, int] = OFFICIAL_EXPECTED_COUNTS,
    expected_slide_ambiguities: Mapping[str, Sequence[str]] = KNOWN_SLIDE_AMBIGUITIES,
    expected_question_ambiguities: Mapping[
        str, Sequence[str]
    ] = KNOWN_QUESTION_AMBIGUITIES,
    expected_unresolved_slide_references: Sequence[
        str
    ] = KNOWN_UNRESOLVED_SLIDE_REFERENCES,
) -> XAIFungiTransferBundle:
    """Build a deterministic source-only state and separate aggregate package."""
    root = Path(source_dir)
    checksums = _validated_md5s(expected_md5s)
    expected = _validated_counts(expected_counts)
    actual_files = _flat_file_names(root)
    if actual_files != set(checksums):
        raise ValueError(
            "XAI-FUNGI source filenames differ from the frozen set: "
            f"missing={sorted(set(checksums) - actual_files)}, "
            f"extra={sorted(actual_files - set(checksums))}"
        )
    records: list[SourceFileRecord] = []
    for filename in sorted(checksums):
        path = root / filename
        md5 = _md5_file(path)
        _require_hash(md5, checksums[filename], filename, "MD5")
        records.append(
            SourceFileRecord(
                filename=filename,
                md5=md5,
                sha256=_sha256_file(path),
                byte_size=path.stat().st_size,
            )
        )

    code_rows = _read_csv_file(root / "CODEBOOK.csv", CODEBOOK_FIELDS)
    summary_rows = _read_csv_file(root / "MAXQDA_SUMMARY.csv", SUMMARY_FIELDS)
    slide_rows = _read_csv_file(root / "SLIDES.csv", SLIDE_FIELDS)
    question_rows = _read_csv_file(root / "QUESTIONS.csv", QUESTION_FIELDS)
    problem_rows = _read_csv_file(root / "PROBLEMS.csv", PROBLEM_FIELDS)
    human_codes, code_id_by_path = _build_human_codes(code_rows)
    slide_ambiguities = _identifier_ambiguities(
        slide_rows, "slide_id", "maxqda_theme", "SLIDES.csv"
    )
    question_ambiguities = _identifier_ambiguities(
        question_rows, "question_id", "related_slide_id", "QUESTIONS.csv"
    )
    _require_ambiguities(slide_ambiguities, expected_slide_ambiguities, "slide")
    _require_ambiguities(
        question_ambiguities, expected_question_ambiguities, "question"
    )

    slide_ids = {row["slide_id"] for _, row in slide_rows}
    question_ids = {row["question_id"] for _, row in question_rows}
    problem_ids = {row["problem_id"] for _, row in problem_rows}
    _require_nonblank_unique(problem_rows, "problem_id", "problem")
    for row_number, row in question_rows:
        if not row["related_slide_id"] or row["related_slide_id"] not in slide_ids:
            raise ValueError(f"Unknown related slide at QUESTIONS.csv row {row_number}")
    aggregate_rows, participants, human_counts = _build_aggregate_rows(
        summary_rows, code_id_by_path, slide_rows
    )

    transcript = _read_transcript_archive(root / "TRANSCRIPTS.zip")
    unresolved_slide_refs = sorted(transcript["slide_references"] - slide_ids)
    expected_unresolved = sorted(expected_unresolved_slide_references)
    if unresolved_slide_refs != expected_unresolved:
        raise ValueError(
            "Unresolved transcript slide-reference drift: "
            f"expected {expected_unresolved}, got {unresolved_slide_refs}"
        )
    unknown_questions = transcript["question_references"] - question_ids
    unknown_problems = transcript["problem_references"] - problem_ids
    if unknown_questions or unknown_problems:
        raise ValueError(
            "Unknown transcript context references: "
            f"questions={sorted(unknown_questions)}, problems={sorted(unknown_problems)}"
        )
    _validate_member_participants(transcript["member_speakers"], participants)

    documents: list[Document] = []
    segments: list[Segment] = []
    units: list[AtomicSourceUnit] = []
    exclusions: list[AtomicSourceExclusion] = []
    for member in sorted(transcript["rows"]):
        rows = transcript["rows"][member]
        doc_id = _document_id(member)
        content_parts: list[str] = []
        member_segments: list[Segment] = []
        member_units: list[AtomicSourceUnit] = []
        cursor = 0
        for row_number, row in rows:
            text = row["text"]
            common = {
                "archive_member": member,
                "csv_row_number": row_number,
                "speaker_id": row["speaker_id"],
                "slide_id": row["slide_id"],
                "question_id": row["question_id"],
                "problem_id": row["problem_id"],
            }
            if not text.strip():
                exclusions.append(
                    AtomicSourceExclusion(
                        id=_stable_id("exclusion", member, str(row_number)),
                        **common,
                        reason="blank_text",
                    )
                )
                continue
            if content_parts:
                content_parts.append("\n")
                cursor += 1
            start = cursor
            content_parts.append(text)
            cursor += len(text)
            index = len(member_segments)
            segment_id = _stable_id(
                "segment", member, str(row_number), str(start), str(cursor), text
            )
            segment = Segment(
                id=segment_id,
                doc_id=doc_id,
                index=index,
                start_char=start,
                end_char=cursor,
                speaker=row["speaker_id"],
                text=text,
            )
            member_segments.append(segment)
            member_units.append(
                AtomicSourceUnit(
                    id=_stable_id("unit", member, str(row_number)),
                    **common,
                    doc_id=doc_id,
                    segment_id=segment_id,
                    segment_index=index,
                    start_char=start,
                    end_char=cursor,
                    text_sha256=_sha256_bytes(text.encode("utf-8")),
                )
            )
        content = "".join(content_parts)
        member_participants = sorted(
            set(transcript["member_speakers"][member]) & participants
        )
        documents.append(
            Document(
                id=doc_id,
                name=f"XAI-FUNGI transcript {member.removesuffix('.csv')}",
                content=content,
                detected_speakers=sorted(transcript["member_speakers"][member]),
                metadata={
                    "source_dataset": "XAI-FUNGI",
                    "source_archive_member": member,
                    "source_participant_ids": member_participants,
                    "source_archive_sha256": _sha256_file(root / "TRANSCRIPTS.zip"),
                    "rights": "CC BY 4.0",
                    "human_analysis_present_in_state": False,
                },
            )
        )
        segments.extend(member_segments)
        units.extend(member_units)

    state = ProjectState(
        id=PROJECT_ID,
        name="XAI-FUNGI transfer substrate",
        created_at=FROZEN_TIMESTAMP,
        updated_at=FROZEN_TIMESTAMP,
        config=ProjectConfig(
            methodology="default",
            model_name="none",
            created_at=FROZEN_TIMESTAMP,
            extra={
                "adapter": "xai_fungi_transfer_adapter_v1",
                "public_transfer": True,
                "atomic_unit_contract": "exact_released_csv_row",
                "ideal_primary_coding_unit_claim": False,
                "human_analysis_present_in_state": False,
                "pipeline_has_run": False,
            },
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(
            phenomenon="How domain experts understand and evaluate XAI explanations",
            population="Released XAI-FUNGI study participants",
            sampling_frame="Public consented, anonymized XAI-FUNGI interview release",
            inclusion_criteria=["Transcript member in the pinned official archive"],
            exclusion_criteria=["One whitespace-only released transcript row"],
            notes=(
                "Polish core interview content with English post-processing metadata; "
                "public transfer corpus, not held out and not passage-level gold."
            ),
        ),
        codebook=Codebook(
            methodology="default",
            created_by=Provenance.SYSTEM,
            created_at=FROZEN_TIMESTAMP,
        ),
        segments=segments,
        data_warnings=[
            "Human codebook and aggregate outcomes are intentionally absent from this ProjectState.",
            "Segments are exact released CSV rows, not asserted ideal qualitative coding units.",
            "Known duplicate and unresolved context identifiers are preserved in the source manifest.",
            "Raw and unit-level transfer artifacts remain local.",
        ],
    )
    state_payload = state.model_dump(mode="json")
    state_hash = _sha256_jsonable(state_payload)
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    atomic_map = AtomicSourceMap(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_atomic_source_map",
        project_id=PROJECT_ID,
        project_state_sha256=state_hash,
        units=units,
        exclusions=exclusions,
    ).model_dump(mode="json")
    atomic_hash = _sha256_jsonable(atomic_map)

    human_package = HumanAnalysisPackage(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_aggregate_human_analysis",
        dataset_name="XAI-FUNGI",
        split="public_transfer",
        project_id=PROJECT_ID,
        project_state_sha256=state_hash,
        corpus_sha256=corpus_hash,
        outcome_granularity="participant_code_context_aggregate_counts",
        context_columns=list(CONTEXT_COLUMNS),
        process={
            "independent_code_generators": 2,
            "coordinated_coders": 3,
            "per_coder_labels": "not_released",
            "human_human_agreement": "not_available",
            "associated_article_doi": ARTICLE_DOI,
        },
        human_codes=human_codes,
        aggregate_rows=aggregate_rows,
        counts=human_counts,
        caveats=[
            "Released outcomes are aggregate counts, not exact passage labels or D3 gold.",
            "Missing participant/code rows are absent; explicit released zeros remain explicit.",
            "No per-coder labels or human-human agreement statistic is released.",
            "Public, contamination-possible transfer substrate; no validity or parity claim.",
        ],
    ).model_dump(mode="json")
    human_hash = _sha256_jsonable(human_package)

    actual_source_counts = {
        "source_file_count": len(records),
        "transcript_member_count": len(transcript["rows"]),
        "transcript_row_count": transcript["row_count"],
        "document_count": len(documents),
        "segment_count": len(segments),
        "blank_row_exclusion_count": len(exclusions),
        "participant_count": len(participants),
        "speaker_count": len(transcript["speakers"]),
        "duplicate_row_occurrence_count": transcript["duplicate_occurrences"],
        "slide_row_count": len(slide_rows),
        "question_row_count": len(question_rows),
        "problem_row_count": len(problem_rows),
    }
    combined_counts = {**actual_source_counts, **human_counts.model_dump(mode="json")}
    _require_counts(combined_counts, expected)
    ambiguity_records = [
        *slide_ambiguities,
        *question_ambiguities,
    ]
    source_manifest = SourceManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_source",
        zenodo_record=ZENODO_RECORD,
        article_doi=ARTICLE_DOI,
        dataset_rights="CC BY 4.0",
        article_rights="CC BY-NC-ND 4.0",
        files=records,
        counts=SourceCounts(**actual_source_counts),
        identifier_ambiguities=ambiguity_records,
        unresolved_slide_references=unresolved_slide_refs,
        outputs={
            "project_id": PROJECT_ID,
            "project_state_sha256": state_hash,
            "corpus_sha256": corpus_hash,
            "atomic_source_map_sha256": atomic_hash,
            "human_analysis_sha256": human_hash,
            "human_analysis_present_in_state": False,
            "pipeline_has_run": False,
        },
        caveats=[
            "Duplicate source rows remain distinct by archive member and CSV row number.",
            "Duplicate and unresolved released context identifiers are reported, not collapsed.",
            "No grouping, summary, context packet, semantic alignment, pipeline, or model call occurred.",
            "This adapter is substrate, not transfer performance or methodological-validity evidence.",
        ],
    ).model_dump(mode="json")
    bundle = XAIFungiTransferBundle(
        project_state=state_payload,
        atomic_source_map=atomic_map,
        human_analysis=human_package,
        source_manifest=source_manifest,
    )
    _validate_bundle_payloads(bundle)
    return bundle


def write_xai_fungi_transfer_bundle(
    bundle: XAIFungiTransferBundle, output_dir: Path | str
) -> dict[str, Any]:
    """Atomically write a deterministic new bundle directory."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"XAI-FUNGI transfer output already exists: {root}")
    _validate_bundle_payloads(bundle)
    state = ProjectState.model_validate(bundle.project_state)
    payloads = {
        f"projects/{state.id}.json": bundle.project_state,
        "atomic_source_map.json": bundle.atomic_source_map,
        "human_analysis.json": bundle.human_analysis,
        "source_manifest.json": bundle.source_manifest,
    }
    encoded = {name: _json_bytes(payload) for name, payload in payloads.items()}
    manifest = BundleManifest(
        schema_version=1,
        package_type="qualitative_coding.xai_fungi_transfer_bundle",
        project_id=state.id,
        files={name: _sha256_bytes(value) for name, value in encoded.items()},
    )
    encoded["bundle_manifest.json"] = _json_bytes(manifest.model_dump(mode="json"))
    root.parent.mkdir(parents=True, exist_ok=True)
    temporary = Path(tempfile.mkdtemp(prefix=f".{root.name}.", dir=root.parent))
    try:
        for relative_name, value in encoded.items():
            path = temporary / relative_name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        os.replace(temporary, root)
    except Exception:
        shutil.rmtree(temporary, ignore_errors=True)
        raise
    return {"output_dir": str(root), **verify_xai_fungi_transfer_bundle(root)}


def verify_xai_fungi_transfer_bundle(bundle_dir: Path | str) -> dict[str, Any]:
    """Verify exact files, hashes, schemas, round trips, and source separation."""
    root = Path(bundle_dir)
    manifest = BundleManifest.model_validate(
        _read_json_object(root / "bundle_manifest.json")
    )
    expected_files = set(manifest.files) | {"bundle_manifest.json"}
    actual_files = {
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()
    }
    if actual_files != expected_files:
        raise ValueError(
            "XAI-FUNGI bundle file set mismatch: "
            f"missing={sorted(expected_files - actual_files)}, "
            f"extra={sorted(actual_files - expected_files)}"
        )
    for relative_name, expected_hash in manifest.files.items():
        if _sha256_file(root / relative_name) != expected_hash:
            raise ValueError(f"XAI-FUNGI bundle hash mismatch for {relative_name}")
    state = ProjectState.model_validate(
        _read_json_object(root / f"projects/{manifest.project_id}.json")
    )
    bundle = XAIFungiTransferBundle(
        project_state=state.model_dump(mode="json"),
        atomic_source_map=_read_json_object(root / "atomic_source_map.json"),
        human_analysis=_read_json_object(root / "human_analysis.json"),
        source_manifest=_read_json_object(root / "source_manifest.json"),
    )
    _validate_bundle_payloads(bundle)
    human = HumanAnalysisPackage.model_validate(bundle.human_analysis)
    source = SourceManifest.model_validate(bundle.source_manifest)
    return {
        "status": "ok",
        "project_id": state.id,
        "files": dict(sorted(manifest.files.items())),
        **source.counts.model_dump(mode="json"),
        **human.counts.model_dump(mode="json"),
    }


def _validate_bundle_payloads(bundle: XAIFungiTransferBundle) -> None:
    state = ProjectState.model_validate(bundle.project_state)
    atomic = AtomicSourceMap.model_validate(bundle.atomic_source_map)
    human = HumanAnalysisPackage.model_validate(bundle.human_analysis)
    source = SourceManifest.model_validate(bundle.source_manifest)
    if (
        len({state.id, atomic.project_id, human.project_id, source.outputs.project_id})
        != 1
    ):
        raise ValueError("XAI-FUNGI bundle project IDs do not match")
    if (
        state.codebook.codes
        or state.code_applications
        or state.claims
        or state.memos
        or state.phase_results
        or state.grounding_issues
        or state.code_relationships
        or state.entities
        or state.entity_relationships
        or state.observed_patterns
        or state.abductive_explanations
        or state.claim_relationships
        or state.review_decisions
        or state.codebook_history
        or state.perspective_analysis is not None
        or state.synthesis is not None
        or state.core_categories
        or state.theoretical_model is not None
        or state.irr_result is not None
        or state.stability_result is not None
    ):
        raise ValueError(
            "Human analysis or pipeline output leaked into XAI-FUNGI ProjectState"
        )
    state_hash = _sha256_jsonable(state.model_dump(mode="json"))
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    atomic_hash = _sha256_jsonable(atomic.model_dump(mode="json"))
    human_hash = _sha256_jsonable(human.model_dump(mode="json"))
    if atomic.project_state_sha256 != state_hash:
        raise ValueError("Atomic source map ProjectState hash mismatch")
    if human.project_state_sha256 != state_hash or human.corpus_sha256 != corpus_hash:
        raise ValueError("Human-analysis state/corpus hash mismatch")
    outputs = source.outputs
    expected_hashes = (state_hash, corpus_hash, atomic_hash, human_hash)
    actual_hashes = (
        outputs.project_state_sha256,
        outputs.corpus_sha256,
        outputs.atomic_source_map_sha256,
        outputs.human_analysis_sha256,
    )
    if actual_hashes != expected_hashes:
        raise ValueError("XAI-FUNGI source-manifest output hash mismatch")
    documents = {document.id: document for document in state.corpus.documents}
    segments = {segment.id: segment for segment in state.segments}
    if len(documents) != len(state.corpus.documents) or len(segments) != len(
        state.segments
    ):
        raise ValueError("Duplicate XAI-FUNGI document or segment ID")
    unit_ids: set[str] = set()
    source_rows: set[tuple[str, int]] = set()
    for unit in atomic.units:
        if (
            unit.id in unit_ids
            or (unit.archive_member, unit.csv_row_number) in source_rows
        ):
            raise ValueError("Duplicate XAI-FUNGI atomic unit identity")
        unit_ids.add(unit.id)
        source_rows.add((unit.archive_member, unit.csv_row_number))
        segment = segments.get(unit.segment_id)
        document = documents.get(unit.doc_id)
        if segment is None or document is None:
            raise ValueError(f"Unknown source-map target: {unit.id}")
        if (
            segment.doc_id != unit.doc_id
            or segment.index != unit.segment_index
            or segment.start_char != unit.start_char
            or segment.end_char != unit.end_char
            or segment.speaker != unit.speaker_id
        ):
            raise ValueError(f"Atomic source metadata mismatch: {unit.id}")
        text = document.content[unit.start_char : unit.end_char]
        if (
            text != segment.text
            or _sha256_bytes(text.encode("utf-8")) != unit.text_sha256
        ):
            raise ValueError(f"Atomic source text does not round-trip: {unit.id}")
    if set(segments) != {unit.segment_id for unit in atomic.units}:
        raise ValueError("Atomic source map does not cover the exact segment universe")
    for exclusion in atomic.exclusions:
        key = (exclusion.archive_member, exclusion.csv_row_number)
        if exclusion.id in unit_ids or key in source_rows:
            raise ValueError("Duplicate XAI-FUNGI exclusion identity")
        unit_ids.add(exclusion.id)
        source_rows.add(key)
    if len(atomic.units) + len(atomic.exclusions) != source.counts.transcript_row_count:
        raise ValueError("Atomic source rows do not match transcript-row count")
    atomic_members = {row.archive_member for row in [*atomic.units, *atomic.exclusions]}
    if len(atomic_members) != source.counts.transcript_member_count:
        raise ValueError("Atomic source members do not match transcript-member count")
    atomic_speakers = {row.speaker_id for row in [*atomic.units, *atomic.exclusions]}
    if len(atomic_speakers) != source.counts.speaker_count:
        raise ValueError("Atomic source speakers do not match speaker count")
    duplicate_occurrences = 0
    keys_by_member: dict[str, list[tuple[str, ...]]] = defaultdict(list)
    for unit in atomic.units:
        keys_by_member[unit.archive_member].append(
            (
                unit.speaker_id,
                unit.slide_id,
                unit.question_id,
                unit.problem_id,
                unit.text_sha256,
            )
        )
    for keys in keys_by_member.values():
        duplicate_occurrences += sum(count - 1 for count in Counter(keys).values())
    if duplicate_occurrences != source.counts.duplicate_row_occurrence_count:
        raise ValueError("Atomic source duplicate-row count mismatch")

    code_ids = {code.id for code in human.human_codes}
    if len(code_ids) != len(human.human_codes):
        raise ValueError("Duplicate XAI-FUNGI human code ID")
    if human.context_columns != list(CONTEXT_COLUMNS):
        raise ValueError("XAI-FUNGI human-analysis context-column contract drift")
    for code in human.human_codes:
        if code.parent_id is not None and code.parent_id not in code_ids:
            raise ValueError(f"Unknown XAI-FUNGI human code parent: {code.id}")
        parts = code.path.split(" > ")
        if code.depth != len(parts) or code.id != _stable_id("human-code", code.path):
            raise ValueError(f"XAI-FUNGI human code identity drift: {code.id}")
    pairs: set[tuple[str, str]] = set()
    for row in human.aggregate_rows:
        pair = (row.participant_id, row.code_id)
        if pair in pairs:
            raise ValueError("Duplicate XAI-FUNGI participant/code aggregate row")
        pairs.add(pair)
        if row.code_id not in code_ids:
            raise ValueError(f"Unknown XAI-FUNGI aggregate code ID: {row.code_id}")
        code_path = next(
            code.path for code in human.human_codes if code.id == row.code_id
        )
        if row.id != _stable_id("aggregate", row.participant_id, code_path):
            raise ValueError(f"XAI-FUNGI aggregate row identity drift: {row.id}")
        if set(row.theme_counts) != set(human.context_columns):
            raise ValueError(f"XAI-FUNGI context-column drift: {row.id}")
        if any(
            type(value) is not int or value < 0 for value in row.theme_counts.values()
        ):
            raise ValueError(f"Invalid XAI-FUNGI aggregate count: {row.id}")
        if row.total_occurrences != sum(row.theme_counts.values()):
            raise ValueError(f"XAI-FUNGI aggregate total mismatch: {row.id}")
    actual_human = {
        "participant_count": len({row.participant_id for row in human.aggregate_rows}),
        "human_code_count": len(human.human_codes),
        "aggregate_row_count": len(human.aggregate_rows),
        "explicit_zero_row_count": sum(
            row.total_occurrences == 0 for row in human.aggregate_rows
        ),
        "nonzero_row_count": sum(
            row.total_occurrences > 0 for row in human.aggregate_rows
        ),
        "total_occurrence_count": sum(
            row.total_occurrences for row in human.aggregate_rows
        ),
        "context_count": len(human.context_columns),
    }
    _require_counts(actual_human, human.counts.model_dump(mode="json"))
    if human.counts.participant_count != source.counts.participant_count:
        raise ValueError("Source and human-analysis participant counts differ")
    actual_source = {
        "document_count": len(documents),
        "segment_count": len(segments),
        "blank_row_exclusion_count": len(atomic.exclusions),
    }
    for key, value in actual_source.items():
        if getattr(source.counts, key) != value:
            raise ValueError(f"XAI-FUNGI source count mismatch for {key}")
    if len(source.files) != source.counts.source_file_count:
        raise ValueError("XAI-FUNGI source-file count mismatch")
    if len({record.filename for record in source.files}) != len(source.files):
        raise ValueError("Duplicate XAI-FUNGI source-file record")
    ambiguity_keys: set[tuple[str, str]] = set()
    for ambiguity in source.identifier_ambiguities:
        key = (ambiguity.source, ambiguity.identifier)
        if (
            key in ambiguity_keys
            or len(ambiguity.row_numbers) < 2
            or ambiguity.row_numbers != sorted(set(ambiguity.row_numbers))
            or len(ambiguity.distinct_values) < 2
            or ambiguity.distinct_values != sorted(set(ambiguity.distinct_values))
        ):
            raise ValueError("Malformed XAI-FUNGI identifier ambiguity record")
        ambiguity_keys.add(key)


def _read_transcript_archive(path: Path) -> dict[str, Any]:
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError(
            f"Could not open strict transcript archive {path}: {exc}"
        ) from exc
    with archive:
        infos = archive.infolist()
        names = [info.filename for info in infos]
        if not names or len(names) != len(set(names)):
            raise ValueError(
                "Transcript archive member names must be non-empty and unique"
            )
        rows_by_member: dict[str, list[tuple[int, dict[str, str]]]] = {}
        speakers: set[str] = set()
        member_speakers: dict[str, set[str]] = {}
        duplicate_occurrences = 0
        slide_refs: set[str] = set()
        question_refs: set[str] = set()
        problem_refs: set[str] = set()
        for info in infos:
            member_path = PurePosixPath(info.filename)
            mode = info.external_attr >> 16
            if (
                info.is_dir()
                or member_path.is_absolute()
                or len(member_path.parts) != 1
                or ".." in member_path.parts
                or member_path.suffix.lower() != ".csv"
                or stat.S_IFMT(mode) == stat.S_IFLNK
            ):
                raise ValueError(
                    f"Unsafe or unsupported transcript archive member: {info.filename!r}"
                )
            raw = archive.read(info)
            rows = _read_csv_bytes(raw, info.filename, TRANSCRIPT_FIELDS)
            rows_by_member[info.filename] = rows
            member_speakers[info.filename] = set()
            member_row_keys: list[tuple[str, ...]] = []
            for row_number, row in rows:
                if not row["speaker_id"]:
                    raise ValueError(
                        f"Blank speaker at {info.filename} row {row_number}"
                    )
                speakers.add(row["speaker_id"])
                member_speakers[info.filename].add(row["speaker_id"])
                member_row_keys.append(tuple(row[field] for field in TRANSCRIPT_FIELDS))
                if row["slide_id"]:
                    slide_refs.add(row["slide_id"])
                if row["question_id"]:
                    question_refs.add(row["question_id"])
                if row["problem_id"]:
                    problem_refs.add(row["problem_id"])
            duplicate_occurrences += sum(
                value - 1 for value in Counter(member_row_keys).values()
            )
        return {
            "rows": rows_by_member,
            "row_count": sum(len(rows) for rows in rows_by_member.values()),
            "speakers": speakers,
            "member_speakers": member_speakers,
            "duplicate_occurrences": duplicate_occurrences,
            "slide_references": slide_refs,
            "question_references": question_refs,
            "problem_references": problem_refs,
        }


def _build_human_codes(
    rows: list[tuple[int, dict[str, str]]],
) -> tuple[list[HumanCode], dict[str, str]]:
    paths: list[str] = []
    memos: dict[str, str] = {}
    for row_number, row in rows:
        path = row["code"]
        if not path or path.strip() != path:
            raise ValueError(f"Invalid code path at CODEBOOK.csv row {row_number}")
        if path in memos:
            raise ValueError(f"Duplicate code path at CODEBOOK.csv row {row_number}")
        paths.append(path)
        memos[path] = row["memo"]
    ids = {path: _stable_id("human-code", path) for path in paths}
    result: list[HumanCode] = []
    known = set(paths)
    for path in paths:
        parts = path.split(" > ")
        if any(not part for part in parts) or " > ".join(parts) != path:
            raise ValueError(f"Malformed hierarchical code path: {path!r}")
        parent = " > ".join(parts[:-1]) if len(parts) > 1 else None
        if parent is not None and parent not in known:
            raise ValueError(f"Missing codebook parent {parent!r} for {path!r}")
        result.append(
            HumanCode(
                id=ids[path],
                path=path,
                memo=memos[path],
                parent_id=ids[parent] if parent else None,
                depth=len(parts),
            )
        )
    return result, ids


def _build_aggregate_rows(
    rows: list[tuple[int, dict[str, str]]],
    code_ids: Mapping[str, str],
    slide_rows: list[tuple[int, dict[str, str]]],
) -> tuple[list[AggregateHumanRow], set[str], HumanAnalysisCounts]:
    themes = {row["maxqda_theme"] for _, row in slide_rows if row["maxqda_theme"]}
    if themes != set(CONTEXT_COLUMNS):
        raise ValueError(
            f"Summary context columns do not match slide themes: {sorted(themes)}"
        )
    participants: set[str] = set()
    pairs: set[tuple[str, str]] = set()
    result: list[AggregateHumanRow] = []
    for row_number, row in rows:
        path = row["code"]
        participant = row["participant_id"]
        if path not in code_ids:
            raise ValueError(f"Unknown code at MAXQDA_SUMMARY.csv row {row_number}")
        if not participant:
            raise ValueError(
                f"Blank participant at MAXQDA_SUMMARY.csv row {row_number}"
            )
        pair = (participant, path)
        if pair in pairs:
            raise ValueError(
                f"Duplicate participant/code pair at summary row {row_number}"
            )
        pairs.add(pair)
        participants.add(participant)
        counts = {
            column: _canonical_nonnegative_int(
                row[column], f"MAXQDA_SUMMARY.csv row {row_number} {column}"
            )
            for column in CONTEXT_COLUMNS
        }
        result.append(
            AggregateHumanRow(
                id=_stable_id("aggregate", participant, path),
                participant_id=participant,
                code_id=code_ids[path],
                theme_counts=counts,
                total_occurrences=sum(counts.values()),
            )
        )
    totals = [row.total_occurrences for row in result]
    return (
        result,
        participants,
        HumanAnalysisCounts(
            participant_count=len(participants),
            human_code_count=len(code_ids),
            aggregate_row_count=len(result),
            explicit_zero_row_count=sum(value == 0 for value in totals),
            nonzero_row_count=sum(value > 0 for value in totals),
            total_occurrence_count=sum(totals),
            context_count=len(CONTEXT_COLUMNS),
        ),
    )


def _identifier_ambiguities(
    rows: list[tuple[int, dict[str, str]]],
    id_field: str,
    value_field: str,
    source: Literal["SLIDES.csv", "QUESTIONS.csv"],
) -> list[IdentifierAmbiguity]:
    grouped: dict[str, list[tuple[int, str]]] = defaultdict(list)
    for row_number, row in rows:
        if not row[id_field]:
            raise ValueError(f"Blank {id_field} at {source} row {row_number}")
        grouped[row[id_field]].append((row_number, row[value_field]))
    result = []
    for identifier, values in grouped.items():
        if len(values) > 1:
            result.append(
                IdentifierAmbiguity(
                    source=source,
                    identifier=identifier,
                    row_numbers=[row_number for row_number, _ in values],
                    distinct_values=sorted({value for _, value in values}),
                )
            )
    return sorted(result, key=lambda row: (row.source, row.identifier))


def _require_ambiguities(
    actual: Sequence[IdentifierAmbiguity],
    expected: Mapping[str, Sequence[str]],
    label: str,
) -> None:
    actual_values = {row.identifier: tuple(row.distinct_values) for row in actual}
    expected_values = {
        identifier: tuple(sorted(values)) for identifier, values in expected.items()
    }
    if actual_values != expected_values:
        raise ValueError(
            f"Known {label} ambiguity drift: expected {expected_values}, got {actual_values}"
        )


def _validate_member_participants(
    member_speakers: Mapping[str, set[str]], participants: set[str]
) -> None:
    seen: set[str] = set()
    for member, speakers in member_speakers.items():
        found = speakers & participants
        stem = member.removesuffix(".csv")
        expected = {"PK_DE_11", "PK_DE_12"} if stem == "PK_DE_11-12" else {stem}
        if found != expected:
            raise ValueError(
                f"Participant/member mapping drift for {member}: "
                f"expected {sorted(expected)}, got {sorted(found)}"
            )
        if seen & found:
            raise ValueError(
                f"Participant appears in multiple transcript members: {sorted(seen & found)}"
            )
        seen.update(found)
    if seen != participants:
        raise ValueError(
            f"Transcript participant set differs from summary: "
            f"missing={sorted(participants - seen)}, extra={sorted(seen - participants)}"
        )


def _read_csv_file(
    path: Path, fields: Sequence[str]
) -> list[tuple[int, dict[str, str]]]:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    return _read_csv_bytes(raw, path.name, fields)


def _read_csv_bytes(
    raw: bytes, label: str, fields: Sequence[str]
) -> list[tuple[int, dict[str, str]]]:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} is not valid UTF-8") from exc
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if tuple(reader.fieldnames or ()) != tuple(fields):
        raise ValueError(
            f"{label} header drift: expected {tuple(fields)!r}, "
            f"got {tuple(reader.fieldnames or ())!r}"
        )
    rows = [(number, dict(row)) for number, row in enumerate(reader, start=2)]
    if not rows:
        raise ValueError(f"{label} contains no rows")
    for row_number, row in rows:
        if None in row or any(row[field] is None for field in fields):
            raise ValueError(
                f"Malformed or surplus CSV columns at {label} row {row_number}"
            )
    return rows


def _require_nonblank_unique(
    rows: Sequence[tuple[int, Mapping[str, str]]], field: str, label: str
) -> None:
    seen: set[str] = set()
    for row_number, row in rows:
        value = row[field]
        if not value or value in seen:
            raise ValueError(f"Blank or duplicate {label} ID at row {row_number}")
        seen.add(value)


def _flat_file_names(root: Path) -> set[str]:
    try:
        entries = list(root.iterdir())
    except OSError as exc:
        raise ValueError(f"Could not read source directory {root}: {exc}") from exc
    if any(not path.is_file() for path in entries):
        raise ValueError("XAI-FUNGI source directory must contain files only")
    return {path.name for path in entries}


def _validated_md5s(values: Mapping[str, str]) -> dict[str, str]:
    result = dict(values)
    if not result or any(
        not isinstance(name, str)
        or not name
        or not isinstance(value, str)
        or len(value) != 32
        or any(character not in "0123456789abcdef" for character in value)
        for name, value in result.items()
    ):
        raise ValueError("Expected source MD5 mapping is invalid")
    return result


def _validated_counts(values: Mapping[str, int]) -> dict[str, int]:
    if set(values) != set(OFFICIAL_EXPECTED_COUNTS):
        raise ValueError(
            "Expected-count keys differ from the frozen XAI-FUNGI contract"
        )
    result = dict(values)
    if any(type(value) is not int or value < 0 for value in result.values()):
        raise ValueError("Expected counts must be non-negative integers")
    return result


def _require_counts(actual: Mapping[str, int], expected: Mapping[str, int]) -> None:
    if dict(actual) != dict(expected):
        raise ValueError(
            f"XAI-FUNGI count drift: expected {dict(expected)}, got {dict(actual)}"
        )


def _canonical_nonnegative_int(value: Any, label: str) -> int:
    if not isinstance(value, str) or not value or not value.isdigit():
        raise ValueError(f"{label} must be a non-negative canonical integer")
    result = int(value)
    if str(result) != value:
        raise ValueError(f"{label} must be a non-negative canonical integer")
    return result


def _document_id(member: str) -> str:
    stem = member.removesuffix(".csv").lower().replace("_", "-")
    return f"xai-fungi-transcript-{stem}"


def _stable_id(kind: str, *values: str) -> str:
    payload = "\0".join(values).encode("utf-8")
    return f"xai-fungi-{kind}-{hashlib.sha256(payload).hexdigest()[:24]}"


def _require_hash(actual: str, expected: str, filename: str, algorithm: str) -> None:
    if actual != expected:
        raise ValueError(
            f"{filename} {algorithm} mismatch: expected {expected}, got {actual}"
        )


def _md5_file(path: Path) -> str:
    try:
        return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - release checksum
    except OSError as exc:
        raise ValueError(f"Could not hash {path}: {exc}") from exc


def _sha256_file(path: Path) -> str:
    try:
        return _sha256_bytes(path.read_bytes())
    except OSError as exc:
        raise ValueError(f"Could not hash {path}: {exc}") from exc


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_jsonable(value: Any) -> str:
    return _sha256_bytes(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    )


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(
            path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys
        )
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read strict JSON object {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        result[key] = value
    return result
