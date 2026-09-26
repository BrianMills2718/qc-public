"""Gold-free aggregate diagnostics for claim-to-document-title signal."""

from __future__ import annotations

import hashlib
import json
import re
import statistics
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, Mapping, Sequence

from pydantic import BaseModel, Field

from qc_clean.schemas.domain import ProjectState


_PACKAGE_TYPE = "qualitative_coding.d7_title_signal_diagnostic"
_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_'-]*")
_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from",
    "has", "have", "in", "into", "is", "it", "its", "of", "on", "or",
    "that", "the", "their", "this", "to", "was", "were", "with",
}
_MARKUP_TOKENS = {"lrb", "rrb", "lsb", "rsb", "lcb", "rcb", "colon"}


@dataclass(frozen=True)
class TitleSignalExpectedCorpus:
    """Pinned identity and dimensions for one local comparator state."""

    corpus_key: str
    project_id: str
    project_state_sha256: str
    document_count: int
    claim_count: int


OFFICIAL_EXPECTED_CORPORA = (
    TitleSignalExpectedCorpus(
        corpus_key="scifact",
        project_id="scifact-d7-public-comparator-v1",
        project_state_sha256=(
            "fefe8b87e8ac55c00d7933e1ef4f676a973b0a3091fe7ce048a4c74fd30652ce"
        ),
        document_count=5_183,
        claim_count=64,
    ),
    TitleSignalExpectedCorpus(
        corpus_key="fever",
        project_id="fever-d7-transfer-public-comparator-v1",
        project_state_sha256=(
            "deaf958712c075243c603b55869f74fa05cfa6b53d925587d8bd01d0a32cdbdb"
        ),
        document_count=84_018,
        claim_count=116,
    ),
)


class TitleSignalCountRate(BaseModel):
    """One count and denominator-relative rate."""

    count: int
    rate: float


class TitleSignalNominationGates(BaseModel):
    """Frozen coverage/selectivity gate outcomes for one corpus."""

    minimum_two_term_coverage_rate: float
    maximum_median_matching_documents: float
    observed_two_term_coverage_rate: float
    observed_median_matching_documents: float | None
    coverage_passed: bool
    selectivity_passed: bool
    nomination_passed: bool


class TitleSignalCorpusResult(BaseModel):
    """Aggregate title-overlap result with no unit identifiers or text."""

    corpus_key: str
    document_count: int
    documents_with_title_terms: int
    claim_count: int
    claims_with_matching_documents: dict[str, TitleSignalCountRate]
    claims_with_contiguous_title_phrase: TitleSignalCountRate
    matching_document_count_histogram_at_two_terms: dict[str, int]
    maximum_shared_term_count_histogram: dict[str, int]
    documents_tied_at_positive_maximum_histogram: dict[str, int]
    median_matching_documents_at_two_terms: float | None
    maximum_matching_documents_at_two_terms: int
    nomination_gates: TitleSignalNominationGates


class D7TitleSignalDiagnosticReport(BaseModel):
    """Strict two-corpus aggregate diagnostic report."""

    schema_version: Literal[1] = 1
    package_type: Literal[
        "qualitative_coding.d7_title_signal_diagnostic"
    ] = _PACKAGE_TYPE
    status: Literal["diagnosed"] = "diagnosed"
    input_sha256: dict[str, dict[str, str]]
    normalization: dict[str, Any]
    corpora: list[TitleSignalCorpusResult]
    checks: dict[str, bool]
    nomination_status: Literal["nominated", "not_nominated"]
    caution: str = Field(description="Claim-discipline boundary for consumers")


