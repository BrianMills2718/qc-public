"""
Thematic coding stage: wraps the current Phase 1 logic.
Produces a Codebook + CodeApplications from the corpus.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

from qc_clean.core.claims import (
    claims_for_code_applications,
    claims_for_codes,
    replace_claims_for_stage,
)
from qc_clean.core.grounding import (
    MatchStatus,
    grounding_issue,
    resolve_and_anchor,
    warn_unanchored as _warn_unanchored,
)
from qc_clean.core.prompting import (
    format_untrusted_data_block,
    format_untrusted_documents,
    render_prompt_override,
)
from qc_clean.core.prompt_override_registry import get_prompt_override_surface
from qc_clean.schemas.analysis_schemas import CodeHierarchy
from qc_clean.schemas.adapters import code_hierarchy_to_codebook
from qc_clean.schemas.domain import (
    AnalysisMemo,
    CodeApplication,
    EvidenceEmphasis,
    GroundingIssueStatus,
    ProjectState,
    Provenance,
)
from ..pipeline_engine import PipelineContext, PipelineStage

logger = logging.getLogger(__name__)


class ThematicCodingStage(PipelineStage):

    def __init__(self, pause_for_review: bool = False):
        self._pause_for_review = pause_for_review

    def name(self) -> str:
        return "thematic_coding"

    def requires_human_review(self) -> bool:
        return self._pause_for_review

    async def execute(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        if ctx.narrow_evidence_coding and not ctx.exhaustive_coding:
            raise RuntimeError("Narrow evidence selection requires exhaustive coding.")
        if ctx.exhaustive_coding:
            return await self._execute_exhaustive(state, ctx)
        return await self._execute_example_quotes(state, ctx)

    async def _execute_example_quotes(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        from qc_clean.core.llm.llm_handler import LLMHandler

        logger.info(
            "Starting thematic_coding: docs=%d, model=%s",
            state.corpus.num_documents, ctx.model_name,
        )
        llm = LLMHandler(
            model_name=ctx.model_name,
            model_justification=ctx.model_justification,
        )

        combined_text = _build_combined_text(state)
        num_interviews = state.corpus.num_documents

        if ctx.prompt_overrides.get("thematic_coding"):
            surface = get_prompt_override_surface("thematic_coding")
            # Use the override prompt, substituting {combined_text} and {num_interviews}
            prompt = render_prompt_override(
                stage_name=surface.stage_name,
                template=ctx.prompt_overrides["thematic_coding"],
                required_placeholders=surface.required_data_placeholders,
                values={
                    "combined_text": combined_text,
                    "num_interviews": num_interviews,
                },
                optional_data_placeholders=surface.optional_data_placeholders,
                metadata_placeholders=surface.metadata_placeholders,
            )
            logger.info("Using prompt override for thematic_coding (%d chars)", len(prompt))
        else:
            prompt = _build_phase1_prompt(combined_text, num_interviews)

        if ctx.irr_prompt_suffix:
            prompt = prompt + "\n\n" + ctx.irr_prompt_suffix
        prompt = ctx.apply_analytic_goal(prompt)

        phase1_response = await llm.extract_structured(
            prompt, CodeHierarchy, **ctx.llm_call_options(self.name())
        )

        # Convert to domain model
        codebook = code_hierarchy_to_codebook(phase1_response)
        state.codebook = codebook

        # Build applications, matching quotes to source documents.
        # The LLM produced codes from all docs combined, so we match each
        # quote to the document(s) it actually appears in.
        all_applications = []
        unresolvable = 0
        ambiguous = 0
        for tc in phase1_response.codes:
            for quote in tc.example_quotes:
                app, match = resolve_and_anchor(
                    quote, state.corpus.documents,
                    code_id=tc.id, codebook_version=codebook.version,
                    confidence=tc.discovery_confidence,
                    segments=state.segments,
                    allow_fuzzy=False,
                )
                if app is not None:
                    all_applications.append(app)
                elif match.status is MatchStatus.AMBIGUOUS:
                    ambiguous += 1  # occurs >1x -> can't uniquely anchor (INV-1)
                    state.grounding_issues.append(grounding_issue(
                        stage_name=self.name(),
                        code_id=tc.id,
                        quote=quote,
                        status=GroundingIssueStatus.AMBIGUOUS_MATCH,
                        occurrence_count=match.total_occurrences,
                    ))
                else:
                    unresolvable += 1  # no source match -> drop (INV-1)
                    state.grounding_issues.append(grounding_issue(
                        stage_name=self.name(),
                        code_id=tc.id,
                        quote=quote,
                        status=GroundingIssueStatus.NO_SOURCE_MATCH,
                        occurrence_count=match.total_occurrences,
                    ))
        state.code_applications = all_applications
        _warn_unanchored(state, unresolvable, ambiguous, label="Thematic coding")

        # Extract analytical memo
        if phase1_response.analytical_memo:
            state.memos.append(AnalysisMemo(
                memo_type="coding",
                title="Thematic Coding Analysis Memo",
                content=phase1_response.analytical_memo,
                code_refs=[c.id for c in state.codebook.codes],
            ))

        # Stash raw response for downstream stages and opt-in failed-run resume.
        ctx.phase1_json = phase1_response.model_dump_json(indent=2)
        from qc_clean.core.pipeline.pipeline_engine import persist_pipeline_context
        persist_pipeline_context(state, ctx, "phase1_json")
        replace_claims_for_stage(
            state,
            self.name(),
            claims_for_codes(state, self.name())
            + claims_for_code_applications(state, self.name()),
            no_claims_reason="thematic coding produced no codes or applications",
        )

        logger.info(
            "Thematic coding complete: %d codes, %d applications",
            len(codebook.codes),
            len(all_applications),
        )
        return state

    async def _execute_exhaustive(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        """Discover once, then fail closed over bounded application batches."""
        from qc_clean.core.grounding import quote_hash
        from qc_clean.core.segmentation import segment_corpus
        from qc_clean.core.thematic_coverage import (
            discover_thematic_hierarchy_async,
            primary_coding_units_from_segments,
            run_frozen_codebook_application_async,
            run_thematic_coverage_async,
            source_corpus_sha256,
        )
        from qc_clean.core.codebook_policy import (
            active_frozen_codebook,
            codebook_policy_sha256,
            record_codebook_proposals,
        )

        segments = list(state.segments) or segment_corpus(state.corpus.documents)
        if not segments:
            raise RuntimeError("Exhaustive coding requires segments but the corpus produced none.")
        documents = {document.id: document for document in state.corpus.documents}
        for segment in segments:
            document = documents.get(segment.doc_id)
            if (
                document is None
                or document.content[segment.start_char:segment.end_char] != segment.text
            ):
                raise RuntimeError(
                    f"Exhaustive coding segment {segment.id!r} does not round-trip "
                    "to its source document."
                )

        logger.info(
            "Starting exhaustive thematic_coding: docs=%d, segments=%d, model=%s",
            state.corpus.num_documents, len(segments), ctx.model_name,
        )
        units = primary_coding_units_from_segments(segments)
        source_sha256 = source_corpus_sha256(state.corpus.documents)
        application_prompt_prefix = (
            ctx.apply_analytic_goal(
                "Use the frozen analytic goal when deciding whether each primary "
                "source unit is relevant to any category."
            )
            if ctx.frozen_analytic_goal is not None
            else ""
        )
        frozen_codebook = active_frozen_codebook(state)
        if frozen_codebook is not None:
            if ctx.narrow_evidence_coding:
                raise RuntimeError(
                    "Frozen codebook application does not yet support narrow evidence selection."
                )
            discovered_hierarchy = None
            policy = state.config.codebook_policy
            if policy is not None and policy.new_code_policy.value == "propose_for_review":
                combined_text = _build_combined_text(state)
                if ctx.prompt_overrides.get("thematic_coding"):
                    surface = get_prompt_override_surface("thematic_coding")
                    proposal_prompt = render_prompt_override(
                        stage_name=surface.stage_name,
                        template=ctx.prompt_overrides["thematic_coding"],
                        required_placeholders=surface.required_data_placeholders,
                        values={
                            "combined_text": combined_text,
                            "num_interviews": state.corpus.num_documents,
                        },
                        optional_data_placeholders=surface.optional_data_placeholders,
                        metadata_placeholders=surface.metadata_placeholders,
                    )
                else:
                    proposal_prompt = _build_phase1_prompt(
                        combined_text, state.corpus.num_documents
                    )
                if ctx.irr_prompt_suffix:
                    proposal_prompt = proposal_prompt + "\n\n" + ctx.irr_prompt_suffix
                proposal_prompt = proposal_prompt + (
                    "\n\nHYBRID REVIEW-GATED MODE:\n"
                    "Propose additions that complement the approved active codebook. "
                    "Return a complete valid hierarchy for the proposed additions; "
                    "these are inactive suggestions and will not be applied until a "
                    "researcher explicitly approves them."
                ) + "\n\n" + format_untrusted_data_block(
                    "Approved codebook: do not duplicate these codes",
                    json.dumps(
                        [
                            {
                                "id": code.id,
                                "name": code.name,
                                "definition": code.definition,
                                "parent_id": code.parent_id,
                                "level": code.level,
                            }
                            for code in frozen_codebook.codes
                        ],
                        ensure_ascii=False,
                        sort_keys=True,
                    ),
                )
                proposal_prompt = ctx.apply_analytic_goal(proposal_prompt)
                discovered_hierarchy = await discover_thematic_hierarchy_async(
                    discovery_prompt=proposal_prompt,
                    model_name=ctx.model_name,
                    trace_id=ctx.trace_id,
                    max_budget=ctx.max_budget,
                    model_justification=ctx.model_justification,
                    reasoning_effort=ctx.reasoning_effort,
                    budget_reservation=ctx.budget_reservation,
                    openrouter_route_policy=ctx.openrouter_route_policy,
                    observability_content_policy=ctx.observability_content_policy,
                )
            coverage = await run_frozen_codebook_application_async(
                units,
                codebook=frozen_codebook,
                source_sha256=source_sha256,
                model_name=ctx.model_name,
                trace_id=ctx.trace_id,
                max_budget=ctx.max_budget,
                model_justification=ctx.model_justification,
                reasoning_effort=ctx.reasoning_effort,
                budget_reservation=ctx.budget_reservation,
                checkpoint_file=ctx.exhaustive_checkpoint_file,
                policy_sha256=codebook_policy_sha256(policy),
                application_prompt_prefix=application_prompt_prefix,
                timeout_seconds=ctx.llm_timeout_seconds,
                num_retries=ctx.llm_max_retries,
                require_native_json_schema=ctx.require_native_json_schema,
                openrouter_route_policy=ctx.openrouter_route_policy,
                observability_content_policy=ctx.observability_content_policy,
            )
            if discovered_hierarchy is not None:
                proposals = record_codebook_proposals(
                    state,
                    code_hierarchy_to_codebook(discovered_hierarchy).codes,
                    trace_id=ctx.trace_id,
                    model_name=ctx.model_name,
                )
                coverage.run_report["proposal_discovery_executed"] = True
                coverage.run_report["proposal_count"] = len(proposals)
        else:
            partition_report: dict = {}
            discovery_selector = None
            if ctx.thematic_discovery_strategy == "partitioned_qca_consolidation":
                if ctx.prompt_overrides.get("thematic_coding"):
                    raise RuntimeError(
                        "Partitioned QCA discovery does not accept a whole-corpus prompt override."
                    )
                if ctx.frozen_analytic_goal is None:
                    raise RuntimeError(
                        "Partitioned QCA discovery requires a frozen analytic goal."
                    )
                if not ctx.exhaustive_checkpoint_file:
                    raise RuntimeError(
                        "Partitioned QCA discovery requires an explicit checkpoint file."
                    )
                from qc_clean.core.partitioned_qca_discovery import (
                    discover_partitioned_qca_hierarchy,
                )

                checkpoint_path = Path(ctx.exhaustive_checkpoint_file)
                report_path = checkpoint_path.with_suffix(".discovery.json")
                if checkpoint_path.exists() and not report_path.exists():
                    raise RuntimeError(
                        "Partitioned QCA checkpoint is missing its discovery report."
                    )
                if report_path.exists():
                    loaded_report = json.loads(report_path.read_text(encoding="utf-8"))
                    if (
                        not isinstance(loaded_report, dict)
                        or loaded_report.get("strategy")
                        != "partitioned_qca_consolidation"
                        or loaded_report.get("analytic_goal_sha256")
                        != ctx.frozen_analytic_goal.goal_sha256
                        or loaded_report.get("model_name") != ctx.model_name
                        or loaded_report.get("trace_id") != ctx.trace_id
                    ):
                        raise RuntimeError(
                            "Partitioned QCA discovery report does not match this run."
                        )
                    partition_report.update(loaded_report)

                async def discovery_selector(**kwargs):
                    result = await discover_partitioned_qca_hierarchy(
                        state.corpus.documents,
                        frozen_goal=ctx.frozen_analytic_goal,
                        max_chars=ctx.thematic_discovery_max_chars,
                        max_concurrency=ctx.thematic_discovery_max_concurrency,
                        max_structural_repairs=(
                            ctx.thematic_discovery_max_structural_repairs
                        ),
                        checkpoint_file=report_path.with_suffix(".partial.json"),
                        **{
                            key: value
                            for key, value in kwargs.items()
                            if key != "prompt"
                        },
                    )
                    partition_report.update(result.report)
                    temporary = report_path.with_name(f".{report_path.name}.tmp")
                    temporary.parent.mkdir(parents=True, exist_ok=True)
                    temporary.write_text(
                        json.dumps(
                            result.report,
                            ensure_ascii=False,
                            indent=2,
                            sort_keys=True,
                        )
                        + "\n",
                        encoding="utf-8",
                    )
                    temporary.replace(report_path)
                    return result.hierarchy

                prompt = ctx.apply_analytic_goal(
                    "PARTITIONED QCA DISCOVERY: the source corpus is supplied only through "
                    "bounded whole-document groups, followed by semantic consolidation."
                )
            else:
                combined_text = _build_combined_text(state)
                num_interviews = state.corpus.num_documents
                if ctx.prompt_overrides.get("thematic_coding"):
                    surface = get_prompt_override_surface("thematic_coding")
                    prompt = render_prompt_override(
                        stage_name=surface.stage_name,
                        template=ctx.prompt_overrides["thematic_coding"],
                        required_placeholders=surface.required_data_placeholders,
                        values={
                            "combined_text": combined_text,
                            "num_interviews": num_interviews,
                        },
                        optional_data_placeholders=surface.optional_data_placeholders,
                        metadata_placeholders=surface.metadata_placeholders,
                    )
                    logger.info(
                        "Using prompt override for exhaustive thematic discovery (%d chars)",
                        len(prompt),
                    )
                else:
                    prompt = _build_phase1_prompt(combined_text, num_interviews)
                if ctx.irr_prompt_suffix:
                    prompt = prompt + "\n\n" + ctx.irr_prompt_suffix
                prompt = ctx.apply_analytic_goal(prompt)
            coverage = await run_thematic_coverage_async(
                units,
                discovery_prompt=prompt,
                source_sha256=source_sha256,
                model_name=ctx.model_name,
                trace_id=ctx.trace_id,
                max_budget=ctx.max_budget,
                model_justification=ctx.model_justification,
                reasoning_effort=ctx.reasoning_effort,
                budget_reservation=ctx.budget_reservation,
                checkpoint_file=ctx.exhaustive_checkpoint_file,
                allow_model_switch_for_testing=ctx.exhaustive_allow_model_switch_for_testing,
                application_prompt_prefix=application_prompt_prefix,
                discovery_max_output_tokens=ctx.llm_stage_max_output_tokens.get(
                    self.name(), ctx.llm_max_output_tokens
                ),
                discovery_max_structural_repairs=(
                    ctx.thematic_discovery_max_structural_repairs
                ),
                timeout_seconds=ctx.llm_timeout_seconds,
                num_retries=ctx.llm_max_retries,
                require_native_json_schema=ctx.require_native_json_schema,
                openrouter_route_policy=ctx.openrouter_route_policy,
                observability_content_policy=ctx.observability_content_policy,
                batch_size=ctx.thematic_application_batch_size,
                application_max_concurrency=ctx.thematic_application_max_concurrency,
                application_semantic_repair_attempts=(
                    ctx.thematic_application_semantic_repairs
                ),
                discovery_selector=discovery_selector,
            )
            if partition_report:
                coverage.run_report["partitioned_discovery"] = partition_report
        codebook = coverage.codebook
        valid_code_ids = {code.id for code in codebook.codes}
        decisions_by_id = {
            decision.unit_id: decision for decision in coverage.decisions
        }
        if set(decisions_by_id) != {segment.id for segment in segments}:
            raise RuntimeError(
                "Completed thematic coverage decisions do not match canonical segments"
            )
        units_by_id = {unit.unit_id: unit for unit in units}

        evidence_by_target: dict[tuple[str, str], list] | None = None
        narrow_evidence_report = None
        if ctx.narrow_evidence_coding:
            from collections import defaultdict

            from qc_clean.core.narrow_evidence import (
                bind_full_context_emphasis,
                run_narrow_evidence_async,
            )

            if not ctx.narrow_evidence_checkpoint_file:
                raise RuntimeError(
                    "Narrow evidence selection requires an explicit checkpoint path."
                )
            narrow = await run_narrow_evidence_async(
                units,
                coverage.decisions,
                codebook=codebook,
                model_name=ctx.model_name,
                trace_id=ctx.trace_id,
                max_budget=ctx.max_budget,
                model_justification=ctx.model_justification,
                reasoning_effort=ctx.reasoning_effort,
                budget_reservation=ctx.budget_reservation,
                timeout_seconds=ctx.llm_timeout_seconds,
                num_retries=ctx.llm_max_retries,
                require_native_json_schema=ctx.require_native_json_schema,
                openrouter_route_policy=ctx.openrouter_route_policy,
                observability_content_policy=ctx.observability_content_policy,
                checkpoint_file=ctx.narrow_evidence_checkpoint_file,
                max_concurrency=ctx.narrow_evidence_max_concurrency,
            )
            grouped = defaultdict(list)
            for span in narrow.spans:
                grouped[(span.unit_id, span.code_id)].append(span)
            evidence_by_target = dict(grouped)
            for unit_id, code_id in narrow.removed_targets:
                decision = decisions_by_id[unit_id]
                decision.code_ids = [
                    selected for selected in decision.code_ids if selected != code_id
                ]
            narrow_evidence_report = narrow.run_report

        applications = []
        coded = no_code = 0
        for segment in segments:
            decision = decisions_by_id[segment.id]
            unknown = sorted(set(decision.code_ids) - valid_code_ids)
            if unknown:
                raise RuntimeError(
                    f"Completed thematic coverage decision for {segment.id} "
                    f"contains unknown code IDs: {unknown}"
                )
            if decision.code_ids:
                segment.decision = "coded"
                coded += 1
                for code_id in decision.code_ids:
                    emphasis = ()
                    if evidence_by_target is not None:
                        emphasis = bind_full_context_emphasis(
                            units_by_id[segment.id],
                            code_id,
                            evidence_by_target.get((segment.id, code_id), []),
                        )
                    applications.append(
                        CodeApplication(
                            code_id=code_id,
                            doc_id=segment.doc_id,
                            quote_text=segment.text,
                            speaker=segment.speaker or None,
                            start_char=segment.start_char,
                            end_char=segment.end_char,
                            quote_hash=quote_hash(segment.text, 0, len(segment.text)),
                            emphasis=[
                                EvidenceEmphasis(
                                    start_char=item.start_char,
                                    end_char=item.end_char,
                                    exact_text=item.exact_text,
                                    exact_hash=item.exact_hash,
                                    binding_mode=item.binding_mode,
                                )
                                for item in emphasis
                            ],
                            applied_by=Provenance.LLM,
                            codebook_version=codebook.version,
                        )
                    )
            else:
                segment.decision = "no_code"
                no_code += 1

        # Atomic promotion: no analytic state is changed until discovery and
        # every application batch have completed and validated.
        state.segments = segments
        state.codebook = codebook
        state.code_applications = applications
        state.config.extra = dict(state.config.extra)
        state.config.extra["thematic_coverage_run"] = coverage.run_report
        if narrow_evidence_report is not None:
            state.config.extra["narrow_evidence_run"] = narrow_evidence_report

        if coverage.hierarchy.analytical_memo:
            state.memos.append(AnalysisMemo(
                memo_type="coding",
                title="Exhaustive Thematic Coding Memo",
                content=coverage.hierarchy.analytical_memo,
                code_refs=[c.id for c in codebook.codes],
            ))

        ctx.phase1_json = coverage.hierarchy.model_dump_json(indent=2)
        from qc_clean.core.pipeline.pipeline_engine import persist_pipeline_context
        persist_pipeline_context(state, ctx, "phase1_json")
        replace_claims_for_stage(
            state,
            self.name(),
            claims_for_codes(state, self.name())
            + claims_for_code_applications(state, self.name()),
            no_claims_reason="exhaustive thematic coding produced no codes or applications",
        )

        logger.info(
            "Exhaustive coding complete: %d codes, %d/%d segments examined "
            "(%d coded, %d no-code), %d applications",
            len(codebook.codes), coded + no_code, len(segments), coded, no_code,
            len(applications),
        )
        return state


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _build_combined_text(state: ProjectState) -> str:
    return format_untrusted_documents(state.corpus.documents, label_prefix="Interview")


def _build_phase1_prompt(combined_text: str, num_interviews: int) -> str:
    return f"""You are a qualitative researcher analyzing {num_interviews} interview(s) to discover thematic codes.

