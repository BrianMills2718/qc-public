#!/usr/bin/env python3
"""Semantically narrow and emphasize exhaustive code applications in a state."""

from __future__ import annotations

import argparse
import asyncio
import gzip
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qc_clean.core.narrow_evidence import (
    bind_full_context_emphasis,
    run_narrow_evidence_async,
)
from qc_clean.core.thematic_coverage import (
    BoundThematicEvidenceSpan,
    PrimaryCodingUnit,
    primary_coding_units_from_segments,
)
from qc_clean.schemas.analysis_schemas import ThematicCoverageDecision
from qc_clean.schemas.domain import CodeApplication, EvidenceEmphasis, ProjectState


_EXPLICIT_SPEAKER_MARKER = re.compile(
    r"^([A-Z][A-Za-z0-9 ._'\-]{0,60}?):[ \t]*",
    re.MULTILINE,
)


def _speakers_for_context(
    content: str,
    start_char: int,
    end_char: int,
    fallback: str,
) -> str:
    """Describe all explicit speakers represented in a retained source unit."""
    speakers: list[str] = []
    preceding = list(_EXPLICIT_SPEAKER_MARKER.finditer(content, 0, start_char + 1))
    if preceding:
        speakers.append(preceding[-1].group(1).strip())
    elif fallback.strip():
        speakers.append(fallback.strip())
    for match in _EXPLICIT_SPEAKER_MARKER.finditer(content, start_char, end_char):
        speaker = match.group(1).strip()
        if speaker and speaker not in speakers:
            speakers.append(speaker)
    return " and ".join(speakers)


def _full_context_application(
    original: CodeApplication,
    spans: Sequence[BoundThematicEvidenceSpan],
    document_content: str,
    unit: PrimaryCodingUnit,
) -> CodeApplication:
    """Attach selected emphasis to the unchanged whole-unit evidence record."""
    if original.start_char is None or original.end_char is None:
        raise ValueError("Evidence enrichment requires exact original offsets")
    if document_content[original.start_char:original.end_char] != original.quote_text:
        raise ValueError("Original evidence no longer matches its source document")
    merged = bind_full_context_emphasis(unit, original.code_id, spans)

    return CodeApplication.model_validate(
        {
            **original.model_dump(mode="python"),
            "speaker": _speakers_for_context(
                document_content,
                original.start_char,
                original.end_char,
                original.speaker or "",
            ),
            "emphasis": [
                EvidenceEmphasis(
                    start_char=item.start_char,
                    end_char=item.end_char,
                    exact_text=item.exact_text,
                    exact_hash=item.exact_hash,
                    binding_mode=item.binding_mode,
                ).model_dump(mode="python")
                for item in merged
            ],
        }
    )


def _read_state(path: Path) -> ProjectState:
    payload = path.read_bytes()
    if path.suffix == ".gz":
        payload = gzip.decompress(payload)
    return ProjectState.model_validate_json(payload)


def _frozen_decisions(
    state: ProjectState,
) -> tuple[list, list[ThematicCoverageDecision], dict[tuple[str, str], CodeApplication]]:
    units = primary_coding_units_from_segments(state.segments)
    unit_by_source = {
        (unit.doc_id, unit.start_char, unit.end_char): unit for unit in units
    }
    codes_by_unit: dict[str, set[str]] = defaultdict(set)
    original_by_target: dict[tuple[str, str], CodeApplication] = {}
    for application in state.code_applications:
        source_key = (application.doc_id, application.start_char, application.end_char)
        unit = unit_by_source.get(source_key)
        if unit is None or application.quote_text != unit.primary_text:
            raise ValueError(
                "Evidence enrichment requires exhaustive whole-unit applications"
            )
        target = (unit.unit_id, application.code_id)
        if target in original_by_target:
            raise ValueError("Evidence enrichment found a duplicated unit/code application")
        original_by_target[target] = application
        codes_by_unit[unit.unit_id].add(application.code_id)
    decisions = [
        ThematicCoverageDecision(
            unit_id=unit.unit_id,
            code_ids=sorted(codes_by_unit.get(unit.unit_id, set())),
        )
        for unit in units
    ]
    coded_units = {segment.id for segment in state.segments if segment.decision == "coded"}
    if coded_units != set(codes_by_unit):
        raise ValueError("Evidence enrichment applications do not cover every coded unit")
    return units, decisions, original_by_target


async def _run(args: argparse.Namespace) -> None:
    state = _read_state(args.source_state)
    units, decisions, original_by_target = _frozen_decisions(state)
    result = await run_narrow_evidence_async(
        units,
        decisions,
        codebook=state.codebook,
        model_name=args.model,
        model_justification=args.model_justification,
        trace_id=args.trace_id,
        max_budget=args.max_budget,
        checkpoint_file=args.checkpoint,
        reasoning_effort=args.reasoning_effort,
        batch_size=args.batch_size,
    )
    spans_by_target: dict[tuple[str, str], list] = defaultdict(list)
    for span in result.spans:
        spans_by_target[(span.unit_id, span.code_id)].append(span)
    enriched: list[CodeApplication] = []
    documents = {document.id: document for document in state.corpus.documents}
    units_by_id = {unit.unit_id: unit for unit in units}
    for target, original in original_by_target.items():
        spans = sorted(
            spans_by_target.get(target, []),
            key=lambda item: (item.start_char, item.end_char),
        )
        if not spans:
            raise ValueError(f"Evidence enrichment lacks target {target!r}")
        enriched.append(
            _full_context_application(
                original,
                spans,
                documents[original.doc_id].content,
                units_by_id[target[0]],
            )
        )
    state.code_applications = enriched
    state.config.extra["narrow_evidence_run"] = result.run_report
    args.output_state.write_text(state.model_dump_json(indent=2), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-state", type=Path, required=True)
    parser.add_argument("--output-state", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-justification")
    parser.add_argument("--trace-id", required=True)
    parser.add_argument("--max-budget", type=float, required=True)
    parser.add_argument("--reasoning-effort", default="none")
    parser.add_argument("--batch-size", type=int, default=24)
    asyncio.run(_run(parser.parse_args()))


if __name__ == "__main__":
    main()
