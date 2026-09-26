"""Deterministic SciFact public-development D7 comparator construction."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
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


SCIFACT_REPOSITORY_COMMIT = "68b98a56d93e0f9da0d2aab4e6c3294699a0f72e"
SCIFACT_CORPUS_SHA256 = "b8d6c89624cb2ed74dee8938effc4f5d8bd2086887880af8110d64be4ceade62"
SCIFACT_CLAIMS_DEV_SHA256 = "86f0435d08fdb65d1aa41d1472684f57e6e71930626497bdf4d7a9ec1a632217"
SCIFACT_PROJECT_ID = "scifact-d7-public-comparator-v1"
SCIFACT_FROZEN_TIMESTAMP = "2026-07-22T00:00:00+00:00"

OFFICIAL_EXPECTED_COUNTS = {
    "document_count": 5183,
    "segment_count": 45952,
    "development_claim_count": 300,
    "contradiction_claim_count": 64,
    "contradiction_pair_count": 71,
    "contradiction_rationale_count": 122,
    "contrary_evidence_count": 131,
}

_CORPUS_KEYS = frozenset({"doc_id", "title", "abstract", "structured"})
_CLAIM_KEYS = frozenset({"id", "claim", "evidence", "cited_doc_ids"})
_RATIONALE_KEYS = frozenset({"sentences", "label"})
_ALLOWED_LABELS = frozenset({"SUPPORT", "CONTRADICT"})


@dataclass(frozen=True)
class SciFactD7PublicComparatorBundle:
    """Serializable outputs from a verified SciFact corpus/development pair."""

    project_state: dict[str, Any]
    d7_gold: dict[str, Any]
    source_manifest: dict[str, Any]


def build_scifact_d7_public_comparator(
    corpus_jsonl: Path | str,
    claims_dev_jsonl: Path | str,
    *,
    expected_corpus_sha256: str = SCIFACT_CORPUS_SHA256,
    expected_claims_dev_sha256: str = SCIFACT_CLAIMS_DEV_SHA256,
    expected_counts: Mapping[str, int] = OFFICIAL_EXPECTED_COUNTS,
) -> SciFactD7PublicComparatorBundle:
    """Build a strict local ProjectState and D7 gold package from SciFact."""
    corpus_path = Path(corpus_jsonl)
    claims_path = Path(claims_dev_jsonl)
    corpus_hash = _sha256_file(corpus_path)
    claims_hash = _sha256_file(claims_path)
    _require_expected_hash(corpus_hash, expected_corpus_sha256, "corpus.jsonl")
    _require_expected_hash(claims_hash, expected_claims_dev_sha256, "claims_dev.jsonl")
    counts = _validated_expected_counts(expected_counts)

    raw_documents = _read_jsonl(corpus_path)
    documents_by_source_id = _validated_documents(raw_documents)
    raw_claims = _read_jsonl(claims_path)
    claims_by_source_id = _validated_claims(raw_claims, documents_by_source_id)

    documents: list[Document] = []
    segments: list[Segment] = []
    sentence_spans: dict[tuple[int, int], tuple[int, int, str, str]] = {}
    for source_doc_id in sorted(documents_by_source_id):
        source = documents_by_source_id[source_doc_id]
        doc_id = _document_id(source_doc_id)
        content = "\n\n".join(source["abstract"])
        document = Document(
            id=doc_id,
            name=source["title"],
            content=content,
            metadata={
                "source_dataset": "SciFact",
                "source_document_id": source_doc_id,
                "title": source["title"],
                "structured_abstract": source["structured"],
                "rights": "S2ORC abstracts under ODC-By 1.0",
            },
        )
        documents.append(document)
        cursor = 0
        for sentence_index, sentence in enumerate(source["abstract"]):
            start_char = cursor
            end_char = start_char + len(sentence)
            segment_id = _segment_id(source_doc_id, sentence_index)
            segment = Segment(
                id=segment_id,
                doc_id=doc_id,
                index=sentence_index,
                start_char=start_char,
                end_char=end_char,
                text=sentence,
            )
            if content[start_char:end_char] != sentence:
                raise ValueError(
                    f"SciFact sentence offset failed to round-trip: {source_doc_id}:{sentence_index}"
                )
            segments.append(segment)
            sentence_spans[(source_doc_id, sentence_index)] = (
                start_char,
                end_char,
                sentence,
                segment_id,
            )
            cursor = end_char + 2

    selected_claims: list[AnalyticClaim] = []
    contrary_evidence: list[dict[str, Any]] = []
    exact_source_keys: set[tuple[int, int, int]] = set()
    contradiction_pairs: set[tuple[int, int]] = set()
    contradiction_rationale_count = 0
    for source_claim_id in sorted(claims_by_source_id):
        source_claim = claims_by_source_id[source_claim_id]
        claim_anchor_rows: list[tuple[int, int]] = []
        for source_doc_id in sorted(source_claim["evidence"]):
            for rationale in source_claim["evidence"][source_doc_id]:
                if rationale["label"] != "CONTRADICT":
                    continue
                contradiction_pairs.add((source_claim_id, source_doc_id))
                contradiction_rationale_count += 1
                claim_anchor_rows.extend(
                    (source_doc_id, sentence_index)
                    for sentence_index in rationale["sentences"]
                )
        if not claim_anchor_rows:
            continue

        target_claim_id = _claim_id(source_claim_id)
        selected_claims.append(
            AnalyticClaim(
                id=target_claim_id,
                claim_kind=ClaimKind.SYNTHESIS_FINDING,
                source_stage="scifact_public_comparator_adapter",
                claim_text=source_claim["claim"],
                scope=ClaimScope(corpus_level=True),
                origin_object_type="SciFactClaim",
                origin_object_id=str(source_claim_id),
                support_status=ClaimSupportStatus.NEEDS_ANCHOR,
                adjudication_status=ClaimAdjudicationStatus.PENDING,
                created_by=Provenance.HUMAN,
                created_at=SCIFACT_FROZEN_TIMESTAMP,
            )
        )
        for source_doc_id, sentence_index in claim_anchor_rows:
            source_key = (source_claim_id, source_doc_id, sentence_index)
            if source_key in exact_source_keys:
                raise ValueError(
                    "Duplicate SciFact contradiction sentence reference: "
                    f"claim={source_claim_id}, doc={source_doc_id}, sentence={sentence_index}"
                )
            exact_source_keys.add(source_key)
            try:
                start_char, end_char, quote_text, segment_id = sentence_spans[
                    (source_doc_id, sentence_index)
                ]
            except KeyError as exc:
                raise ValueError(
                    "SciFact contradiction sentence reference is out of range: "
                    f"claim={source_claim_id}, doc={source_doc_id}, sentence={sentence_index}"
                ) from exc
            contrary_evidence.append(
                {
                    "target_claim_id": target_claim_id,
                    "doc_id": _document_id(source_doc_id),
                    "start_char": start_char,
                    "end_char": end_char,
                    "segment_id": segment_id,
                    "quote_text": quote_text,
                }
            )

    actual_counts = {
        "document_count": len(documents),
        "segment_count": len(segments),
        "development_claim_count": len(claims_by_source_id),
        "contradiction_claim_count": len(selected_claims),
        "contradiction_pair_count": len(contradiction_pairs),
        "contradiction_rationale_count": contradiction_rationale_count,
        "contrary_evidence_count": len(contrary_evidence),
    }
    _require_counts(actual_counts, counts)

    state = ProjectState(
        id=SCIFACT_PROJECT_ID,
        name="SciFact D7 public comparator",
        created_at=SCIFACT_FROZEN_TIMESTAMP,
        updated_at=SCIFACT_FROZEN_TIMESTAMP,
        config=ProjectConfig(
            methodology="default",
            model_name="none",
            created_at=SCIFACT_FROZEN_TIMESTAMP,
            extra={
                "adapter": "scifact_d7_public_comparator_v1",
                "source_split": "public development contradiction subset",
                "public_comparator": True,
                "gold_answers_present_in_state": False,
                "note": (
                    "Scientific fact-verification comparator; not interviews, held out, "
                    "or qualitative methodological-validity evidence."
                ),
            },
        ),
        corpus=Corpus(documents=documents),
        corpus_scope=CorpusScope(
            phenomenon="Retrieval of published scientific contradiction rationales",
            population="SciFact public development claims and S2ORC abstract corpus",
            sampling_frame="All SciFact development claims with CONTRADICT evidence",
            inclusion_criteria=["At least one published CONTRADICT rationale"],
            exclusion_criteria=["SUPPORT-only or unlabeled development claims"],
            notes=(
                "Public contamination-possible fact-verification data; not an interview "
                "corpus or a prevalence sample of arbitrary claims."
            ),
        ),
        codebook=Codebook(
            methodology="default",
            created_by=Provenance.SYSTEM,
            created_at=SCIFACT_FROZEN_TIMESTAMP,
        ),
        segments=segments,
        claims=selected_claims,
        data_warnings=[
            "SciFact source and labels are public; model-training contamination is not ruled out.",
            "Refuted claims were controlled expert-written negations, not organic qualitative claims.",
            "Gold contrary-evidence anchors are intentionally excluded from this ProjectState.",
        ],
    )
    state_payload = state.model_dump(mode="json")
    corpus_payload_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    state_payload_hash = _sha256_jsonable(state_payload)

    d7_gold = {
        "schema_version": 1,
        "gold_set_id": "scifact-development-contradiction-public-comparator-v1",
        "dataset_name": "SciFact public development contradiction subset",
        "split": "public_comparator",
        "corpus_sha256": corpus_payload_hash,
        "project_state_sha256": state_payload_hash,
        "prompt_frozen": False,
        "contamination_checked": False,
        "adjudication": {
            "coder_count": 1,
            "adjudicator": "SciFact authors' released verification labels and rationales",
            "protocol": (
                "Separate SciFact claim writers and verifiers produced claim-abstract "
                "labels and sentence rationales; this adapter imports released CONTRADICT "
                "rationales without relabeling."
            ),
            "human_human_agreement": {
                "scope": "SciFact paper's independently reannotated 232 claim-abstract pairs",
                "label_cohens_kappa": 0.75,
                "rationale_sentence_cohens_kappa": 0.71,
                "applies_to_every_imported_pair": False,
            },
            "notes": (
                "coder_count=1 is conservative for released per-pair provenance; published "
                "reannotation agreement is dataset-level and not asserted for every imported pair."
            ),
        },
        "contrary_evidence": contrary_evidence,
    }
    validated_gold = validate_d7_gold_set_payload(d7_gold).model_dump(mode="json")
    gold_payload_hash = _sha256_jsonable(validated_gold)

    source_manifest = {
        "schema_version": 1,
        "package_type": "qualitative_coding.scifact_d7_public_comparator_source",
        "source": {
            "repository_url": "https://github.com/allenai/scifact",
            "paper_url": "https://aclanthology.org/2020.emnlp-main.609/",
            "repository_commit": SCIFACT_REPOSITORY_COMMIT,
            "corpus_jsonl_sha256": corpus_hash,
            "claims_dev_jsonl_sha256": claims_hash,
            "claim_annotation_rights": "CC BY 4.0",
            "abstract_rights": "S2ORC abstracts under ODC-By 1.0",
        },
        "selection": {
            "rule": "all public-development claims with at least one CONTRADICT rationale",
            **actual_counts,
        },
        "outputs": {
            "project_id": SCIFACT_PROJECT_ID,
            "project_state_sha256": state_payload_hash,
            "corpus_sha256": corpus_payload_hash,
            "d7_gold_sha256": gold_payload_hash,
            "split": "public_comparator",
            "gold_answers_present_in_state": False,
        },
        "caveats": [
            "Public source; not held out and contamination is not ruled out.",
            "Scientific fact verification, not interview-domain qualitative analysis.",
            "Refuted claims are controlled expert-written negations.",
            "Positive-target subset only; it does not estimate contrary-evidence prevalence.",
            "Adapter output is not a D7 score, expert-parity result, or validity claim.",
        ],
    }
    return SciFactD7PublicComparatorBundle(
        project_state=state_payload,
        d7_gold=validated_gold,
        source_manifest=source_manifest,
    )


def write_scifact_d7_public_comparator_bundle(
    bundle: SciFactD7PublicComparatorBundle,
    output_dir: Path | str,
) -> dict[str, Any]:
    """Write a new deterministic comparator bundle without overwriting files."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"SciFact comparator output already exists: {root}")

    state = ProjectState.model_validate(bundle.project_state)
    gold = validate_d7_gold_set_payload(bundle.d7_gold)
    state_hash = _sha256_jsonable(state.model_dump(mode="json"))
    corpus_hash = _sha256_jsonable(state.corpus.model_dump(mode="json"))
    if gold.project_state_sha256 != state_hash:
        raise ValueError("SciFact D7 gold project_state_sha256 does not match ProjectState")
    if gold.corpus_sha256 != corpus_hash:
        raise ValueError("SciFact D7 gold corpus_sha256 does not match ProjectState corpus")
    if bundle.source_manifest.get("outputs", {}).get("d7_gold_sha256") != _sha256_jsonable(
        gold.model_dump(mode="json")
    ):
        raise ValueError("SciFact source manifest D7 gold hash does not match package")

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


