"""Resolve and verify the external governed inputs for F1 measurement.

The loader reads exact source views only for the duration of a run.  Returned
portable metadata contains hashes and window identities, never source text.
Unreviewed DOJ OCR remains loadable for denominator accounting but is marked
ineligible for coding until a separate page-review step changes its authority.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any, Literal

import yaml  # type: ignore[import-untyped]
from pydantic import Field

from qc_clean.core.f1_framing import (
    F1_FUNCTIONS,
    F1_RESOURCES,
    F1ResourceId,
    SourceWindowRef,
    StrictModel,
    window_denominator_sha256,
)

_SHA256_PATTERN = r"^[0-9a-f]{64}$"


@dataclass(frozen=True)
class LoadedWindow:
    """Hold verified source text transiently beside its portable reference."""

    ref: SourceWindowRef
    text: str


@dataclass(frozen=True)
class LoadedInstrument:
    """Group every verified window belonging to one F1 instrument."""

    resource_id: F1ResourceId
    windows: tuple[LoadedWindow, ...]
    coding_allowed: bool
    coding_blocker: str | None


@dataclass(frozen=True)
class LoadedF1Inputs:
    """Carry exact input identities plus transient source text into the runner."""

    packet_id: str
    packet_sha256: str
    study_id: str
    study_specification_sha256: str
    theory_artifact_id: str
    theory_artifact_sha256: str
    windows_sha256: str
    instruments: tuple[LoadedInstrument, ...]


class InstrumentInputClosure(StrictModel):
    """Record one instrument's denominator without retaining its content."""

    resource_id: F1ResourceId
    window_count: int = Field(gt=0)
    window_denominator_sha256: str = Field(pattern=_SHA256_PATTERN)
    coding_allowed: bool
    coding_blocker: str | None


class F1InputClosureManifest(StrictModel):
    """Portable proof that all F1 input identities closed before measurement."""

    schema_version: Literal[1]
    packet_id: Literal["css-s0-iran-election-2024-framing-v3-frozen-1"]
    packet_sha256: str = Field(pattern=_SHA256_PATTERN)
    study_id: Literal["css-iran-election-2024-framing"]
    study_specification_sha256: str = Field(pattern=_SHA256_PATTERN)
    theory_artifact_id: Literal["tf-op-framing-theory-entman-1993-f1-v1"]
    theory_artifact_sha256: str = Field(pattern=_SHA256_PATTERN)
    windows_sha256: str = Field(pattern=_SHA256_PATTERN)
    functions: list[Literal[
        "problem_definition",
        "causal_diagnosis",
        "moral_evaluation",
        "treatment_recommendation",
    ]]
    instruments: list[InstrumentInputClosure]
    restricted_source_bytes_included: Literal[False]


