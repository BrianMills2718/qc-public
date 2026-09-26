from __future__ import annotations

from copy import deepcopy
from hashlib import sha256
import json

import pytest

from qc_clean.core.theory_entman_seam import (
    DEFINITION_CLAIM_ID,
    FUNCTIONS_CLAIM_ID,
    FUNCTION_IDS,
    PINNED_FIXTURE_PATH,
    PINNED_OPERATIONALIZATION_SHA256,
    PINNED_PRODUCER_COMMIT,
    PINNED_SOURCE_ARTIFACT_SHA256,
    PINNED_THEORY_FORGE_REVISION,
    PINNED_THEORY_SCHEMA_SHA256,
    EntmanArtifactInspection,
    EntmanSourceBinding,
    EntmanSourceLocator,
    adapt_entman_operationalization_bytes,
    load_pinned_entman_seam,
    resolve_entman_passage,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    RelationComponent,
)


def _inspection(artifact_bytes: bytes) -> EntmanArtifactInspection:
    return EntmanArtifactInspection(
        inspected_repository_revision=PINNED_THEORY_FORGE_REVISION,
        operationalization_artifact_sha256=sha256(artifact_bytes).hexdigest(),
        embedded_producer_commit=PINNED_PRODUCER_COMMIT,
        embedded_theory_schema_sha256=PINNED_THEORY_SCHEMA_SHA256,
        source_artifact_sha256=PINNED_SOURCE_ARTIFACT_SHA256,
    )


def _adapt_payload(payload: dict) -> object:
    artifact_bytes = (json.dumps(payload, separators=(",", ":")) + "\n").encode()
    return adapt_entman_operationalization_bytes(
        artifact_bytes,
        inspection=_inspection(artifact_bytes),
    )


def _payload() -> dict:
    return json.loads(PINNED_FIXTURE_PATH.read_text(encoding="utf-8"))


def test_pinned_entman_seam_keeps_all_provenance_identities_separate() -> None:
    seam = load_pinned_entman_seam()
    inspection = seam.source_binding.inspection

    assert inspection.inspected_repository_revision == PINNED_THEORY_FORGE_REVISION
    assert inspection.operationalization_artifact_sha256 == PINNED_OPERATIONALIZATION_SHA256
    assert inspection.embedded_producer_commit == PINNED_PRODUCER_COMMIT
    assert inspection.embedded_theory_schema_sha256 == PINNED_THEORY_SCHEMA_SHA256
    assert inspection.source_artifact_sha256 == PINNED_SOURCE_ARTIFACT_SHA256
    assert [item.theory_claim_id for item in seam.source_binding.bindings] == [
        DEFINITION_CLAIM_ID,
        FUNCTIONS_CLAIM_ID,
    ]


def test_entman_definition_is_constitutive_not_causal() -> None:
    proposition = load_pinned_entman_seam().theory_version.propositions[0]
    root = next(
        component
        for component in proposition.components
        if component.id == proposition.root_component_ref
    )

    assert isinstance(root, RelationComponent)
    assert root.relation_family.qualified_name == "core:constitutive"
    assert root.predicate.qualified_name == "entman:selects_and_makes_salient"
    assert [link.role.term for link in root.participants] == [
        "defined_concept",
        "selected_material",
        "manifestation_location",
    ]
    assert "causal" not in root.relation_family.term


def test_four_functions_are_possibilities_without_an_invented_minimum() -> None:
    proposition = load_pinned_entman_seam().theory_version.propositions[1]
    root = next(
        component
        for component in proposition.components
        if component.id == proposition.root_component_ref
    )

    assert isinstance(root, CollectionComponent)
    assert root.semantic_force.qualified_name == "core:possibility_set"
    assert root.minimum_satisfied is None
    assert [
        next(
            component.referent_ref
            for component in proposition.components
            if component.id == member.component_ref
        )
        for member in root.members
    ] == list(FUNCTION_IDS)
    assert "all four jointly required" in proposition.authoritative_statement
    assert "performs none" not in proposition.authoritative_statement


def test_participants_and_possible_functions_are_not_scope_conditions() -> None:
    propositions = load_pinned_entman_seam().theory_version.propositions

    assert [proposition.scope_refs for proposition in propositions] == [[], []]


def test_passages_default_unavailable_and_neutral_payload_has_no_source_windows() -> None:
    seam = load_pinned_entman_seam()

    assert [passage.status for passage in seam.passages] == [
        "passage_unavailable",
        "passage_unavailable",
    ]
    assert all(passage.passage is None for passage in seam.passages)
    neutral_json = seam.theory_version.model_dump_json()
    assert "normalized_char_start" not in neutral_json
    assert "source_artifact_sha256" not in neutral_json
    assert DEFINITION_CLAIM_ID in neutral_json
    assert FUNCTIONS_CLAIM_ID in neutral_json


