#!/usr/bin/env python3
"""Audit every selected core relationship against both complete endpoint pools."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from qc_clean.core.public_demo import PublicExampleManifest, load_public_example
from qc_clean.core.relationship_consolidation import RelationshipConsolidationCheckpoint
from qc_clean.core.relationship_core import RelationshipCoreCheckpoint
from qc_clean.core.relationship_core_audit import (
    CoreRelationshipAuditEntry,
    CoreRelationshipAuditPackage,
    project_core_relationship_audit_read,
    project_core_relationship_candidate_sets,
    relationship_core_checkpoint_sha256,
)
from qc_clean.core.relationship_discovery import RelationshipDiscoveryCheckpoint
from qc_clean.core.relationship_evidence_audit import (
    validate_relationship_audit_proposal,
)
from scripts.run_public_relationship_evidence_audit import (
    _call_model,
    build_relationship_audit_prompt,
    relationship_audit_output_schema,
    resolve_relationship_audit_aliases,
)


PROMPT_REVISION = "relationship-core-evidence-audit-v1-complete-endpoint-pool"
DEFAULT_MODEL = "codex/gpt-5.6-luna"
DEFAULT_REASONING_EFFORT = "medium"
DEFAULT_TRACE = "qualitative_coding/plan343/relationship-core-audit-v1"


def _write_json(path: Path, payload: object, *, overwrite: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not overwrite:
        raise FileExistsError(f"Refusing to overwrite {path}")
    encoded = (
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_bytes(encoded)
    temporary.replace(path)


def _load_checkpoint(
    args: argparse.Namespace,
    *,
    source_state_sha256: str,
    source_core_sha256: str,
) -> CoreRelationshipAuditPackage:
    if not args.checkpoint.is_file():
        return CoreRelationshipAuditPackage(
            source_state_sha256=source_state_sha256,
            source_core_sha256=source_core_sha256,
            model_name=args.model,
            reasoning_effort=args.reasoning_effort,
            trace_id=args.trace_id,
            prompt_revision=PROMPT_REVISION,
        )
    checkpoint = CoreRelationshipAuditPackage.model_validate_json(
        args.checkpoint.read_bytes()
    )
    expected = (
        source_state_sha256,
        source_core_sha256,
        args.model,
        args.reasoning_effort,
        args.trace_id,
        PROMPT_REVISION,
    )
    actual = (
        checkpoint.source_state_sha256,
        checkpoint.source_core_sha256,
        checkpoint.model_name,
        checkpoint.reasoning_effort,
        checkpoint.trace_id,
        checkpoint.prompt_revision,
    )
    if actual != expected:
        raise ValueError("Core relationship-audit checkpoint does not match this run")
    return checkpoint


async def run(args: argparse.Namespace) -> dict[str, Any]:
    manifest = PublicExampleManifest.model_validate_json(
        (args.package / "public_example.json").read_bytes()
    )
    _, state = load_public_example(args.package)
    discovery = RelationshipDiscoveryCheckpoint.model_validate_json(
        args.discovery.read_bytes()
    )
    consolidation = RelationshipConsolidationCheckpoint.model_validate_json(
        args.consolidation.read_bytes()
    )
    core = RelationshipCoreCheckpoint.model_validate_json(args.core.read_bytes())
    candidate_sets = project_core_relationship_candidate_sets(
        state, discovery, consolidation, core
    )
    core_sha = relationship_core_checkpoint_sha256(core)
    checkpoint = _load_checkpoint(
        args,
        source_state_sha256=manifest.state_sha256,
        source_core_sha256=core_sha,
    )
    completed = {item.relationship_id: item for item in checkpoint.relationship_audits}
    pending = [
        (index, item)
        for index, item in enumerate(candidate_sets, start=1)
        if item.relationship_id not in completed
    ]
    if args.stop_after:
        pending = pending[: args.stop_after]

    async def execute(ordinal: int, candidate_set: Any) -> tuple[Any, Any, str, int]:
        prompt = build_relationship_audit_prompt(candidate_set)
        trace_id = f"{args.trace_id}/{ordinal:03d}"
        parsed, metadata = await _call_model(
            args,
            prompt,
            response_model=relationship_audit_output_schema(candidate_set),
            trace_id=trace_id,
        )
        audit = validate_relationship_audit_proposal(
            candidate_set,
            resolve_relationship_audit_aliases(candidate_set, parsed),
        )
        return audit, metadata, trace_id, len(prompt)

    new_calls: list[dict[str, Any]] = []
    for start in range(0, len(pending), args.concurrency):
        batch = pending[start : start + args.concurrency]
        results = await asyncio.gather(
            *(
                execute(ordinal, candidate_set)
                for ordinal, candidate_set in batch
            ),
            return_exceptions=True,
        )
        errors: list[BaseException] = []
        for result in results:
            if isinstance(result, BaseException):
                errors.append(result)
                continue
            audit, metadata, trace_id, prompt_characters = result
            entry = CoreRelationshipAuditEntry(
                relationship_id=audit.relationship_id,
                candidate_set_sha256=audit.candidate_set_sha256,
                supporting_passage_ids=audit.supporting_passage_ids,
                qualifying_passage_ids=audit.qualifying_passage_ids,
                contradictory_passage_ids=audit.contradictory_passage_ids,
                logical_call_id=metadata.logical_call_id,
                trace_id=trace_id,
            )
            completed[entry.relationship_id] = entry
            row = {
                "relationship_id": entry.relationship_id,
                "logical_call_id": entry.logical_call_id,
                "trace_id": trace_id,
                "candidate_passages": len(
                    next(
                        item.passages
                        for item in candidate_sets
                        if item.relationship_id == entry.relationship_id
                    )
                ),
                "supporting": len(entry.supporting_passage_ids),
                "qualifying": len(entry.qualifying_passage_ids),
                "contradictory": len(entry.contradictory_passage_ids),
                "prompt_characters": prompt_characters,
                "observed_cost_usd": metadata.cost,
                "observed_usage": metadata.usage,
            }
            new_calls.append(row)
            print(json.dumps(row), file=sys.stderr, flush=True)
        checkpoint = checkpoint.model_copy(
            update={
                "relationship_audits": [
                    completed[item.relationship_id]
                    for item in candidate_sets
                    if item.relationship_id in completed
                ]
            }
        )
        _write_json(
            args.checkpoint, checkpoint.model_dump(mode="json"), overwrite=True
        )
        if errors:
            raise errors[0]
    read = project_core_relationship_audit_read(
        state, discovery, consolidation, core, checkpoint
    )
    return {
        "checkpoint": str(args.checkpoint),
        "coverage": read.model_dump(mode="json"),
        "new_calls": new_calls,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--package", type=Path, default=Path("public_demo_assets/open_science")
    )
    parser.add_argument(
        "--discovery",
        type=Path,
        default=Path("test_output/plan343_relationship_discovery/checkpoint.json"),
    )
    parser.add_argument(
        "--consolidation",
        type=Path,
        default=Path("test_output/plan343_relationship_consolidation/checkpoint.json"),
    )
    parser.add_argument(
        "--core",
        type=Path,
        default=Path("test_output/plan343_relationship_core/checkpoint.json"),
    )
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=Path("test_output/plan343_relationship_core_audit/checkpoint.json"),
    )
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--reasoning-effort", default=DEFAULT_REASONING_EFFORT)
    parser.add_argument("--trace-id", default=DEFAULT_TRACE)
    parser.add_argument("--max-budget", type=float, default=0.5)
    parser.add_argument("--max-tokens", type=int, default=12_000)
    parser.add_argument("--concurrency", type=int, choices=range(1, 4), default=3)
    parser.add_argument("--stop-after", type=int, default=0)
    args = parser.parse_args()
    result = asyncio.run(run(args))
    if args.receipt:
        _write_json(args.receipt, result, overwrite=False)
    print(json.dumps(result, ensure_ascii=False, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
