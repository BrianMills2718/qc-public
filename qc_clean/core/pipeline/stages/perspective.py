"""
Perspective stage: wraps the current Phase 2 speaker/participant analysis.
"""

from __future__ import annotations

import asyncio
import json
import logging

from qc_clean.core.claims import (
    claim_relationships_for_perspectives,
    claims_for_perspectives,
    replace_claim_relationships_for_stage,
    replace_claims_for_stage,
)
from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.analysis_schemas import SpeakerAnalysis
from qc_clean.schemas.adapters import speaker_analysis_to_perspectives
from qc_clean.schemas.domain import AnalysisMemo, ProjectState
from ..pipeline_engine import PipelineContext, PipelineStage

logger = logging.getLogger(__name__)


class PerspectiveStage(PipelineStage):

    def name(self) -> str:
        return "perspective"

    async def execute(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        from qc_clean.core.llm.llm_handler import LLMHandler

        logger.info(
            "Starting perspective: docs=%d, codes=%d, model=%s",
            state.corpus.num_documents, len(state.codebook.codes), ctx.model_name,
        )
        llm = LLMHandler(
            model_name=ctx.model_name,
            model_justification=ctx.model_justification,
        )

        phase1_text = format_untrusted_data_block(
            "Phase 1 code hierarchy JSON",
            ctx.require("phase1_json", self.name()),
        )
        if (
            ctx.downstream_corpus_mode == "grounded_evidence_digest"
            and state.corpus.num_documents > 1
        ):
            phase2_response = await _analyze_partitioned_perspectives(
                state, ctx, llm, phase1_text
            )
        else:
            combined_text = _build_combined_text(state, ctx)
            num_interviews = state.corpus.num_documents

            # Determine single vs multi-speaker from detected speakers, not doc count.
            # A single document can be a multi-speaker focus group.
            all_speakers = []
            for doc in state.corpus.documents:
                for s in doc.detected_speakers:
                    if s not in all_speakers:
                        all_speakers.append(s)
            is_single_speaker = len(all_speakers) <= 1

            prompt = _build_phase2_prompt(
                combined_text, phase1_text, num_interviews, is_single_speaker
            )
            prompt = ctx.apply_analytic_goal(prompt)

            phase2_response = await llm.extract_structured(
                prompt, SpeakerAnalysis, **ctx.llm_call_options(self.name())
            )
        state.perspective_analysis = speaker_analysis_to_perspectives(phase2_response)

        # Extract analytical memo
        if phase2_response.analytical_memo:
            state.memos.append(AnalysisMemo(
                memo_type="pattern",
                title="Perspective Analysis Memo",
                content=phase2_response.analytical_memo,
                doc_refs=[d.id for d in state.corpus.documents],
            ))

        # Stash for downstream
        ctx.phase2_json = phase2_response.model_dump_json(indent=2)
        from qc_clean.core.pipeline.pipeline_engine import persist_pipeline_context
        persist_pipeline_context(state, ctx, "phase2_json")
        replace_claims_for_stage(
            state,
            self.name(),
            claims_for_perspectives(state, self.name()),
            no_claims_reason="perspective analysis produced no participants or themes",
        )
        replace_claim_relationships_for_stage(
            state,
            self.name(),
            claim_relationships_for_perspectives(state, self.name()),
        )

        logger.info(
            "Perspective analysis complete: %d participants",
            len(state.perspective_analysis.participants),
        )
        return state


def _build_combined_text(state: ProjectState, ctx: PipelineContext) -> str:
    return ctx.downstream_corpus_text(state, label_prefix="Interview")


async def _analyze_partitioned_perspectives(
    state: ProjectState,
    ctx: PipelineContext,
    llm,
    phase1_text: str,
) -> SpeakerAnalysis:
    """Analyze each document concurrently, then reconcile cross-document patterns."""
    documents = [
        document
        for document in state.corpus.documents
        if any(app.doc_id == document.id for app in state.code_applications)
    ]
    if not documents:
        raise RuntimeError("Partitioned perspective analysis has no grounded documents")
    semaphore = asyncio.Semaphore(ctx.perspective_max_concurrency)

    async def analyze_document(index, document):
        async with semaphore:
            evidence = ctx.downstream_corpus_text(
                state, label_prefix="Interview", document_ids={document.id}
            )
            prompt = _build_phase2_prompt(
                evidence,
                phase1_text,
                1,
                len(document.detected_speakers) <= 1,
            )
            response = await llm.extract_structured(
                ctx.apply_analytic_goal(prompt),
                SpeakerAnalysis,
                **ctx.llm_call_options("perspective_document"),
            )
            return index, response

    results = await asyncio.gather(
        *(analyze_document(index, document) for index, document in enumerate(documents))
    )
    ordered = [response for _index, response in sorted(results)]
    partition_json = json.dumps(
        [response.model_dump(mode="json") for response in ordered],
        ensure_ascii=False,
        sort_keys=True,
    )
    consolidation_prompt = (
        "Consolidate the document-level participant analyses below into one "
        "SpeakerAnalysis. Preserve every distinct participant. Report consensus "
        "only when supported across multiple document analyses; preserve genuine "
        "differences and internal tensions. Deduplicate participant mappings and "
        "use only code IDs present in the supplied phase-1 code hierarchy.\n\n"
        f"PHASE 1 CODES:\n{phase1_text}\n\n"
        + format_untrusted_data_block(
            "Document-level grounded perspective analyses", partition_json
        )
    )
    return await llm.extract_structured(
        ctx.apply_analytic_goal(consolidation_prompt),
        SpeakerAnalysis,
        **ctx.llm_call_options("perspective_consolidation"),
    )


def _build_phase2_prompt(
    combined_text: str,
    phase1_text: str,
    num_interviews: int,
    is_single_speaker: bool,
) -> str:
    if is_single_speaker:
        return f"""Analyze the single interview participant's perspective in depth.

CRITICAL: This is a SINGLE-SPEAKER interview. Do NOT fabricate consensus or disagreement between multiple people.

INSTRUCTIONS:
1. Identify the speaker by name and role from the interview content
2. Analyze their perspective in relation to the discovered codes
3. For each participant, fill "position_statements" with 2-5 short bounded assertions that capture what they are actually claiming, valuing, contesting, or evaluating. These should be stance-bearing statements, not just topic labels.
4. For "codes_emphasized": list ONLY the top 5-7 code IDs this speaker discusses MOST, not every code
5. For "consensus_themes": list the speaker's strongest, most consistent positions (things they state firmly and repeatedly)
6. For "divergent_viewpoints": identify any INTERNAL tensions, ambivalences, or contradictions within the speaker's OWN views (e.g., "sees AI as useful but worries about IP"). If there are none, return an empty list — do NOT fabricate tensions
7. For "perspective_mapping": map the speaker's name to their top 5-7 most emphasized code IDs

PHASE 1 CODES (for reference):
{phase1_text}

INTERVIEW CONTENT:
{combined_text}

ANALYTICAL MEMO: After completing the analysis above, write a brief analytical memo (3-5 sentences) in the "analytical_memo" field recording:
- Key analytical decisions you made and why
- Patterns or surprises that emerged during analysis
- Uncertainties or areas needing further investigation

Provide detailed single-speaker analysis."""
    else:
        return f"""Analyze the different participant perspectives across {num_interviews} interviews.

INSTRUCTIONS:
1. Identify each distinct speaker by name and role
2. Analyze how different perspectives relate to the discovered codes
3. For each participant, fill "position_statements" with 2-5 short bounded assertions that capture what they are actually claiming, valuing, contesting, or evaluating. These should be stance-bearing statements, not just topic labels.
4. For "codes_emphasized": list ONLY the top 5-7 code IDs each speaker discusses MOST
5. For "consensus_themes": identify genuine areas where multiple speakers AGREE
6. For "divergent_viewpoints": identify genuine areas where speakers DISAGREE or hold different positions
7. For "perspective_mapping": map each speaker's name to their top 5-7 most emphasized code IDs

PHASE 1 CODES (for reference):
{phase1_text}

INTERVIEW CONTENT:
{combined_text}

ANALYTICAL MEMO: After completing the analysis above, write a brief analytical memo (3-5 sentences) in the "analytical_memo" field recording:
- Key analytical decisions you made and why
- Patterns or surprises that emerged during analysis
- Uncertainties or areas needing further investigation

Provide detailed multi-speaker analysis."""
