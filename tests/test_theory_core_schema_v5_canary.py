from __future__ import annotations

from pathlib import Path

from scripts.run_theory_core_schema_v5_canary import preflight, response_schema


def test_v5_preflight_passes() -> None:
    result = preflight(Path(__file__).resolve().parents[1])
    assert result["passed"]
    assert result["inconsistent_unordered_collection_rejected"]
    assert result["ordering_failure_is_targeted"]
    assert result["schema_disambiguates_ordering"]
    assert result["prior_v4_failure_bound"]


def test_v5_response_schema_has_disjoint_ordering_states() -> None:
    definitions = response_schema()["$defs"]
    unordered = definitions["CoreExtractedUnorderedCollectionMember"]["properties"]
    ordered = definitions["CoreExtractedOrderedCollectionMember"]["properties"]

    assert unordered["order"]["const"] is None
    assert ordered["order"]["minimum"] == 1
    assert (
        definitions["CoreExtractedUnorderedCollection"]["properties"]["ordered"][
            "const"
        ]
        is False
    )
    assert (
        definitions["CoreExtractedOrderedCollection"]["properties"]["ordered"]["const"]
        is True
    )
