from __future__ import annotations

from pathlib import Path

from scripts.run_theory_core_schema_canary import preflight, response_schema


def test_core_schema_preflight_passes() -> None:
    repo_root = Path(__file__).resolve().parents[1]
    result = preflight(repo_root)
    assert result["passed"]
    assert result["prior_noncanonical_output_rejected"]
    assert result["prior_rejection_mentions_core_terms"]


def test_response_schema_has_no_generic_relation_escape_hatch() -> None:
    definitions = response_schema()["$defs"]
    relation = definitions["CoreExtractedRelation"]
    participant = definitions["CoreExtractedRelationParticipant"]

    assert "core_inhibits" not in relation["properties"]["predicate"]["enum"]
    assert "inhibits" in relation["properties"]["predicate"]["enum"]
    assert "core_influence" not in participant["properties"]["role"]["enum"]
    assert "influence" in participant["properties"]["role"]["enum"]
    assert "ExtractedRelation" not in definitions
    assert "CoreExtractedUnorderedCollectionMember" in definitions
    assert "CoreExtractedOrderedCollectionMember" in definitions
