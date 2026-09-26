#!/usr/bin/env python3
"""Generate the semantic annotations for the public proposition-centered theory view."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from llm_client import acall_llm_structured
from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.grounded_theory_development import (
    GroundedTheoryDevelopmentRead,
    GroundedTheoryDevelopmentRun,
    GroundedTheoryEffectivePropositionAnnotation,
    GroundedTheoryQuantitativeFollowUp,
    GroundedTheorySplitEvidenceAssessment,
    GroundedTheorySplitEvidenceItem,
    GroundedTheoryTheoryViewPackage,
    TheoryInferentialIntent,
    grounded_theory_candidate_set_sha256,
    project_grounded_theory_theory_view,
)
from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.core.public_demo import (
    load_public_example,
    load_public_grounded_theory_full_corpus,
)


DEFAULT_MODEL = "codex/gpt-5.6-luna"
DEFAULT_REASONING = "medium"
DEFAULT_TRACE = "qualitative_coding/plan346/open-science-theory-view"
PROMPT_REVISION = "proposition-centered-theory-view-v2"
OUTPUT_NAME = "grounded_theory_theory_view.json"


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EffectiveAnnotationDraft(_StrictModel):
    source_proposition_index: int = Field(ge=1, le=6)
    revised_statement_index: int = Field(ge=1, le=2)
    inferential_intent: TheoryInferentialIntent
    stated_condition: str = Field(min_length=1, max_length=600)
    stated_process_or_response: str = Field(min_length=1, max_length=600)
    stated_consequence: str = Field(min_length=1, max_length=600)
    boundary_conditions: list[str] = Field(default_factory=list, max_length=8)
    assessment_summary: str = Field(min_length=1, max_length=900)


class EvidenceDispositionDraft(_StrictModel):
    addressing_status: Literal["addressing", "non_addressing", "uncertain"]
    stances: list[Literal["supporting", "qualifying", "contradictory"]] = Field(
        default_factory=list, max_length=3
    )
    rationale: str = Field(min_length=1, max_length=500)


class SplitEvidenceRowDraft(_StrictModel):
    source_alias: str = Field(pattern=r"^U\d{3}$")
    p4a: EvidenceDispositionDraft
    p4b: EvidenceDispositionDraft


class QuantitativeFollowUpDraft(_StrictModel):
    explanation: str = Field(min_length=1, max_length=1200)
    candidate_constructs: list[str] = Field(min_length=2, max_length=8)
    candidate_relationships: list[str] = Field(min_length=1, max_length=8)
    requirements_before_estimation: list[str] = Field(min_length=3, max_length=10)
    prohibited_inference: str = Field(min_length=1, max_length=700)


class TheoryViewDraft(_StrictModel):
    theory_summary: str = Field(min_length=1, max_length=1800)
    effective_propositions: list[EffectiveAnnotationDraft] = Field(
        min_length=7, max_length=7
    )
    split_evidence_rows: list[SplitEvidenceRowDraft] = Field(min_length=1)
    quantitative_follow_up: QuantitativeFollowUpDraft


def _effective_sources(
    development: GroundedTheoryDevelopmentRead,
) -> list[tuple[str, int, int, str]]:
    rows: list[tuple[str, int, int, str]] = []
    for source_index, proposition in enumerate(development.propositions, start=1):
        if proposition.appraisal is None:
            raise ValueError("Every proposition requires an appraisal")
        for revised_index, statement in enumerate(
            proposition.appraisal.revised_statements, start=1
        ):
            suffix = (
                chr(ord("a") + revised_index - 1)
                if len(proposition.appraisal.revised_statements) == 2
                else ""
            )
            rows.append((f"P{source_index}{suffix}", source_index, revised_index, statement))
    if [row[0] for row in rows] != ["P1", "P2", "P3", "P4a", "P4b", "P5", "P6"]:
        raise ValueError("The accepted source artifact no longer has the expected P4 split")
    return rows


def _candidate_rows(development: GroundedTheoryDevelopmentRead):
    appraisal = development.propositions[3].appraisal
    if appraisal is None:
        raise ValueError("Proposition 4 appraisal is missing")
    sources = {
        item.source_unit_id: item
        for disposition in appraisal.dispositions
        for item in disposition.evidence
    }
    candidate_ids = appraisal.candidate_source_unit_ids
    if set(candidate_ids) != set(sources):
        raise ValueError("Proposition 4 candidate identities drifted")
    aliases = {
        f"U{index:03d}": source_id
        for index, source_id in enumerate(candidate_ids, start=1)
    }
    rows = []
    for alias, source_id in aliases.items():
        source = sources[source_id]
        rows.append(
            "\n".join(
                (
                    f"SOURCE {alias}",
                    f"Interview: {source.document_name}",
                    f"Speaker: {source.speaker or 'not labeled'}",
                    "Passage:",
                    source.text,
                )
            )
        )
    return aliases, "\n\n".join(rows)


def _build_prompt(development: GroundedTheoryDevelopmentRead) -> tuple[str, dict[str, str]]:
    effective = _effective_sources(development)
    aliases, source_text = _candidate_rows(development)
    proposition_context = []
    for effective_id, source_index, revised_index, statement in effective:
        source = development.propositions[source_index - 1]
        appraisal = source.appraisal
        if appraisal is None:
            raise ValueError("Proposition appraisal is missing")
        proposition_context.append(
            {
                "effective_id": effective_id,
                "source_proposition_index": source_index,
                "revised_statement_index": revised_index,
                "authoritative_statement": statement,
                "existing_condition": appraisal.stated_condition,
                "existing_process_or_response": appraisal.stated_process_or_response,
                "existing_consequence": appraisal.stated_consequence,
                "existing_boundaries": appraisal.added_scope_conditions,
                "categories": source.category_names,
            }
        )
    relationship_context = [
        {
            "source": item.source_category,
            "type": item.relationship_type,
            "target": item.target_category,
            "explanation": item.explanation,
        }
        for item in development.relationships
    ]
    analytic_context = json.dumps(
        {
            "core_process": development.core_process.model_dump(mode="json"),
            "effective_propositions": proposition_context,
            "category_relationships": relationship_context,
        },
        ensure_ascii=False,
        indent=2,
    )
    prompt = f"""Create the semantic annotations for a researcher-facing view of one
