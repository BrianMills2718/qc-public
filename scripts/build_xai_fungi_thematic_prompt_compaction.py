#!/usr/bin/env python3
"""Build the zero-call Plan #295 prompt-compaction bundle."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qc_clean.core.xai_fungi_thematic_prompt_compaction import (
    build_xai_fungi_thematic_prompt_compaction,
    write_xai_fungi_thematic_prompt_compaction_bundle,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_bundle", type=Path)
    parser.add_argument("preflight", type=Path)
    parser.add_argument("system_bundle", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    packages = [
        build_xai_fungi_thematic_prompt_compaction(
            args.source_bundle,
            args.preflight,
            args.system_bundle,
        )
        for _ in range(3)
    ]
    encoded = [
        json.dumps(package, sort_keys=True, separators=(",", ":"))
        for package in packages
    ]
    if len(set(encoded)) != 1:
        raise ValueError("Plan #295 three-build byte stability failed")
    write_xai_fungi_thematic_prompt_compaction_bundle(packages[0], args.output)
    print(json.dumps(packages[0]["totals"], sort_keys=True))


if __name__ == "__main__":
    main()
