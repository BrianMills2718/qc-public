#!/usr/bin/env python3
"""Freeze Plan #339's two anonymous comparison packets without model calls."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.goal_aware_evaluation import (
    GoalAwareEvaluationProtocol,
    BlindAnalysisPacket,
    build_human_blind_packet,
    build_system_blind_packet,
    canonical_sha256,
)
from qc_clean.core.open_science_interview_comparator import HumanAnalysisPackage
from qc_clean.schemas.domain import ProjectState


SAMPLE_SEED = "plan339-open-science-packet-sampling-v1"


def build_comparison(root: Path, *, sample_seed: str = SAMPLE_SEED) -> dict[str, Any]:
    """Build anonymous packets and custody receipts from immutable v8 inputs."""
    if sample_seed != SAMPLE_SEED:
        raise ValueError("Plan #339 packet sampling seed is frozen")
    protocol = GoalAwareEvaluationProtocol.model_validate_json(
        _read(root / "protocol.json")
    )
    protocol_sha = canonical_sha256(protocol)
    source_state = ProjectState.model_validate_json(_read(root / "source_state_goal_configured.json"))
    system_state = ProjectState.model_validate_json(_read(root / "system_state.json"))
    human = HumanAnalysisPackage.model_validate_json(
        _read(root / "sealed_comparator" / "human_analysis.json")
    )
    source_manifest = _json(root / "sealed_comparator" / "source_manifest.json")
    system_manifest = _json(root / "system_run_manifest.json")

    if canonical_sha256(system_state) != system_manifest["system_state_sha256"]:
        raise ValueError("System state canonical hash does not match system run manifest")
    parent_protocol_sha = _revision_parent_protocol_sha(root)
    if system_manifest["protocol_sha256"] not in {protocol_sha, parent_protocol_sha}:
        raise ValueError("System run manifest does not match this protocol or its declared parent")
    outputs = source_manifest.get("outputs") or {}
    if canonical_sha256(human) != outputs.get("human_analysis_sha256"):
        raise ValueError("Human analysis canonical hash does not match source manifest")
    if human.corpus_sha256 != protocol.corpus_sha256 or outputs.get("corpus_sha256") != protocol.corpus_sha256:
        raise ValueError("Human package/source manifest corpus does not match protocol")
    if system_state.last_run_analytic_goal is None or system_state.last_run_analytic_goal.goal_sha256 != protocol.analytic_goal_sha256:
        raise ValueError("System state does not retain the frozen analytic goal")

    human_packet = build_human_blind_packet(
        source_state, human, packet_id="unassigned", analytic_goal_sha256=protocol.analytic_goal_sha256,
        corpus_sha256=protocol.corpus_sha256, sample_seed=sample_seed,
    )
    system_packet = build_system_blind_packet(
        system_state, packet_id="unassigned", analytic_goal_sha256=protocol.analytic_goal_sha256,
        corpus_sha256=protocol.corpus_sha256, sample_seed=sample_seed,
    )
    # A deterministic permutation prevents a human choice at the custody boundary.
    human_first = int(hashlib.sha256(f"{protocol_sha}|{sample_seed}".encode()).hexdigest(), 16) % 2 == 0
    assigned = [("human", human_packet), ("system", system_packet)] if human_first else [("system", system_packet), ("human", human_packet)]
    packets: dict[str, BlindAnalysisPacket] = {}
    custody: dict[str, str] = {}
    for candidate, (origin, packet) in zip(("candidate-a", "candidate-b"), assigned, strict=True):
        packets[candidate] = packet.model_copy(update={"packet_id": candidate})
        custody[candidate] = origin
    for packet in packets.values():
        BlindAnalysisPacket.model_validate(packet.model_dump(mode="json"))

    packet_payloads = {name: packet.model_dump(mode="json") for name, packet in packets.items()}
    packet_hashes = {name: canonical_sha256(packet) for name, packet in packets.items()}
    manifest = {
        "schema_version": 1,
        "protocol_sha256": protocol_sha,
        "system_condition_protocol_sha256": system_manifest["protocol_sha256"],
        "sample_seed": sample_seed,
        "analytic_goal_sha256": protocol.analytic_goal_sha256,
        "corpus_sha256": protocol.corpus_sha256,
        "human_package_sha256": canonical_sha256(human),
        "system_state_sha256": canonical_sha256(system_state),
        "packet_sha256": packet_hashes,
        "category_counts": {name: len(packet.categories) for name, packet in packets.items()},
        "application_counts": {name: sum(category.application_count for category in packet.categories) for name, packet in packets.items()},
        "document_counts": {
            "candidate-a": len(source_state.corpus.documents),
            "candidate-b": len(system_state.corpus.documents),
        },
    }
    custody_manifest = {
        "schema_version": 1,
        "protocol_sha256": protocol_sha,
        "sample_seed": sample_seed,
        "candidate_origins": custody,
        "packet_sha256": packet_hashes,
    }
    comparison = root / "comparison"
    writes = {
        comparison / "candidate-a.packet.json": packet_payloads["candidate-a"],
        comparison / "candidate-b.packet.json": packet_payloads["candidate-b"],
        comparison / "packet_manifest.json": manifest,
        comparison / "custody_manifest.json": custody_manifest,
    }
    _atomic_write_all(writes)
    return manifest


def _read(path: Path) -> str:
    if not path.is_file():
        raise FileNotFoundError(f"Required frozen input is missing: {path}")
    return path.read_text(encoding="utf-8")


def _json(path: Path) -> dict[str, Any]:
    value = json.loads(_read(path))
    if not isinstance(value, dict):
        raise ValueError(f"Expected JSON object: {path}")
    return value


def _revision_parent_protocol_sha(root: Path) -> str:
    """Return the v8 parent identity only for an explicit renderer-only revision."""
    revision_path = root / "protocol_revision.json"
    if not revision_path.exists():
        return ""
    revision = _json(revision_path)
    if revision.get("authorized_change") not in {
        "common_renderer_route_only",
        "common_renderer_route_and_judge_trace",
    }:
        raise ValueError("Unsupported Plan #339 protocol revision type")
    parent = revision.get("parent_protocol_sha256")
    if not isinstance(parent, str) or len(parent) != 64:
        raise ValueError("Protocol revision lacks a valid parent protocol hash")
    return parent


def _atomic_write_all(writes: dict[Path, Any]) -> None:
    temporary: list[tuple[Path, Path]] = []
    try:
        for destination, payload in writes.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            staged = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
            staged.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            temporary.append((staged, destination))
        for staged, destination in temporary:
            staged.replace(destination)
    finally:
        for staged, _destination in temporary:
            if staged.exists():
                staged.unlink()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evaluation-dir", type=Path, default=Path("test_output/plan339/open_science_goal_aware_v8"))
    args = parser.parse_args()
    print(json.dumps(build_comparison(args.evaluation_dir.resolve()), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
