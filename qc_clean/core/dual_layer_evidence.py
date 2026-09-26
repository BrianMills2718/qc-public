"""Source-verified dual-layer evidence over frozen thematic targets."""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from enum import Enum
from typing import Any

from qc_clean.core.thematic_coverage import (
    BoundThematicEvidenceSpan,
    PrimaryCodingUnit,
    primary_coding_units_from_segments,
)
from qc_clean.schemas.analysis_schemas import ThematicCoverageDecision
from qc_clean.schemas.domain import Document, ProjectState

DUAL_LAYER_EVIDENCE_SCHEMA_VERSION = 1


@dataclass(frozen=True)
class ContextPassage:
    """One deterministic source passage containing exact evidence cores."""

    doc_id: str
    start_char: int
    end_char: int
    quote_text: str
    quote_sha256: str
    relationship: str = "primary_unit_contains_core"


@dataclass(frozen=True)
class DualLayerCodeEvidence:
    """Exact semantic cores plus their explicit containing context passage."""

    unit_id: str
    code_id: str
    exact_cores: tuple[BoundThematicEvidenceSpan, ...]
    context_passage: ContextPassage


class EvidenceConsumerProfile(str, Enum):
    """Explicit consumer purpose; no implicit evidence-layer default."""

    GROUNDING_CORE = "grounding_core"
    QUALITATIVE_REVIEW = "qualitative_review"
    COMPARISON_CORE = "comparison_core"
    COMPARISON_CONTEXT = "comparison_context"


def project_dual_layer_evidence(
    documents: Sequence[Document],
    units: Sequence[PrimaryCodingUnit],
    decisions: Sequence[ThematicCoverageDecision],
    exact_cores: Sequence[BoundThematicEvidenceSpan],
) -> tuple[DualLayerCodeEvidence, ...]:
    """Project exact cores and primary-unit context without model calls."""
    doc_map = {document.id: document for document in documents}
    unit_map = {unit.unit_id: unit for unit in units}
    decision_map = {decision.unit_id: set(decision.code_ids) for decision in decisions}
    if len(doc_map) != len(documents):
        raise ValueError("Dual-layer evidence documents contain duplicate IDs")
    if not units or len(unit_map) != len(units):
        raise ValueError("Dual-layer evidence requires distinct primary units")
    if len(decision_map) != len(decisions) or set(decision_map) != set(unit_map):
        raise ValueError("Dual-layer evidence requires one decision per primary unit")
    for unit in units:
        document = doc_map.get(unit.doc_id)
        if (
            document is None
            or unit.start_char < 0
            or unit.end_char - unit.start_char != len(unit.primary_text)
            or document.content[unit.start_char:unit.end_char] != unit.primary_text
        ):
            raise ValueError("Dual-layer primary unit does not round-trip to source")

    expected_targets = {
        (unit.unit_id, code_id)
        for unit in units
        for code_id in decision_map[unit.unit_id]
    }
    cores_by_target: dict[
        tuple[str, str], list[BoundThematicEvidenceSpan]
    ] = {}
    seen_cores: set[tuple[str, str, int, int]] = set()
    for core in exact_cores:
        target = (core.unit_id, core.code_id)
        unit = unit_map.get(core.unit_id)
        key = (*target, core.start_char, core.end_char)
        if target not in expected_targets or unit is None:
            raise ValueError("Dual-layer exact core has no frozen positive target")
        if (
            core.doc_id != unit.doc_id
            or core.speaker != unit.speaker
            or core.start_char < unit.start_char
            or core.end_char > unit.end_char
            or core.end_char <= core.start_char
            or (
                core.start_char == unit.start_char
                and core.end_char == unit.end_char
            )
            or key in seen_cores
        ):
            raise ValueError("Dual-layer exact core violates context containment")
        document = doc_map[core.doc_id]
        source_text = document.content[core.start_char:core.end_char]
        if (
            source_text != core.quote_text
            or _sha256(source_text) != core.quote_sha256
        ):
            raise ValueError("Dual-layer exact core does not verify against source")
        seen_cores.add(key)
        cores_by_target.setdefault(target, []).append(core)
    if set(cores_by_target) != expected_targets:
        raise ValueError("Dual-layer evidence lacks an exact core for every target")

    projected: list[DualLayerCodeEvidence] = []
    for unit in units:
        context = ContextPassage(
            doc_id=unit.doc_id,
            start_char=unit.start_char,
            end_char=unit.end_char,
            quote_text=unit.primary_text,
            quote_sha256=_sha256(unit.primary_text),
        )
        for code_id in sorted(decision_map[unit.unit_id]):
            cores = sorted(
                cores_by_target[(unit.unit_id, code_id)],
                key=lambda core: (core.start_char, core.end_char),
            )
            projected.append(
                DualLayerCodeEvidence(
                    unit_id=unit.unit_id,
                    code_id=code_id,
                    exact_cores=tuple(cores),
                    context_passage=context,
                )
            )
    return tuple(projected)


