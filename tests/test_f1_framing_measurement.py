"""Contract and corruption tests for the F1 framing measurement seam."""

from __future__ import annotations

from copy import deepcopy

import pytest
from pydantic import BaseModel, ConfigDict, ValidationError

from qc_clean.core.f1_framing import (
    F1_FUNCTIONS,
    F1_RESOURCES,
    F1FramingObservationBundle,
    window_denominator_sha256,
)


def _valid_payload() -> dict[str, object]:
    """Build one complete synthetic 4×4 reviewed measurement bundle."""

    windows = []
    coverage = []
    observations = []
    for resource_id in F1_RESOURCES:
        window_id = f"{resource_id}-window-1"
        windows.append(
            {
                "window_id": window_id,
                "resource_id": resource_id,
                "source_artifact_version_id": f"art-{resource_id}-v1",
                "source_artifact_sha256": "a" * 64,
                "source_view_version_id": f"view-{resource_id}-v1",
                "source_view_sha256": "b" * 64,
                "extracted_text_sha256": "c" * 64,
                "review_status": "verified_derived_text",
            }
        )
        coverage_id = f"coverage-{resource_id}"
        coverage.append(
            {
                "coverage_id": coverage_id,
                "resource_id": resource_id,
                "examined_window_ids": [window_id],
                "denominator_count": 1,
                "denominator_sha256": window_denominator_sha256([window_id]),
                "search_strategy": "exhaustive_window_review",
                "reviewed": True,
            }
        )
        for index, function_id in enumerate(F1_FUNCTIONS):
            status = "present" if index == 0 else "absent"
            candidate_id = f"candidate-{resource_id}-{function_id}"
            observations.append(
                {
                    "observation_id": f"obs-{resource_id}-{function_id}",
                    "resource_id": resource_id,
                    "function_id": function_id,
                    "status": status,
                    "evidence_window_ids": [window_id] if status == "present" else [],
                    "coverage_id": coverage_id,
                    "rationale": f"Reviewed {function_id} coding.",
                    "alternative_readings": [],
                    "uncertainty_notes": [],
                    "candidate_id": candidate_id,
                    "review": {
                        "decision": "accepted",
                        "reviewer_id": "agent:reviewer",
                        "reviewed_at": "2026-07-15T00:00:00Z",
                        "rationale": "Checked against the exact source window.",
                    },
                }
            )
    return {
        "schema_version": 1,
        "bundle_id": "qc-f1-framing-observations-v1",
        "run": {
            "run_id": "qc-f1-framing-run-v1",
            "packet_id": "css-s0-iran-election-2024-framing-v3-frozen-1",
            "packet_sha256": "1" * 64,
            "study_id": "css-iran-election-2024-framing",
            "study_specification_sha256": "2" * 64,
            "theory_artifact_id": "tf-op-framing-theory-entman-1993-f1-v1",
            "theory_artifact_sha256": "3" * 64,
            "prompt_sha256": "4" * 64,
            "requested_model": "gpt-5-mini",
            "execution_models": ["openrouter/openai/gpt-5-mini"],
            "configuration_id": "f1-framing-config-v1",
            "code_commit": "5" * 40,
            "trace_id": "qualitative_coding/f1-framing/run-v1",
            "max_budget_usd": 2.0,
            "cash_cost_usd": 0.1,
            "input_tokens": 100,
            "output_tokens": 50,
            "started_at": "2026-07-15T00:00:00Z",
            "completed_at": "2026-07-15T00:01:00Z",
        },
        "window_registry": windows,
        "coverage_records": coverage,
        "candidate_records": [
            {
                "candidate_id": row["candidate_id"],
                "resource_id": row["resource_id"],
                "function_id": row["function_id"],
                "proposed_status": row["status"],
                "proposed_window_ids": row["evidence_window_ids"],
                "rationale": row["rationale"],
                "alternative_readings": row["alternative_readings"],
                "uncertainty_notes": row["uncertainty_notes"],
                "disposition": "accepted",
            }
            for row in observations
        ],
        "observations": observations,
        "excluded_claims": [
            "agency effects",
            "audience effects",
            "communicator intent",
            "truth of allegations",
            "prevalence",
        ],
        "raw_source_content_included": False,
        "scientific_review_status": "not_performed",
    }


