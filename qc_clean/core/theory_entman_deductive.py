"""One real Entman-theory-to-deductive-evidence example.

This bounded projector joins the neutral Entman candidate to QC's existing
reviewed F1 observation bundle and one exact public-source statement.  It does
not run a model, generalize the Theory Forge adapter, or turn the observation
ledger into a scientific finding.
"""

from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.f1_framing import (
    F1FunctionId,
    F1FramingObservationBundle,
    FramingObservation,
    F1_FUNCTIONS,
)
from qc_clean.core.theory_entman_seam import (
    FUNCTIONS_CLAIM_ID,
    PINNED_OPERATIONALIZATION_SHA256,
    EntmanSeamRead,
    load_pinned_entman_seam,
)
from qc_clean.core.theory_model_prototype import (
    CollectionComponent,
    ReferenceComponent,
)


_REPO_ROOT = Path(__file__).resolve().parents[2]
PINNED_F1_OBSERVATION_PATH = (
    _REPO_ROOT / "docs" / "fixtures" / "f1" / "observation_bundle_v1.json"
)
PINNED_F1_OBSERVATION_SHA256 = (
    "c135da965f0fa61da85aa49008c7fe93711368ac8422c5c83816c69a0346934f"
)
PINNED_EVIDENCE_PATH = (
    _REPO_ROOT
    / "docs"
    / "fixtures"
    / "f1"
    / "entman_deductive_example_evidence_v1.json"
)
EXAMPLE_RESOURCE_ID = "odni-2024-08-19-joint"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class EntmanDeductiveEvidenceWindow(_StrictModel):
    window_id: str = Field(min_length=1)
    extracted_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    text: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_text_hash(self) -> "EntmanDeductiveEvidenceWindow":
        if sha256(self.text.encode("utf-8")).hexdigest() != self.extracted_text_sha256:
            raise ValueError(f"Evidence text does not match {self.window_id!r}")
        return self


class EntmanDeductiveEvidenceFixture(_StrictModel):
    schema_version: Literal[1]
    fixture_id: Literal["entman-deductive-example-evidence-v1"]
    research_synthesis_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    source_windows_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    resource_id: Literal["odni-2024-08-19-joint"]
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    issued_at: str = Field(min_length=1)
    canonical_url: str = Field(min_length=1)
    source_view_version_id: str = Field(min_length=1)
    source_view_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    rights_basis: str = Field(min_length=1)
    windows: list[EntmanDeductiveEvidenceWindow] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_unique_windows(self) -> "EntmanDeductiveEvidenceFixture":
        window_ids = [window.window_id for window in self.windows]
        if len(window_ids) != len(set(window_ids)):
            raise ValueError("Deductive example evidence contains duplicate window IDs")
        return self


class EntmanDeductivePassageRead(_StrictModel):
    window_id: str = Field(min_length=1)
    extracted_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_view_version_id: str = Field(min_length=1)
    text: str = Field(min_length=1)


class EntmanDeductiveCodeRead(_StrictModel):
    function_id: F1FunctionId
    label: str = Field(min_length=1)
    definition: str = Field(min_length=1)
    theory_proposition_id: Literal["entman_function_possibilities"]
    theory_claim_id: Literal["entman-four-functions-and-optional-presence"]
    status: Literal["present", "absent", "ambiguous", "not_observable"]
    rationale: str = Field(min_length=1)
    review_decision: Literal["accepted", "revised"]
    review_rationale: str = Field(min_length=1)
    passages: list[EntmanDeductivePassageRead]


class EntmanDeductiveExampleRead(_StrictModel):
    schema_version: Literal["entman-deductive-example/1"] = (
        "entman-deductive-example/1"
    )
    theory_version_id: Literal["framing-theory-entman-1993/1.0.0"]
    theory_artifact_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    observation_bundle_id: Literal["qc-f1-framing-observations-v1"]
    observation_bundle_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    resource_id: Literal["odni-2024-08-19-joint"]
    title: str = Field(min_length=1)
    publisher: str = Field(min_length=1)
    issued_at: str = Field(min_length=1)
    canonical_url: str = Field(min_length=1)
    source_view_version_id: str = Field(min_length=1)
    source_view_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_fixture_revision: str = Field(pattern=r"^[0-9a-f]{40}$")
    run_trace_id: str = Field(min_length=1)
    execution_models: list[str] = Field(min_length=1)
    coding_status: Literal["coding_review_complete"]
    codes: list[EntmanDeductiveCodeRead] = Field(min_length=4, max_length=4)

    @model_validator(mode="after")
    def validate_codebook(self) -> "EntmanDeductiveExampleRead":
        if tuple(code.function_id for code in self.codes) != F1_FUNCTIONS:
            raise ValueError("Deductive example must preserve the four-function order")
        return self


def _load_json_bytes(path: Path, *, expected_sha256: str | None = None) -> bytes:
    value = path.read_bytes()
    if expected_sha256 is not None and sha256(value).hexdigest() != expected_sha256:
        raise ValueError(f"Pinned fixture bytes changed: {path.name}")
    return value


def _neutral_functions(seam: EntmanSeamRead) -> list[tuple[str, str, str]]:
    proposition = next(
        item
        for item in seam.theory_version.propositions
        if item.id == "entman_function_possibilities"
    )
    components = {component.id: component for component in proposition.components}
    root = components[proposition.root_component_ref]
    if not isinstance(root, CollectionComponent):
        raise ValueError("Entman function proposition must use a collection root")
    if root.semantic_force.qualified_name != "core:possibility_set":
        raise ValueError("Entman functions must remain a possibility set")
    if root.minimum_satisfied is not None:
        raise ValueError("Entman function possibility set cannot acquire a minimum")
    concepts = {concept.id: concept for concept in seam.theory_version.concepts}
    result: list[tuple[str, str, str]] = []
    for member in root.members:
        component = components[member.component_ref]
        if not isinstance(component, ReferenceComponent):
            raise ValueError("Every Entman function member must be a concept reference")
        concept = concepts[component.referent_ref]
        if concept.definition is None:
            raise ValueError(f"Entman function {concept.id!r} lacks a definition")
        result.append((concept.id, concept.label, concept.definition))
    if tuple(item[0] for item in result) != F1_FUNCTIONS:
        raise ValueError("Neutral Entman functions do not match the F1 codebook")
    return result


