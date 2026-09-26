#!/usr/bin/env python3
"""Freeze the provider-free material for the first two-call seam canary.

This script deliberately uses the committed synthetic reviewer state.  It does
not contact a provider and keeps rendered prompts local under ``test_output``.
The verifier prompt is an upper-bound probe, rather than a claimed exact future
prompt: its real candidate is necessarily produced by the first call.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import tiktoken

from qc_clean.core.pipeline.stages.synthesis import (
    _build_phase4_prompt,
    _build_synthesis_source_map,
    build_synthesis_entailment_prompt,
    build_synthesis_entailment_request,
)
from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.analysis_schemas import AnalysisSynthesis, SynthesisStatementSupport
from qc_clean.schemas.domain import ProjectState

ROOT = Path(__file__).resolve().parents[1]
INPUT = ROOT / (
    "docs/benchmarks/sanitized_reviewer_walkthrough_2026_07_22/analysis/"
    "project_state.json"
)
OUTPUT = ROOT / "test_output/plan329"


def canonical_json(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        + "\n"
    ).encode()


def sha256(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def phase_contexts(state: ProjectState) -> dict[str, str]:
    """Derive source-bound structural contexts without importing human labels."""
    phase1 = state.codebook.model_dump(mode="json")
    phase2 = {
        "participants": [],
        "consensus_themes": [],
        "divergent_viewpoints": [],
        "perspective_mapping": {},
        "analytical_memo": "No separate perspective-analysis payload is present.",
    }
    phase3 = {
        "entities": [entity.name for entity in state.entities],
        "relationships": [
            relationship.model_dump(mode="json")
            for relationship in state.entity_relationships
        ],
        "code_relationships": [
            relationship.model_dump(mode="json")
            for relationship in state.code_relationships
        ],
        "cause_effect_chains": [],
        "conceptual_connections": [],
        "analytical_memo": "Derived only from the frozen synthetic state.",
    }
    return {
        "phase1_json": json.dumps(phase1, ensure_ascii=False, sort_keys=True),
        "phase2_json": json.dumps(phase2, ensure_ascii=False, sort_keys=True),
        "phase3_json": json.dumps(phase3, ensure_ascii=False, sort_keys=True),
    }


def verifier_capacity_probe(state: ProjectState) -> AnalysisSynthesis:
    """Build a label-free maximum-cardinality candidate for sizing only."""
    application_ids = [application.id for application in state.code_applications]
    return AnalysisSynthesis(
        executive_summary="Synthetic canary capacity probe; not an expected result.",
        key_findings=[
            "Synthetic canary capacity probe statement one.",
            "Synthetic canary capacity probe statement two.",
            "Synthetic canary capacity probe statement three.",
        ],
        key_finding_support=[
            SynthesisStatementSupport(
                statement_index=index,
                supporting_application_ids=application_ids,
            )
            for index in range(3)
        ],
        analytical_memo="Sizing-only probe; no expected semantic disposition.",
    )


def build_material() -> dict[str, Any]:
    input_bytes = INPUT.read_bytes()
    state = ProjectState.model_validate_json(input_bytes)
    contexts = phase_contexts(state)
    source_map = _build_synthesis_source_map(state)
    synthesis_prompt = _build_phase4_prompt(
        source_map,
        format_untrusted_data_block("Phase 1 code hierarchy JSON", contexts["phase1_json"]),
        format_untrusted_data_block("Phase 2 perspective analysis JSON", contexts["phase2_json"]),
        format_untrusted_data_block("Phase 3 relationship mapping JSON", contexts["phase3_json"]),
    )
    probe_request = build_synthesis_entailment_request(
        verifier_capacity_probe(state), state
    )
    verifier_probe_prompt = build_synthesis_entailment_prompt(probe_request)
    encoding = tiktoken.get_encoding("o200k_base")
    return {
        "state": state,
        "contexts": contexts,
        "source_map": source_map,
        "synthesis_prompt": synthesis_prompt,
        "verifier_probe_prompt": verifier_probe_prompt,
        "record": {
            "schema_version": 1,
            "plan": 329,
            "input_kind": "committed_synthetic_source_bound_state",
            "input_sha256": sha256(input_bytes),
            "document_count": len(state.corpus.documents),
            "application_count": len(state.code_applications),
            "phase_context_sha256": sha256(canonical_json(contexts)),
            "source_map_sha256": sha256(source_map.encode()),
            "synthesis_prompt_sha256": sha256(synthesis_prompt.encode()),
            "synthesis_prompt_tokens_o200k": len(encoding.encode(synthesis_prompt)),
            "verifier_probe_prompt_sha256": sha256(verifier_probe_prompt.encode()),
            "verifier_probe_prompt_tokens_o200k": len(
                encoding.encode(verifier_probe_prompt)
            ),
            "verifier_probe_kind": "label_free_capacity_bound_not_future_call",
            "analysis_synthesis_schema_sha256": sha256(
                canonical_json(AnalysisSynthesis.model_json_schema())
            ),
        },
    }


def main() -> None:
    material = build_material()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "synthesis_prompt.txt").write_text(material["synthesis_prompt"])
    (OUTPUT / "verifier_capacity_probe_prompt.txt").write_text(
        material["verifier_probe_prompt"]
    )
    (OUTPUT / "preflight.json").write_bytes(canonical_json(material["record"]))
    print(json.dumps(material["record"], indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
