#!/usr/bin/env python3
"""Attribute an existing NYC CRZ Describe project's segments to printed speaker turns.

Writes a timestamped backup of the project JSON first, then fills
``Document.detected_speakers``, ``Segment.speaker`` and ``CodeApplication.speaker``
from the stenographer labels without re-segmenting or re-coding. With
``--reopen-after-thematic-coding`` the project is set back to its review pause
after thematic coding, so ``qc_cli project run`` re-runs only the downstream
stages (perspective, relationship, synthesis, cross-interview, negative cases).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from qc_clean.core.nyc_crz_speaker_turns import backfill_speaker_turns  # noqa: E402
from qc_clean.core.persistence.project_store import ProjectStore  # noqa: E402
from qc_clean.schemas.domain import PipelineStatus  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    """Back up, backfill speaker turns, optionally reopen downstream stages, save."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--projects-dir", type=Path, required=True)
    parser.add_argument("--project-id", required=True)
    parser.add_argument("--reopen-after-thematic-coding", action="store_true")
    args = parser.parse_args(argv)

    store = ProjectStore(args.projects_dir)
    source = args.projects_dir / f"{args.project_id}.json"
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    backup = source.with_name(f"{source.stem}.pre-speaker-backfill-{stamp}.json.bak")
    shutil.copy2(source, backup)

    state = store.load(args.project_id)
    report = backfill_speaker_turns(state)
    if args.reopen_after_thematic_coding:
        state.pipeline_status = PipelineStatus.PAUSED_FOR_REVIEW
        state.current_phase = "thematic_coding"
    store.save(state)

    totals = {
        key: sum(entry[key] for entry in report.values())
        for key in ("turns", "speakers", "segments_attributed", "applications_attributed")
    }
    print(json.dumps({"backup": str(backup), "totals": totals, "segments": len(state.segments),
                      "applications": len(state.code_applications),
                      "pipeline_status": state.pipeline_status.value}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