def _read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    try:
        with path.open(encoding="utf-8") as handle:
            for line_number, line in enumerate(handle, start=1):
                if not line.strip():
                    raise ValueError(f"{path.name} contains a blank line at {line_number}")
                try:
                    value = json.loads(line, object_pairs_hook=_object_without_duplicate_keys)
                except json.JSONDecodeError as exc:
                    raise ValueError(
                        f"{path.name} line {line_number} is not valid JSON: {exc}"
                    ) from exc
                if not isinstance(value, dict):
                    raise ValueError(f"{path.name} line {line_number} must be a JSON object")
                rows.append(value)
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc
    if not rows:
        raise ValueError(f"{path.name} contains no rows")
    return rows


def _object_without_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError(f"Duplicate JSON object key: {key!r}")
        value[key] = item
    return value


def _validated_documents(rows: list[dict[str, Any]]) -> dict[int, dict[str, Any]]:
    documents: dict[int, dict[str, Any]] = {}
    for row_number, row in enumerate(rows, start=1):
        _require_exact_keys(row, _CORPUS_KEYS, f"corpus row {row_number}")
        source_id = _positive_int(row["doc_id"], f"corpus row {row_number} doc_id")
        if source_id in documents:
            raise ValueError(f"Duplicate SciFact corpus doc_id: {source_id}")
        title = _nonempty_string(row["title"], f"corpus doc {source_id} title")
        if not isinstance(row["structured"], bool):
            raise ValueError(f"SciFact corpus doc {source_id} structured must be boolean")
        abstract = row["abstract"]
        if not isinstance(abstract, list) or not abstract:
            raise ValueError(f"SciFact corpus doc {source_id} abstract must be a non-empty list")
        sentences = [
            _nonempty_string(sentence, f"corpus doc {source_id} abstract sentence {index}")
            for index, sentence in enumerate(abstract)
        ]
        documents[source_id] = {
            "doc_id": source_id,
            "title": title,
            "abstract": sentences,
            "structured": row["structured"],
        }
    return documents


