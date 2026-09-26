#!/usr/bin/env python3
"""Verify a Plan #295 prompt-compaction bundle."""

from __future__ import annotations

import argparse
from pathlib import Path

from qc_clean.core.xai_fungi_thematic_prompt_compaction import (
    verify_xai_fungi_thematic_prompt_compaction,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    verify_xai_fungi_thematic_prompt_compaction(args.bundle)
    print("Plan #295 prompt-compaction bundle verified")


if __name__ == "__main__":
    main()
