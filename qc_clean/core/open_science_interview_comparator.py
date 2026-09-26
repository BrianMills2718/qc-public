"""Strict Open Science interview comparator adapter.

This module builds a source-only ``ProjectState`` and a separate local human-
analysis package. It never runs the qualitative pipeline or places human codes
in pipeline inputs.
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import tempfile
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Literal, Mapping, Sequence

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.pipeline.stages.ingest import _detect_speakers
from qc_clean.core.segmentation import segment_corpus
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


ZENODO_VERSION_DOI = "10.5281/zenodo.17630137"
ZENODO_METADATA_SHA256 = "771f11783fc2d3d9acd26df29883146cd1526354fbd881964912dfcb63f5e89c"
ARTICLE_DOI = "10.3998/jep.7974"
CSV_FILENAME = "OS_Interviews_Coded_Passages_OpenQDA_12_11_2025.csv"
CSV_MD5 = "42c16358b70e3d2c1d7dc517ec9e8c2e"
PROJECT_ID = "open-science-interview-comparator-v1"
FROZEN_TIMESTAMP = "2026-07-22T00:00:00+00:00"
TRANSCRIPT_IDS = tuple(f"A{number:02d}" for number in range(2, 27))
CSV_FIELDS = (
    "file",
    "code category",
    "created by",
    "created at",
    "last update",
    "start pos",
    "end pos",
    "selection",
)
TRANSCRIPT_MD5S = {
    "A02.txt": "4cb2aadb47716847c704d3252a274530",
    "A03.txt": "386edefb64cccfda77646744868ac6e9",
    "A04.txt": "c7108c1dd0f1a2825d4e5dd485e71d4f",
    "A05.txt": "8f32220e06128e8d7f04cf5686a78fdd",
    "A06.txt": "a78c34366d65c22ad4076437c0574ff6",
    "A07.txt": "77e69f3f567dcfc9460ef836a808cf99",
    "A08.txt": "4e23b182498023d5d5243c95166856f7",
    "A09.txt": "105ece37a402298c61401fdcfe64976a",
    "A10.txt": "0a78cd8a8e9f48dcc71b50068a238147",
    "A11.txt": "6fea32727900031a11e2b3a973dc5580",
    "A12.txt": "84681cebf825afb06ae832a782b4c7fa",
    "A13.txt": "1821abbd7c656da33f4b17d49c284e3b",
    "A14.txt": "a7d776f364ee4e18e7552845e181d94d",
    "A15.txt": "e968fc2b5e5ffa37ddd686adb377805e",
    "A16.txt": "4ac834b1d9ad85d9edc35f5b414a006c",
    "A17.txt": "da53e2dc117ca4f5aa2a81465117614f",
    "A18.txt": "85ddb22fcb80fb0f89db1ec021439642",
    "A19.txt": "60223188c815d543c0184db2a619441d",
    "A20.txt": "b21bd3b5702761cb819938023b5c5c49",
    "A21.txt": "b5410545fc20879c290ff1a3a4ea211d",
    "A22.txt": "1c12296b026f0ac14a8bd9583f8680a7",
    "A23.txt": "f3a2d496dec04e828cad75c6f4ab46fd",
    "A24.txt": "7797f04d4c442d497d7defc4e5aa20ab",
    "A25.txt": "f5a62886482dd3bdb916ea6bacff78fc",
    "A26.txt": "b3793d2bda5cc85bd9466c7ecbb5938a",
}
OFFICIAL_EXPECTED_COUNTS = {
    "document_count": 25,
    "input_annotation_count": 799,
    "human_category_count": 39,
    "accepted_application_count": 758,
    "exclusion_count": 41,
}

_QUOTE_TRANSLATION = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_DASH_TRANSLATION = str.maketrans({"–": "-", "—": "-"})


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Md5 = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]


class HumanCode(_StrictModel):
    id: str
    name: str


class HumanApplication(_StrictModel):
    id: str
    source_row_number: int = Field(ge=2)
    code_id: str
    doc_id: str
    start_char: int = Field(ge=0)
    end_char: int = Field(gt=0)
    quote_text: str = Field(min_length=1)
    quote_sha256: Sha256
    imported_start_pos: int = Field(ge=0)
    imported_end_pos: int = Field(ge=0)


class HumanExclusion(_StrictModel):
    id: str
    source_row_number: int = Field(ge=2)
    code_id: str
    doc_id: str
    reason: Literal["non_unique_or_missing_normalized_match"]
    normalized_occurrence_count: int = Field(ge=0)
    imported_start_pos: int = Field(ge=0)
    imported_end_pos: int = Field(ge=0)


class HumanAnalysisCounts(_StrictModel):
    document_count: int = Field(ge=1)
    input_annotation_count: int = Field(ge=1)
    human_category_count: int = Field(ge=1)
    accepted_application_count: int = Field(ge=0)
    exclusion_count: int = Field(ge=0)


class HumanAdjudication(_StrictModel):
    coder_count: Literal[1]
    coder: Literal["study author"]
    protocol: str
    human_human_agreement: Literal["not_available"]
    associated_article_doi: str


class HumanAnalysisPackage(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.open_science_human_analysis"]
    dataset_name: str
    split: Literal["public_comparator"]
    project_id: str
    project_state_sha256: Sha256
    corpus_sha256: Sha256
    normalization: str
    adjudication: HumanAdjudication
    human_codes: list[HumanCode]
    applications: list[HumanApplication]
    exclusions: list[HumanExclusion]
    counts: HumanAnalysisCounts
    caveats: list[str]


class SourceFileRecord(_StrictModel):
    filename: str
    md5: Md5
    sha256: Sha256
    byte_size: int = Field(gt=0)


class SourceDetails(_StrictModel):
    zenodo_version_doi: str
    zenodo_metadata_sha256: Sha256
    article_doi: str
    dataset_rights: Literal["CC BY-SA 4.0"]
    article_rights: Literal["CC BY-NC 4.0"]
    files: list[SourceFileRecord]


class SourceSelection(_StrictModel):
    rule: str
    transcript_ids: list[str]
    document_count: int = Field(ge=1)
    input_annotation_count: int = Field(ge=1)
    human_category_count: int = Field(ge=1)
    accepted_application_count: int = Field(ge=0)
    exclusion_count: int = Field(ge=0)


class SourceOutputs(_StrictModel):
    project_id: str
    project_state_sha256: Sha256
    corpus_sha256: Sha256
    human_analysis_sha256: Sha256
    human_analysis_present_in_state: Literal[False]
    pipeline_has_run: Literal[False]


class SourceManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.open_science_interview_comparator_source"]
    source: SourceDetails
    selection: SourceSelection
    outputs: SourceOutputs
    caveats: list[str]


class BundleManifest(_StrictModel):
    schema_version: Literal[1]
    package_type: Literal["qualitative_coding.open_science_interview_comparator_bundle"]
    project_id: str
    files: dict[str, Sha256]


@dataclass(frozen=True)
class OpenScienceInterviewComparatorBundle:
    project_state: dict[str, Any]
    human_analysis: dict[str, Any]
    source_manifest: dict[str, Any]


def build_open_science_interview_comparator(
    source_dir: Path | str,
    metadata_json: Path | str,
    *,
    project_id: str = PROJECT_ID,
    project_name: str = "Open Science interview public comparator",
    selection_rule: str = "A02-A26 English transcripts; A01 excluded because it is German",
    expected_metadata_sha256: str = ZENODO_METADATA_SHA256,
    expected_csv_md5: str = CSV_MD5,
    expected_transcript_md5s: Mapping[str, str] = TRANSCRIPT_MD5S,
    transcript_ids: Sequence[str] = TRANSCRIPT_IDS,
    allowed_csv_transcript_ids: Sequence[str] | None = None,
    expected_doi: str = ZENODO_VERSION_DOI,
    expected_counts: Mapping[str, int] = OFFICIAL_EXPECTED_COUNTS,
) -> OpenScienceInterviewComparatorBundle:
    """Build a strict source-only state plus separate human-analysis package."""
    root = Path(source_dir)
    metadata_path = Path(metadata_json)
    ids = _validated_transcript_ids(transcript_ids)
    filenames = tuple(f"{value}.txt" for value in ids)
    checksums = dict(expected_transcript_md5s)
    if set(checksums) != set(filenames):
        raise ValueError("Transcript checksum filenames do not match selected transcript IDs")
    counts = _validated_counts(expected_counts)

    expected_files = set(filenames) | {CSV_FILENAME}
    try:
        actual_files = {path.name for path in root.iterdir() if path.is_file()}
    except OSError as exc:
        raise ValueError(f"Could not read source directory {root}: {exc}") from exc
    if actual_files != expected_files:
        raise ValueError(
            "Open Science source filenames differ from the frozen set: "
            f"missing={sorted(expected_files - actual_files)}, "
            f"extra={sorted(actual_files - expected_files)}"
        )

    metadata_hash = _sha256_file(metadata_path)
    _require_hash(metadata_hash, expected_metadata_sha256, metadata_path.name, "SHA-256")
    metadata = _read_json_object(metadata_path)
    if metadata.get("doi") != expected_doi:
        raise ValueError(
            f"Zenodo metadata DOI drift: expected {expected_doi!r}, got {metadata.get('doi')!r}"
        )
    metadata_files = _metadata_file_index(metadata)

    source_records: list[SourceFileRecord] = []
    documents: list[Document] = []
    document_content: dict[str, str] = {}
    for filename in filenames:
        path = root / filename
        actual_md5 = _md5_file(path)
        _require_hash(actual_md5, checksums[filename], filename, "MD5")
        _require_metadata_file(metadata_files, filename, actual_md5, path.stat().st_size)
        content = _read_utf8(path)
        participant_id = filename.removesuffix(".txt")
        doc_id = _document_id(participant_id)
        document_content[doc_id] = content
        documents.append(
            Document(
                id=doc_id,
                name=f"Open Science interview {participant_id}",
                content=content,
                detected_speakers=_detect_speakers(content),
                metadata={
                    "source_dataset": "Open Science linguist interviews",
                    "source_participant_id": participant_id,
                    "source_filename": filename,
                    "source_file_sha256": _sha256_file(path),
                    "rights": "CC BY-SA 4.0",
                    "human_analysis_present_in_state": False,
                },
            )
        )
        source_records.append(_source_file_record(path, actual_md5))

    csv_path = root / CSV_FILENAME
    csv_md5 = _md5_file(csv_path)
    _require_hash(csv_md5, expected_csv_md5, CSV_FILENAME, "MD5")
    _require_metadata_file(metadata_files, CSV_FILENAME, csv_md5, csv_path.stat().st_size)
    source_records.append(_source_file_record(csv_path, csv_md5))
    allowed_csv_ids = (
        _validated_transcript_ids(allowed_csv_transcript_ids)
        if allowed_csv_transcript_ids is not None
        else ids
    )
    rows = _read_coded_rows(
        csv_path,
        allowed_filenames={f"{value}.txt" for value in allowed_csv_ids} | {"A01.txt"},
    )
    selected_rows = [item for item in rows if item[1]["file"] in filenames]

    raw_segments = segment_corpus(documents)
    segments = [
        Segment(
            id=f"open-science-{segment.doc_id}-segment-{segment.index:04d}",
            doc_id=segment.doc_id,
            index=segment.index,
            start_char=segment.start_char,
            end_char=segment.end_char,
            speaker=segment.speaker,
            text=segment.text,
        )
        for segment in raw_segments
    ]
    state = ProjectState(
        id=project_id,
        name=project_name,
        created_at=FROZEN_TIMESTAMP,
        updated_at=FROZEN_TIMESTAMP,
        config=ProjectConfig(
            methodology="default",
            model_name="none",
            created_at=FROZEN_TIMESTAMP,
            extra={
                "adapter": "open_science_interview_comparator_v1",
                "public_comparator": True,
                "human_analysis_present_in_state": False,
                "pipeline_has_run": False,
            },
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(
            phenomenon="Experiences and perceptions of open science in linguistics",
            population=f"Released study participants {', '.join(ids)}",
            sampling_frame=f"Public consented and anonymized study interviews {', '.join(ids)}",
            inclusion_criteria=["Released English transcript", f"Participant ID in {', '.join(ids)}"],
            exclusion_criteria=["Every released transcript outside the declared selection"],
            notes=(
                "Public, purposively sampled, single-study interview corpus; not held out, "
                "population-representative, or a multi-coder gold standard."
            ),
        ),
        codebook=Codebook(
            methodology="default",
            created_by=Provenance.SYSTEM,
            created_at=FROZEN_TIMESTAMP,
        ),
        segments=segments,
        data_warnings=[
            "Human codes and applications are intentionally absent from this ProjectState.",
            "Public source; model-training contamination is not ruled out.",
            "Raw and unit-level comparator artifacts remain local despite public availability.",
        ],
    )
    state_payload = state.model_dump(mode="json")
    state_hash = _sha256_jsonable(state_payload)
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))

    category_names = sorted({row["code category"] for _, row in selected_rows})
    code_ids = {name: _human_code_id(name) for name in category_names}
    normalized_documents = {
        doc_id: _normalize_with_offsets(content)
        for doc_id, content in document_content.items()
    }
    applications: list[HumanApplication] = []
    exclusions: list[HumanExclusion] = []
    for source_row_number, row in selected_rows:
        participant_id = row["file"].removesuffix(".txt")
        doc_id = _document_id(participant_id)
        code_id = code_ids[row["code category"]]
        normalized_selection = normalize_for_matching(row["selection"])
        normalized_text, starts, ends = normalized_documents[doc_id]
        occurrences = _occurrences(normalized_text, normalized_selection)
        common = {
            "source_row_number": source_row_number,
            "code_id": code_id,
            "doc_id": doc_id,
            "imported_start_pos": _nonnegative_int(row["start pos"], "start pos"),
            "imported_end_pos": _nonnegative_int(row["end pos"], "end pos"),
        }
        if len(occurrences) != 1:
            exclusions.append(
                HumanExclusion(
                    id=f"open-science-exclusion-row-{source_row_number:04d}",
                    **common,
                    reason="non_unique_or_missing_normalized_match",
                    normalized_occurrence_count=len(occurrences),
                )
            )
            continue
        normalized_start = occurrences[0]
        normalized_end = normalized_start + len(normalized_selection)
        start_char = starts[normalized_start]
        end_char = ends[normalized_end - 1]
        quote_text = document_content[doc_id][start_char:end_char]
        if normalize_for_matching(quote_text) != normalized_selection:
            raise ValueError(
                f"Normalized anchor failed to round-trip at CSV row {source_row_number}"
            )
        applications.append(
            HumanApplication(
                id=f"open-science-application-row-{source_row_number:04d}",
                **common,
                start_char=start_char,
                end_char=end_char,
                quote_text=quote_text,
                quote_sha256=_sha256_bytes(quote_text.encode("utf-8")),
            )
        )

    actual_counts = {
        "document_count": len(documents),
        "input_annotation_count": len(selected_rows),
        "human_category_count": len(category_names),
        "accepted_application_count": len(applications),
        "exclusion_count": len(exclusions),
    }
    _require_counts(actual_counts, counts)

    human_package = HumanAnalysisPackage(
        schema_version=1,
        package_type="qualitative_coding.open_science_human_analysis",
        dataset_name="Open Science linguist interviews",
        split="public_comparator",
        project_id=project_id,
        project_state_sha256=state_hash,
        corpus_sha256=corpus_hash,
        normalization=(
            "Unicode NFKC; curly single/double quotes to ASCII; en/em dash to hyphen; "
            "each whitespace run to one ASCII space; trim"
        ),
        adjudication={
            "coder_count": 1,
            "coder": "study author",
            "protocol": "Inductive qualitative content analysis released as OpenQDA coded passages",
            "human_human_agreement": "not_available",
            "associated_article_doi": ARTICLE_DOI,
        },
        human_codes=[HumanCode(id=code_ids[name], name=name) for name in category_names],
        applications=applications,
        exclusions=exclusions,
        counts=HumanAnalysisCounts(**actual_counts),
        caveats=[
            "Public single-author analysis; not held out and no human-human reliability estimate exists.",
            "Human and system code namespaces are not exact-label equivalents.",
            "Excluded rows have no fuzzy or inferred released-source placement.",
            "This package is comparison substrate, not a D3 score, expert-parity result, or validity claim.",
        ],
    ).model_dump(mode="json")
    human_hash = _sha256_jsonable(human_package)
    source_manifest = SourceManifest(
        schema_version=1,
        package_type="qualitative_coding.open_science_interview_comparator_source",
        source={
            "zenodo_version_doi": expected_doi,
            "zenodo_metadata_sha256": metadata_hash,
            "article_doi": ARTICLE_DOI,
            "dataset_rights": "CC BY-SA 4.0",
            "article_rights": "CC BY-NC 4.0",
            "files": [record.model_dump(mode="json") for record in source_records],
        },
        selection={
            "rule": selection_rule,
            "transcript_ids": list(ids),
            **actual_counts,
        },
        outputs={
            "project_id": project_id,
            "project_state_sha256": state_hash,
            "corpus_sha256": corpus_hash,
            "human_analysis_sha256": human_hash,
            "human_analysis_present_in_state": False,
            "pipeline_has_run": False,
        },
        caveats=[
            "Raw transcripts, coded passages, per-unit mappings, state, and manifests remain local.",
            "Imported OpenQDA positions are provenance only; accepted anchors were recomputed.",
            "No fuzzy matching, semantic alignment, qualitative pipeline, or model call occurred.",
            "Adapter output is not expert parity, methodological validity, superiority, or SOTA evidence.",
        ],
    ).model_dump(mode="json")
    bundle = OpenScienceInterviewComparatorBundle(
        project_state=state_payload,
        human_analysis=human_package,
        source_manifest=source_manifest,
    )
    _validate_bundle_payloads(bundle)
    return bundle


def write_open_science_interview_comparator_bundle(
    bundle: OpenScienceInterviewComparatorBundle,
    output_dir: Path | str,
) -> dict[str, Any]:
    """Atomically write a deterministic new bundle directory."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"Open Science comparator output already exists: {root}")
    _validate_bundle_payloads(bundle)
    state = ProjectState.model_validate(bundle.project_state)
    payloads = {
        f"projects/{state.id}.json": bundle.project_state,
        "human_analysis.json": bundle.human_analysis,
        "source_manifest.json": bundle.source_manifest,
    }
    encoded = {name: _json_bytes(payload) for name, payload in payloads.items()}
    file_hashes = {name: _sha256_bytes(value) for name, value in encoded.items()}
    manifest = BundleManifest(
        schema_version=1,
        package_type="qualitative_coding.open_science_interview_comparator_bundle",
        project_id=state.id,
        files=file_hashes,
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
    report = verify_open_science_interview_comparator_bundle(root)
    return {"output_dir": str(root), **report}


def verify_open_science_interview_comparator_bundle(
    bundle_dir: Path | str,
) -> dict[str, Any]:
    """Verify exact files, hashes, schemas, anchors, and source/gold separation."""
    root = Path(bundle_dir)
    manifest_path = root / "bundle_manifest.json"
    manifest = BundleManifest.model_validate(_read_json_object(manifest_path))
    expected_files = set(manifest.files) | {"bundle_manifest.json"}
    actual_files = {
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()
    }
    if actual_files != expected_files:
        raise ValueError(
            "Open Science bundle file set mismatch: "
            f"missing={sorted(expected_files - actual_files)}, "
            f"extra={sorted(actual_files - expected_files)}"
        )
    for relative_name, expected_hash in manifest.files.items():
        actual_hash = _sha256_file(root / relative_name)
        if actual_hash != expected_hash:
            raise ValueError(f"Open Science bundle hash mismatch for {relative_name}")

    state = ProjectState.model_validate(
        _read_json_object(root / f"projects/{manifest.project_id}.json")
    )
    human = HumanAnalysisPackage.model_validate(
        _read_json_object(root / "human_analysis.json")
    )
    source = SourceManifest.model_validate(_read_json_object(root / "source_manifest.json"))
    bundle = OpenScienceInterviewComparatorBundle(
        project_state=state.model_dump(mode="json"),
        human_analysis=human.model_dump(mode="json"),
        source_manifest=source.model_dump(mode="json"),
    )
    _validate_bundle_payloads(bundle)
    return {
        "status": "ok",
        "project_id": state.id,
        "files": dict(sorted(manifest.files.items())),
        **human.counts.model_dump(mode="json"),
        "segment_count": len(state.segments),
    }


def normalize_for_matching(value: str) -> str:
    """Apply the frozen matching normalization without source mapping."""
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.translate(_QUOTE_TRANSLATION).translate(_DASH_TRANSLATION)
    return " ".join(normalized.split())


def _normalize_with_offsets(value: str) -> tuple[str, list[int], list[int]]:
    output: list[str] = []
    starts: list[int] = []
    ends: list[int] = []
    pending_whitespace: tuple[int, int] | None = None
    index = 0
    while index < len(value):
        cluster_end = index + 1
        while cluster_end < len(value) and unicodedata.combining(value[cluster_end]):
            cluster_end += 1
        cluster = unicodedata.normalize("NFKC", value[index:cluster_end])
        cluster = cluster.translate(_QUOTE_TRANSLATION).translate(_DASH_TRANSLATION)
        for character in cluster:
            if character.isspace():
                if pending_whitespace is None:
                    pending_whitespace = (index, cluster_end)
                else:
                    pending_whitespace = (pending_whitespace[0], cluster_end)
                continue
            if pending_whitespace is not None and output:
                output.append(" ")
                starts.append(pending_whitespace[0])
                ends.append(pending_whitespace[1])
            pending_whitespace = None
            output.append(character)
            starts.append(index)
            ends.append(cluster_end)
        index = cluster_end
    normalized = "".join(output)
    if normalized != normalize_for_matching(value):
        raise ValueError("Text contains a Unicode normalization sequence unsupported for offset mapping")
    return normalized, starts, ends


def _validate_bundle_payloads(bundle: OpenScienceInterviewComparatorBundle) -> None:
    state = ProjectState.model_validate(bundle.project_state)
    human = HumanAnalysisPackage.model_validate(bundle.human_analysis)
    source = SourceManifest.model_validate(bundle.source_manifest)
    if state.id != human.project_id:
        raise ValueError("Human-analysis project_id does not match ProjectState")
    if state.codebook.codes or state.code_applications or state.claims or state.memos:
        raise ValueError("Human analysis leaked into Open Science ProjectState")
    state_hash = _sha256_jsonable(state.model_dump(mode="json"))
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    human_hash = _sha256_jsonable(human.model_dump(mode="json"))
    if human.project_state_sha256 != state_hash or human.corpus_sha256 != corpus_hash:
        raise ValueError("Human-analysis state/corpus hash does not match ProjectState")
    outputs = source.outputs
    if outputs.project_state_sha256 != state_hash:
        raise ValueError("Source manifest ProjectState hash mismatch")
    if outputs.corpus_sha256 != corpus_hash:
        raise ValueError("Source manifest corpus hash mismatch")
    if outputs.human_analysis_sha256 != human_hash:
        raise ValueError("Source manifest human-analysis hash mismatch")
    if outputs.human_analysis_present_in_state is not False:
        raise ValueError("Source manifest must declare human analysis absent from state")
    documents = {document.id: document for document in state.corpus.documents}
    code_ids = {code.id for code in human.human_codes}
    if len(code_ids) != len(human.human_codes):
        raise ValueError("Duplicate human code ID")
    row_numbers: set[int] = set()
    item_ids: set[str] = set()
    for application in human.applications:
        if application.id in item_ids:
            raise ValueError(f"Duplicate human-analysis item ID: {application.id}")
        item_ids.add(application.id)
        if application.source_row_number in row_numbers:
            raise ValueError(
                f"Duplicate human-analysis source row: {application.source_row_number}"
            )
        row_numbers.add(application.source_row_number)
        if application.code_id not in code_ids:
            raise ValueError(f"Unknown human code ID: {application.code_id}")
        document = documents.get(application.doc_id)
        if document is None:
            raise ValueError(f"Unknown human application document: {application.doc_id}")
        quote = document.content[application.start_char : application.end_char]
        if quote != application.quote_text:
            raise ValueError(f"Human application anchor does not round-trip: {application.id}")
        if _sha256_bytes(quote.encode("utf-8")) != application.quote_sha256:
            raise ValueError(f"Human application quote hash mismatch: {application.id}")
    for exclusion in human.exclusions:
        if exclusion.id in item_ids:
            raise ValueError(f"Duplicate human-analysis item ID: {exclusion.id}")
        item_ids.add(exclusion.id)
        if exclusion.source_row_number in row_numbers:
            raise ValueError(
                f"Duplicate human-analysis source row: {exclusion.source_row_number}"
            )
        row_numbers.add(exclusion.source_row_number)
        if exclusion.code_id not in code_ids:
            raise ValueError(f"Unknown excluded human code ID: {exclusion.code_id}")
        if exclusion.doc_id not in documents:
            raise ValueError(f"Unknown excluded document: {exclusion.doc_id}")
    actual_counts = {
        "document_count": len(documents),
        "input_annotation_count": len(human.applications) + len(human.exclusions),
        "human_category_count": len(human.human_codes),
        "accepted_application_count": len(human.applications),
        "exclusion_count": len(human.exclusions),
    }
    _require_counts(actual_counts, human.counts.model_dump(mode="json"))


def _read_coded_rows(
    path: Path,
    *,
    allowed_filenames: set[str],
) -> list[tuple[int, dict[str, str]]]:
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=";")
            if tuple(reader.fieldnames or ()) != CSV_FIELDS:
                raise ValueError(
                    f"{CSV_FILENAME} header drift: expected {CSV_FIELDS!r}, "
                    f"got {tuple(reader.fieldnames or ())!r}"
                )
            rows = [(number, dict(row)) for number, row in enumerate(reader, start=2)]
    except UnicodeDecodeError as exc:
        raise ValueError(f"{CSV_FILENAME} is not valid UTF-8") from exc
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    if not rows:
        raise ValueError(f"{CSV_FILENAME} contains no rows")
    seen: set[tuple[str, ...]] = set()
    for row_number, row in rows:
        if None in row:
            raise ValueError(f"Surplus CSV columns at row {row_number}")
        values = tuple(row[field] for field in CSV_FIELDS)
        if values in seen:
            raise ValueError(f"Duplicate full OpenQDA row at CSV row {row_number}")
        seen.add(values)
        if row["file"] not in allowed_filenames:
            raise ValueError(f"Unknown transcript filename at CSV row {row_number}: {row['file']!r}")
        for field in ("file", "code category", "created by", "created at", "start pos", "end pos", "selection"):
            if not row[field]:
                raise ValueError(f"Empty {field!r} at CSV row {row_number}")
        imported_start = _nonnegative_int(
            row["start pos"], f"CSV row {row_number} start pos"
        )
        imported_end = _nonnegative_int(row["end pos"], f"CSV row {row_number} end pos")
        if imported_end < imported_start:
            raise ValueError(f"Imported offsets are reversed at CSV row {row_number}")
    return rows