def _observation_by_function(
    bundle: F1FramingObservationBundle,
) -> dict[str, FramingObservation]:
    selected = [
        observation
        for observation in bundle.observations
        if observation.resource_id == EXAMPLE_RESOURCE_ID
    ]
    if len(selected) != len(F1_FUNCTIONS):
        raise ValueError("Deductive example requires one observation per Entman function")
    by_function = {observation.function_id: observation for observation in selected}
    if tuple(by_function) != F1_FUNCTIONS:
        raise ValueError("Deductive observations do not preserve the four-function order")
    return by_function


def project_entman_deductive_example(
    *,
    seam: EntmanSeamRead,
    observation_bundle: F1FramingObservationBundle,
    evidence: EntmanDeductiveEvidenceFixture,
    observation_bundle_sha256: str,
) -> EntmanDeductiveExampleRead:
    """Join reviewed theory, coding, and exact public evidence without inference."""

    if observation_bundle.run.theory_artifact_sha256 != PINNED_OPERATIONALIZATION_SHA256:
        raise ValueError("F1 observations do not use the pinned Entman theory artifact")
    if (
        seam.source_binding.inspection.operationalization_artifact_sha256
        != observation_bundle.run.theory_artifact_sha256
    ):
        raise ValueError("Neutral theory and F1 observations have different theory lineage")
    if evidence.resource_id != EXAMPLE_RESOURCE_ID:
        raise ValueError("Deductive evidence is for the wrong resource")

    registry = {
        window.window_id: window
        for window in observation_bundle.window_registry
        if window.resource_id == EXAMPLE_RESOURCE_ID
    }
    evidence_by_id = {window.window_id: window for window in evidence.windows}
    observations = _observation_by_function(observation_bundle)
    cited_window_ids = {
        window_id
        for observation in observations.values()
        for window_id in observation.evidence_window_ids
    }
    if set(evidence_by_id) != cited_window_ids:
        raise ValueError("Evidence fixture must contain exactly the cited source windows")
    for window_id, supplied in evidence_by_id.items():
        registered = registry.get(window_id)
        if registered is None:
            raise ValueError(f"Evidence window {window_id!r} is not registered")
        if registered.review_status != "verified_derived_text":
            raise ValueError(f"Evidence window {window_id!r} is not verified text")
        if (
            registered.extracted_text_sha256 != supplied.extracted_text_sha256
            or registered.source_view_version_id != evidence.source_view_version_id
            or registered.source_view_sha256 != evidence.source_view_sha256
        ):
            raise ValueError(f"Evidence window {window_id!r} changed identity")

    codes: list[EntmanDeductiveCodeRead] = []
    for function_id, label, definition in _neutral_functions(seam):
        observation = observations[function_id]
        codes.append(
            EntmanDeductiveCodeRead(
                function_id=function_id,
                label=label,
                definition=definition,
                theory_proposition_id="entman_function_possibilities",
                theory_claim_id=FUNCTIONS_CLAIM_ID,
                status=observation.status,
                rationale=observation.rationale,
                review_decision=observation.review.decision,
                review_rationale=observation.review.rationale,
                passages=[
                    EntmanDeductivePassageRead(
                        window_id=window_id,
                        extracted_text_sha256=evidence_by_id[
                            window_id
                        ].extracted_text_sha256,
                        source_view_version_id=evidence.source_view_version_id,
                        text=evidence_by_id[window_id].text,
                    )
                    for window_id in observation.evidence_window_ids
                ],
            )
        )

    return EntmanDeductiveExampleRead(
        theory_version_id=seam.theory_version.id,
        theory_artifact_sha256=observation_bundle.run.theory_artifact_sha256,
        observation_bundle_id=observation_bundle.bundle_id,
        observation_bundle_sha256=observation_bundle_sha256,
        resource_id=evidence.resource_id,
        title=evidence.title,
        publisher=evidence.publisher,
        issued_at=evidence.issued_at,
        canonical_url=evidence.canonical_url,
        source_view_version_id=evidence.source_view_version_id,
        source_view_sha256=evidence.source_view_sha256,
        source_fixture_revision=evidence.research_synthesis_revision,
        run_trace_id=observation_bundle.run.trace_id,
        execution_models=observation_bundle.run.execution_models,
        coding_status="coding_review_complete",
        codes=codes,
    )


def load_pinned_entman_deductive_example() -> EntmanDeductiveExampleRead:
    """Load the exact existing F1 run and its four public evidence windows."""

    observation_bytes = _load_json_bytes(
        PINNED_F1_OBSERVATION_PATH,
        expected_sha256=PINNED_F1_OBSERVATION_SHA256,
    )
    evidence_bytes = _load_json_bytes(PINNED_EVIDENCE_PATH)
    observation_bundle = F1FramingObservationBundle.model_validate_json(
        observation_bytes
    )
    evidence = EntmanDeductiveEvidenceFixture.model_validate_json(evidence_bytes)
    return project_entman_deductive_example(
        seam=load_pinned_entman_seam(),
        observation_bundle=observation_bundle,
        evidence=evidence,
        observation_bundle_sha256=sha256(observation_bytes).hexdigest(),
    )