def _validated_claims(
    rows: list[dict[str, Any]],
    documents: Mapping[int, dict[str, Any]],
) -> dict[int, dict[str, Any]]:
    claims: dict[int, dict[str, Any]] = {}
    for row_number, row in enumerate(rows, start=1):
        _require_exact_keys(row, _CLAIM_KEYS, f"claim row {row_number}")
        source_id = _positive_int(row["id"], f"claim row {row_number} id")
        if source_id in claims:
            raise ValueError(f"Duplicate SciFact claim id: {source_id}")
        claim_text = _nonempty_string(row["claim"], f"claim {source_id} text")
        cited = row["cited_doc_ids"]
        if not isinstance(cited, list):
            raise ValueError(f"SciFact claim {source_id} cited_doc_ids must be a list")
        cited_doc_ids = [
            _positive_int(value, f"claim {source_id} cited_doc_ids[{index}]")
            for index, value in enumerate(cited)
        ]
        evidence = row["evidence"]
        if not isinstance(evidence, dict):
            raise ValueError(f"SciFact claim {source_id} evidence must be an object")
        validated_evidence: dict[int, list[dict[str, Any]]] = {}
        for raw_doc_id, raw_rationales in evidence.items():
            if not isinstance(raw_doc_id, str) or not raw_doc_id.isdigit():
                raise ValueError(f"SciFact claim {source_id} evidence doc_id must be decimal text")
            doc_id = _positive_int(int(raw_doc_id), f"claim {source_id} evidence doc_id")
            if doc_id in validated_evidence:
                raise ValueError(f"SciFact claim {source_id} has duplicate evidence doc_id {doc_id}")
            if doc_id not in documents:
                raise ValueError(f"SciFact claim {source_id} evidence doc_id {doc_id} is missing")
            if doc_id not in cited_doc_ids:
                raise ValueError(
                    f"SciFact claim {source_id} evidence doc_id {doc_id} is not cited"
                )
            if not isinstance(raw_rationales, list) or not raw_rationales:
                raise ValueError(
                    f"SciFact claim {source_id} evidence doc {doc_id} must contain rationales"
                )
            rationales: list[dict[str, Any]] = []
            for rationale_index, rationale in enumerate(raw_rationales):
                if not isinstance(rationale, dict):
                    raise ValueError(
                        f"SciFact claim {source_id} rationale {doc_id}:{rationale_index} must be an object"
                    )
                _require_exact_keys(
                    rationale,
                    _RATIONALE_KEYS,
                    f"claim {source_id} rationale {doc_id}:{rationale_index}",
                )
                label = rationale["label"]
                if label not in _ALLOWED_LABELS:
                    raise ValueError(
                        f"SciFact claim {source_id} has unsupported evidence label {label!r}"
                    )
                raw_sentences = rationale["sentences"]
                if not isinstance(raw_sentences, list) or not raw_sentences:
                    raise ValueError(
                        f"SciFact claim {source_id} rationale {doc_id}:{rationale_index} "
                        "sentences must be a non-empty list"
                    )
                sentences = [
                    _nonnegative_int(
                        value,
                        f"claim {source_id} rationale {doc_id}:{rationale_index} sentence",
                    )
                    for value in raw_sentences
                ]
                if len(sentences) != len(set(sentences)):
                    raise ValueError(
                        f"SciFact claim {source_id} rationale {doc_id}:{rationale_index} "
                        "has duplicate sentence indices"
                    )
                for sentence_index in sentences:
                    if sentence_index >= len(documents[doc_id]["abstract"]):
                        raise ValueError(
                            "SciFact evidence sentence reference is out of range: "
                            f"claim={source_id}, doc={doc_id}, sentence={sentence_index}"
                        )
                rationales.append({"sentences": sentences, "label": label})
            validated_evidence[doc_id] = rationales
        claims[source_id] = {
            "id": source_id,
            "claim": claim_text,
            "evidence": validated_evidence,
            "cited_doc_ids": cited_doc_ids,
        }
    return claims