def dual_layer_evidence_from_project_state(
    state: ProjectState,
) -> tuple[DualLayerCodeEvidence, ...]:
    """Reconstruct dual layers from one completed narrow-exhaustive state."""
    validated = ProjectState.model_validate(state)
    segments = list(validated.segments)
    if not segments or any(segment.decision is None for segment in segments):
        raise ValueError("Dual-layer project evidence requires exhaustive decisions")
    units = primary_coding_units_from_segments(segments)
    segment_by_id = {segment.id: segment for segment in segments}
    codes_by_unit: dict[str, set[str]] = {
        segment.id: set() for segment in segments
    }
    cores: list[BoundThematicEvidenceSpan] = []
    documents = {document.id: document for document in validated.corpus.documents}
    valid_code_ids = {code.id for code in validated.codebook.codes}
    for application in validated.code_applications:
        if (
            application.start_char is None
            or application.end_char is None
            or application.quote_hash is None
        ):
            raise ValueError("Dual-layer project application lacks an exact anchor")
        containers = [
            segment
            for segment in segments
            if segment.doc_id == application.doc_id
            and segment.start_char <= application.start_char
            and application.end_char <= segment.end_char
        ]
        if len(containers) != 1:
            raise ValueError(
                "Dual-layer project application lacks one containing primary unit"
            )
        segment = containers[0]
        document = documents.get(application.doc_id)
        if (
            document is None
            or application.code_id not in valid_code_ids
            or (application.speaker or "") != segment.speaker
            or document.content[
                application.start_char:application.end_char
            ] != application.quote_text
            or _sha256(application.quote_text) != application.quote_hash
        ):
            raise ValueError("Dual-layer project application does not verify")
        codes_by_unit[segment.id].add(application.code_id)
        cores.append(
            BoundThematicEvidenceSpan(
                unit_id=segment.id,
                code_id=application.code_id,
                doc_id=application.doc_id,
                start_char=application.start_char,
                end_char=application.end_char,
                quote_text=application.quote_text,
                quote_sha256=application.quote_hash,
                speaker=segment.speaker,
            )
        )
    for segment_id, segment in segment_by_id.items():
        has_codes = bool(codes_by_unit[segment_id])
        if (segment.decision == "coded") != has_codes:
            raise ValueError(
                "Dual-layer project decisions and applications are inconsistent"
            )
        if segment.decision not in {"coded", "no_code"}:
            raise ValueError("Dual-layer project has an invalid segment decision")
    decisions = [
        ThematicCoverageDecision(
            unit_id=unit.unit_id,
            code_ids=sorted(codes_by_unit[unit.unit_id]),
        )
        for unit in units
    ]
    return project_dual_layer_evidence(
        validated.corpus.documents,
        units,
        decisions,
        cores,
    )


def dual_layer_evidence_payload(
    rows: Sequence[DualLayerCodeEvidence],
) -> dict[str, Any]:
    """Return a stable JSON-ready opt-in artifact payload."""
    return {
        "schema_version": DUAL_LAYER_EVIDENCE_SCHEMA_VERSION,
        "layer_contract": {
            "exact_cores": "model_selected_source_verified",
            "context_passage": "deterministic_primary_unit_container",
        },
        "targets": [
            {
                "unit_id": row.unit_id,
                "code_id": row.code_id,
                "exact_cores": [asdict(core) for core in row.exact_cores],
                "context_passage": asdict(row.context_passage),
            }
            for row in rows
        ],
    }


def dual_layer_consumer_payload(
    rows: Sequence[DualLayerCodeEvidence],
    profile: EvidenceConsumerProfile,
) -> dict[str, Any]:
    """Project one explicitly named layer policy for a downstream consumer."""
    try:
        selected_profile = EvidenceConsumerProfile(profile)
    except ValueError as error:
        raise ValueError("Unknown dual-layer evidence consumer profile") from error
    if selected_profile in {
        EvidenceConsumerProfile.GROUNDING_CORE,
        EvidenceConsumerProfile.COMPARISON_CORE,
    }:
        selected_layer = "exact_core"
        targets = [
            {
                "unit_id": row.unit_id,
                "code_id": row.code_id,
                "exact_cores": [asdict(core) for core in row.exact_cores],
            }
            for row in rows
        ]
    elif selected_profile is EvidenceConsumerProfile.QUALITATIVE_REVIEW:
        selected_layer = "context_with_core_highlights"
        targets = [
            {
                "unit_id": row.unit_id,
                "code_id": row.code_id,
                "context_passage": asdict(row.context_passage),
                "core_highlights": [asdict(core) for core in row.exact_cores],
            }
            for row in rows
        ]
    else:
        selected_layer = "context_passage"
        targets = [
            {
                "unit_id": row.unit_id,
                "code_id": row.code_id,
                "context_passage": asdict(row.context_passage),
            }
            for row in rows
        ]
    return {
        "schema_version": DUAL_LAYER_EVIDENCE_SCHEMA_VERSION,
        "consumer_profile": selected_profile.value,
        "selected_layer": selected_layer,
        "target_count": len(targets),
        "targets": targets,
    }


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()
