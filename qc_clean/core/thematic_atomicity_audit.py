"""Zero-call evidence-granularity audit for exhaustive thematic coding.

The audit intentionally separates *coverage* (a decision exists for every
primary unit) from *atomicity* (an application anchor is narrow enough to be
meaningfully compared with independently authored evidence spans).  It makes
no code-label or validity claim.
"""

from __future__ import annotations

from typing import Any, Iterable

from qc_clean.core.open_science_end_to_end_comparison import compare_exact_regions
from qc_clean.core.open_science_interview_comparator import HumanAnalysisPackage
from qc_clean.schemas.domain import ProjectState


def audit_thematic_application_atomicity(
    system_state: ProjectState | dict[str, Any],
    human_package: HumanAnalysisPackage | dict[str, Any],
) -> dict[str, Any]:
    """Return aggregate and local-step-down atomicity diagnostics.

    Both inputs are validated by the existing exact-region comparator before
    metrics are derived.  The result is safe to summarize at aggregate level;
    ``step_down`` IDs remain for local diagnosis only.
    """
    state = ProjectState.model_validate(system_state)
    human = HumanAnalysisPackage.model_validate(human_package)
    exact = compare_exact_regions(state, human)
    segment_spans = {
        (segment.doc_id, segment.start_char, segment.end_char): segment.id
        for segment in state.segments
    }

    system_rows = [
        app for app in state.code_applications
        if app.start_char is not None and app.end_char is not None
    ]
    system_lengths = [app.end_char - app.start_char for app in system_rows]
    human_lengths = [app.end_char - app.start_char for app in human.applications]
    whole_segment_ids = [
        app.id for app in system_rows
        if (app.doc_id, app.start_char, app.end_char) in segment_spans
    ]
    human_whole_segment_ids = [
        app.id for app in human.applications
        if (app.doc_id, app.start_char, app.end_char) in segment_spans
    ]
    region = exact["character_union"]
    counts = exact["application_counts"]
    return {
        "schema_version": 1,
        "package_type": "qualitative_coding.thematic_application_atomicity_audit",
        "claim_boundary": {
            "code_label_validity": False,
            "human_agreement": False,
            "interpretation": "coverage-versus-anchor-granularity diagnostic only",
        },
        "system_application_lengths": _length_summary(system_lengths),
        "human_application_lengths": _length_summary(human_lengths),
        "whole_segment_anchor_rate": {
            "system_count": len(whole_segment_ids),
            "system_total": len(system_rows),
            "system_rate": _ratio(len(whole_segment_ids), len(system_rows)),
            "human_count": len(human_whole_segment_ids),
            "human_total": len(human.applications),
            "human_rate": _ratio(len(human_whole_segment_ids), len(human.applications)),
        },
        "overlap_shape": {
            "system_exact_boundary_any_human": counts["system_exact_boundary_any_human"],
            "system_overlapping_any_human": counts["system_overlapping_any_human"],
            "human_exact_boundary_any_system": counts["human_exact_boundary_any_system"],
            "human_overlapping_any_system": counts["human_overlapping_any_system"],
            "system_union_to_human_union_ratio": _ratio(
                region["system_chars"], region["human_chars"]
            ),
            "union_character_recall": region["recall"],
            "union_character_precision": region["precision"],
        },
        "step_down": {
            "system_whole_segment_application_ids": sorted(whole_segment_ids),
            "human_whole_segment_application_ids": sorted(human_whole_segment_ids),
            "system_exact_boundary_application_ids": exact["step_down"]["system_exact"],
            "system_partial_overlap_application_ids": exact["step_down"]["system_partial"],
        },
    }


def _length_summary(lengths: Iterable[int]) -> dict[str, int | float | None]:
    values = sorted(lengths)
    if not values:
        return {"count": 0, "total_chars": 0, "min": None, "p50": None, "p90": None, "max": None}
    return {
        "count": len(values),
        "total_chars": sum(values),
        "min": values[0],
        "p50": _percentile(values, 0.5),
        "p90": _percentile(values, 0.9),
        "max": values[-1],
    }


def _percentile(values: list[int], quantile: float) -> int:
    """Nearest-rank percentile, stable and dependency-free."""
    index = max(0, min(len(values) - 1, int((len(values) - 1) * quantile)))
    return values[index]


def _ratio(numerator: int, denominator: int) -> float | None:
    return numerator / denominator if denominator else None