accepted fixed-corpus candidate theory. The proposition wording supplied below is
authoritative. Do not rewrite it.

Return seven effective-proposition annotations in exactly this order:
P1, P2, P3, P4a, P4b, P5, P6. Identify each by its supplied one-based source proposition
index and revised-statement index. Classify inferential intent from this controlled set:
descriptive, interpretive, constitutive, processual, configurational,
causal_hypothesis, normative, taxonomic_compositional, statistical_association.
Do not call a proposition causal merely because it describes a process or uses directional
language. The present artifact does not establish causal identification.

For each effective proposition, state its condition, process or response, consequence,
material boundaries, and a concise assessment summary. For retained propositions, remain
faithful to the supplied accepted appraisal. For P4a and P4b, separate the bundled source
appraisal into two independently meaningful explanations. P4a's condition, process, and
consequence must discuss only requirements accompanied by support and their practicability;
they must not repeat the unsupported-requirement pathway. P4b's condition, process, and
consequence must discuss only requirements without accessible support or recognition and
their labour, demotivation, or inequality risks; they must not repeat the supported pathway.

Then classify every supplied U### passage against P4a and P4b separately. Return one row
per alias in the supplied order. Semantic judgment must use the full passage, not lexical
overlap. `addressing` means the passage actually bears on the exact statement and requires
one or more stances. `non_addressing` requires an empty stance list. `uncertain` is only for
genuine ambiguity. Stances are multi-valued: a passage may both support a statement and
qualify its scope. Contradictory means the passage points against the statement itself,
not merely that it describes difficulty or variation already allowed by the statement.

Finally, explain the bounded quantitative follow-up. Name plausible candidate constructs
and relationships, but make clear that this qualitative artifact is conceptual input only:
it contains no validated measures, suitable quantitative observations, identified model,
or fitted SEM. Do not manufacture indicators from quotation or code counts.

Write one plain-language theory summary that integrates the seven effective propositions.
Return only JSON matching the schema.

{format_untrusted_data_block('Accepted theory objects', analytic_context)}