def diagnose_d7_title_signal(
    state_payloads: Mapping[str, Any],
    *,
    input_file_sha256: Mapping[str, str],
    expected_corpora: Sequence[TitleSignalExpectedCorpus] = OFFICIAL_EXPECTED_CORPORA,
) -> dict[str, Any]:
    """Return aggregate title-signal coverage without gold or predictions."""
    expected = list(expected_corpora)
    expected_keys = [item.corpus_key for item in expected]
    if len(expected_keys) != len(set(expected_keys)):
        raise ValueError("D7 title diagnostic expected corpus keys must be unique")
    if set(state_payloads) != set(expected_keys):
        raise ValueError("D7 title diagnostic state keys must match expected corpora")
    if set(input_file_sha256) != set(expected_keys):
        raise ValueError("D7 title diagnostic input hash keys must match expected corpora")

    results: list[TitleSignalCorpusResult] = []
    hashes: dict[str, dict[str, str]] = {}
    for spec in expected:
        file_hash = input_file_sha256[spec.corpus_key].lower()
        _require_sha256(file_hash, f"input_file_sha256[{spec.corpus_key!r}]")
        state = ProjectState.model_validate(state_payloads[spec.corpus_key])
        canonical_hash = _sha256_jsonable(state.model_dump(mode="json"))
        if state.id != spec.project_id:
            raise ValueError(
                f"D7 title diagnostic {spec.corpus_key} project ID mismatch: "
                f"expected {spec.project_id!r}, found {state.id!r}"
            )
        if canonical_hash != spec.project_state_sha256.lower():
            raise ValueError(
                f"D7 title diagnostic {spec.corpus_key} state SHA-256 mismatch: "
                f"expected {spec.project_state_sha256}, found {canonical_hash}"
            )
        if len(state.corpus.documents) != spec.document_count:
            raise ValueError(
                f"D7 title diagnostic {spec.corpus_key} document count mismatch: "
                f"expected {spec.document_count}, found {len(state.corpus.documents)}"
            )
        if len(state.claims) != spec.claim_count:
            raise ValueError(
                f"D7 title diagnostic {spec.corpus_key} claim count mismatch: "
                f"expected {spec.claim_count}, found {len(state.claims)}"
            )
        results.append(_diagnose_corpus(spec.corpus_key, state))
        hashes[spec.corpus_key] = {
            "input_file": file_hash,
            "project_state": canonical_hash,
        }

    all_nominated = all(result.nomination_gates.nomination_passed for result in results)
    checks = {
        "exact_expected_corpora": len(results) == len(expected) == 2,
        "state_hashes_and_dimensions_verified": True,
        "claim_text_and_document_name_only": True,
        "gold_input_absent": True,
        "prediction_input_absent": True,
        "histograms_sum_to_claim_counts": all(_histograms_sum(result) for result in results),
        "aggregate_only_no_unit_rows": True,
    }
    report = D7TitleSignalDiagnosticReport(
        input_sha256=hashes,
        normalization={
            "unicode": "NFKC_then_casefold",
            "separators_replaced_with_space": ["underscore", "hyphen"],
            "token_expression": _TOKEN_RE.pattern,
            "minimum_token_length": 2,
            "stopword_count": len(_STOPWORDS),
            "markup_tokens_removed": sorted(_MARKUP_TOKENS),
            "title_phrase_minimum_terms": 2,
        },
        corpora=results,
        checks=checks,
        nomination_status="nominated" if all_nominated else "not_nominated",
        caution=(
            "Gold-free structural title-signal diagnostic only. It reports no D7 "
            "correctness, held-out, interview-domain, expert-parity, methodological-"
            "validity, superiority, or SOTA evidence."
        ),
    )
    return report.model_dump(mode="json")


def write_d7_title_signal_diagnostic(
    report: Mapping[str, Any],
    output_path: Path | str,
) -> str:
    """Write one deterministic report without overwriting an existing path."""
    path = Path(output_path)
    if path.exists():
        raise ValueError(f"D7 title diagnostic output already exists: {path}")
    validated = D7TitleSignalDiagnosticReport.model_validate(report)
    encoded = _json_bytes(validated.model_dump(mode="json"))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(encoded)
    return hashlib.sha256(encoded).hexdigest()