ANALYTIC QUESTION: What are the key themes, patterns, and insights in these interviews?

CRITICAL INSTRUCTIONS:
1. Read through ALL interview content comprehensively
2. Distinguish between INTERVIEWER QUESTIONS and INTERVIEWEE RESPONSES — only code the interviewee's statements, not the interviewer's framing questions
3. Create a hierarchical code structure with up to 3 levels
4. Target 10-15 total codes (5-7 top-level themes with selective sub-codes). Merge overlapping themes rather than creating near-duplicates
5. Each code MUST have these fields:
   - id: Unique ID in CAPS_WITH_UNDERSCORES format
   - name: Clear human-readable name
   - description: 2-3 sentences explaining the code
   - semantic_definition: Clear definition of what qualifies for this code
   - parent_id: ID of parent code (null for top-level codes)
   - level: Hierarchy level (0=top, 1=sub, 2=detailed)
   - example_quotes: normally 2 source-groundable quotes from the INTERVIEWEE (not the interviewer), following the QUOTE CONTRACT below
   - mention_count: Count how many distinct times this theme is mentioned or referenced across the interview(s). Be precise — count actual mentions, not estimates
   - discovery_confidence: Float 0.0-1.0 using the FULL range:
     * 0.0-0.3: Weakly supported (mentioned once, tangentially)
     * 0.3-0.6: Moderately supported (mentioned a few times, some detail)
     * 0.6-0.8: Strongly supported (discussed substantively, with examples)
     * 0.8-1.0: Very strongly supported (major theme with extensive discussion)
   - reasoning: 1-2 sentences explaining WHY you created this code — what analytical decision led to it, what data pattern you noticed

