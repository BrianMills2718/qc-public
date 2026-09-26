"""Aggregate-only localization of D7 retrieval errors."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any, Literal

from pydantic import BaseModel, Field

from qc_clean.core.d7_baseline_package import validate_d7_baseline_package_payload
from qc_clean.core.d7_gold import d7_gold_anchor_key, validate_d7_gold_set_payload
from qc_clean.core.d7_retrieval import D7RetrievalBaselinePackage


_SHA256_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
_PACKAGE_TYPE = "qualitative_coding.d7_retrieval_error_localization"


class D7LocalizationCountRate(BaseModel):
    """One aggregate stratum count and denominator-relative rate."""

    count: int
    rate: float


class D7LocalizationStrata(BaseModel):
    """Frozen exact/document-only/no-document partition."""

    exact_anchor_hit: D7LocalizationCountRate
    gold_document_only: D7LocalizationCountRate
    no_gold_document: D7LocalizationCountRate


class D7LocalizationDenominators(BaseModel):
    """Declared aggregate universes for one localization report."""

    target_claim_count: int
    gold_claim_document_pair_count: int
    gold_anchor_count: int
    prediction_count: int


class D7LocalizationRunMetadata(BaseModel):
    """Non-sensitive retrieval configuration carried from the prediction package."""

    baseline_name: str
    retrieval_mode: str
    max_targets: int
    target_claim_count: int
    candidates_per_claim: int
    candidate_count: int
    bm25_k1: float
    bm25_b: float
    contrary_cue_weight: float
    expanded_term_weight: float
    embedding_model: str | None
    embedding_dimensions: int | None
    max_budget: float


class D7LocalizationRankDiagnostics(BaseModel):
    """Aggregate rank histograms without claim or anchor identifiers."""

    exact_anchor_predictions_by_rank: dict[str, int]
    first_exact_anchor_hit_claims_by_rank: dict[str, int]
    first_gold_document_hit_claims_by_rank: dict[str, int]


class D7RetrievalErrorLocalizationReport(BaseModel):
    """Strict aggregate-only D7 error-localization report."""

    schema_version: Literal[1] = 1
    package_type: Literal[
        "qualitative_coding.d7_retrieval_error_localization"
    ] = _PACKAGE_TYPE
    status: Literal["localized"] = "localized"
    input_sha256: dict[str, str]
    run: D7LocalizationRunMetadata
    denominators: D7LocalizationDenominators
    claim_strata: D7LocalizationStrata
    gold_claim_document_pair_strata: D7LocalizationStrata
    gold_anchor_strata: D7LocalizationStrata
    prediction_strata: D7LocalizationStrata
    rank_diagnostics: D7LocalizationRankDiagnostics
    checks: dict[str, bool]
    caution: str = Field(description="Claim-discipline boundary for consumers")


def localize_d7_retrieval_errors(
    gold_payload: Any,
    prediction_payload: Any,
    *,
    gold_file_sha256: str,
    prediction_file_sha256: str,
    baseline_name: str | None = None,
) -> dict[str, Any]:
    """Return strict aggregate error strata for one D7 retrieval baseline."""
    _require_sha256(gold_file_sha256, "gold_file_sha256")
    _require_sha256(prediction_file_sha256, "prediction_file_sha256")
    gold = validate_d7_gold_set_payload(gold_payload)
    package = validate_d7_baseline_package_payload(prediction_payload)
    if not isinstance(package, D7RetrievalBaselinePackage):
        raise ValueError("D7 error localization currently requires a retrieval prediction package")
    metadata = package.retrieval_run
    if metadata.corpus_sha256 != gold.corpus_sha256:
        raise ValueError("D7 localization corpus_sha256 mismatch between gold and predictions")
    if metadata.project_state_sha256 != gold.project_state_sha256:
        raise ValueError(
            "D7 localization project_state_sha256 mismatch between gold and predictions"
        )

    baseline = _select_baseline(package, baseline_name)
    gold_anchors = list(gold.contrary_evidence)
    predictions = list(baseline.contrary_evidence)
    gold_keys = {d7_gold_anchor_key(anchor) for anchor in gold_anchors}
    prediction_keys = [d7_gold_anchor_key(anchor) for anchor in predictions]
    duplicate_prediction_keys = sorted(
        key for key, count in Counter(prediction_keys).items() if count > 1
    )
    if duplicate_prediction_keys:
        raise ValueError(
            "Duplicate D7 prediction exact key(s): " + ", ".join(duplicate_prediction_keys)
        )

    gold_target_ids = {anchor.target_claim_id for anchor in gold_anchors}
    prediction_target_ids = {anchor.target_claim_id for anchor in predictions}
    unknown_targets = sorted(prediction_target_ids - gold_target_ids)
    if unknown_targets:
        raise ValueError(
            "D7 localization predictions contain unknown target claim(s): "
            + ", ".join(unknown_targets)
        )
    if metadata.target_claim_count != len(gold_target_ids):
        raise ValueError(
            "D7 localization target_claim_count mismatch: "
            f"metadata={metadata.target_claim_count}, gold={len(gold_target_ids)}"
        )
    if metadata.candidate_count != len(predictions):
        raise ValueError(
            "D7 localization candidate_count mismatch: "
            f"metadata={metadata.candidate_count}, baseline={len(predictions)}"
        )

    predictions_by_claim: dict[str, list[Any]] = defaultdict(list)
    for prediction in predictions:
        predictions_by_claim[prediction.target_claim_id].append(prediction)
    over_limit = sorted(
        claim_id
        for claim_id, rows in predictions_by_claim.items()
        if len(rows) > metadata.candidates_per_claim
    )
    if over_limit:
        raise ValueError("D7 localization candidates_per_claim limit exceeded")

    gold_pairs = {(anchor.target_claim_id, anchor.doc_id) for anchor in gold_anchors}
    prediction_pairs = {
        (anchor.target_claim_id, anchor.doc_id) for anchor in predictions
    }
    exact_prediction_keys = set(prediction_keys) & gold_keys
    exact_pairs = {
        (anchor.target_claim_id, anchor.doc_id)
        for anchor in predictions
        if d7_gold_anchor_key(anchor) in gold_keys
    }

    claim_exact = {
        anchor.target_claim_id
        for anchor in predictions
        if d7_gold_anchor_key(anchor) in gold_keys
    }
    claim_gold_document = {
        anchor.target_claim_id
        for anchor in predictions
        if (anchor.target_claim_id, anchor.doc_id) in gold_pairs
    }
    claim_strata = _partition_counts(
        denominator=len(gold_target_ids),
        exact=len(claim_exact),
        document_only=len(claim_gold_document - claim_exact),
    )
    pair_strata = _partition_counts(
        denominator=len(gold_pairs),
        exact=len(gold_pairs & exact_pairs),
        document_only=len((gold_pairs & prediction_pairs) - exact_pairs),
    )

    exact_gold_anchor_count = len(gold_keys & set(prediction_keys))
    gold_anchor_document_only = sum(
        1
        for anchor in gold_anchors
        if d7_gold_anchor_key(anchor) not in exact_prediction_keys
        and (anchor.target_claim_id, anchor.doc_id) in prediction_pairs
    )
    gold_anchor_strata = _partition_counts(
        denominator=len(gold_anchors),
        exact=exact_gold_anchor_count,
        document_only=gold_anchor_document_only,
    )

    prediction_exact_count = len(exact_prediction_keys)
    prediction_document_only = sum(
        1
        for anchor in predictions
        if d7_gold_anchor_key(anchor) not in gold_keys
        and (anchor.target_claim_id, anchor.doc_id) in gold_pairs
    )
    prediction_strata = _partition_counts(
        denominator=len(predictions),
        exact=prediction_exact_count,
        document_only=prediction_document_only,
    )

    exact_by_rank: Counter[int] = Counter()
    first_exact_by_rank: Counter[int] = Counter()
    first_document_by_rank: Counter[int] = Counter()
    for target_id in sorted(gold_target_ids):
        rows = predictions_by_claim.get(target_id, [])
        exact_ranks: list[int] = []
        document_ranks: list[int] = []
        for rank, anchor in enumerate(rows, start=1):
            if d7_gold_anchor_key(anchor) in gold_keys:
                exact_by_rank[rank] += 1
                exact_ranks.append(rank)
            if (anchor.target_claim_id, anchor.doc_id) in gold_pairs:
                document_ranks.append(rank)
        if exact_ranks:
            first_exact_by_rank[min(exact_ranks)] += 1
        if document_ranks:
            first_document_by_rank[min(document_ranks)] += 1

    denominators = D7LocalizationDenominators(
        target_claim_count=len(gold_target_ids),
        gold_claim_document_pair_count=len(gold_pairs),
        gold_anchor_count=len(gold_anchors),
        prediction_count=len(predictions),
    )
    report = D7RetrievalErrorLocalizationReport(
        input_sha256={
            "gold_file": gold_file_sha256.lower(),
            "prediction_file": prediction_file_sha256.lower(),
            "corpus": gold.corpus_sha256.lower(),
            "project_state": (gold.project_state_sha256 or "").lower(),
        },
        run=D7LocalizationRunMetadata(
            baseline_name=baseline.name,
            retrieval_mode=metadata.retrieval_mode,
            max_targets=metadata.max_targets,
            target_claim_count=metadata.target_claim_count,
            candidates_per_claim=metadata.candidates_per_claim,
            candidate_count=metadata.candidate_count,
            bm25_k1=metadata.bm25_k1,
            bm25_b=metadata.bm25_b,
            contrary_cue_weight=metadata.contrary_cue_weight,
            expanded_term_weight=metadata.expanded_term_weight,
            embedding_model=metadata.embedding_model,
            embedding_dimensions=metadata.embedding_dimensions,
            max_budget=metadata.max_budget,
        ),
        denominators=denominators,
        claim_strata=claim_strata,
        gold_claim_document_pair_strata=pair_strata,
        gold_anchor_strata=gold_anchor_strata,
        prediction_strata=prediction_strata,
        rank_diagnostics=D7LocalizationRankDiagnostics(
            exact_anchor_predictions_by_rank=_rank_payload(exact_by_rank),
            first_exact_anchor_hit_claims_by_rank=_rank_payload(first_exact_by_rank),
            first_gold_document_hit_claims_by_rank=_rank_payload(first_document_by_rank),
        ),
        checks={
            "gold_prediction_corpus_hash_match": True,
            "gold_prediction_project_state_hash_match": True,
            "unique_prediction_exact_keys": True,
            "known_prediction_target_claims": True,
            "candidate_count_matches_metadata": True,
            "all_strata_sum_to_denominators": True,
            "aggregate_only_no_unit_rows": True,
        },
        caution=(
            "Aggregate error localization over a supplied D7 public-comparator baseline. "
            "It is not held-out, interview-domain, expert-parity, methodological-validity, "
            "superiority, or SOTA evidence."
        ),
    )
    return report.model_dump(mode="json")


def _select_baseline(
    package: D7RetrievalBaselinePackage,
    baseline_name: str | None,
):
    baselines = package.disconfirmation_baselines
    if baseline_name is None:
        if len(baselines) != 1:
            raise ValueError("D7 localization requires --baseline-name for multi-baseline packages")
        return baselines[0]
    matches = [baseline for baseline in baselines if baseline.name == baseline_name]
    if len(matches) != 1:
        raise ValueError(f"D7 localization baseline {baseline_name!r} was not found exactly once")
    return matches[0]


def _partition_counts(
    *,
    denominator: int,
    exact: int,
    document_only: int,
) -> D7LocalizationStrata:
    no_document = denominator - exact - document_only
    if min(denominator, exact, document_only, no_document) < 0:
        raise ValueError("D7 localization produced invalid aggregate stratum counts")
    return D7LocalizationStrata(
        exact_anchor_hit=_count_rate(exact, denominator),
        gold_document_only=_count_rate(document_only, denominator),
        no_gold_document=_count_rate(no_document, denominator),
    )


def _count_rate(count: int, denominator: int) -> D7LocalizationCountRate:
    return D7LocalizationCountRate(
        count=count,
        rate=count / denominator if denominator else 0.0,
    )


def _rank_payload(counts: Counter[int]) -> dict[str, int]:
    return {str(rank): counts[rank] for rank in sorted(counts)}


def _require_sha256(value: str, label: str) -> None:
    if not _SHA256_RE.fullmatch(value):
        raise ValueError(f"D7 localization {label} must be a 64-character SHA-256")