def _metadata_file_index(metadata: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    raw_files = metadata.get("files")
    if not isinstance(raw_files, list) or not raw_files:
        raise ValueError("Zenodo metadata files must be a non-empty list")
    result: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(raw_files):
        if not isinstance(raw, dict):
            raise ValueError(f"Zenodo metadata file row {index} must be an object")
        key = raw.get("key")
        checksum = raw.get("checksum")
        size = raw.get("size")
        if not isinstance(key, str) or not key:
            raise ValueError(f"Zenodo metadata file row {index} has invalid key")
        if key in result:
            raise ValueError(f"Duplicate Zenodo metadata filename: {key}")
        if not isinstance(checksum, str) or not checksum.startswith("md5:"):
            raise ValueError(f"Zenodo metadata checksum is invalid for {key}")
        if not isinstance(size, int) or size <= 0:
            raise ValueError(f"Zenodo metadata size is invalid for {key}")
        result[key] = {"checksum": checksum, "size": size}
    return result


def _require_metadata_file(
    files: Mapping[str, Mapping[str, Any]], filename: str, md5: str, size: int
) -> None:
    record = files.get(filename)
    if record is None:
        raise ValueError(f"Zenodo metadata is missing {filename}")
    if record["checksum"] != f"md5:{md5}" or record["size"] != size:
        raise ValueError(f"Zenodo metadata file record drift for {filename}")


def _validated_transcript_ids(values: Sequence[str]) -> tuple[str, ...]:
    ids = tuple(values)
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Transcript IDs must be non-empty and unique")
    if ids != tuple(sorted(ids)):
        raise ValueError("Transcript IDs must be sorted")
    for value in ids:
        if len(value) != 3 or value[0] != "A" or not value[1:].isdigit() or value == "A01":
            raise ValueError(f"Invalid English comparator transcript ID: {value!r}")
    return ids


def _validated_counts(values: Mapping[str, int]) -> dict[str, int]:
    if set(values) != set(OFFICIAL_EXPECTED_COUNTS):
        raise ValueError("Expected-count keys differ from the frozen contract")
    result = dict(values)
    if any(not isinstance(value, int) or value < 0 for value in result.values()):
        raise ValueError("Expected counts must be non-negative integers")
    return result


def _require_counts(actual: Mapping[str, int], expected: Mapping[str, int]) -> None:
    if dict(actual) != dict(expected):
        raise ValueError(f"Open Science count drift: expected {dict(expected)}, got {dict(actual)}")


def _source_file_record(path: Path, md5: str) -> SourceFileRecord:
    return SourceFileRecord(
        filename=path.name,
        md5=md5,
        sha256=_sha256_file(path),
        byte_size=path.stat().st_size,
    )


def _read_utf8(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name} is not valid UTF-8") from exc
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_no_duplicate_keys)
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


def _occurrences(haystack: str, needle: str) -> list[int]:
    if not needle:
        raise ValueError("Normalized coded passage must not be empty")
    result: list[int] = []
    start = 0
    while True:
        found = haystack.find(needle, start)
        if found < 0:
            return result
        result.append(found)
        start = found + 1


def _document_id(participant_id: str) -> str:
    return f"open-science-interview-{participant_id.lower()}"


def _human_code_id(name: str) -> str:
    return f"human-code-{_sha256_bytes(name.encode('utf-8'))[:16]}"


def _nonnegative_int(value: Any, label: str) -> int:
    try:
        result = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a non-negative integer") from exc
    if result < 0 or str(result) != str(value):
        raise ValueError(f"{label} must be a non-negative canonical integer")
    return result


def _require_hash(actual: str, expected: str, filename: str, algorithm: str) -> None:
    if actual != expected:
        raise ValueError(
            f"{filename} {algorithm} mismatch: expected {expected}, got {actual}"
        )


def _md5_file(path: Path) -> str:
    try:
        return hashlib.md5(path.read_bytes()).hexdigest()  # noqa: S324 - official checksum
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
        json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    )


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
