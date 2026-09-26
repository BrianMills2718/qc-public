#!/usr/bin/env python3
"""Write one local-only aggregate/step-down atomicity audit."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from qc_clean.core.thematic_atomicity_audit import audit_thematic_application_atomicity


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("state", type=Path)
    parser.add_argument("human", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise FileExistsError(f"Refusing to overwrite audit output: {args.output}")
    state = json.loads(args.state.read_text(encoding="utf-8"))
    human = json.loads(args.human.read_text(encoding="utf-8"))
    audit = audit_thematic_application_atomicity(state, human)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(audit, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
