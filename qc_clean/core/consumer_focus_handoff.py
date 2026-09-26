"""Strict data-only ingress for source-complete, target-explicit focus bundles."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.preprocessing_handoff import HandoffAtomicSourceDocumentV1
from qc_clean.core.thematic_coverage import CodingContext, GraphPrimaryCodingUnit


def _sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha256_text(value: str) -> str:
    return _sha256_bytes(value.encode("utf-8"))


def _canonical_sha(value: object) -> str:
    return _sha256_bytes(
        json.dumps(
            value,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        ).encode("utf-8")
    )


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


FocusBoundaryReasonV1 = Literal[
    "document_start",
    "speaker_turn",
    "section",
    "thread",
    "semantic_boundary",
    "size_limit",
    "continuation",
    "explicit_policy",
]


class HandoffConsumerFocusPolicyV1(_StrictModel):
    schema_version: Literal["consumer-focus-policy-v1"]
    policy_name: str = Field(min_length=1)
    consumer_profile_name: Literal["qualitative_coding"]
    construction_kind: Literal[
        "source_structure",
        "deterministic_policy",
        "model_proposal",
    ]
    atom_separator: Literal["\n"]
    policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _policy_replays(self) -> "HandoffConsumerFocusPolicyV1":
        payload = self.model_dump(mode="json", exclude={"policy_digest"})
        if _canonical_sha(payload) != self.policy_digest:
            raise ValueError("consumer_focus_handoff_policy_digest_mismatch")
        return self


class HandoffConsumerFocusUnitV1(_StrictModel):
    focus_unit_id: str = Field(pattern=r"^focus1_[0-9a-f]{24}$")
    ordinal: int = Field(ge=1)
    disposition: Literal["target", "non_target_context"]
    atom_ids: tuple[str, ...] = Field(min_length=1)
    label: str = Field(min_length=1)
    speaker: str
    boundary_reason: FocusBoundaryReasonV1
    continues_previous: bool
    exact_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    rationale: str = Field(min_length=1)
    focus_unit_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _focus_unit_replays(self) -> "HandoffConsumerFocusUnitV1":
        if len(self.atom_ids) != len(set(self.atom_ids)):
            raise ValueError("consumer_focus_handoff_unit_atom_duplicated")
        if _sha256_text(self.exact_text) != self.text_sha256:
            raise ValueError("consumer_focus_handoff_unit_text_digest_mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"focus_unit_id", "focus_unit_digest"},
        )
        if _canonical_sha(payload) != self.focus_unit_digest:
            raise ValueError("consumer_focus_handoff_unit_digest_mismatch")
        if self.focus_unit_id != f"focus1_{self.focus_unit_digest[:24]}":
            raise ValueError("consumer_focus_handoff_unit_id_mismatch")
        return self


class HandoffConsumerFocusViewV1(_StrictModel):
    schema_version: Literal["consumer-focus-view-v1"]
    focus_view_id: str = Field(pattern=r"^focusview1_[0-9a-f]{24}$")
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    policy: HandoffConsumerFocusPolicyV1
    focus_units: tuple[HandoffConsumerFocusUnitV1, ...] = Field(min_length=1)
    source_atom_ids: tuple[str, ...] = Field(min_length=1)
    target_focus_unit_ids: tuple[str, ...] = Field(min_length=1)
    non_target_focus_unit_ids: tuple[str, ...]
    focus_view_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _focus_view_replays(self) -> "HandoffConsumerFocusViewV1":
        if tuple(unit.ordinal for unit in self.focus_units) != tuple(
            range(1, len(self.focus_units) + 1)
        ):
            raise ValueError("consumer_focus_handoff_unit_order_mismatch")
        flattened = tuple(
            atom_id for unit in self.focus_units for atom_id in unit.atom_ids
        )
        if flattened != self.source_atom_ids or len(flattened) != len(set(flattened)):
            raise ValueError("consumer_focus_handoff_atom_partition_mismatch")
        expected_targets = tuple(
            unit.focus_unit_id
            for unit in self.focus_units
            if unit.disposition == "target"
        )
        expected_non_targets = tuple(
            unit.focus_unit_id
            for unit in self.focus_units
            if unit.disposition == "non_target_context"
        )
        if self.target_focus_unit_ids != expected_targets:
            raise ValueError("consumer_focus_handoff_target_index_mismatch")
        if self.non_target_focus_unit_ids != expected_non_targets:
            raise ValueError("consumer_focus_handoff_non_target_index_mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"focus_view_id", "focus_view_digest"},
        )
        if _canonical_sha(payload) != self.focus_view_digest:
            raise ValueError("consumer_focus_handoff_view_digest_mismatch")
        if self.focus_view_id != f"focusview1_{self.focus_view_digest[:24]}":
            raise ValueError("consumer_focus_handoff_view_id_mismatch")
        return self


ContextRelationshipV1 = Literal[
    "preceding_question",
    "continuation",
    "thread_parent",
    "reply_to",
    "quotation",
    "reference",
    "speaker_evidence",
    "explicit_context",
]
ContextSelectorKindV1 = Literal[
    "adjacent_source",
    "structural_relation",
    "reference_resolution",
    "explicit_policy",
    "model_proposal",
]


class HandoffContextSelectionPolicyV1(_StrictModel):
    schema_version: Literal["context-selection-policy-v1"]
    policy_name: str = Field(min_length=1)
    consumer_profile_name: Literal["qualitative_coding"]
    allowed_relationships: tuple[ContextRelationshipV1, ...]
    allowed_selector_kinds: tuple[ContextSelectorKindV1, ...]
    max_context_atoms: int = Field(ge=0, le=512)
    max_context_chars: int = Field(ge=0)
    ordering: Literal["source_order"]
    summary_policy: Literal["none"]
    policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _selection_policy_replays(self) -> "HandoffContextSelectionPolicyV1":
        if len(self.allowed_relationships) != len(set(self.allowed_relationships)):
            raise ValueError("consumer_focus_handoff_relationship_duplicated")
        if len(self.allowed_selector_kinds) != len(set(self.allowed_selector_kinds)):
            raise ValueError("consumer_focus_handoff_selector_kind_duplicated")
        if (self.max_context_atoms == 0) != (self.max_context_chars == 0):
            raise ValueError("consumer_focus_handoff_zero_budgets_must_match")
        payload = self.model_dump(mode="json", exclude={"policy_digest"})
        if _canonical_sha(payload) != self.policy_digest:
            raise ValueError("consumer_focus_handoff_context_policy_digest_mismatch")
        return self


class HandoffSelectedContextAtomV2(_StrictModel):
    atom_id: str = Field(pattern=r"^satom1_[0-9a-f]{24}$")
    relationship: ContextRelationshipV1
    selector_kind: ContextSelectorKindV1
    rationale: str = Field(min_length=1)
    unit_kind: str = Field(min_length=1)
    text_origin: Literal["source_decoded", "derived_ocr"]
    locator: dict[str, Any]
    exact_text: str = Field(min_length=1)
    text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _selected_context_replays(self) -> "HandoffSelectedContextAtomV2":
        if _sha256_text(self.exact_text) != self.text_sha256:
            raise ValueError("consumer_focus_handoff_context_text_digest_mismatch")
        if self.locator.get("locator_kind") != self.unit_kind:
            raise ValueError("consumer_focus_handoff_context_locator_kind_mismatch")
        return self


class HandoffConsumerContextPacketV2(_StrictModel):
    packet_id: str = Field(pattern=r"^cfpacket2_[0-9a-f]{24}$")
    focus_view_id: str = Field(pattern=r"^focusview1_[0-9a-f]{24}$")
    focus_unit_id: str = Field(pattern=r"^focus1_[0-9a-f]{24}$")
    focus_atom_ids: tuple[str, ...] = Field(min_length=1)
    exact_focus_text: str = Field(min_length=1)
    focus_text_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    speaker: str
    selected_context: tuple[HandoffSelectedContextAtomV2, ...]
    summary: None
    packet_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _packet_replays(self) -> "HandoffConsumerContextPacketV2":
        if _sha256_text(self.exact_focus_text) != self.focus_text_sha256:
            raise ValueError("consumer_focus_handoff_focus_text_digest_mismatch")
        context_ids = tuple(item.atom_id for item in self.selected_context)
        if len(context_ids) != len(set(context_ids)):
            raise ValueError("consumer_focus_handoff_context_atom_duplicated")
        if set(context_ids) & set(self.focus_atom_ids):
            raise ValueError("consumer_focus_handoff_context_overlaps_focus")
        payload = self.model_dump(mode="json", exclude={"packet_id", "packet_digest"})
        if _canonical_sha(payload) != self.packet_digest:
            raise ValueError("consumer_focus_handoff_packet_digest_mismatch")
        if self.packet_id != f"cfpacket2_{self.packet_digest[:24]}":
            raise ValueError("consumer_focus_handoff_packet_id_mismatch")
        return self


class HandoffConsumerContextPacketSetV2(_StrictModel):
    schema_version: Literal["consumer-context-packet-set-v2"]
    packet_set_id: str = Field(pattern=r"^cfpktset2_[0-9a-f]{24}$")
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    source_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    focus_view_id: str = Field(pattern=r"^focusview1_[0-9a-f]{24}$")
    policy: HandoffContextSelectionPolicyV1
    packets: tuple[HandoffConsumerContextPacketV2, ...] = Field(min_length=1)
    target_focus_unit_ids: tuple[str, ...] = Field(min_length=1)
    summaries_present: Literal[False]
    packet_set_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _packet_set_replays(self) -> "HandoffConsumerContextPacketSetV2":
        packet_targets = tuple(packet.focus_unit_id for packet in self.packets)
        if packet_targets != self.target_focus_unit_ids:
            raise ValueError("consumer_focus_handoff_packet_targets_mismatch")
        if len(packet_targets) != len(set(packet_targets)):
            raise ValueError("consumer_focus_handoff_packet_target_duplicated")
        if any(packet.focus_view_id != self.focus_view_id for packet in self.packets):
            raise ValueError("consumer_focus_handoff_packet_view_mismatch")
        payload = self.model_dump(
            mode="json",
            exclude={"packet_set_id", "packet_set_digest"},
        )
        if _canonical_sha(payload) != self.packet_set_digest:
            raise ValueError("consumer_focus_handoff_packet_set_digest_mismatch")
        if self.packet_set_id != f"cfpktset2_{self.packet_set_digest[:24]}":
            raise ValueError("consumer_focus_handoff_packet_set_id_mismatch")
        return self


class HandoffConsumerFocusBundleArtifactV1(_StrictModel):
    filename: Literal[
        "source_document.json",
        "consumer_focus_view.json",
        "context_packet_set.json",
    ]
    schema_version: str = Field(min_length=1)
    artifact_id: str = Field(min_length=1)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class HandoffConsumerFocusBundleManifestV1(_StrictModel):
    schema_version: Literal["consumer-focus-bundle-manifest-v1"]
    bundle_id: str = Field(pattern=r"^cfbundle1_[0-9a-f]{24}$")
    source_document_id: str = Field(pattern=r"^srcdoc1_[0-9a-f]{24}$")
    focus_view_id: str = Field(pattern=r"^focusview1_[0-9a-f]{24}$")
    context_packet_set_id: str = Field(pattern=r"^cfpktset2_[0-9a-f]{24}$")
    consumer_profile_name: Literal["qualitative_coding"]
    artifacts: tuple[HandoffConsumerFocusBundleArtifactV1, ...] = Field(min_length=3)
    bundle_digest: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def _manifest_replays(self) -> "HandoffConsumerFocusBundleManifestV1":
        expected_names = (
            "source_document.json",
            "consumer_focus_view.json",
            "context_packet_set.json",
        )
        if tuple(item.filename for item in self.artifacts) != expected_names:
            raise ValueError("consumer_focus_handoff_manifest_order_mismatch")
        payload = self.model_dump(mode="json", exclude={"bundle_id", "bundle_digest"})
        if _canonical_sha(payload) != self.bundle_digest:
            raise ValueError("consumer_focus_handoff_bundle_digest_mismatch")
        if self.bundle_id != f"cfbundle1_{self.bundle_digest[:24]}":
            raise ValueError("consumer_focus_handoff_bundle_id_mismatch")
        return self


@dataclass(frozen=True)
class ConsumerFocusHandoffV2:
    source_document: HandoffAtomicSourceDocumentV1
    focus_view: HandoffConsumerFocusViewV1
    context_packets: HandoffConsumerContextPacketSetV2
    manifest: HandoffConsumerFocusBundleManifestV1
    units: tuple[GraphPrimaryCodingUnit, ...]


def load_consumer_focus_handoff_v2(
    bundle_dir: Path | str,
) -> ConsumerFocusHandoffV2:
    """Load and independently replay one portable V2 consumer-focus bundle."""

    root = Path(bundle_dir)
    manifest = HandoffConsumerFocusBundleManifestV1.model_validate_json(
        _read_bytes(root / "manifest.json")
    )
    expected_files = {
        "manifest.json",
        *(artifact.filename for artifact in manifest.artifacts),
    }
    try:
        actual_files = {path.name for path in root.iterdir() if path.is_file()}
    except OSError as exc:
        raise ValueError(f"Could not list consumer-focus bundle: {root}") from exc
    if actual_files != expected_files:
        raise ValueError("consumer_focus_handoff_file_set_mismatch")
    artifact_bytes: dict[str, bytes] = {}
    for artifact in manifest.artifacts:
        encoded = _read_bytes(root / artifact.filename)
        if _sha256_bytes(encoded) != artifact.sha256:
            raise ValueError(
                f"consumer_focus_handoff_file_digest_mismatch:{artifact.filename}"
            )
        artifact_bytes[artifact.filename] = encoded
    source = HandoffAtomicSourceDocumentV1.model_validate_json(
        artifact_bytes["source_document.json"]
    )
    focus = HandoffConsumerFocusViewV1.model_validate_json(
        artifact_bytes["consumer_focus_view.json"]
    )
    packets = HandoffConsumerContextPacketSetV2.model_validate_json(
        artifact_bytes["context_packet_set.json"]
    )
    return _compile_handoff(source, focus, packets, manifest)


def _compile_handoff(
    source: HandoffAtomicSourceDocumentV1,
    focus: HandoffConsumerFocusViewV1,
    packets: HandoffConsumerContextPacketSetV2,
    manifest: HandoffConsumerFocusBundleManifestV1,
) -> ConsumerFocusHandoffV2:
    if (
        focus.source_document_id != source.source_document_id
        or packets.source_document_id != source.source_document_id
        or manifest.source_document_id != source.source_document_id
    ):
        raise ValueError("consumer_focus_handoff_source_join_mismatch")
    if (
        focus.source_digest != source.source_digest
        or packets.source_digest != source.source_digest
    ):
        raise ValueError("consumer_focus_handoff_source_digest_join_mismatch")
    if (
        packets.focus_view_id != focus.focus_view_id
        or manifest.focus_view_id != focus.focus_view_id
    ):
        raise ValueError("consumer_focus_handoff_view_join_mismatch")
    if manifest.context_packet_set_id != packets.packet_set_id:
        raise ValueError("consumer_focus_handoff_packet_set_join_mismatch")
    profiles = {
        focus.policy.consumer_profile_name,
        packets.policy.consumer_profile_name,
        manifest.consumer_profile_name,
    }
    if len(profiles) != 1:
        raise ValueError("consumer_focus_handoff_profile_join_mismatch")
    source_atom_ids = tuple(atom.atom_id for atom in source.atoms)
    if focus.source_atom_ids != source_atom_ids:
        raise ValueError("consumer_focus_handoff_source_partition_mismatch")
    if packets.target_focus_unit_ids != focus.target_focus_unit_ids:
        raise ValueError("consumer_focus_handoff_target_join_mismatch")
    expected_artifacts = (
        (source.schema_version, source.source_document_id),
        (focus.schema_version, focus.focus_view_id),
        (packets.schema_version, packets.packet_set_id),
    )
    actual_artifacts = tuple(
        (artifact.schema_version, artifact.artifact_id)
        for artifact in manifest.artifacts
    )
    if actual_artifacts != expected_artifacts:
        raise ValueError("consumer_focus_handoff_manifest_artifact_join_mismatch")

    atoms = {atom.atom_id: atom for atom in source.atoms}
    atom_ordinals = {atom.atom_id: atom.ordinal for atom in source.atoms}
    focus_units = {unit.focus_unit_id: unit for unit in focus.focus_units}
    units: list[GraphPrimaryCodingUnit] = []
    for packet in packets.packets:
        focus_unit = focus_units[packet.focus_unit_id]
        if (
            focus_unit.disposition != "target"
            or packet.focus_atom_ids != focus_unit.atom_ids
            or packet.exact_focus_text != focus_unit.exact_text
            or packet.focus_text_sha256 != focus_unit.text_sha256
            or packet.speaker != focus_unit.speaker
        ):
            raise ValueError("consumer_focus_handoff_packet_focus_join_mismatch")
        expected_text = focus.policy.atom_separator.join(
            atoms[atom_id].exact_text for atom_id in focus_unit.atom_ids
        )
        if focus_unit.exact_text != expected_text:
            raise ValueError("consumer_focus_handoff_focus_source_text_mismatch")
        context_ids = tuple(item.atom_id for item in packet.selected_context)
        if set(context_ids) - set(atom_ordinals):
            raise ValueError("consumer_focus_handoff_context_atom_unknown")
        if context_ids != tuple(sorted(context_ids, key=atom_ordinals.__getitem__)):
            raise ValueError("consumer_focus_handoff_context_order_mismatch")
        if len(context_ids) > packets.policy.max_context_atoms:
            raise ValueError("consumer_focus_handoff_context_atom_budget_exceeded")
        context_chars = sum(
            len(item.exact_text) for item in packet.selected_context
        )
        if context_chars > packets.policy.max_context_chars:
            raise ValueError("consumer_focus_handoff_context_character_budget_exceeded")
        contexts: list[CodingContext] = []
        for item in packet.selected_context:
            source_atom = atoms.get(item.atom_id)
            if source_atom is None:
                raise ValueError("consumer_focus_handoff_context_atom_unknown")
            if item.relationship not in packets.policy.allowed_relationships:
                raise ValueError("consumer_focus_handoff_context_relationship_not_allowed")
            if item.selector_kind not in packets.policy.allowed_selector_kinds:
                raise ValueError("consumer_focus_handoff_context_selector_not_allowed")
            if item.atom_id in focus_unit.atom_ids:
                raise ValueError("consumer_focus_handoff_context_overlaps_focus")
            if (
                item.unit_kind != source_atom.unit_kind
                or item.text_origin != source_atom.text_origin
                or item.locator != source_atom.locator
                or item.exact_text != source_atom.exact_text
                or item.text_sha256 != source_atom.text_sha256
            ):
                raise ValueError("consumer_focus_handoff_context_source_join_mismatch")
            contexts.append(
                CodingContext(
                    source_unit_id=item.atom_id,
                    relationship=item.relationship,
                    text=item.exact_text,
                )
            )
        units.append(
            GraphPrimaryCodingUnit(
                unit_id=focus_unit.focus_unit_id,
                doc_id=source.source_document_id,
                primary_text=focus_unit.exact_text,
                source_atom_ids=focus_unit.atom_ids,
                context_packet_id=packet.packet_id,
                source_document_atom_ids=source_atom_ids,
                speaker=focus_unit.speaker,
                context=tuple(contexts),
            )
        )
    return ConsumerFocusHandoffV2(
        source_document=source,
        focus_view=focus,
        context_packets=packets,
        manifest=manifest,
        units=tuple(units),
    )


def _read_bytes(path: Path) -> bytes:
    try:
        return path.read_bytes()
    except OSError as exc:
        raise ValueError(f"Could not read consumer-focus bundle file: {path}") from exc
