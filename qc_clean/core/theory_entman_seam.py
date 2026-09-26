"""Bounded Entman (1993) Theory Forge-to-QC representation seam.

This module consumes one pinned Theory Forge operationalization artifact.  It
does not define a generic Theory Forge import format, adopt the neutral theory
prototype, or move source custody into QC.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ComponentLink,
    Concept,
    Proposition,
    ReferenceComponent,
    RelationComponent,
    SemanticTerm,
    TheoryVersion,
)


PINNED_THEORY_FORGE_REVISION = "0fbb9df4a972b9e1e22e131733b36d59004ddff6"
PINNED_OPERATIONALIZATION_SHA256 = (
    "460e4d6de1dedc2cfa5cff7262244a7d7e6b3a046f3b90fe9a6e7d78f00af3d9"
)
PINNED_PRODUCER_COMMIT = "0ee68d589fedfa8a36f631a8fbef9911ab9f27f4"
PINNED_THEORY_SCHEMA_SHA256 = (
    "83365cdf727aea5a20cdd66a80ee710a375dea8e602ef910012fa1fa20fd38e4"
)
PINNED_SOURCE_ARTIFACT_SHA256 = (
    "d94a92c5dc4c4ddd75f06f5c2879706edb6d9811ae10c15244ab9348e1a87817"
)
PINNED_ARTIFACT_ID = "tf-op-framing-theory-entman-1993-f1-v1"
PINNED_FIXTURE_PATH = (
    Path(__file__).with_name("fixtures") / "entman_theory_operationalization_v1.json"
)

DEFINITION_CLAIM_ID = "entman-definition-selection-salience"
FUNCTIONS_CLAIM_ID = "entman-four-functions-and-optional-presence"
REQUIRED_CLAIM_IDS = (DEFINITION_CLAIM_ID, FUNCTIONS_CLAIM_ID)
FUNCTION_IDS = (
    "problem_definition",
    "causal_diagnosis",
    "moral_evaluation",
    "treatment_recommendation",
)

_EXPECTED_LOCATORS = {
    DEFINITION_CLAIM_ID: {
        "claim_type": "framing_definition",
        "pdf_page": 2,
        "printed_page": 52,
        "normalized_page_sha256": (
            "e1286c2df453ac9446cfe46bfbdb3648550c83494901fb5d2a79fe70c17441e8"
        ),
        "normalized_char_start": 929,
        "normalized_char_end": 1252,
        "extracted_text_sha256": (
            "bea274d41209c8732c7c1e522bed9760be090f33c5258edb717a87e44a8ccfed"
        ),
    },
    FUNCTIONS_CLAIM_ID: {
        "claim_type": "framing_functions",
        "pdf_page": 2,
        "printed_page": 52,
        "normalized_page_sha256": (
            "e1286c2df453ac9446cfe46bfbdb3648550c83494901fb5d2a79fe70c17441e8"
        ),
        "normalized_char_start": 1698,
        "normalized_char_end": 2295,
        "extracted_text_sha256": (
            "2332b161a14bc276aac11504c3528edf88dbe02ce0b6fe1cb135784afe58fefb"
        ),
    },
}


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EntmanArtifactInspection(_StrictModel):
    """Independent identities recorded when the producer artifact is inspected."""

    inspected_repository_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    operationalization_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    embedded_producer_commit: str = Field(pattern=r"^[0-9a-f]{40}$")
    embedded_theory_schema_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class EntmanSourceLocator(_StrictModel):
    source_artifact_version_id: str = Field(min_length=1)
    source_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    pdf_page: int = Field(ge=1)
    printed_page: int = Field(ge=1)
    normalized_page_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    normalized_char_start: int = Field(ge=0)
    normalized_char_end: int = Field(gt=0)
    extracted_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_window(self) -> "EntmanSourceLocator":
        if self.normalized_char_end <= self.normalized_char_start:
            raise ValueError("Normalized source window must have positive length")
        return self


class EntmanSourceBinding(_StrictModel):
    theory_claim_id: Literal[
        "entman-definition-selection-salience",
        "entman-four-functions-and-optional-presence",
    ]
    claim_type: Literal["framing_definition", "framing_functions"]
    interpretation: str = Field(min_length=1)
    locator: EntmanSourceLocator
    allowed_use: list[str] = Field(min_length=1)
    excluded_inference: list[str] = Field(min_length=1)


class EntmanSourceBindingEnvelope(_StrictModel):
    """Producer-owned source facts kept beside, never inside, neutral semantics."""

    schema_version: Literal["entman-source-binding/1"] = "entman-source-binding/1"
    producer_repository: Literal["theory-forge"] = "theory-forge"
    artifact_id: Literal["tf-op-framing-theory-entman-1993-f1-v1"]
    inspection: EntmanArtifactInspection
    bindings: list[EntmanSourceBinding] = Field(min_length=2, max_length=2)

    @model_validator(mode="after")
    def validate_required_bindings(self) -> "EntmanSourceBindingEnvelope":
        claim_ids = [binding.theory_claim_id for binding in self.bindings]
        if tuple(claim_ids) != REQUIRED_CLAIM_IDS:
            raise ValueError(
                "Entman seam requires the definition and optional-functions bindings "
                "in that order"
            )
        return self


class EntmanPassageRead(_StrictModel):
    theory_claim_id: str = Field(min_length=1)
    status: Literal["passage_unavailable", "available"]
    locator: EntmanSourceLocator
    passage: str | None = None

    @model_validator(mode="after")
    def validate_passage_state(self) -> "EntmanPassageRead":
        if (self.status == "available") != (self.passage is not None):
            raise ValueError("Available passage state and passage text must agree")
        return self


class EntmanGraphNode(_StrictModel):
    node_id: str = Field(min_length=1)
    node_type: Literal["theory_version", "proposition", "component", "concept"]
    label: str = Field(min_length=1)
    detail: str | None = None


class EntmanGraphEdge(_StrictModel):
    edge_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    target_id: str = Field(min_length=1)
    edge_type: Literal[
        "administrative_membership", "proposition_root", "semantic_role", "referent"
    ]
    label: str = Field(min_length=1)


class EntmanTheoryGraphRead(_StrictModel):
    nodes: list[EntmanGraphNode] = Field(min_length=1)
    edges: list[EntmanGraphEdge] = Field(min_length=1)


class EntmanSeamRead(_StrictModel):
    schema_version: Literal["entman-neutral-seam/1"] = "entman-neutral-seam/1"
    theory_version: TheoryVersion
    source_binding: EntmanSourceBindingEnvelope
    passages: list[EntmanPassageRead] = Field(min_length=2, max_length=2)
    graph: EntmanTheoryGraphRead


def _term(namespace: str, term: str) -> SemanticTerm:
    return SemanticTerm(namespace=namespace, term=term)


def _concept(concept_id: str, label: str, definition: str) -> Concept:
    return Concept(
        id=concept_id,
        label=label,
        definition=definition,
        kind=_term("core", "theoretical_construct"),
    )


def _reference(component_id: str, referent_ref: str, label: str) -> ReferenceComponent:
    return ReferenceComponent(
        id=component_id,
        referent_ref=referent_ref,
        referent_kind="concept",
        label=label,
    )


def _build_theory_version(functions: list[dict[str, Any]]) -> TheoryVersion:
    function_ids: list[str] = []
    for item in functions:
        function_id = item.get("function_id")
        if not isinstance(function_id, str) or not function_id:
            raise ValueError("Every framing function requires a non-empty function_id")
        function_ids.append(function_id)
    duplicate_function_ids = sorted(
        function_id
        for function_id in set(function_ids)
        if function_ids.count(function_id) > 1
    )
    if duplicate_function_ids:
        raise ValueError(
            f"Entman seam has duplicate framing-function IDs: {duplicate_function_ids}"
        )
    if tuple(function_ids) != FUNCTION_IDS:
        raise ValueError("Entman seam requires exactly the four ordered framing functions")
    function_by_id = dict(zip(function_ids, functions, strict=True))
    for function_id, item in function_by_id.items():
        if item.get("theory_claim_ids") != [FUNCTIONS_CLAIM_ID]:
            raise ValueError(f"Framing function {function_id!r} is not bound to its source claim")

    concepts = [
        _concept("framing", "Framing", "Selection and salience in a communicating text."),
        _concept(
            "perceived_reality_aspects",
            "Aspects of perceived reality",
            "Material from perceived reality selected for communication.",
        ),
        _concept(
            "communicating_text",
            "Communicating text",
            "The textual location in which selected aspects are made salient.",
        ),
    ]
    concepts.extend(
        _concept(
            function_id,
            str(function_by_id[function_id]["label"]),
            str(function_by_id[function_id]["description"]),
        )
        for function_id in FUNCTION_IDS
    )

    definition_components = [
        _reference("definition_frame", "framing", "framing"),
        _reference(
            "definition_material",
            "perceived_reality_aspects",
            "selected aspects of perceived reality",
        ),
        _reference("definition_text", "communicating_text", "communicating text"),
        RelationComponent(
            id="definition_selection_salience",
            predicate=_term("entman", "selects_and_makes_salient"),
            relation_family=_term("core", "constitutive"),
            participants=[
                ComponentLink(
                    role=_term("entman", "defined_concept"),
                    component_ref="definition_frame",
                ),
                ComponentLink(
                    role=_term("entman", "selected_material"),
                    component_ref="definition_material",
                ),
                ComponentLink(
                    role=_term("entman", "manifestation_location"),
                    component_ref="definition_text",
                ),
            ],
        ),
    ]
    definition = Proposition(
        id="entman_definition",
        authoritative_statement=(
            "Framing is defined through selecting aspects of perceived reality and "
            "making them salient in a communicating text."
        ),
        root_component_ref="definition_selection_salience",
        epistemic_status=_term("core", "published_theory_claim"),
        components=definition_components,
        scope_refs=[],
        provenance_refs=[f"theory-forge-binding:{DEFINITION_CLAIM_ID}"],
    )

    function_references = [
        _reference(f"function_{function_id}", function_id, str(function_by_id[function_id]["label"]))
        for function_id in FUNCTION_IDS
    ]
    possibilities = CollectionComponent(
        id="framing_function_possibilities",
        collection_kind=_term("entman", "framing_functions"),
        semantic_force=_term("core", "possibility_set"),
        members=[
            ComponentLink(
                role=_term("core", "possible_member"),
                component_ref=reference.id,
            )
            for reference in function_references
        ],
        ordered=False,
        minimum_satisfied=None,
    )
    functions_proposition = Proposition(
        id="entman_function_possibilities",
        authoritative_statement=(
            "Entman distinguishes four possible framing functions—problem definition, "
            "causal diagnosis, moral evaluation, and treatment recommendation—without "
            "making all four jointly required."
        ),
        root_component_ref=possibilities.id,
        epistemic_status=_term("core", "published_theory_claim"),
        components=[*function_references, possibilities],
        scope_refs=[],
        provenance_refs=[f"theory-forge-binding:{FUNCTIONS_CLAIM_ID}"],
    )

    return TheoryVersion(
        id="framing-theory-entman-1993/1.0.0",
        theory_id="framing_theory_entman_1993",
        version="1.0.0",
        status="published",
        authoritative_sources=[
            "Entman, R. M. (1993). Framing: Toward clarification of a fractured paradigm."
        ],
        concepts=concepts,
        propositions=[definition, functions_proposition],
    )


def _required_mapping(value: Any, label: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ValueError(f"{label} must be an object")
    return value


def _required_list(value: Any, label: str) -> list[Any]:
    if not isinstance(value, list):
        raise ValueError(f"{label} must be an array")
    return value


def _build_source_binding(
    payload: dict[str, Any], inspection: EntmanArtifactInspection
) -> EntmanSourceBindingEnvelope:
    if payload.get("schema_version") != 1 or payload.get("artifact_id") != PINNED_ARTIFACT_ID:
        raise ValueError("Unsupported Entman operationalization identity")
    if payload.get("theory_id") != "framing_theory_entman_1993":
        raise ValueError("Operationalization is not the pinned Entman theory")

    producer = _required_mapping(payload.get("producer"), "producer")
    if producer.get("repository") != "theory-forge":
        raise ValueError("Entman producer repository must be theory-forge")
    if producer.get("commit") != inspection.embedded_producer_commit:
        raise ValueError("Embedded producer commit does not match recorded inspection")
    if producer.get("theory_schema_sha256") != inspection.embedded_theory_schema_sha256:
        raise ValueError("Embedded theory-schema hash does not match recorded inspection")

    study = _required_mapping(payload.get("study_binding"), "study_binding")
    if study.get("portable_source_custody") is not False:
        raise ValueError("Entman source custody must remain external and nonportable")
    if study.get("theory_source_artifact_sha256") != inspection.source_artifact_sha256:
        raise ValueError("Source artifact hash does not match recorded inspection")
    source_artifact_id = study.get("theory_source_artifact_id")
    if not isinstance(source_artifact_id, str) or not source_artifact_id:
        raise ValueError("Source artifact identity is missing")

    raw_bindings = _required_list(payload.get("theory_bindings"), "theory_bindings")
    parsed_bindings: list[dict[str, Any]] = []
    claim_ids: list[str] = []
    for raw_binding in raw_bindings:
        binding = _required_mapping(raw_binding, "theory binding")
        claim_id = binding.get("theory_claim_id")
        if not isinstance(claim_id, str) or not claim_id:
            raise ValueError("Every theory binding requires a non-empty theory_claim_id")
        parsed_bindings.append(binding)
        claim_ids.append(claim_id)
    duplicate_claim_ids = sorted(
        claim_id for claim_id in set(claim_ids) if claim_ids.count(claim_id) > 1
    )
    if duplicate_claim_ids:
        raise ValueError(
            f"Entman seam has duplicate theory_claim_id values: {duplicate_claim_ids}"
        )
    bindings_by_id = dict(zip(claim_ids, parsed_bindings, strict=True))
    missing = [claim_id for claim_id in REQUIRED_CLAIM_IDS if claim_id not in bindings_by_id]
    if missing:
        raise ValueError(f"Entman seam is missing required source bindings: {missing}")

    bindings: list[EntmanSourceBinding] = []
    for claim_id in REQUIRED_CLAIM_IDS:
        raw = bindings_by_id[claim_id]
        expected = _EXPECTED_LOCATORS[claim_id]
        for field_name, expected_value in expected.items():
            if raw.get(field_name) != expected_value:
                raise ValueError(
                    f"Entman binding {claim_id!r} has altered {field_name}"
                )
        if raw.get("source_artifact_version_id") != source_artifact_id:
            raise ValueError(f"Entman binding {claim_id!r} has altered source identity")
        if raw.get("source_artifact_sha256") != inspection.source_artifact_sha256:
            raise ValueError(f"Entman binding {claim_id!r} has altered source hash")
        allowed_use = raw.get("allowed_use")
        excluded_inference = raw.get("excluded_inference")
        if not isinstance(allowed_use, list) or not all(
            isinstance(item, str) and item for item in allowed_use
        ):
            raise ValueError(f"Entman binding {claim_id!r} has invalid allowed use")
        if not isinstance(excluded_inference, list) or not all(
            isinstance(item, str) and item for item in excluded_inference
        ):
            raise ValueError(f"Entman binding {claim_id!r} has invalid exclusions")
        interpretation = raw.get("interpretation")
        if not isinstance(interpretation, str) or not interpretation:
            raise ValueError(f"Entman binding {claim_id!r} lacks an interpretation")
        bindings.append(
            EntmanSourceBinding(
                theory_claim_id=claim_id,
                claim_type=expected["claim_type"],
                interpretation=interpretation,
                locator=EntmanSourceLocator(
                    source_artifact_version_id=source_artifact_id,
                    source_artifact_sha256=inspection.source_artifact_sha256,
                    pdf_page=expected["pdf_page"],
                    printed_page=expected["printed_page"],
                    normalized_page_sha256=expected["normalized_page_sha256"],
                    normalized_char_start=expected["normalized_char_start"],
                    normalized_char_end=expected["normalized_char_end"],
                    extracted_text_sha256=expected["extracted_text_sha256"],
                ),
                allowed_use=allowed_use,
                excluded_inference=excluded_inference,
            )
        )

    return EntmanSourceBindingEnvelope(
        artifact_id=PINNED_ARTIFACT_ID,
        inspection=inspection,
        bindings=bindings,
    )


def project_entman_theory_graph(version: TheoryVersion) -> EntmanTheoryGraphRead:
    """Project the neutral component graph without changing its semantics."""

    nodes = [
        EntmanGraphNode(
            node_id=version.id,
            node_type="theory_version",
            label="Framing Theory — Entman (1993)",
            detail="Pinned neutral candidate version",
        )
    ]
    nodes.extend(
        EntmanGraphNode(
            node_id=concept.id,
            node_type="concept",
            label=concept.label,
            detail=concept.definition,
        )
        for concept in version.concepts
    )
    edges: list[EntmanGraphEdge] = []
    edge_index = 0

    def edge(source_id: str, target_id: str, edge_type: str, label: str) -> None:
        nonlocal edge_index
        edge_index += 1
        edges.append(
            EntmanGraphEdge(
                edge_id=f"entman-edge-{edge_index}",
                source_id=source_id,
                target_id=target_id,
                edge_type=edge_type,
                label=label,
            )
        )

    for proposition in version.propositions:
        nodes.append(
            EntmanGraphNode(
                node_id=proposition.id,
                node_type="proposition",
                label=proposition.id.replace("_", " ").title(),
                detail=proposition.authoritative_statement,
            )
        )
        edge(version.id, proposition.id, "administrative_membership", "contains")
        by_id = {component.id: component for component in proposition.components}
        for component in proposition.components:
            nodes.append(
                EntmanGraphNode(
                    node_id=component.id,
                    node_type="component",
                    label=component.id.replace("_", " "),
                    detail=component.component_type,
                )
            )
            if component.id == proposition.root_component_ref:
                edge(proposition.id, component.id, "proposition_root", "root component")
            if isinstance(component, ReferenceComponent):
                edge(component.id, component.referent_ref, "referent", "refers to")
            elif isinstance(component, RelationComponent):
                for participant in component.participants:
                    edge(
                        component.id,
                        participant.component_ref,
                        "semantic_role",
                        participant.role.qualified_name,
                    )
            elif isinstance(component, CollectionComponent):
                for member in component.members:
                    edge(
                        component.id,
                        member.component_ref,
                        "semantic_role",
                        member.role.qualified_name,
                    )
            elif component.component_refs():
                for target_id in component.component_refs():
                    if target_id in by_id:
                        edge(component.id, target_id, "semantic_role", "component")
    return EntmanTheoryGraphRead(nodes=nodes, edges=edges)


def adapt_entman_operationalization_bytes(
    artifact_bytes: bytes,
    *,
    inspection: EntmanArtifactInspection,
) -> EntmanSeamRead:
    """Adapt one verified Entman artifact; caller owns inspection provenance."""

    observed_artifact_sha256 = sha256(artifact_bytes).hexdigest()
    if observed_artifact_sha256 != inspection.operationalization_artifact_sha256:
        raise ValueError("Operationalization bytes do not match the recorded artifact hash")
    try:
        payload = json.loads(artifact_bytes)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise ValueError("Entman operationalization is not valid UTF-8 JSON") from error
    payload = _required_mapping(payload, "operationalization")
    source_binding = _build_source_binding(payload, inspection)
    functions = [
        _required_mapping(item, "framing function")
        for item in _required_list(payload.get("framing_functions"), "framing_functions")
    ]
    theory_version = _build_theory_version(functions)
    passages = [
        EntmanPassageRead(
            theory_claim_id=binding.theory_claim_id,
            status="passage_unavailable",
            locator=binding.locator,
        )
        for binding in source_binding.bindings
    ]
    return EntmanSeamRead(
        theory_version=theory_version,
        source_binding=source_binding,
        passages=passages,
        graph=project_entman_theory_graph(theory_version),
    )


def load_pinned_entman_seam() -> EntmanSeamRead:
    """Load the exact reviewed GitHub artifact committed for this visible seam."""

    artifact_bytes = PINNED_FIXTURE_PATH.read_bytes()
    inspection = EntmanArtifactInspection(
        inspected_repository_revision=PINNED_THEORY_FORGE_REVISION,
        operationalization_artifact_sha256=PINNED_OPERATIONALIZATION_SHA256,
        embedded_producer_commit=PINNED_PRODUCER_COMMIT,
        embedded_theory_schema_sha256=PINNED_THEORY_SCHEMA_SHA256,
        source_artifact_sha256=PINNED_SOURCE_ARTIFACT_SHA256,
    )
    if inspection.inspected_repository_revision != PINNED_THEORY_FORGE_REVISION:
        raise ValueError("Unexpected Theory Forge inspection revision")
    return adapt_entman_operationalization_bytes(
        artifact_bytes,
        inspection=inspection,
    )


def resolve_entman_passage(
    binding: EntmanSourceBinding,
    *,
    source_artifact_bytes: bytes,
    normalized_page_text: str,
) -> EntmanPassageRead:
    """Resolve one passage only from caller-supplied bytes matching every hash."""

    locator = binding.locator
    if sha256(source_artifact_bytes).hexdigest() != locator.source_artifact_sha256:
        raise ValueError("Source artifact bytes do not match the Entman source hash")
    if sha256(normalized_page_text.encode("utf-8")).hexdigest() != locator.normalized_page_sha256:
        raise ValueError("Normalized page text does not match the Entman page hash")
    if locator.normalized_char_end > len(normalized_page_text):
        raise ValueError("Entman source window exceeds the normalized page")
    passage = normalized_page_text[
        locator.normalized_char_start : locator.normalized_char_end
    ]
    if sha256(passage.encode("utf-8")).hexdigest() != locator.extracted_text_sha256:
        raise ValueError("Resolved Entman passage does not match the extracted-text hash")
    return EntmanPassageRead(
        theory_claim_id=binding.theory_claim_id,
        status="available",
        locator=locator,
        passage=passage,
    )