def _sha256(path: Path) -> str:
    """Return the exact digest for a required file."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load_yaml(path: Path) -> dict[str, Any]:
    """Load a YAML object or fail loudly."""

    value = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a YAML object")
    return value


def _load_json(path: Path) -> dict[str, Any]:
    """Load a JSON object or fail loudly."""

    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _one(rows: list[dict[str, Any]], field: str, expected: str) -> dict[str, Any]:
    """Resolve exactly one identity-bearing record."""

    matches = [row for row in rows if row.get(field) == expected]
    if len(matches) != 1:
        raise ValueError(f"expected one {field}={expected!r}; found {len(matches)}")
    return matches[0]


def _window_text(*, window: dict[str, Any], view_text: str) -> str:
    """Reconstruct one exact paragraph or OCR-page window."""

    locator_kind = window.get("locator_kind")
    locator_value = str(window.get("locator_value"))
    if locator_kind == "paragraph":
        parts = view_text.split("\n\n")
        index = int(locator_value) - 1
        if index < 0 or index >= len(parts):
            raise ValueError(f"paragraph locator {locator_value} is out of range")
        # The frozen registry hashes bounded paragraph content, excluding the
        # view file's terminal newline.  Strip only at the locator boundary so
        # the reconstructed bytes match that governed denominator exactly.
        return parts[index].strip()
    if locator_kind == "pdf_page_ocr":
        parts = re.split(r"^--- PAGE (\d+) ---\n", view_text, flags=re.MULTILINE)
        pages = dict(zip(parts[1::2], parts[2::2], strict=True))
        if locator_value not in pages:
            raise ValueError(f"OCR page locator {locator_value} is absent")
        return pages[locator_value].strip()
    raise ValueError(f"unsupported F1 locator kind {locator_kind!r}")


def load_f1_inputs(
    *,
    source_packet_path: Path,
    study_specification_path: Path,
    source_windows_path: Path,
    theory_artifact_path: Path,
) -> LoadedF1Inputs:
    """Verify the frozen packet, theory export, views, and all 74 windows."""

    packet = _load_yaml(source_packet_path)
    study = _load_yaml(study_specification_path)
    windows_doc = _load_json(source_windows_path)
    theory = _load_json(theory_artifact_path)

    packet_sha = _sha256(source_packet_path)
    study_sha = _sha256(study_specification_path)
    windows_sha = _sha256(source_windows_path)
    theory_sha = _sha256(theory_artifact_path)
    if packet.get("packet_status") != "frozen" or packet.get("analysis_performed") is not False:
        raise ValueError("F1 packet must be frozen and pre-analysis")
    if packet.get("study_specification_sha256") != study_sha:
        raise ValueError("study specification hash does not match the packet")
    if packet.get("windows_sha256") != windows_sha:
        raise ValueError("source-window registry hash does not match the packet")
    if study.get("status") != "frozen" or study.get("analysis_performed") is not False:
        raise ValueError("F1 study must be frozen and pre-analysis")
    if theory.get("artifact_id") != "tf-op-framing-theory-entman-1993-f1-v1":
        raise ValueError("wrong Theory Forge artifact")
    theory_binding = theory.get("study_binding")
    if not isinstance(theory_binding, dict):
        raise ValueError("Theory Forge artifact lacks a study binding")
    if theory_binding.get("packet_id") != packet.get("packet_id"):
        raise ValueError("Theory Forge artifact binds another packet")
    if theory_binding.get("packet_sha256") != packet_sha:
        raise ValueError("Theory Forge artifact packet digest is stale or substituted")
    functions = theory.get("framing_functions")
    if not isinstance(functions, list) or {
        row.get("function_id") for row in functions if isinstance(row, dict)
    } != set(F1_FUNCTIONS):
        raise ValueError("Theory Forge artifact must expose exactly four F1 functions")

    source_views = packet.get("source_views")
    raw_windows = windows_doc.get("windows")
    if not isinstance(source_views, list) or not isinstance(raw_windows, list):
        raise ValueError("packet views and source windows must be arrays")
    packet_root = source_packet_path.parent
    views_by_id: dict[str, tuple[dict[str, Any], str]] = {}
    for view in source_views:
        storage_ref = view.get("storage_ref")
        if not isinstance(storage_ref, str):
            raise ValueError("every F1 source view must have managed storage")
        view_path = packet_root / storage_ref
        if _sha256(view_path) != view.get("sha256"):
            raise ValueError(f"source view bytes do not match {view.get('source_view_version_id')}")
        views_by_id[str(view.get("source_view_version_id"))] = (
            view,
            view_path.read_text(encoding="utf-8"),
        )

    instruments: list[LoadedInstrument] = []
    for resource_id in F1_RESOURCES:
        resource_windows = [row for row in raw_windows if row.get("resource_id") == resource_id]
        if not resource_windows:
            raise ValueError(f"no windows found for {resource_id}")
        loaded: list[LoadedWindow] = []
        for row in resource_windows:
            view_id = str(row.get("source_view_version_id"))
            if view_id not in views_by_id:
                raise ValueError(f"window references unknown view {view_id}")
            view, view_text = views_by_id[view_id]
            text = _window_text(window=row, view_text=view_text)
            if hashlib.sha256(text.encode()).hexdigest() != row.get("extracted_text_sha256"):
                raise ValueError(f"window text digest mismatch for {row.get('window_id')}")
            if len(text) != row.get("character_length"):
                raise ValueError(f"window length mismatch for {row.get('window_id')}")
            unreviewed_ocr = view.get("review_status") == "unreviewed"
            loaded.append(
                LoadedWindow(
                    ref=SourceWindowRef(
                        window_id=row.get("window_id"),
                        resource_id=resource_id,
                        source_artifact_version_id=row.get("source_artifact_version_id"),
                        source_artifact_sha256=row.get("source_artifact_sha256"),
                        source_view_version_id=view_id,
                        source_view_sha256=row.get("source_view_sha256"),
                        extracted_text_sha256=row.get("extracted_text_sha256"),
                        review_status=(
                            "unreviewed_ocr" if unreviewed_ocr else "verified_derived_text"
                        ),
                    ),
                    text=text,
                )
            )
        coding_allowed = all(row.ref.review_status == "verified_derived_text" for row in loaded)
        instruments.append(
            LoadedInstrument(
                resource_id=resource_id,
                windows=tuple(loaded),
                coding_allowed=coding_allowed,
                coding_blocker=(
                    None
                    if coding_allowed
                    else "The only available source view is unreviewed OCR; emit not_observable."
                ),
            )
        )
    return LoadedF1Inputs(
        packet_id=str(packet.get("packet_id")),
        packet_sha256=packet_sha,
        study_id=str(study.get("study_id")),
        study_specification_sha256=study_sha,
        theory_artifact_id=str(theory.get("artifact_id")),
        theory_artifact_sha256=theory_sha,
        windows_sha256=windows_sha,
        instruments=tuple(instruments),
    )


def input_closure_manifest(inputs: LoadedF1Inputs) -> F1InputClosureManifest:
    """Project verified transient inputs into a content-free portable manifest."""

    return F1InputClosureManifest.model_validate(
        {
            "schema_version": 1,
            "packet_id": inputs.packet_id,
            "packet_sha256": inputs.packet_sha256,
            "study_id": inputs.study_id,
            "study_specification_sha256": inputs.study_specification_sha256,
            "theory_artifact_id": inputs.theory_artifact_id,
            "theory_artifact_sha256": inputs.theory_artifact_sha256,
            "windows_sha256": inputs.windows_sha256,
            "functions": list(F1_FUNCTIONS),
            "instruments": [
                {
                    "resource_id": instrument.resource_id,
                    "window_count": len(instrument.windows),
                    "window_denominator_sha256": window_denominator_sha256(
                        [row.ref.window_id for row in instrument.windows]
                    ),
                    "coding_allowed": instrument.coding_allowed,
                    "coding_blocker": instrument.coding_blocker,
                }
                for instrument in inputs.instruments
            ],
            "restricted_source_bytes_included": False,
        }
    )
