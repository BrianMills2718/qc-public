"""Deterministic FEVER public-development D7 transfer-shard construction."""

from __future__ import annotations

import hashlib
import json
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Mapping

from qc_clean.core.d7_gold import validate_d7_gold_set_payload
from qc_clean.schemas.domain import (
    AnalyticClaim,
    ClaimAdjudicationStatus,
    ClaimKind,
    ClaimScope,
    ClaimSupportStatus,
    Codebook,
    Corpus,
    CorpusScope,
    Document,
    ProjectConfig,
    ProjectState,
    Provenance,
    Segment,
)


FEVER_WIKI_ZIP_SHA256 = "4b06d95da6adf7fe02d2796176c670dacccb21348da89cba4c50676ab99665f2"
FEVER_CLAIMS_DEV_SHA256 = "e89865bfe1b4dd054e03dd57d7241a6fde24862905f31117cf0cd719f7c78df7"
FEVER_LICENSE_SHA256 = "eaddbd6e2854b45e6925bac9171fb6a2438492dc0efd4fda80144e836ae1ad05"
FEVER_PROJECT_ID = "fever-d7-transfer-public-comparator-v1"
FEVER_FROZEN_TIMESTAMP = "2026-07-22T00:00:00+00:00"
FEVER_SHARD_MODULUS = 64
FEVER_SHARD_REMAINDER = 0

OFFICIAL_EXPECTED_COUNTS = {
    "source_page_count": 5_416_537,
    "empty_page_id_count": 1,
    "unique_page_count": 5_416_536,
    "selected_page_count": 84_355,
    "selected_empty_page_count": 337,
    "document_count": 84_018,
    "segment_count": 388_915,
    "document_character_count": 44_395_783,
    "auxiliary_continuation_line_count": 5,
    "development_claim_count": 19_998,
    "development_refutes_count": 6_666,
    "eligible_claim_count": 116,
    "complete_evidence_set_count": 202,
    "contrary_evidence_count": 163,
    "unique_source_sentence_count": 60,
}

_WIKI_KEYS = frozenset({"id", "text", "lines"})
_CLAIM_KEYS = frozenset({"id", "verifiable", "label", "claim", "evidence"})
_ALLOWED_LABELS = frozenset({"SUPPORTS", "REFUTES", "NOT ENOUGH INFO"})
_ALLOWED_VERIFIABILITY = frozenset({"VERIFIABLE", "NOT VERIFIABLE"})


@dataclass(frozen=True)
class FeverD7PublicComparatorBundle:
    """Serializable outputs from a verified FEVER snapshot/development pair."""

    project_state: dict[str, Any]
    d7_gold: dict[str, Any]
    source_manifest: dict[str, Any]


@dataclass(frozen=True)
class _SelectedPage:
    page_id: str
    text: str
    sentence_spans: dict[int, tuple[int, int, str]]


