#!/usr/bin/env python3
"""Build the provider-free Plan #333 Packet 4.7a preflight."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.open_science_participant_focus_replay import (
    compile_packet47a,
    verify_packet47a_artifacts,
    write_packet47a_artifacts,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--human-package", type=Path, required=True)
    parser.add_argument("--downloads-dir", type=Path, required=True)
    parser.add_argument("--bundles-root", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()

    compilation = compile_packet47a(
        state_path=args.state.resolve(),
        human_package_path=args.human_package.resolve(),
        downloads_dir=args.downloads_dir.resolve(),
        bundles_root=args.bundles_root.resolve(),
    )
    write_packet47a_artifacts(compilation, output_dir=args.output_dir.resolve())
    result = verify_packet47a_artifacts(args.output_dir.resolve())
    print("Packet 4.7a provider-free preflight passed")
    print(f"  provider calls: {result.provider_calls_made}")
    print(
        "  atoms/targets/non-targets: "
        f"{result.atom_count}/{result.target_count}/{result.non_target_count}"
    )
    print(
        f"  prompts/calls: {len(result.prompt_records)}/{result.expected_call_count}"
    )
    print(f"  prompt tokens ({result.prompt_records[0].batch_id}..): {result.prompt_tokens_o200k}")
    print(f"  output: {args.output_dir.resolve()}")


if __name__ == "__main__":
    main()
