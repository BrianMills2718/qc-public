#!/usr/bin/env python3
"""Execute and score the exact Plan #333 Packet 4.7b condition."""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_participant_focus_execution import (
    certify_packet47_route_readiness,
    execute_packet47_model_output,
    freeze_packet47_model_output,
    read_packet47_execution_ledger,
    score_packet47_execution,
    verify_packet47_execution_artifacts,
)
from qc_clean.core.open_science_participant_focus_replay import (
    compile_packet47a,
    verify_packet47a_artifacts,
    write_packet47a_artifacts,
)


async def _run(args: argparse.Namespace) -> None:
    output_root = args.output_dir.resolve()
    preflight_dir = output_root / "preflight"
    execution_dir = output_root / "execution"
    compilation = compile_packet47a(
        state_path=args.state.resolve(),
        human_package_path=args.human_package.resolve(),
        downloads_dir=args.downloads_dir.resolve(),
        bundles_root=args.bundles_root.resolve(),
    )
    write_packet47a_artifacts(compilation, output_dir=preflight_dir)
    if verify_packet47a_artifacts(preflight_dir) != compilation.preflight:
        raise ValueError("packet47_saved_preflight_mismatch")
    readiness = certify_packet47_route_readiness()
    run = await execute_packet47_model_output(compilation)
    _frozen, candidate = freeze_packet47_model_output(
        compilation=compilation,
        run=run,
        route_readiness=readiness,
        preflight_path=preflight_dir / "preflight.json",
        output_dir=execution_dir,
    )
    ledger = read_packet47_execution_ledger(
        observability_db=args.observability_db.resolve(),
        trace_id=compilation.preflight.trace_id,
        expected_calls=compilation.preflight.expected_call_count,
    )
    result = score_packet47_execution(
        compilation=compilation,
        route_readiness=readiness,
        candidate_state=candidate,
        human_package_path=args.human_package.resolve(),
        ledger=ledger,
        output_dir=execution_dir,
    )
    verify_packet47_execution_artifacts(execution_dir)
    metrics = result.candidate.character_union
    print("Packet 4.7b execution and scoring passed all structural controls")
    print(f"  calls/retries: {result.ledger.successful_call_count}/{result.ledger.retry_count}")
    print(f"  observed cost: ${result.ledger.cost_usd:.8f}")
    print(
        "  recall/precision/iou: "
        f"{metrics.recall:.6f}/{metrics.precision:.6f}/{metrics.iou:.6f}"
    )
    print(
        "  system-only characters: "
        f"{result.candidate_system_only_chars} ({result.system_only_chars_delta:+d})"
    )
    print(f"  proposed decision: {result.proposed_decision}")
    print(f"  output: {output_root}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--human-package", type=Path, required=True)
    parser.add_argument("--downloads-dir", type=Path, required=True)
    parser.add_argument("--bundles-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument(
        "--observability-db",
        type=Path,
        default=Path.home() / "projects" / "data" / "llm_observability.db",
    )
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