def test_complete_four_by_four_bundle_validates() -> None:
    """Exactly one reviewed observation must exist for every F1 matrix cell."""

    bundle = F1FramingObservationBundle.model_validate(_valid_payload())

    assert len(bundle.observations) == 16
    assert {(o.resource_id, o.function_id) for o in bundle.observations} == {
        (resource_id, function_id)
        for resource_id in F1_RESOURCES
        for function_id in F1_FUNCTIONS
    }


def test_missing_cell_does_not_become_absence() -> None:
    """Omitting a model output must invalidate the run, not create an absent cell."""

    payload = _valid_payload()
    observations = payload["observations"]
    assert isinstance(observations, list)
    observations.pop()

    with pytest.raises(ValidationError):
        F1FramingObservationBundle.model_validate(payload)


def test_present_and_ambiguous_require_exact_windows() -> None:
    """Positive or ambiguous coding cannot survive without evidence bindings."""

    for status in ("present", "ambiguous"):
        payload = _valid_payload()
        observations = payload["observations"]
        assert isinstance(observations, list)
        row = observations[0]
        assert isinstance(row, dict)
        row["status"] = status
        row["evidence_window_ids"] = []

        with pytest.raises(ValidationError):
            F1FramingObservationBundle.model_validate(payload)


def test_absence_requires_reviewed_exhaustive_denominator() -> None:
    """Absence is licensed by reviewed coverage, never by an empty model response."""

    payload = _valid_payload()
    coverage = payload["coverage_records"]
    assert isinstance(coverage, list)
    first = coverage[0]
    assert isinstance(first, dict)
    first["reviewed"] = False

    with pytest.raises(ValidationError):
        F1FramingObservationBundle.model_validate(payload)

    payload = _valid_payload()
    coverage = payload["coverage_records"]
    assert isinstance(coverage, list)
    first = coverage[0]
    assert isinstance(first, dict)
    first["search_strategy"] = "custody_constraint_review"

    with pytest.raises(ValidationError):
        F1FramingObservationBundle.model_validate(payload)


def test_wrong_frozen_packet_or_theory_artifact_rejects() -> None:
    """The scientific fixture cannot drift to another packet or instrument."""

    for field, value in (
        ("packet_id", "another-packet"),
        ("theory_artifact_id", "another-theory"),
    ):
        payload = _valid_payload()
        run = payload["run"]
        assert isinstance(run, dict)
        run[field] = value
        with pytest.raises(ValidationError):
            F1FramingObservationBundle.model_validate(payload)


def test_cross_document_or_unknown_window_binding_rejects() -> None:
    """Evidence must resolve to a declared window owned by the same instrument."""

    payload = _valid_payload()
    observations = payload["observations"]
    assert isinstance(observations, list)
    first = observations[0]
    assert isinstance(first, dict)
    first["evidence_window_ids"] = ["unknown-window"]

    with pytest.raises(ValidationError):
        F1FramingObservationBundle.model_validate(payload)


def test_bundle_rejects_raw_content_or_scientific_approval() -> None:
    """QC exports observations, not protected bytes or a scientific verdict."""

    for field, value in (
        ("raw_source_content_included", True),
        ("scientific_review_status", "approved"),
    ):
        payload = _valid_payload()
        payload[field] = value
        with pytest.raises(ValidationError):
            F1FramingObservationBundle.model_validate(payload)


def test_permissive_downstream_consumer_needs_no_qc_types() -> None:
    """A consumer can parse the stable seam without importing QC implementation classes."""

    class ConsumerBundle(BaseModel):
        model_config = ConfigDict(extra="ignore")

        schema_version: int
        bundle_id: str
        observations: list[dict[str, object]]

    producer = F1FramingObservationBundle.model_validate(_valid_payload())
    consumer = ConsumerBundle.model_validate_json(producer.model_dump_json())

    assert consumer.schema_version == 1
    assert len(consumer.observations) == 16


def test_widened_causal_claims_are_forbidden() -> None:
    """The bundle must retain every frozen study exclusion."""

    payload = _valid_payload()
    excluded = deepcopy(payload["excluded_claims"])
    assert isinstance(excluded, list)
    excluded.remove("agency effects")
    payload["excluded_claims"] = excluded

    with pytest.raises(ValidationError):
        F1FramingObservationBundle.model_validate(payload)