def build_fever_d7_public_comparator(
    wiki_zip: Path | str,
    claims_dev_jsonl: Path | str,
    *,
    expected_wiki_zip_sha256: str = FEVER_WIKI_ZIP_SHA256,
    expected_claims_dev_sha256: str = FEVER_CLAIMS_DEV_SHA256,
    expected_license_sha256: str = FEVER_LICENSE_SHA256,
    expected_counts: Mapping[str, int] = OFFICIAL_EXPECTED_COUNTS,
) -> FeverD7PublicComparatorBundle:
    """Build a strict ProjectState and D7 package from the frozen FEVER shard."""
    wiki_path = Path(wiki_zip)
    claims_path = Path(claims_dev_jsonl)
    wiki_hash = _sha256_file(wiki_path)
    claims_hash = _sha256_file(claims_path)
    _require_expected_hash(wiki_hash, expected_wiki_zip_sha256, wiki_path.name)
    _require_expected_hash(claims_hash, expected_claims_dev_sha256, claims_path.name)
    expected = _validated_expected_counts(expected_counts)

    selected_pages, page_universe, corpus_counts, license_hash = _read_wiki_shard(
        wiki_path,
        expected_license_sha256=expected_license_sha256,
    )
    selected_claims, gold_source_rows, claim_counts = _read_selected_claims(
        claims_path,
        selected_pages=selected_pages,
        page_universe=page_universe,
    )
    del page_universe
    actual_counts = {**corpus_counts, **claim_counts}
    _require_counts(actual_counts, expected)

    documents: list[Document] = []
    segments: list[Segment] = []
    segment_lookup: dict[tuple[str, int], tuple[str, str, int, int, str]] = {}
    document_ids: set[str] = set()
    for page_id in sorted(selected_pages):
        page = selected_pages[page_id]
        page_digest = _page_digest(page_id)
        doc_id = f"fever-page-{page_digest}"
        if doc_id in document_ids:
            raise ValueError(f"FEVER selected page digest collision: {page_id!r}")
        document_ids.add(doc_id)
        documents.append(
            Document(
                id=doc_id,
                name=page_id,
                content=page.text,
                metadata={
                    "source_dataset": "FEVER",
                    "source_page_id": page_id,
                    "source_snapshot": "June 2017 English Wikipedia",
                    "rights": "Wikipedia page terms; bundled FEVER attribution notice",
                    "shard_modulus": FEVER_SHARD_MODULUS,
                    "shard_remainder": FEVER_SHARD_REMAINDER,
                },
            )
        )
        for sentence_index in sorted(page.sentence_spans):
            start_char, end_char, sentence = page.sentence_spans[sentence_index]
            segment_id = f"fever-{page_digest}-sentence-{sentence_index}"
            segments.append(
                Segment(
                    id=segment_id,
                    doc_id=doc_id,
                    index=sentence_index,
                    start_char=start_char,
                    end_char=end_char,
                    text=sentence,
                )
            )
            segment_lookup[(page_id, sentence_index)] = (
                doc_id,
                segment_id,
                start_char,
                end_char,
                sentence,
            )

    claims: list[AnalyticClaim] = []
    for source_claim_id, claim_text in selected_claims:
        claims.append(
            AnalyticClaim(
                id=_claim_id(source_claim_id),
                claim_kind=ClaimKind.SYNTHESIS_FINDING,
                source_stage="fever_public_comparator_adapter",
                claim_text=claim_text,
                scope=ClaimScope(corpus_level=True),
                origin_object_type="FEVERClaim",
                origin_object_id=str(source_claim_id),
                support_status=ClaimSupportStatus.NEEDS_ANCHOR,
                adjudication_status=ClaimAdjudicationStatus.PENDING,
                created_by=Provenance.HUMAN,
                created_at=FEVER_FROZEN_TIMESTAMP,
            )
        )

    contrary_evidence: list[dict[str, Any]] = []
    for source_claim_id, page_id, sentence_index in gold_source_rows:
        try:
            doc_id, segment_id, start_char, end_char, quote_text = segment_lookup[
                (page_id, sentence_index)
            ]
        except KeyError as exc:
            raise ValueError(
                "FEVER selected evidence sentence did not resolve during state construction: "
                f"claim={source_claim_id}, page={page_id!r}, sentence={sentence_index}"
            ) from exc
        contrary_evidence.append(
            {
                "target_claim_id": _claim_id(source_claim_id),
                "doc_id": doc_id,
                "start_char": start_char,
                "end_char": end_char,
                "segment_id": segment_id,
                "quote_text": quote_text,
            }
        )
    del segment_lookup

    state = ProjectState(
        id=FEVER_PROJECT_ID,
        name="FEVER D7 transfer public comparator",
        created_at=FEVER_FROZEN_TIMESTAMP,
        updated_at=FEVER_FROZEN_TIMESTAMP,
        config=ProjectConfig(
            methodology="default",
            model_name="none",
            created_at=FEVER_FROZEN_TIMESTAMP,
            extra={
                "adapter": "fever_d7_public_comparator_v1",
                "source_split": "public development REFUTES transfer subset",
                "public_comparator": True,
                "gold_answers_present_in_state": False,
                "shard_rule": (
                    "int(sha256(page_id), 16) % 64 == 0; fixed before label inspection"
                ),
                "note": (
                    "Wikipedia fact-verification comparator; not interviews, held out, "
                    "or qualitative methodological-validity evidence."
                ),
            },
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(
            phenomenon="Retrieval of human-verified Wikipedia refutation evidence",
            population="FEVER public development claims and June 2017 Wikipedia snapshot",
            sampling_frame=(
                "Label-blind 1/64 SHA-256 page-ID shard; eligible REFUTES claims have "
                "at least one complete evidence set inside the shard"
            ),
            inclusion_criteria=[
                "Page ID satisfies the frozen hash-shard rule",
                "Page has at least one non-empty indexed sentence",
                "Claim has at least one complete REFUTES evidence set in the shard",
            ],
            exclusion_criteria=[
                "Selected pages without non-empty indexed sentences",
                "SUPPORTS and NOT ENOUGH INFO claims",
                "REFUTES claims without a complete evidence set in the shard",
            ],
            notes=(
                "Public contamination-possible fact-verification data; not an interview "
                "corpus or a prevalence sample of arbitrary qualitative claims."
            ),
        ),
        codebook=Codebook(
            methodology="default",
            created_by=Provenance.SYSTEM,
            created_at=FEVER_FROZEN_TIMESTAMP,
        ),
        segments=segments,
        claims=claims,
        data_warnings=[
            "FEVER source and labels are public; model-training contamination is not ruled out.",
            "Claims were crowd-created for Wikipedia fact verification, not qualitative analysis.",
            "Gold labels, evidence sets, and evidence document scope are excluded from ProjectState.",
            "Only known REFUTES targets with complete in-shard evidence are represented.",
        ],
    )
    state_payload = state.model_dump(mode="json")
    corpus_payload_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    state_payload_hash = _sha256_jsonable(state_payload)

    d7_gold = {
        "schema_version": 1,
        "gold_set_id": "fever-development-refutes-transfer-public-comparator-v1",
        "dataset_name": "FEVER public development REFUTES label-blind transfer shard",
        "split": "public_comparator",
        "corpus_sha256": corpus_payload_hash,
        "project_state_sha256": state_payload_hash,
        "prompt_frozen": False,
        "contamination_checked": False,
        "adjudication": {
            "coder_count": 1,
            "adjudicator": "FEVER authors' released crowd-verification labels and evidence",
            "protocol": (
                "FEVER claim generation and separate verification produced labels and exact "
                "Wikipedia page/sentence evidence; the adapter imports complete released "
                "REFUTES evidence sets without relabeling."
            ),
            "human_human_agreement": {
                "scope": "FEVER paper's aggregate claim verification task",
                "label_fleiss_kappa": 0.6841,
                "applies_to_every_imported_anchor": False,
            },
            "notes": (
                "coder_count=1 is conservative because per-anchor independent rater rows are "
                "not represented in this package; published agreement is dataset-level."
            ),
        },
        "contrary_evidence": contrary_evidence,
    }
    validated_gold = validate_d7_gold_set_payload(d7_gold).model_dump(mode="json")
    gold_payload_hash = _sha256_jsonable(validated_gold)

    source_manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.fever_d7_public_comparator_source",
        "source": {
            "dataset_url": "https://fever.ai/dataset/fever.html",
            "paper_url": "https://aclanthology.org/N18-1074/",
            "wiki_zip_sha256": wiki_hash,
            "claims_dev_jsonl_sha256": claims_hash,
            "embedded_license_sha256": license_hash,
            "source_snapshot": "June 2017 English Wikipedia",
            "rights": "Bundled Wikipedia Copyright Policy and CC BY-SA 3.0 notice",
        },
        "selection": {
            "shard_rule": "int(sha256(page_id), 16) % 64 == 0",
            "shard_fixed_before_label_inspection": True,
            "claim_rule": (
                "public-development REFUTES claims with at least one complete evidence set "
                "inside the usable frozen shard"
            ),
            **actual_counts,
        },
        "outputs": {
            "project_id": FEVER_PROJECT_ID,
            "project_state_sha256": state_payload_hash,
            "corpus_sha256": corpus_payload_hash,
            "d7_gold_sha256": gold_payload_hash,
            "split": "public_comparator",
            "gold_answers_present_in_state": False,
        },
        "caveats": [
            "Public source; not held out and contamination is not ruled out.",
            "Wikipedia fact verification, not interview-domain qualitative analysis.",
            "Positive-target subset only; it does not estimate contrary-evidence prevalence.",
            "Published crowd agreement is dataset-level, not expert qualitative adjudication.",
            "Adapter output is not a D7 score, expert-parity result, or validity claim.",
        ],
    }
    return FeverD7PublicComparatorBundle(
        project_state=state_payload,
        d7_gold=validated_gold,
        source_manifest=source_manifest,
    )


