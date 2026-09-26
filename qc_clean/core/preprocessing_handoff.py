"""Strict data ingress for source-aware preprocessing v1 artifacts."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.thematic_coverage import (
    CodingContext,
    GraphPrimaryCodingUnit,
)


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _canonical_sha(value: object) -> str:
    encoded = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class HandoffAtomicSourceUnitV1(_StrictModel):
    atom_id: str = Field(pattern=r"^satom1_[0-9a-f]{24}$")
    ordinal: int = Field(ge=1)
    unit_kind: str = Field(min_length=1)
    text_origin: Literal["source_decoded", "derived_ocr"]
    locator: dict[str, Any]
    exact_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _exact_text_replays(self) -> "HandoffAtomicSourceUnitV1":
        if _sha256_text(self.exact_text) != self.text_sha256:
            raise ValueError("preprocessing_handoff_atom_text_digest_mismatch")
        if self.locator.get("locator_kind") != self.unit_kind:
            raise ValueError("preprocessing_handoff_atom_locator_kind_mismatch")
        return self


class HandoffStructuralEdgeV1(_StrictModel):
    edge_id: str = Field(pattern=r"^sedge1_[0-9a-f]{24}$")
    relation_type: Literal[
        "precedes",
        "contains",
        "thread_parent",
        "reply_to",
        "mentions",
        "quotes",
        "links_to",
    ]
    source_atom_id: str = Field(pattern=r"^satom1_[0-9a-f]{24}$")
    target_kind: Literal["unit", "external"]
    target_ref: str = Field(min_length=1)


class HandoffAtomicSourceDocumentV1(_StrictModel):
    schema_version: Literal["atomic-source-document-v1"]
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    source_kind: Literal["pdf", "structured_document", "slack_channel_event_graph"]
    source_ref: str = Field(min_length=1)
    document_title: str = Field(min_length=1)
    declared_document_author: str | None
    source_content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    atoms: tuple[HandoffAtomicSourceUnitV1, ...] = Field(min_length=1)
    structural_edges: tuple[HandoffStructuralEdgeV1, ...]
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _document_replays(self) -> "HandoffAtomicSourceDocumentV1":
        atom_ids = tuple(atom.atom_id for atom in self.atoms)
        if tuple(atom.ordinal for atom in self.atoms) != tuple(
            range(1, len(self.atoms) + 1)
        ):
            raise ValueError("preprocessing_handoff_atom_order_mismatch")
        if len(atom_ids) != len(set(atom_ids)):
            raise ValueError("preprocessing_handoff_atom_ids_duplicated")
        atom_id_set = set(atom_ids)
        edge_ids = [edge.edge_id for edge in self.structural_edges]
        if len(edge_ids) != len(set(edge_ids)):
            raise ValueError("preprocessing_handoff_edge_ids_duplicated")
        for edge in self.structural_edges:
            if edge.source_atom_id not in atom_id_set:
                raise ValueError("preprocessing_handoff_edge_source_unknown")
            if edge.target_kind == "unit" and edge.target_ref not in atom_id_set:
                raise ValueError("preprocessing_handoff_edge_target_unknown")
            if edge.target_kind == "unit" and edge.target_ref == edge.source_atom_id:
                raise ValueError("preprocessing_handoff_edge_self_reference")
        actual_order = tuple(
            (edge.source_atom_id, edge.target_ref)
            for edge in self.structural_edges
            if edge.relation_type == "precedes" and edge.target_kind == "unit"
        )
        if actual_order != tuple(zip(atom_ids, atom_ids[1:], strict=False)):
            raise ValueError("preprocessing_handoff_precedes_order_mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"source_document_id", "source_digest"},
        )
        if _canonical_sha(payload) != self.source_digest:
            raise ValueError("preprocessing_handoff_source_digest_mismatch")
        if self.source_document_id != f"srcdoc1_{self.source_digest[:24]}":
            raise ValueError("preprocessing_handoff_source_id_mismatch")
        return self


class HandoffNarratorNameEvidenceV1(_StrictModel):
    observed_name: str = Field(min_length=1)
    supporting_atom_id: str = Field(pattern=r"^satom1_[0-9a-f]{24}$")


class HandoffNarratorCandidateV1(_StrictModel):
    candidate_id: str = Field(pattern=r"^narrcand1_[0-9a-f]{24}$")
    name: str = Field(min_length=1)
    name_evidence: tuple[HandoffNarratorNameEvidenceV1, ...] = Field(min_length=1)
    supporting_atom_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def _evidence_is_complete(self) -> "HandoffNarratorCandidateV1":
        evidence_atom_ids = tuple(
            evidence.supporting_atom_id for evidence in self.name_evidence
        )
        if (
            len(evidence_atom_ids) != len(set(evidence_atom_ids))
            or set(evidence_atom_ids) != set(self.supporting_atom_ids)
        ):
            raise ValueError("preprocessing_handoff_narrator_evidence_mismatch")
        if self.name not in {
            evidence.observed_name for evidence in self.name_evidence
        }:
            raise ValueError("preprocessing_handoff_narrator_name_not_observed")
        return self


class HandoffNarratorBindingV1(_StrictModel):
    status: Literal["resolved", "ambiguous", "unresolved", "not_applicable"]
    candidates: tuple[HandoffNarratorCandidateV1, ...]
    selected_candidate_id: str

    @model_validator(mode="after")
    def _selection_is_consistent(self) -> "HandoffNarratorBindingV1":
        candidate_ids = [candidate.candidate_id for candidate in self.candidates]
        if len(candidate_ids) != len(set(candidate_ids)):
            raise ValueError("preprocessing_handoff_narrator_candidates_duplicated")
        if self.status == "resolved":
            if (
                len(candidate_ids) != 1
                or self.selected_candidate_id != candidate_ids[0]
            ):
                raise ValueError("preprocessing_handoff_resolved_narrator_invalid")
        elif self.selected_candidate_id:
            raise ValueError("preprocessing_handoff_unresolved_narrator_selected")
        return self


class HandoffPrimarySegmentV1(_StrictModel):
    segment_id: str = Field(pattern=r"^seg1_[0-9a-f]{24}$")
    ordinal: int = Field(ge=1)
    atom_ids: tuple[str, ...] = Field(min_length=1)
    section_label: str = Field(min_length=1)
    segment_label: str = Field(min_length=1)
    boundary_before: str = Field(min_length=1)
    continues_previous_segment: bool
    exact_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    narrator: HandoffNarratorBindingV1
    dependency_atom_ids: tuple[str, ...]
    rationale: str = Field(min_length=1)

    @model_validator(mode="after")
    def _segment_replays(self) -> "HandoffPrimarySegmentV1":
        if len(self.atom_ids) != len(set(self.atom_ids)):
            raise ValueError("preprocessing_handoff_segment_atoms_duplicated")
        if _sha256_text(self.exact_text) != self.text_sha256:
            raise ValueError("preprocessing_handoff_segment_text_digest_mismatch")
        return self


class HandoffDocumentSegmentationPlanV1(_StrictModel):
    schema_version: Literal["document-segmentation-plan-v1"]
    plan_id: str = Field(pattern=r"^segplan1_[0-9a-f]{24}$")
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    preprocessing_profile_name: Literal[
        "book", "official_report", "conversation_event_graph"
    ]
    preprocessing_profile_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    trace_id: str = Field(min_length=1)
    logical_call_id: str = Field(min_length=1)
    requested_model: str = Field(min_length=1)
    resolved_model: str = Field(min_length=1)
    segments: tuple[HandoffPrimarySegmentV1, ...] = Field(min_length=1)
    primary_atom_ids: tuple[str, ...] = Field(min_length=1)
    summaries_present: Literal[False]
    plan_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _plan_replays(self) -> "HandoffDocumentSegmentationPlanV1":
        if tuple(segment.ordinal for segment in self.segments) != tuple(
            range(1, len(self.segments) + 1)
        ):
            raise ValueError("preprocessing_handoff_segment_order_mismatch")
        flattened = tuple(
            atom_id for segment in self.segments for atom_id in segment.atom_ids
        )
        if flattened != self.primary_atom_ids:
            raise ValueError("preprocessing_handoff_primary_partition_mismatch")
        if len(flattened) != len(set(flattened)):
            raise ValueError("preprocessing_handoff_primary_atom_reused")
        payload = self.model_dump(mode="json", exclude={"plan_id", "plan_digest"})
        if _canonical_sha(payload) != self.plan_digest:
            raise ValueError("preprocessing_handoff_plan_digest_mismatch")
        if self.plan_id != f"segplan1_{self.plan_digest[:24]}":
            raise ValueError("preprocessing_handoff_plan_id_mismatch")
        return self


class HandoffContextAtomReferenceV1(_StrictModel):
    atom_id: str = Field(pattern=r"^satom1_[0-9a-f]{24}$")
    reason: Literal["provider_dependency", "narrator_evidence"]
    unit_kind: str = Field(min_length=1)
    text_origin: Literal["source_decoded", "derived_ocr"]
    locator: dict[str, Any]
    exact_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _context_replays(self) -> "HandoffContextAtomReferenceV1":
        if _sha256_text(self.exact_text) != self.text_sha256:
            raise ValueError("preprocessing_handoff_context_text_digest_mismatch")
        return self


class HandoffContextPacketV1(_StrictModel):
    packet_id: str = Field(pattern=r"^ctxpkt1_[0-9a-f]{24}$")
    profile_name: Literal["qualitative_coding"]
    focus_segment_id: str = Field(pattern=r"^seg1_[0-9a-f]{24}$")
    focus_atom_ids: tuple[str, ...] = Field(min_length=1)
    exact_focus_text: str = Field(min_length=1)
    focus_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    reused_context: tuple[HandoffContextAtomReferenceV1, ...]
    narrator: HandoffNarratorBindingV1
    summary: None
    packet_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _packet_replays(self) -> "HandoffContextPacketV1":
        if _sha256_text(self.exact_focus_text) != self.focus_text_sha256:
            raise ValueError("preprocessing_handoff_focus_text_digest_mismatch")
        context_ids = [item.atom_id for item in self.reused_context]
        if len(context_ids) != len(set(context_ids)):
            raise ValueError("preprocessing_handoff_context_atom_reused")
        if set(context_ids) & set(self.focus_atom_ids):
            raise ValueError("preprocessing_handoff_focus_reused_as_context")
        payload = self.model_dump(mode="json", exclude={"packet_id", "packet_digest"})
        if _canonical_sha(payload) != self.packet_digest:
            raise ValueError("preprocessing_handoff_packet_digest_mismatch")
        if self.packet_id != f"ctxpkt1_{self.packet_digest[:24]}":
            raise ValueError("preprocessing_handoff_packet_id_mismatch")
        return self


class HandoffContextPacketSetV1(_StrictModel):
    schema_version: Literal["context-packet-set-v1"]
    packet_set_id: str = Field(pattern=r"^ctxpktset1_[0-9a-f]{24}$")
    segmentation_plan_id: str = Field(pattern=r"^segplan1_[0-9a-f]{24}$")
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    profile_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    packets: tuple[HandoffContextPacketV1, ...] = Field(min_length=1)
    primary_focus_atom_ids: tuple[str, ...] = Field(min_length=1)
    summaries_present: Literal[False]
    packet_set_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _packet_set_replays(self) -> "HandoffContextPacketSetV1":
        flattened = tuple(
            atom_id for packet in self.packets for atom_id in packet.focus_atom_ids
        )
        if flattened != self.primary_focus_atom_ids:
            raise ValueError("preprocessing_handoff_packet_partition_mismatch")
        if len(flattened) != len(set(flattened)):
            raise ValueError("preprocessing_handoff_packet_focus_reused")
        payload = self.model_dump(
            mode="json",
            exclude={"packet_set_id", "packet_set_digest"},
        )
        if _canonical_sha(payload) != self.packet_set_digest:
            raise ValueError("preprocessing_handoff_packet_set_digest_mismatch")
        if self.packet_set_id != f"ctxpktset1_{self.packet_set_digest[:24]}":
            raise ValueError("preprocessing_handoff_packet_set_id_mismatch")
        return self


@dataclass(frozen=True)
class PreprocessingHandoffV1:
    source_document: HandoffAtomicSourceDocumentV1
    segmentation_plan: HandoffDocumentSegmentationPlanV1
    context_packets: HandoffContextPacketSetV1
    units: tuple[GraphPrimaryCodingUnit, ...]


def compile_preprocessing_handoff_v1(
    source_document: dict[str, Any],
    segmentation_plan: dict[str, Any],
    context_packets: dict[str, Any],
) -> PreprocessingHandoffV1:
    """Validate and join the three producer artifacts, then project QC units."""
    source = HandoffAtomicSourceDocumentV1.model_validate(source_document)
    plan = HandoffDocumentSegmentationPlanV1.model_validate(segmentation_plan)
    packets = HandoffContextPacketSetV1.model_validate(context_packets)
    if (
        plan.source_document_id != source.source_document_id
        or packets.source_document_id != source.source_document_id
    ):
        raise ValueError("preprocessing_handoff_source_document_join_mismatch")
    if plan.source_digest != source.source_digest:
        raise ValueError("preprocessing_handoff_source_digest_join_mismatch")
    if packets.segmentation_plan_id != plan.plan_id:
        raise ValueError("preprocessing_handoff_segmentation_plan_join_mismatch")
    source_atom_ids = tuple(atom.atom_id for atom in source.atoms)
    if plan.primary_atom_ids != source_atom_ids:
        raise ValueError("preprocessing_handoff_source_partition_mismatch")
    if packets.primary_focus_atom_ids != plan.primary_atom_ids:
        raise ValueError("preprocessing_handoff_packet_source_partition_mismatch")
    if len(packets.packets) != len(plan.segments):
        raise ValueError("preprocessing_handoff_packet_segment_count_mismatch")

    atoms = {atom.atom_id: atom for atom in source.atoms}
    units: list[GraphPrimaryCodingUnit] = []
    for segment, packet in zip(plan.segments, packets.packets, strict=True):
        if (
            packet.focus_segment_id != segment.segment_id
            or packet.focus_atom_ids != segment.atom_ids
            or packet.exact_focus_text != segment.exact_text
            or packet.focus_text_sha256 != segment.text_sha256
            or packet.narrator != segment.narrator
        ):
            raise ValueError("preprocessing_handoff_packet_focus_join_mismatch")
        referenced_atom_ids = set(segment.dependency_atom_ids) | {
            atom_id
            for candidate in segment.narrator.candidates
            for atom_id in candidate.supporting_atom_ids
        }
        if referenced_atom_ids - atoms.keys():
            raise ValueError("preprocessing_handoff_segment_context_atom_unknown")
        expected_reason_by_atom: dict[
            str,
            Literal["provider_dependency", "narrator_evidence"],
        ] = {}
        for atom_id in segment.dependency_atom_ids:
            if atom_id not in segment.atom_ids:
                expected_reason_by_atom[atom_id] = "provider_dependency"
        for candidate in segment.narrator.candidates:
            for atom_id in candidate.supporting_atom_ids:
                if atom_id not in segment.atom_ids:
                    expected_reason_by_atom[atom_id] = "narrator_evidence"
        expected_context = tuple(
            (atom.atom_id, expected_reason_by_atom[atom.atom_id])
            for atom in source.atoms
            if atom.atom_id in expected_reason_by_atom
        )
        actual_context = tuple(
            (context.atom_id, context.reason)
            for context in packet.reused_context
        )
        if actual_context != expected_context:
            raise ValueError("preprocessing_handoff_context_selection_mismatch")
        contexts: list[CodingContext] = []
        for context in packet.reused_context:
            source_atom = atoms.get(context.atom_id)
            if source_atom is None:
                raise ValueError("preprocessing_handoff_context_atom_unknown")
            if (
                context.unit_kind != source_atom.unit_kind
                or context.text_origin != source_atom.text_origin
                or context.locator != source_atom.locator
                or context.exact_text != source_atom.exact_text
                or context.text_sha256 != source_atom.text_sha256
            ):
                raise ValueError("preprocessing_handoff_context_atom_join_mismatch")
            contexts.append(
                CodingContext(
                    source_unit_id=context.atom_id,
                    relationship=context.reason,
                    text=context.exact_text,
                )
            )
        speaker = _resolved_speaker(segment.narrator)
        units.append(
            GraphPrimaryCodingUnit(
                unit_id=segment.segment_id,
                doc_id=source.source_document_id,
                primary_text=segment.exact_text,
                source_atom_ids=segment.atom_ids,
                context_packet_id=packet.packet_id,
                source_document_atom_ids=source_atom_ids,
                speaker=speaker,
                context=tuple(contexts),
            )
        )
    return PreprocessingHandoffV1(
        source_document=source,
        segmentation_plan=plan,
        context_packets=packets,
        units=tuple(units),
    )


def load_preprocessing_handoff_v1(
    source_document_file: Path | str,
    segmentation_plan_file: Path | str,
    context_packets_file: Path | str,
) -> PreprocessingHandoffV1:
    """Load three JSON objects and compile their exact cross-artifact handoff."""
    return compile_preprocessing_handoff_v1(
        _read_json_object(Path(source_document_file)),
        _read_json_object(Path(segmentation_plan_file)),
        _read_json_object(Path(context_packets_file)),
    )


def _resolved_speaker(narrator: HandoffNarratorBindingV1) -> str:
    if narrator.status != "resolved":
        return ""
    return next(
        candidate.name
        for candidate in narrator.candidates
        if candidate.candidate_id == narrator.selected_candidate_id
    )


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read preprocessing handoff JSON: {path}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"Preprocessing handoff artifact must be an object: {path}")
    return value