def _diagnose_corpus(corpus_key: str, state: ProjectState) -> TitleSignalCorpusResult:
    title_rows = [_normalized_terms(document.name) for document in state.corpus.documents]
    title_sets = [set(row) for row in title_rows]
    title_documents = sum(bool(row) for row in title_rows)
    match_counts: dict[int, int] = {1: 0, 2: 0, 3: 0}
    two_term_document_counts: list[int] = []
    maximum_overlap_histogram: dict[str, int] = {}
    tied_maximum_histogram: dict[str, int] = {}
    phrase_claims = 0

    for claim in state.claims:
        claim_sequence = _normalized_terms(claim.claim_text)
        claim_terms = set(claim_sequence)
        shared_counts = [len(claim_terms & title_terms) for title_terms in title_sets]
        for threshold in (1, 2, 3):
            matching_documents = sum(count >= threshold for count in shared_counts)
            if matching_documents:
                match_counts[threshold] += 1
            if threshold == 2:
                two_term_document_counts.append(matching_documents)
        maximum = max(shared_counts, default=0)
        _increment_bucket(maximum_overlap_histogram, _small_count_bucket(maximum))
        tied = sum(count == maximum for count in shared_counts) if maximum > 0 else 0
        _increment_bucket(tied_maximum_histogram, _document_count_bucket(tied))
        if any(
            len(title_sequence) >= 2
            and len(title_sequence) <= len(claim_sequence)
            and _contains_contiguous_sequence(claim_sequence, title_sequence)
            for title_sequence in title_rows
        ):
            phrase_claims += 1

    claim_count = len(state.claims)
    covered_two_term_counts = [count for count in two_term_document_counts if count > 0]
    median_matches = (
        float(statistics.median(covered_two_term_counts))
        if covered_two_term_counts
        else None
    )
    coverage_rate = match_counts[2] / claim_count if claim_count else 0.0
    coverage_passed = coverage_rate >= 0.25
    selectivity_passed = median_matches is not None and median_matches <= 20
    two_term_histogram: dict[str, int] = {}
    for count in two_term_document_counts:
        _increment_bucket(two_term_histogram, _document_count_bucket(count))
    return TitleSignalCorpusResult(
        corpus_key=corpus_key,
        document_count=len(state.corpus.documents),
        documents_with_title_terms=title_documents,
        claim_count=claim_count,
        claims_with_matching_documents={
            str(threshold): TitleSignalCountRate(
                count=match_counts[threshold],
                rate=match_counts[threshold] / claim_count if claim_count else 0.0,
            )
            for threshold in (1, 2, 3)
        },
        claims_with_contiguous_title_phrase=TitleSignalCountRate(
            count=phrase_claims,
            rate=phrase_claims / claim_count if claim_count else 0.0,
        ),
        matching_document_count_histogram_at_two_terms=two_term_histogram,
        maximum_shared_term_count_histogram=maximum_overlap_histogram,
        documents_tied_at_positive_maximum_histogram=tied_maximum_histogram,
        median_matching_documents_at_two_terms=median_matches,
        maximum_matching_documents_at_two_terms=max(two_term_document_counts, default=0),
        nomination_gates=TitleSignalNominationGates(
            minimum_two_term_coverage_rate=0.25,
            maximum_median_matching_documents=20.0,
            observed_two_term_coverage_rate=coverage_rate,
            observed_median_matching_documents=median_matches,
            coverage_passed=coverage_passed,
            selectivity_passed=selectivity_passed,
            nomination_passed=coverage_passed and selectivity_passed,
        ),
    )


def _normalized_terms(value: str) -> list[str]:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    normalized = normalized.replace("_", " ").replace("-", " ")
    sequence: list[str] = []
    for raw in _TOKEN_RE.findall(normalized):
        term = raw.strip("'_-")
        if len(term) < 2 or term in _STOPWORDS or term in _MARKUP_TOKENS:
            continue
        sequence.append(term)
    return sequence


def _contains_contiguous_sequence(haystack: list[str], needle: list[str]) -> bool:
    width = len(needle)
    return any(haystack[index : index + width] == needle for index in range(len(haystack) - width + 1))


def _small_count_bucket(value: int) -> str:
    return str(value) if value <= 4 else "5_plus"


def _document_count_bucket(value: int) -> str:
    if value == 0:
        return "0"
    if value == 1:
        return "1"
    if value <= 5:
        return "2_to_5"
    if value <= 20:
        return "6_to_20"
    if value <= 100:
        return "21_to_100"
    return "101_plus"


def _increment_bucket(histogram: dict[str, int], bucket: str) -> None:
    histogram[bucket] = histogram.get(bucket, 0) + 1


def _histograms_sum(result: TitleSignalCorpusResult) -> bool:
    return all(
        sum(histogram.values()) == result.claim_count
        for histogram in (
            result.matching_document_count_histogram_at_two_terms,
            result.maximum_shared_term_count_histogram,
            result.documents_tied_at_positive_maximum_histogram,
        )
    )


def _require_sha256(value: str, label: str) -> None:
    if not re.fullmatch(r"[A-Fa-f0-9]{64}", value):
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest")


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
