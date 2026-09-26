"""Gold-free aggregate diagnostics for D7 document-cap allocation."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Literal

from pydantic import BaseModel, Field

from qc_clean.core.d7_baseline_package import validate_d7_baseline_package_payload
from qc_clean.core.d7_gold import d7_gold_anchor_key
from qc_clean.core.d7_retrieval import D7RetrievalBaselinePackage


_SHA256_RE = re.compile(r"^[A-Fa-f0-9]{64}$")
_PACKAGE_TYPE = "qualitative_coding.d7_allocation_diagnostic"
_CAPS = (1, 2, 3, 4, 5)
_EXPECTED_TARGETS = 64
_EXPECTED_CANDIDATES_PER_TARGET = 50
_OUTPUT_CANDIDATES_PER_TARGET = 5


class D7AllocationRunMetadata(BaseModel):
    """Non-sensitive configuration copied from the deep retrieval package."""

    baseline_name: str
    retrieval_mode: str
    target_claim_count: int
    candidates_per_claim: int
    candidate_count: int
    output_candidates_per_claim: int
    evaluated_document_caps: list[int]
    bm25_k1: float
    bm25_b: float
    contrary_cue_weight: float
    expanded_term_weight: float
    max_budget: float


class D7AllocationCapResult(BaseModel):
    """Aggregate structural outcomes for one per-document cap."""

    document_cap: int
    claim_count: int
    claims_filled_to_five: int
    selected_candidate_count: int
    selected_count_histogram: dict[str, int]
    distinct_document_count_histogram: dict[str, int]
    original_top_five_retained_histogram: dict[str, int]
    deepest_input_rank_for_filled_claims_histogram: dict[str, int]


class D7AllocationDiagnosticReport(BaseModel):
    """Strict aggregate-only report with no gold or per-claim output."""

    schema_version: Literal[1] = 1
    package_type: Literal[
        "qualitative_coding.d7_allocation_diagnostic"
    ] = _PACKAGE_TYPE
    status: Literal["diagnosed"] = "diagnosed"
    input_sha256: dict[str, str]
    run: D7AllocationRunMetadata
    cap_results: list[D7AllocationCapResult]
    checks: dict[str, bool]
    caution: str = Field(description="Claim-discipline boundary for consumers")


def diagnose_d7_allocation(
    prediction_payload: Any,
    *,
    prediction_file_sha256: str,
) -> dict[str, Any]:
    """Simulate document caps from a frozen deep lexical ranking without gold."""
    _require_sha256(prediction_file_sha256, "prediction_file_sha256")
    package = validate_d7_baseline_package_payload(prediction_payload)
    if not isinstance(package, D7RetrievalBaselinePackage):
        raise ValueError("D7 allocation diagnostic requires a retrieval prediction package")
    metadata = package.retrieval_run
    if metadata.retrieval_mode != "lexical_bm25":
        raise ValueError("D7 allocation diagnostic requires retrieval_mode=lexical_bm25")
    if metadata.target_claim_count != _EXPECTED_TARGETS:
        raise ValueError(
            "D7 allocation diagnostic requires target_claim_count="
            f"{_EXPECTED_TARGETS}"
        )
    if metadata.max_targets != _EXPECTED_TARGETS:
        raise ValueError(
            f"D7 allocation diagnostic requires max_targets={_EXPECTED_TARGETS}"
        )
    if metadata.candidates_per_claim != _EXPECTED_CANDIDATES_PER_TARGET:
        raise ValueError(
            "D7 allocation diagnostic requires candidates_per_claim="
            f"{_EXPECTED_CANDIDATES_PER_TARGET}"
        )
    expected_candidate_count = _EXPECTED_TARGETS * _EXPECTED_CANDIDATES_PER_TARGET
    if metadata.candidate_count != expected_candidate_count:
        raise ValueError(
            f"D7 allocation diagnostic requires candidate_count={expected_candidate_count}"
        )
    if metadata.max_budget != 0.0:
        raise ValueError("D7 allocation diagnostic requires max_budget=0")
    if metadata.embedding_model is not None or metadata.embedding_dimensions is not None:
        raise ValueError("D7 allocation diagnostic prohibits embedding configuration")
    if len(package.disconfirmation_baselines) != 1:
        raise ValueError("D7 allocation diagnostic requires exactly one baseline")

    baseline = package.disconfirmation_baselines[0]
    predictions = list(baseline.contrary_evidence)
    if len(predictions) != expected_candidate_count:
        raise ValueError(
            "D7 allocation diagnostic candidate_count mismatch between metadata and baseline"
        )
    keys = [d7_gold_anchor_key(anchor) for anchor in predictions]
    if len(set(keys)) != len(keys):
        raise ValueError("D7 allocation diagnostic rejects duplicate candidate anchors")

    blocks = _contiguous_claim_blocks(predictions)
    if len(blocks) != _EXPECTED_TARGETS:
        raise ValueError(
            f"D7 allocation diagnostic requires {_EXPECTED_TARGETS} contiguous claim blocks"
        )
    block_sizes = [len(rows) for rows in blocks]
    if any(size != _EXPECTED_CANDIDATES_PER_TARGET for size in block_sizes):
        raise ValueError(
            "D7 allocation diagnostic requires exactly 50 candidates in every claim block"
        )

    cap_results = [_simulate_cap(blocks, cap=cap) for cap in _CAPS]
    checks = {
        "validated_retrieval_package": True,
        "unchanged_lexical_mode": True,
        "zero_budget_no_embedding": True,
        "exact_64_by_50_pool": True,
        "contiguous_complete_claim_blocks": True,
        "unique_candidate_anchors": True,
        "all_histograms_sum_to_denominators": all(
            _cap_histograms_sum(result) for result in cap_results
        ),
        "aggregate_only_no_unit_rows": True,
        "gold_input_absent": True,
    }
    report = D7AllocationDiagnosticReport(
        input_sha256={
            "prediction_file": prediction_file_sha256.lower(),
            "corpus": metadata.corpus_sha256.lower(),
            "project_state": metadata.project_state_sha256.lower(),
        },
        run=D7AllocationRunMetadata(
            baseline_name=baseline.name,
            retrieval_mode=metadata.retrieval_mode,
            target_claim_count=metadata.target_claim_count,
            candidates_per_claim=metadata.candidates_per_claim,
            candidate_count=metadata.candidate_count,
            output_candidates_per_claim=_OUTPUT_CANDIDATES_PER_TARGET,
            evaluated_document_caps=list(_CAPS),
            bm25_k1=metadata.bm25_k1,
            bm25_b=metadata.bm25_b,
            contrary_cue_weight=metadata.contrary_cue_weight,
            expanded_term_weight=metadata.expanded_term_weight,
            max_budget=metadata.max_budget,
        ),
        cap_results=cap_results,
        checks=checks,
        caution=(
            "Gold-free structural allocation diagnostic only. It reports no correctness, "
            "held-out, interview-domain, expert-parity, methodological-validity, "
            "superiority, or SOTA evidence."
        ),
    )
    return report.model_dump(mode="json")


def _contiguous_claim_blocks(predictions: list[Any]) -> list[list[Any]]:
    blocks: list[list[Any]] = []
    seen: set[str] = set()
    current_target: str | None = None
    for prediction in predictions:
        target_id = prediction.target_claim_id
        if target_id != current_target:
            if target_id in seen:
                raise ValueError(
                    "D7 allocation diagnostic requires each target claim in one contiguous block"
                )
            seen.add(target_id)
            blocks.append([])
            current_target = target_id
        blocks[-1].append(prediction)
    return blocks


def _simulate_cap(blocks: list[list[Any]], *, cap: int) -> D7AllocationCapResult:
    selected_counts: Counter[int] = Counter()
    distinct_document_counts: Counter[int] = Counter()
    original_retained_counts: Counter[int] = Counter()
    deepest_ranks: Counter[int] = Counter()
    selected_total = 0
    filled = 0
    for rows in blocks:
        per_document: Counter[str] = Counter()
        selected: list[tuple[int, Any]] = []
        for rank, row in enumerate(rows, start=1):
            if per_document[row.doc_id] >= cap:
                continue
            per_document[row.doc_id] += 1
            selected.append((rank, row))
            if len(selected) == _OUTPUT_CANDIDATES_PER_TARGET:
                break
        selected_count = len(selected)
        selected_total += selected_count
        selected_counts[selected_count] += 1
        distinct_document_counts[len({row.doc_id for _, row in selected})] += 1
        original_retained_counts[sum(rank <= 5 for rank, _ in selected)] += 1
        if selected_count == _OUTPUT_CANDIDATES_PER_TARGET:
            filled += 1
            deepest_ranks[selected[-1][0]] += 1
    return D7AllocationCapResult(
        document_cap=cap,
        claim_count=len(blocks),
        claims_filled_to_five=filled,
        selected_candidate_count=selected_total,
        selected_count_histogram=_histogram(selected_counts),
        distinct_document_count_histogram=_histogram(distinct_document_counts),
        original_top_five_retained_histogram=_histogram(original_retained_counts),
        deepest_input_rank_for_filled_claims_histogram=_histogram(deepest_ranks),
    )


def _histogram(counter: Counter[int]) -> dict[str, int]:
    return {str(key): counter[key] for key in sorted(counter)}


def _cap_histograms_sum(result: D7AllocationCapResult) -> bool:
    return (
        sum(result.selected_count_histogram.values()) == result.claim_count
        and sum(result.distinct_document_count_histogram.values()) == result.claim_count
        and sum(result.original_top_five_retained_histogram.values()) == result.claim_count
        and sum(result.deepest_input_rank_for_filled_claims_histogram.values())
        == result.claims_filled_to_five
    )


def _require_sha256(value: str, label: str) -> None:
    if not _SHA256_RE.fullmatch(value):
        raise ValueError(f"{label} must be a 64-character SHA-256 hex digest")