def _validated_expected_counts(value: Mapping[str, int]) -> dict[str, int]:
    expected_keys = frozenset(OFFICIAL_EXPECTED_COUNTS)
    if set(value) != expected_keys:
        raise ValueError(
            "SciFact expected_counts keys must be exactly: " + ", ".join(sorted(expected_keys))
        )
    result: dict[str, int] = {}
    for key in sorted(expected_keys):
        result[key] = _nonnegative_int(value[key], f"expected_counts[{key!r}]")
    return result


def _require_counts(actual: Mapping[str, int], expected: Mapping[str, int]) -> None:
    mismatches = [
        f"{key}: expected {expected[key]}, found {actual[key]}"
        for key in sorted(expected)
        if actual[key] != expected[key]
    ]
    if mismatches:
        raise ValueError("SciFact frozen count mismatch: " + "; ".join(mismatches))


def _require_exact_keys(value: Mapping[str, Any], expected: frozenset[str], label: str) -> None:
    if set(value) != expected:
        raise ValueError(
            f"Unexpected SciFact {label} schema: expected {sorted(expected)}, found {sorted(value)}"
        )


def _positive_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"SciFact {label} must be a positive integer")
    return value


def _nonnegative_int(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"SciFact {label} must be a non-negative integer")
    return value


def _nonempty_string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"SciFact {label} must be a non-empty string")
    return value


def _document_id(source_doc_id: int) -> str:
    return f"scifact-abstract-{source_doc_id}"


def _segment_id(source_doc_id: int, sentence_index: int) -> str:
    return f"scifact-{source_doc_id}-sentence-{sentence_index}"


def _claim_id(source_claim_id: int) -> str:
    return f"scifact-claim-{source_claim_id}"


def _require_expected_hash(actual: str, expected: str, name: str) -> None:
    if actual.lower() != expected.lower():
        raise ValueError(f"{name} SHA-256 mismatch: expected {expected}, found {actual}")


def _sha256_file(path: Path) -> str:
    try:
        return hashlib.sha256(path.read_bytes()).hexdigest()
    except OSError as exc:
        raise ValueError(f"Could not read {path}: {exc}") from exc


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