{format_untrusted_data_block('Complete Proposition 4 candidate passage pool', source_text)}
"""
    return prompt, aliases


async def _call(
    prompt: str,
    *,
    model_name: str,
    reasoning_effort: str,
    trace_id: str,
    max_budget: float,
) -> TheoryViewDraft:
    kwargs = dict(
        response_model=TheoryViewDraft,
        model_justification=(
            "Inferential-intent classification, proposition decomposition, and passage-to-claim "
            "assessment are semantic judgments; deterministic code owns source identity, "
            "completeness, revision lineage, and rendering."
        ),
        reasoning_effort=reasoning_effort,
        task="qualitative_coding.grounded_theory_theory_view",
        trace_id=trace_id,
        max_budget=max_budget,
        num_retries=1,
        timeout=900,
        max_tokens=18000,
    )
    messages = [
        {"role": "system", "content": "You are a careful qualitative methodologist."},
        {"role": "user", "content": prompt},
    ]
    if model_name == "codex" or model_name.startswith("codex/"):
        with TemporaryDirectory(prefix="qc_theory_view_") as workdir:
            value, _ = await acall_llm_structured(
                model_name,
                messages,
                model_reasoning_effort=reasoning_effort,
                codex_transport="cli",
                working_directory=workdir,
                sandbox_mode="read-only",
                approval_policy="never",
                network_access_enabled=False,
                web_search_enabled=False,
                skip_git_repo_check=True,
                **kwargs,
            )
    else:
        value, _ = await acall_llm_structured(model_name, messages, **kwargs)
    return value


def _materialize(
    development: GroundedTheoryDevelopmentRead,
    draft: TheoryViewDraft,
    aliases: dict[str, str],
    *,
    source_sha256: str,
    model_name: str,
    reasoning_effort: str,
    trace_id: str,
) -> GroundedTheoryTheoryViewPackage:
    expected_sources = _effective_sources(development)
    actual_indexes = [
        (item.source_proposition_index, item.revised_statement_index)
        for item in draft.effective_propositions
    ]
    expected_indexes = [(row[1], row[2]) for row in expected_sources]
    if actual_indexes != expected_indexes:
        raise ValueError("Theory-view annotations do not match the effective proposition order")
    expected_aliases = list(aliases)
    actual_aliases = [item.source_alias for item in draft.split_evidence_rows]
    if actual_aliases != expected_aliases:
        raise ValueError("Theory-view split evidence must classify every candidate in order")

    annotations = []
    for source_row, item in zip(expected_sources, draft.effective_propositions, strict=True):
        effective_id, source_index, revised_index, statement = source_row
        source_appraisal = development.propositions[source_index - 1].appraisal
        if source_appraisal is None:
            raise ValueError("Source appraisal is missing")
        is_split = effective_id in {"P4a", "P4b"}
        annotations.append(
            GroundedTheoryEffectivePropositionAnnotation(
                effective_id=effective_id,
                source_proposition_index=source_index,
                revised_statement_index=revised_index,
                authoritative_statement=statement,
                inferential_intent=item.inferential_intent,
                stated_condition=(
                    item.stated_condition
                    if is_split
                    else source_appraisal.stated_condition or item.stated_condition
                ),
                stated_process_or_response=(
                    item.stated_process_or_response
                    if is_split
                    else source_appraisal.stated_process_or_response
                    or item.stated_process_or_response
                ),
                stated_consequence=(
                    item.stated_consequence
                    if is_split
                    else source_appraisal.stated_consequence or item.stated_consequence
                ),
                boundary_conditions=(
                    item.boundary_conditions
                    if is_split
                    else source_appraisal.added_scope_conditions
                ),
                assessment_summary=item.assessment_summary,
            )
        )

    candidate_ids = list(aliases.values())
    split_assessments = []
    for effective_id, field_name in (("P4a", "p4a"), ("P4b", "p4b")):
        statement = next(
            item.authoritative_statement
            for item in annotations
            if item.effective_id == effective_id
        )
        split_assessments.append(
            GroundedTheorySplitEvidenceAssessment(
                effective_id=effective_id,
                candidate_set_sha256=grounded_theory_candidate_set_sha256(
                    statement, candidate_ids
                ),
                evidence_items=[
                    GroundedTheorySplitEvidenceItem(
                        source_unit_id=aliases[row.source_alias],
                        **getattr(row, field_name).model_dump(),
                    )
                    for row in draft.split_evidence_rows
                ],
            )
        )

    package = GroundedTheoryTheoryViewPackage(
        source_grounded_theory_sha256=source_sha256,
        run=GroundedTheoryDevelopmentRun(
            model_name=model_name,
            reasoning_effort=reasoning_effort,
            trace_id=trace_id,
            prompt_revision=PROMPT_REVISION,
        ),
        theory_summary=draft.theory_summary,
        effective_propositions=annotations,
        split_evidence_assessments=split_assessments,
        quantitative_follow_up=GroundedTheoryQuantitativeFollowUp(
            verdict="conceptual_follow_up_only",
            **draft.quantitative_follow_up.model_dump(),
        ),
    )
    project_grounded_theory_theory_view(
        development, package, source_grounded_theory_sha256=source_sha256
    )
    return package


def _write(path: Path, package: GroundedTheoryTheoryViewPackage) -> None:
    payload = package.model_dump_json(indent=2) + "\n"
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(payload, encoding="utf-8")
    temporary.replace(path)


async def _run(args: argparse.Namespace) -> None:
    root = args.example_root.resolve()
    _, state = load_public_example(root)
    development = load_public_grounded_theory_full_corpus(root, state)
    if development is None:
        raise ValueError("The public full-corpus grounded-theory artifact is missing")
    source_path = root / "grounded_theory_full_corpus.json"
    source_sha256 = hashlib.sha256(source_path.read_bytes()).hexdigest()
    prompt, aliases = _build_prompt(development)
    draft = await _call(
        prompt,
        model_name=args.model,
        reasoning_effort=args.reasoning_effort,
        trace_id=args.trace_id,
        max_budget=args.max_budget,
    )
    package = _materialize(
        development,
        draft,
        aliases,
        source_sha256=source_sha256,
        model_name=args.model,
        reasoning_effort=args.reasoning_effort,
        trace_id=args.trace_id,
    )
    output = args.output or root / OUTPUT_NAME
    _write(output, package)
    print(output)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--example-root",
        type=Path,
        default=Path("public_demo_assets/open_science"),
    )
    parser.add_argument("--output", type=Path)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--reasoning-effort", default=DEFAULT_REASONING)
    parser.add_argument("--trace-id", default=DEFAULT_TRACE)
    parser.add_argument("--max-budget", type=float, default=1.5)
    args = parser.parse_args()
    asyncio.run(_run(args))


if __name__ == "__main__":
    main()