6. Hierarchy: Level 0 = main themes, Level 1 = sub-themes, Level 2 = detailed codes
7. Codes must be mutually distinct — if two codes would share >50% of their supporting quotes, merge them

QUOTE CONTRACT (applies to every item in example_quotes):
- Each quote must be one contiguous character span copied from a single interviewee response in INTERVIEW CONTENT
- Do not join noncontiguous phrases or combine text from different sentences, responses, speakers, or interviews
- Do not use ellipses (`...` or `…`), brackets, omissions, or editorial insertions
- Do not add, remove, substitute, or reorder words; copy its spelling, capitalization, and punctuation exactly
- Do not add surrounding quotation marks unless those marks occur in the source span
- Prefer a complete clause of 8-40 words that is specific enough to resolve uniquely
- Normally provide exactly 2 valid quotes per code, selecting distinct evidence and using different responses or interviews when available
- Use one quote only when the corpus contains only one valid span for that code; add a third only when it contributes materially distinct evidence
- If a code is supported but you cannot supply a valid exact span, return an empty example_quotes list rather than paraphrasing or fabricating evidence

INTERVIEW CONTENT:
{combined_text}

Generate a complete hierarchical taxonomy of codes.

ANALYTICAL MEMO: After completing the analysis above, write a brief analytical memo (3-5 sentences) in the "analytical_memo" field recording:
- Key analytical decisions you made and why
- Patterns or surprises that emerged during analysis
- Uncertainties or areas needing further investigation"""