def test_reified_graph_exposes_propositions_components_and_semantic_roles() -> None:
    graph = load_pinned_entman_seam().graph

    assert {node.node_type for node in graph.nodes} == {
        "theory_version",
        "proposition",
        "component",
        "concept",
    }
    assert sum(edge.edge_type == "administrative_membership" for edge in graph.edges) == 2
    semantic_labels = {
        edge.label for edge in graph.edges if edge.edge_type == "semantic_role"
    }
    assert "entman:defined_concept" in semantic_labels
    assert "core:possible_member" in semantic_labels


def test_import_rejects_missing_required_binding() -> None:
    payload = _payload()
    payload["theory_bindings"] = [
        binding
        for binding in payload["theory_bindings"]
        if binding["theory_claim_id"] != FUNCTIONS_CLAIM_ID
    ]

    with pytest.raises(ValueError, match="missing required source bindings"):
        _adapt_payload(payload)


def test_import_rejects_duplicate_theory_claim_id_before_indexing() -> None:
    payload = _payload()
    duplicate = deepcopy(payload["theory_bindings"][0])
    duplicate["interpretation"] = "A duplicate that must not replace the first row."
    payload["theory_bindings"].append(duplicate)

    with pytest.raises(ValueError, match="duplicate theory_claim_id values"):
        _adapt_payload(payload)


def test_import_rejects_duplicate_framing_function_id_before_indexing() -> None:
    payload = _payload()
    duplicate = deepcopy(payload["framing_functions"][0])
    duplicate["label"] = "A duplicate that must not replace the first row"
    payload["framing_functions"].append(duplicate)

    with pytest.raises(ValueError, match="duplicate framing-function IDs"):
        _adapt_payload(payload)


def test_import_rejects_altered_source_hash() -> None:
    payload = _payload()
    payload["theory_bindings"][0]["source_artifact_sha256"] = "0" * 64

    with pytest.raises(ValueError, match="altered source hash"):
        _adapt_payload(payload)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("normalized_char_end", 2294),
        ("normalized_page_sha256", "0" * 64),
        ("extracted_text_sha256", "0" * 64),
    ],
)
def test_import_rejects_altered_window_or_hash(field: str, value: object) -> None:
    payload = _payload()
    binding = next(
        item
        for item in payload["theory_bindings"]
        if item["theory_claim_id"] == FUNCTIONS_CLAIM_ID
    )
    binding[field] = value

    with pytest.raises(ValueError, match=f"altered {field}"):
        _adapt_payload(payload)


def test_one_claim_cannot_satisfy_both_semantic_requirements() -> None:
    payload = _payload()
    definition = next(
        item
        for item in payload["theory_bindings"]
        if item["theory_claim_id"] == DEFINITION_CLAIM_ID
    )
    counterfeit = deepcopy(definition)
    counterfeit["theory_claim_id"] = FUNCTIONS_CLAIM_ID
    counterfeit["claim_type"] = "framing_functions"
    payload["theory_bindings"] = [definition, counterfeit]

    with pytest.raises(ValueError, match="altered normalized_char_start"):
        _adapt_payload(payload)


def test_passage_resolver_requires_separately_supplied_exact_bytes() -> None:
    source_bytes = b"synthetic-source-artifact"
    normalized_page = "prefix exact bounded passage suffix"
    start = normalized_page.index("exact")
    end = normalized_page.index(" suffix")
    passage = normalized_page[start:end]
    binding = EntmanSourceBinding(
        theory_claim_id=DEFINITION_CLAIM_ID,
        claim_type="framing_definition",
        interpretation="Synthetic resolver contract test.",
        locator=EntmanSourceLocator(
            source_artifact_version_id="synthetic-source",
            source_artifact_sha256=sha256(source_bytes).hexdigest(),
            pdf_page=1,
            printed_page=1,
            normalized_page_sha256=sha256(normalized_page.encode()).hexdigest(),
            normalized_char_start=start,
            normalized_char_end=end,
            extracted_text_sha256=sha256(passage.encode()).hexdigest(),
        ),
        allowed_use=["Resolver contract test."],
        excluded_inference=["No substantive inference."],
    )

    resolved = resolve_entman_passage(
        binding,
        source_artifact_bytes=source_bytes,
        normalized_page_text=normalized_page,
    )

    assert resolved.status == "available"
    assert resolved.passage == passage
    with pytest.raises(ValueError, match="source hash"):
        resolve_entman_passage(
            binding,
            source_artifact_bytes=b"altered",
            normalized_page_text=normalized_page,
        )