def write_fever_d7_public_comparator_bundle(
    bundle: FeverD7PublicComparatorBundle,
    output_dir: Path | str,
) -> dict[str, Any]:
    """Write a new deterministic FEVER comparator bundle without overwriting."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"FEVER comparator output already exists: {root}")

    state = ProjectState.model_validate(bundle.project_state)
    gold = validate_d7_gold_set_payload(bundle.d7_gold)
    state_hash = _sha256_jsonable(state.model_dump(mode="json"))
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    if gold.project_state_sha256 != state_hash:
        raise ValueError("FEVER D7 gold project_state_sha256 does not match ProjectState")
    if gold.corpus_sha256 != corpus_hash:
        raise ValueError("FEVER D7 gold corpus_sha256 does not match ProjectState corpus")
    if bundle.source_manifest.get("outputs", {}).get("d7_gold_sha256") != _sha256_jsonable(
        gold.model_dump(mode="json")
    ):
        raise ValueError("FEVER source manifest D7 gold hash does not match package")

    payloads = {
        f"projects/{state.id}.json": state.model_dump(mode="json"),
        "d7_gold.json": gold.model_dump(mode="json"),
        "source_manifest.json": bundle.source_manifest,
    }
    encoded_payloads = {name: _json_bytes(payload) for name, payload in payloads.items()}
    root.mkdir(parents=True)
    hashes: dict[str, str] = {}
    for relative_name, encoded in encoded_payloads.items():
        path = root / relative_name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(encoded)
        hashes[relative_name] = hashlib.sha256(encoded).hexdigest()
    return {
        "output_dir": str(root),
        "projects_dir": str(root / "projects"),
        "project_id": state.id,
        "files": hashes,
        "project_state_sha256": state_hash,
        "corpus_sha256": corpus_hash,
        "document_count": len(state.corpus.documents),
        "segment_count": len(state.segments),
        "claim_count": len(state.claims),
        "contrary_evidence_count": len(gold.contrary_evidence),
    }


def _read_wiki_shard(
    path: Path,
    *,
    expected_license_sha256: str,
) -> tuple[dict[str, _SelectedPage], set[bytes], dict[str, int], str]:
    selected: dict[str, _SelectedPage] = {}
    page_universe: set[bytes] = set()
    counts = {
        "source_page_count": 0,
        "empty_page_id_count": 0,
        "unique_page_count": 0,
        "selected_page_count": 0,
        "selected_empty_page_count": 0,
        "document_count": 0,
        "segment_count": 0,
        "document_character_count": 0,
        "auxiliary_continuation_line_count": 0,
    }
    try:
        archive = zipfile.ZipFile(path)
    except (OSError, zipfile.BadZipFile) as exc:
        raise ValueError(f"Could not open FEVER Wikipedia ZIP {path}: {exc}") from exc
    with archive:
        infos = archive.infolist()
        names: set[str] = set()
        for info in infos:
            _validate_archive_member(info.filename)
            if info.filename in names:
                raise ValueError(f"Duplicate FEVER ZIP member: {info.filename}")
            names.add(info.filename)
        try:
            license_bytes = archive.read("license.html")
        except KeyError as exc:
            raise ValueError("FEVER Wikipedia ZIP is missing license.html") from exc
        license_hash = hashlib.sha256(license_bytes).hexdigest()
        _require_expected_hash(license_hash, expected_license_sha256, "license.html")
        wiki_infos = sorted(
            (
                info
                for info in infos
                if info.filename.startswith("wiki-pages/")
                and info.filename.endswith(".jsonl")
                and not info.is_dir()
            ),
            key=lambda info: info.filename,
        )
        if not wiki_infos:
            raise ValueError("FEVER Wikipedia ZIP contains no wiki-pages/*.jsonl members")
        for info in wiki_infos:
            try:
                handle = archive.open(info)
            except (KeyError, OSError, RuntimeError) as exc:
                raise ValueError(f"Could not read FEVER ZIP member {info.filename}: {exc}") from exc
            with handle:
                for line_number, raw_line in enumerate(handle, start=1):
                    counts["source_page_count"] += 1
                    if not raw_line.strip():
                        raise ValueError(
                            f"FEVER {info.filename} contains a blank line at {line_number}"
                        )
                    try:
                        line = raw_line.decode("utf-8")
                    except UnicodeDecodeError as exc:
                        raise ValueError(
                            f"FEVER {info.filename} line {line_number} is not UTF-8"
                        ) from exc
                    try:
                        row = json.loads(line, object_pairs_hook=_object_without_duplicate_keys)
                    except (json.JSONDecodeError, ValueError) as exc:
                        raise ValueError(
                            f"FEVER {info.filename} line {line_number} is not valid JSON: {exc}"
                        ) from exc
                    if not isinstance(row, dict):
                        raise ValueError(
                            f"FEVER {info.filename} line {line_number} must be a JSON object"
                        )
                    _require_exact_keys(row, _WIKI_KEYS, f"wiki row {info.filename}:{line_number}")
                    page_id = _string(row["id"], f"wiki row {info.filename}:{line_number} id")
                    text = _string(row["text"], f"wiki page {page_id!r} text")
                    lines = _string(row["lines"], f"wiki page {page_id!r} lines")
                    if not page_id:
                        counts["empty_page_id_count"] += 1
                        continue
                    identity = _page_identity(page_id)
                    if identity in page_universe:
                        raise ValueError(f"Duplicate FEVER page ID or identity digest: {page_id!r}")
                    page_universe.add(identity)
                    counts["unique_page_count"] += 1
                    if not _is_shard_page_id(page_id):
                        continue
                    counts["selected_page_count"] += 1
                    spans, continuation_count = _parse_selected_page_lines(page_id, text, lines)
                    counts["auxiliary_continuation_line_count"] += continuation_count
                    if not spans:
                        counts["selected_empty_page_count"] += 1
                        continue
                    selected[page_id] = _SelectedPage(
                        page_id=page_id,
                        text=text,
                        sentence_spans=spans,
                    )
                    counts["document_count"] += 1
                    counts["segment_count"] += len(spans)
                    counts["document_character_count"] += len(text)
    return selected, page_universe, counts, license_hash


def _parse_selected_page_lines(
    page_id: str,
    text: str,
    lines: str,
) -> tuple[dict[int, tuple[int, int, str]], int]:
    spans: dict[int, tuple[int, int, str]] = {}
    sentence_indices: set[int] = set()
    continuation_count = 0
    cursor = 0
    for raw_record in lines.splitlines():
        parts = raw_record.split("\t")
        if not parts[0].isdigit():
            continuation_count += 1
            continue
        if len(parts) < 2:
            raise ValueError(f"FEVER page {page_id!r} has malformed indexed sentence line")
        sentence_index = int(parts[0])
        if sentence_index in sentence_indices:
            raise ValueError(
                f"FEVER page {page_id!r} has duplicate sentence index {sentence_index}"
            )
        sentence_indices.add(sentence_index)
        sentence = parts[1]
        if not sentence:
            continue
        start_char = text.find(sentence, cursor)
        if start_char < 0:
            raise ValueError(
                f"FEVER page {page_id!r} sentence {sentence_index} does not occur in source text"
            )
        end_char = start_char + len(sentence)
        if text[start_char:end_char] != sentence:
            raise ValueError(
                f"FEVER page {page_id!r} sentence {sentence_index} failed to round-trip"
            )
        spans[sentence_index] = (start_char, end_char, sentence)
        cursor = end_char
    return spans, continuation_count


def _read_selected_claims(
    path: Path,
    *,
    selected_pages: Mapping[str, _SelectedPage],
    page_universe: set[bytes],
) -> tuple[list[tuple[int, str]], list[tuple[int, str, int]], dict[str, int]]:
    seen_claim_ids: set[int] = set()
    selected_claims: list[tuple[int, str]] = []
    gold_rows: list[tuple[int, str, int]] = []
    counts = {
        "development_claim_count": 0,
        "development_refutes_count": 0,
        "eligible_claim_count": 0,
        "complete_evidence_set_count": 0,
        "contrary_evidence_count": 0,
        "unique_source_sentence_count": 0,
    }
    try:
        handle = path.open(encoding="utf-8")
    except OSError as exc:
        raise ValueError(f"Could not read FEVER development claims {path}: {exc}") from exc
    with handle:
        for line_number, line in enumerate(handle, start=1):
            if not line.strip():
                raise ValueError(f"{path.name} contains a blank line at {line_number}")
            try:
                row = json.loads(line, object_pairs_hook=_object_without_duplicate_keys)
            except (json.JSONDecodeError, ValueError) as exc:
                raise ValueError(f"{path.name} line {line_number} is not valid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path.name} line {line_number} must be a JSON object")
            _require_exact_keys(row, _CLAIM_KEYS, f"claim row {line_number}")
            claim_id = _positive_int(row["id"], f"claim row {line_number} id")
            if claim_id in seen_claim_ids:
                raise ValueError(f"Duplicate FEVER development claim id: {claim_id}")
            seen_claim_ids.add(claim_id)
            counts["development_claim_count"] += 1
            claim_text = _nonempty_string(row["claim"], f"claim {claim_id} text")
            label = row["label"]
            if label not in _ALLOWED_LABELS:
                raise ValueError(f"FEVER claim {claim_id} has unsupported label {label!r}")
            verifiable = row["verifiable"]
            if verifiable not in _ALLOWED_VERIFIABILITY:
                raise ValueError(
                    f"FEVER claim {claim_id} has unsupported verifiable value {verifiable!r}"
                )
            if (label == "NOT ENOUGH INFO") != (verifiable == "NOT VERIFIABLE"):
                raise ValueError(
                    f"FEVER claim {claim_id} label/verifiability combination is inconsistent"
                )
            evidence_sets = row["evidence"]
            if not isinstance(evidence_sets, list):
                raise ValueError(f"FEVER claim {claim_id} evidence must be a list")
            validated_sets = [
                _validated_evidence_set(claim_id, index, raw_set, page_universe)
                for index, raw_set in enumerate(evidence_sets)
            ]
            if label != "REFUTES":
                continue
            counts["development_refutes_count"] += 1
            complete_sets: list[list[tuple[str, int]]] = []
            for evidence_set in validated_sets:
                if not evidence_set:
                    raise ValueError(f"FEVER REFUTES claim {claim_id} has an empty evidence set")
                resolved: list[tuple[str, int]] = []
                complete = True
                for page_id, sentence_index in evidence_set:
                    page = selected_pages.get(page_id)
                    if page is None:
                        complete = False
                        continue
                    if sentence_index not in page.sentence_spans:
                        raise ValueError(
                            "FEVER selected evidence sentence reference is missing: "
                            f"claim={claim_id}, page={page_id!r}, sentence={sentence_index}"
                        )
                    resolved.append((page_id, sentence_index))
                if complete:
                    complete_sets.append(resolved)
            if not complete_sets:
                continue
            counts["complete_evidence_set_count"] += len(complete_sets)
            selected_claims.append((claim_id, claim_text))
            claim_keys = sorted({key for evidence_set in complete_sets for key in evidence_set})
            gold_rows.extend((claim_id, page_id, sentence_index) for page_id, sentence_index in claim_keys)

    selected_claims.sort(key=lambda row: row[0])
    gold_rows.sort(key=lambda row: (row[0], row[1], row[2]))
    if len(gold_rows) != len(set(gold_rows)):
        raise ValueError("Duplicate FEVER exact gold anchors remain after evidence-set flattening")
    counts["eligible_claim_count"] = len(selected_claims)
    counts["contrary_evidence_count"] = len(gold_rows)
    counts["unique_source_sentence_count"] = len({row[1:] for row in gold_rows})
    return selected_claims, gold_rows, counts


def _validated_evidence_set(
    claim_id: int,
    set_index: int,
    raw_set: Any,
    page_universe: set[bytes],
) -> list[tuple[str, int]]:
    if not isinstance(raw_set, list):
        raise ValueError(f"FEVER claim {claim_id} evidence set {set_index} must be a list")
    result: list[tuple[str, int]] = []
    for entry_index, entry in enumerate(raw_set):
        if not isinstance(entry, list) or len(entry) != 4:
            raise ValueError(
                f"FEVER claim {claim_id} evidence {set_index}:{entry_index} must have four fields"
            )
        annotation_id, evidence_id, page_id, sentence_index = entry
        _positive_int(annotation_id, f"claim {claim_id} annotation id")
        if evidence_id is None and page_id is None and sentence_index is None:
            continue
        _positive_int(evidence_id, f"claim {claim_id} evidence id")
        page_id = _nonempty_string(page_id, f"claim {claim_id} evidence page id")
        sentence_index = _nonnegative_int(
            sentence_index,
            f"claim {claim_id} evidence sentence index",
        )
        if _page_identity(page_id) not in page_universe:
            raise ValueError(
                f"FEVER claim {claim_id} evidence page {page_id!r} is missing from snapshot"
            )
        result.append((page_id, sentence_index))
    return sorted(set(result))


def _validated_expected_counts(value: Mapping[str, int]) -> dict[str, int]:
    expected_keys = frozenset(OFFICIAL_EXPECTED_COUNTS)
    if set(value) != expected_keys:
        raise ValueError(
            "FEVER expected_counts keys must be exactly: " + ", ".join(sorted(expected_keys))
        )
    return {
        key: _nonnegative_int(value[key], f"expected_counts[{key!r}]")
        for key in sorted(expected_keys)
    }


def _require_counts(actual: Mapping[str, int], expected: Mapping[str, int]) -> None:
    mismatches = [
        f"{key}: expected {expected[key]}, found {actual[key]}"
        for key in sorted(expected)
        if actual[key] != expected[key]
    ]
    if mismatches:
        raise ValueError("FEVER frozen count mismatch: " + "; ".join(mismatches))


def _validate_archive_member(name: str) -> None:
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\\" in name:
        raise ValueError(f"Unsafe FEVER ZIP member path: {name!r}")


def _require_exact_keys(value: Mapping[str, Any], expected: frozenset[str], label: str) -> None:
    if set(value) != expected:
        raise ValueError(
            f"Unexpected FEVER {label} schema: expected {sorted(expected)}, found {sorted(value)}"
        )


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        value[key] = item
    return value


def _positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"FEVER {label} must be a positive integer")
    return value


def _nonnegative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"FEVER {label} must be a non-negative integer")
    return value


def _string(value: Any, label: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"FEVER {label} must be a string")
    return value


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"FEVER {label} must be a non-empty string")
    return value


def _page_identity(page_id: str) -> bytes:
    return hashlib.sha256(_canonical_page_id(page_id).encode("utf-8")).digest()[:16]


def _canonical_page_id(page_id: str) -> str:
    return unicodedata.normalize("NFC", page_id)


def _page_digest(page_id: str) -> str:
    return hashlib.sha256(page_id.encode("utf-8")).hexdigest()[:24]


def _is_shard_page_id(page_id: str) -> bool:
    return int(hashlib.sha256(page_id.encode("utf-8")).hexdigest(), 16) % 64 == 0


def _claim_id(source_claim_id: int) -> str:
    return f"fever-claim-{source_claim_id}"


def _require_expected_hash(actual: str, expected: str, name: str) -> None:
    if actual.lower() != expected.lower():
        raise ValueError(f"{name} SHA-256 mismatch: expected {expected}, found {actual}")


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    try:
        with path.open("rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    return digest.hexdigest()


def _sha256_jsonable(value: Any) -> str:
    encoded = json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode(
        "utf-8"
    )
