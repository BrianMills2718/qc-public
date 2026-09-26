"""
Synthesis stage: wraps the current Phase 4 final synthesis & recommendations.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re

from qc_clean.core.claims import claims_for_synthesis, replace_claims_for_stage
from qc_clean.core.grounding import verify_anchor
from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.analysis_schemas import (
    AnalysisSynthesis,
    SynthesisClauseEvidence,
    SynthesisClauseEntailmentVerdict,
    SynthesisEntailmentClause,
    SynthesisEntailmentRequest,
    SynthesisEntailmentResponse,
    SynthesisStatementSupport,
)
from qc_clean.schemas.adapters import analysis_synthesis_to_synthesis
from qc_clean.schemas.domain import (
    AnalysisMemo,
    CodeApplication,
    ProjectState,
)
from ..pipeline_engine import PipelineContext, PipelineStage

logger = logging.getLogger(__name__)

_DIRECT_QUOTATION_MARKS = frozenset({'"', "“", "”", "„", "‟", "«", "»"})
_SINGLE_QUOTATION_RE = re.compile(
    r"(?<!\w)'[^\n]+?'(?!\w)|‘[^\n]+?’"
)
_MARKDOWN_BLOCK_QUOTE_RE = re.compile(r"(?m)^\s*>")


class SynthesisStage(PipelineStage):

    def name(self) -> str:
        return "synthesis"

    async def execute(self, state: ProjectState, ctx: PipelineContext) -> ProjectState:
        from qc_clean.core.llm.llm_handler import LLMHandler

        logger.info(
            "Starting synthesis: docs=%d, codes=%d, entities=%d, model=%s",
            state.corpus.num_documents, len(state.codebook.codes),
            len(state.entities), ctx.model_name,
        )
        llm = LLMHandler(
            model_name=ctx.model_name,
            model_justification=ctx.model_justification,
        )
        verifier_config = ctx.synthesis_entailment_verifier
        verifier_options = (
            ctx.synthesis_entailment_call_options()
            if verifier_config.enabled
            else None
        )

        bounded_source_map = ctx.downstream_corpus_mode == "grounded_evidence_digest"
        source_map = (
            _build_bounded_synthesis_source_map(
                state, max_chars=ctx.downstream_evidence_max_chars
            )
            if bounded_source_map
            else _build_synthesis_source_map(state)
        )
        phase1_text = format_untrusted_data_block(
            "Phase 1 code hierarchy JSON",
            ctx.require("phase1_json", self.name()),
        )
        phase2_text = format_untrusted_data_block(
            "Phase 2 perspective analysis JSON",
            ctx.require("phase2_json", self.name()),
        )
        phase3_text = format_untrusted_data_block(
            "Phase 3 relationship mapping JSON",
            ctx.require("phase3_json", self.name()),
        )

        prompt = _build_phase4_prompt(
            source_map,
            phase1_text,
            phase2_text,
            phase3_text,
            complete_source_map=not bounded_source_map,
        )
        prompt = ctx.apply_analytic_goal(prompt)

        phase4_response = await llm.extract_structured(
            prompt, AnalysisSynthesis, **ctx.llm_call_options(self.name())
        )
        phase4_response, normalized_fields = (
            normalize_synthesis_quotation_presentation(phase4_response)
        )
        if normalized_fields:
            logger.info(
                "Removed direct-quotation presentation from %d generated "
                "synthesis field(s) before publication validation",
                normalized_fields,
            )
        phase4_response, unsupported_statements = (
            narrow_synthesis_to_supported_statements(phase4_response)
        )
        if unsupported_statements:
            logger.warning(
                "Dropped %d unsupported synthesis statement(s) before publication",
                unsupported_statements,
            )
        try:
            validate_synthesis_publication(phase4_response, state)
        except ValueError as error:
            if not _is_repairable_synthesis_publication_error(error):
                raise
            if (
                ctx.observability_content_policy is not None
                and ctx.observability_content_policy.mode == "metadata_only"
            ):
                logger.warning(
                    "Repairing rejected synthesis output: error_type=%s",
                    type(error).__name__,
                )
            else:
                logger.warning("Repairing rejected synthesis output: %s", error)
            repair_options = ctx.llm_call_options(f"{self.name()}_repair")
            application_references, _ = _application_reference_maps(
                {application.id: application for application in state.code_applications}
            )
            phase4_response = await llm.extract_structured(
                _build_synthesis_repair_prompt(
                    prompt,
                    phase4_response,
                    error,
                    allowed_application_references=sorted(
                        application_references.values()
                    ),
                ),
                AnalysisSynthesis,
                **repair_options,
            )
            phase4_response, normalized_fields = (
                normalize_synthesis_quotation_presentation(phase4_response)
            )
            if normalized_fields:
                logger.info(
                    "Removed direct-quotation presentation from %d generated "
                    "repaired synthesis field(s) before publication validation",
                    normalized_fields,
                )
            phase4_response, unsupported_statements = (
                narrow_synthesis_to_supported_statements(phase4_response)
            )
            if unsupported_statements:
                logger.warning(
                    "Dropped %d unsupported repaired synthesis statement(s) "
                    "before publication",
                    unsupported_statements,
                )
            validate_synthesis_publication(phase4_response, state)
        if verifier_config.enabled:
            request = build_synthesis_entailment_request(phase4_response, state)
            assert verifier_config.model_name is not None
            verifier = LLMHandler(
                model_name=verifier_config.model_name,
                model_justification=verifier_config.model_justification,
            )
            verifier_response = await verifier.extract_structured(
                ctx.apply_analytic_goal(build_synthesis_entailment_prompt(request)),
                SynthesisEntailmentResponse,
                **verifier_options,
            )
            validate_synthesis_entailment_identity(request, verifier_response)
            try:
                validate_synthesis_entailment_response(request, verifier_response)
            except ValueError as error:
                logger.warning("Repairing source-rejected synthesis: %s", error)
                phase4_response = await llm.extract_structured(
                    _build_synthesis_entailment_repair_prompt(
                        prompt, phase4_response, request, verifier_response
                    ),
                    AnalysisSynthesis,
                    **ctx.llm_call_options("synthesis_entailment_repair"),
                )
                phase4_response, _ = normalize_synthesis_quotation_presentation(
                    phase4_response
                )
                phase4_response, _ = narrow_synthesis_to_supported_statements(
                    phase4_response
                )
                validate_synthesis_publication(phase4_response, state)
                repaired_request = build_synthesis_entailment_request(
                    phase4_response, state
                )
                repaired_verdict = await verifier.extract_structured(
                    ctx.apply_analytic_goal(
                        build_synthesis_entailment_prompt(repaired_request)
                    ),
                    SynthesisEntailmentResponse,
                    **verifier_options,
                )
                validate_synthesis_entailment_response(
                    repaired_request, repaired_verdict
                )
        state = promote_synthesis_response(phase4_response, state)

        logger.info("Synthesis complete")
        return state


def _is_repairable_synthesis_publication_error(error: ValueError) -> bool:
    """Allow one corrective model pass only for known response-shape failures."""
    message = str(error)
    return (
        "support must cover every emitted statement index exactly" in message
        or "support references unknown application IDs" in message
        or "must not present generated text as a direct quotation" in message
    )


def _build_synthesis_repair_prompt(
    original_prompt: str,
    rejected_response: AnalysisSynthesis,
    error: ValueError,
    *,
    allowed_application_references: list[str],
) -> str:
    """Ask for one constrained correction without changing source evidence."""
    rejected_json = json.dumps(
        rejected_response.model_dump(mode="json"), ensure_ascii=False, sort_keys=True
    )
    return (
        original_prompt
        + "\n\nREPAIR TASK: The prior candidate below was rejected before publication. "
        "Return a complete replacement JSON object, not a patch. Preserve only "
        "claims supported by the supplied source map and compact application "
        "references. Do not use quotation marks, apostrophe-delimited quotes, or "
        "Markdown block quotes in generated analytic prose. Ensure support rows "
        "cover every finding and pattern index exactly. Copy application "
        "references only from the source map; if a statement has no matching "
        "application, omit it rather than guessing a nearby reference.\n\n"
        + format_untrusted_data_block("Validator rejection reason", str(error))
        + "\n\n"
        + format_untrusted_data_block("Rejected synthesis candidate JSON", rejected_json)
        + "\n\nALLOWED APPLICATION REFERENCES FOR THIS PROJECT: "
        + json.dumps(allowed_application_references)
        + ". Any other application reference in the rejected candidate is invalid. "
        "For each retained statement, select only a listed reference whose "
        "source-map text actually supports it; otherwise omit the statement."
    )


def _build_synthesis_entailment_repair_prompt(
    original_prompt: str,
    rejected_response: AnalysisSynthesis,
    request: SynthesisEntailmentRequest,
    verdict: SynthesisEntailmentResponse,
) -> str:
    """Give the generator one source-bound correction, then verify it anew."""
    feedback = {
        "candidate": rejected_response.model_dump(mode="json"),
        "exact_clause_evidence": request.model_dump(mode="json"),
        "independent_verdict": verdict.model_dump(mode="json"),
    }
    return (
        original_prompt
        + "\n\nSOURCE-SUPPORT REPAIR TASK: The candidate below failed an independent "
        "check against its own selected source passages. Return a complete "
        "replacement JSON object, not a patch. Each finding and pattern must "
        "be one atomic statement fully supported at its stated scope by its "
        "selected applications. For comparisons, select direct evidence from "
        "every side being compared. Narrow or omit unsupported material; "
        "do not simply attach more unrelated passages. If the corpus cannot "
        "support a finding or pattern, leave its list empty and state the "
        "uncertainty in the analytical memo. Keep the executive summary and "
        "recommendations within the retained, supported findings; if none "
        "remain, state that no source-supported conclusion was reached. "
        "The replacement will receive a "
        "new independent check before promotion.\n\n"
        + format_untrusted_data_block(
            "Rejected candidate, exact selected passages, and verifier feedback",
            json.dumps(feedback, ensure_ascii=False, sort_keys=True),
        )
    )


def promote_synthesis_response(
    response: AnalysisSynthesis,
    state: ProjectState,
) -> ProjectState:
    """Validate and atomically promote one synthesis response."""
    normalized = validate_synthesis_publication(response, state)
    promoted = state.model_copy(deep=True)
    promoted.synthesis = analysis_synthesis_to_synthesis(normalized)

    if normalized.analytical_memo:
        promoted.memos.append(AnalysisMemo(
            memo_type="theoretical",
            title="Synthesis & Recommendations Memo",
            content=normalized.analytical_memo,
            code_refs=[c.id for c in promoted.codebook.codes],
        ))

    stage_name = "synthesis"
    replace_claims_for_stage(
        promoted,
        stage_name,
        claims_for_synthesis(promoted, stage_name),
        no_claims_reason=(
            "synthesis produced no findings, patterns, recommendations, "
            "or confidence claims"
        ),
    )
    return promoted


def promote_entailment_verified_synthesis_response(
    response: AnalysisSynthesis,
    entailment_response: SynthesisEntailmentResponse | None,
    state: ProjectState,
) -> ProjectState:
    """Promote only after a complete digest-bound semantic verdict passes.

    This provider-free boundary is intentionally separate from
    ``SynthesisStage.execute`` until the frozen verifier calibration succeeds.
    """
    request = build_synthesis_entailment_request(response, state)
    validate_synthesis_entailment_response(request, entailment_response)
    return promote_synthesis_response(response, state)


def build_synthesis_entailment_request(
    response: AnalysisSynthesis,
    state: ProjectState,
) -> SynthesisEntailmentRequest:
    """Build an immutable clause/evidence packet after custody validation."""
    normalized = validate_synthesis_publication(response, state)
    applications = _verified_application_index(state)
    clauses: list[SynthesisEntailmentClause] = []
    for kind, statements, support in (
        ("finding", normalized.key_findings, normalized.key_finding_support),
        (
            "pattern",
            normalized.cross_cutting_patterns,
            normalized.cross_cutting_pattern_support,
        ),
    ):
        by_index = {item.statement_index: item for item in support}
        for statement_index, statement in enumerate(statements):
            support_item = by_index[statement_index]
            evidence = []
            for application_id in support_item.supporting_application_ids:
                application = applications[application_id]
                assert application.start_char is not None
                assert application.end_char is not None
                evidence.append(
                    SynthesisClauseEvidence(
                        application_id=application.id,
                        code_id=application.code_id,
                        document_id=application.doc_id,
                        start_char=application.start_char,
                        end_char=application.end_char,
                        quote_hash=application.quote_hash,
                        exact_text=application.quote_text,
                    )
                )
            clauses.append(
                SynthesisEntailmentClause(
                    clause_id=f"{kind}:{statement_index}:clause:0",
                    text=statement,
                    evidence=evidence,
                )
            )

    return SynthesisEntailmentRequest(
        candidate_digest=_synthesis_entailment_digest(clauses),
        clauses=clauses,
    )


def build_synthesis_entailment_prompt(
    request: SynthesisEntailmentRequest,
) -> str:
    """Render only the immutable verifier packet as untrusted source data."""
    packet = format_untrusted_data_block(
        "Candidate clauses and their exact selected source applications",
        request.model_dump_json(indent=2),
    )
    return f"""Independently verify whether each generated qualitative-synthesis clause is semantically supported by only the exact evidence attached to that clause.

Rules:
- Evaluate every clause independently. Never use evidence attached to another clause.
- Do not retrieve, infer, or substitute other evidence.
- Do not rewrite, split, merge, repair, or omit any clause.
- Copy candidate_digest and every clause_id and application_id exactly.
- Return exactly one clause verdict per supplied clause and exactly one evidence verdict per supplied application.
- supported: the selected evidence, alone or jointly, entails the whole clause at its stated scope and strength.
- partial: some material content is supported, but a qualifier, relation, scope, or conjunct is not.
- unsupported: the selected evidence does not support the material clause.
- ambiguous: the selected evidence permits materially different readings or does not permit a confident decision.
- non_atomic: the clause contains independently decidable material claims that require separate verification.
- contributes: this selected passage makes a semantically relevant contribution to support for the clause.
- does_not_support: this selected passage does not contribute support for the clause.
- contradicts: this selected passage conflicts with the clause.
- ambiguous evidence: this selected passage's relationship to the clause cannot be resolved.
- Rationale must be concise analytic prose. Do not quote source text.

{packet}
"""


def _synthesis_entailment_digest(
    clauses: list[SynthesisEntailmentClause]
    | tuple[SynthesisEntailmentClause, ...],
) -> str:
    """Hash canonical clause/evidence content; never trust a supplied digest."""
    digest_payload = {
        "contract_version": 1,
        "clauses": [clause.model_dump(mode="json") for clause in clauses],
    }
    return hashlib.sha256(
        json.dumps(
            digest_payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def validate_synthesis_entailment_response(
    request: SynthesisEntailmentRequest,
    response: SynthesisEntailmentResponse | None,
) -> None:
    """Fail closed unless every exact clause/evidence row is supported."""
    validated = validate_synthesis_entailment_identity(request, response)
    expected_clauses = {clause.clause_id: clause for clause in request.clauses}
    for verdict in validated.verdicts:
        clause = expected_clauses[verdict.clause_id]
        _validate_synthesis_clause_entailment(clause, verdict)


def validate_synthesis_entailment_identity(
    request: SynthesisEntailmentRequest,
    response: SynthesisEntailmentResponse | None,
) -> SynthesisEntailmentResponse:
    """Validate immutable request binding and exact response cardinality."""
    if response is None:
        raise ValueError("Synthesis entailment verifier is unavailable")
    recomputed_digest = _synthesis_entailment_digest(request.clauses)
    if request.candidate_digest != recomputed_digest:
        raise ValueError("Synthesis entailment request digest is corrupt")
    if response.contract_version != request.contract_version:
        raise ValueError("Synthesis entailment contract version mismatch")
    if response.candidate_digest != request.candidate_digest:
        raise ValueError("Synthesis entailment candidate digest mismatch")

    expected_clauses = {clause.clause_id: clause for clause in request.clauses}
    actual_verdicts = {verdict.clause_id: verdict for verdict in response.verdicts}
    if actual_verdicts.keys() != expected_clauses.keys():
        missing = sorted(expected_clauses.keys() - actual_verdicts.keys())
        extra = sorted(actual_verdicts.keys() - expected_clauses.keys())
        raise ValueError(
            "Synthesis entailment verdicts must cover every clause exactly; "
            f"missing={missing}, extra={extra}"
        )

    for clause_id, clause in expected_clauses.items():
        verdict = actual_verdicts[clause_id]
        _validate_synthesis_clause_entailment_identity(clause, verdict)
    return response


def _validate_synthesis_clause_entailment_identity(
    clause: SynthesisEntailmentClause,
    verdict: SynthesisClauseEntailmentVerdict,
) -> None:
    """Validate complete evidence accounting without judging eligibility."""
    expected_application_ids = {
        evidence.application_id for evidence in clause.evidence
    }
    evidence_verdicts = {
        item.application_id: item for item in verdict.evidence_verdicts
    }
    if evidence_verdicts.keys() != expected_application_ids:
        missing = sorted(expected_application_ids - evidence_verdicts.keys())
        extra = sorted(evidence_verdicts.keys() - expected_application_ids)
        raise ValueError(
            "Synthesis entailment evidence verdicts must cover every selected "
            f"application exactly for {clause.clause_id}; "
            f"missing={missing}, extra={extra}"
        )


def _validate_synthesis_clause_entailment(
    clause: SynthesisEntailmentClause,
    verdict: SynthesisClauseEntailmentVerdict,
) -> None:
    """Enforce publication eligibility after identity validation."""
    if verdict.disposition != "supported":
        raise ValueError(
            "Synthesis entailment rejected clause "
            f"{clause.clause_id}: {verdict.disposition}"
        )
    noncontributing = sorted(
        item.application_id
        for item in verdict.evidence_verdicts
        if item.disposition != "contributes"
    )
    if noncontributing:
        raise ValueError(
            "Synthesis entailment selected evidence must all contribute for "
            f"{clause.clause_id}: {', '.join(noncontributing)}"
        )


def _verified_application_index(state: ProjectState) -> dict[str, CodeApplication]:
    """Return anchored applications keyed by unique ID or fail closed."""
    documents = {document.id: document.content for document in state.corpus.documents}
    if len(documents) != len(state.corpus.documents):
        raise ValueError("Synthesis evidence corpus contains duplicate document IDs")
    known_code_ids = {code.id for code in state.codebook.codes}
    applications: dict[str, CodeApplication] = {}
    for application in state.code_applications:
        if application.id in applications:
            raise ValueError(
                f"Synthesis evidence contains duplicate application ID: {application.id}"
            )
        if application.code_id not in known_code_ids:
            raise ValueError(
                f"Synthesis evidence application references an unknown code: "
                f"{application.id}"
            )
        if application.codebook_version != state.codebook.version:
            raise ValueError(
                f"Synthesis evidence application has a stale codebook version: "
                f"{application.id}"
            )
        content = documents.get(application.doc_id)
        if content is None:
            raise ValueError(
                "Synthesis evidence references an unknown document: "
                f"{application.id}"
            )
        if not verify_anchor(
            content,
            application.start_char,
            application.end_char,
            application.quote_hash,
        ):
            raise ValueError(
                f"Synthesis evidence application is not source-verified: {application.id}"
            )
        assert application.start_char is not None
        assert application.end_char is not None
        if content[application.start_char:application.end_char] != application.quote_text:
            raise ValueError(
                f"Synthesis evidence text does not equal its source span: {application.id}"
            )
        applications[application.id] = application
    return applications


def _build_synthesis_source_map(state: ProjectState) -> str:
    """Render every source byte once, annotated with exact covering applications."""
    applications = _verified_application_index(state)
    application_references, _ = _application_reference_maps(applications)
    rows = []
    for document_index, document in enumerate(state.corpus.documents, start=1):
        rows.append(
            json.dumps(
                {
                    "k": "d",
                    "d": document_index,
                    "id": document.id,
                    "name": document.name,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        )
        document_applications = sorted(
            (
                application
                for application in applications.values()
                if application.doc_id == document.id
            ),
            key=lambda application: (
                application.start_char,
                application.end_char,
                application.code_id,
                application.id,
            ),
        )
        boundaries = {0, len(document.content)}
        for application in document_applications:
            assert application.start_char is not None
            assert application.end_char is not None
            boundaries.update((application.start_char, application.end_char))
        ordered_boundaries = sorted(boundaries)
        for start_char, end_char in zip(
            ordered_boundaries,
            ordered_boundaries[1:],
        ):
            if start_char == end_char:
                continue
            references = [
                {
                    "application_id": application.id,
                    "code_id": application.code_id,
                }
                for application in document_applications
                if (
                    application.start_char is not None
                    and application.end_char is not None
                    and application.start_char <= start_char
                    and application.end_char >= end_char
                )
            ]
            rows.append(
                json.dumps(
                    {
                        "k": "s",
                        "d": document_index,
                        "s": start_char,
                        "e": end_char,
                        "a": [
                            [
                                application_references[reference["application_id"]],
                                reference["code_id"],
                            ]
                            for reference in references
                        ],
                        "t": document.content[start_char:end_char],
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
            )
    return format_untrusted_data_block(
        "Complete source map with exact code-application bindings JSONL",
        "\n".join(rows),
    )


def _build_bounded_synthesis_source_map(
    state: ProjectState, *, max_chars: int
) -> str:
    """Render a document/code-stratified subset of exact anchored applications."""
    applications = _verified_application_index(state)
    application_references, _ = _application_reference_maps(applications)
    rows: list[str] = []
    by_document: dict[str, list[CodeApplication]] = {
        document.id: [] for document in state.corpus.documents
    }
    for application in applications.values():
        by_document[application.doc_id].append(application)
    for document_applications in by_document.values():
        document_applications.sort(
            key=lambda item: (
                item.start_char,
                item.end_char,
                item.code_id,
                item.id,
            )
        )
        by_code: dict[str, list[CodeApplication]] = {}
        for application in document_applications:
            by_code.setdefault(application.code_id, []).append(application)
        document_applications[:] = [
            application
            for position in range(max(map(len, by_code.values()), default=0))
            for code_id in sorted(by_code)
            if position < len(by_code[code_id])
            for application in (by_code[code_id][position],)
        ]

    for document_index, document in enumerate(state.corpus.documents, start=1):
        rows.append(
            json.dumps(
                {"k": "d", "d": document_index, "id": document.id, "name": document.name},
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
        )
    cursors = {document.id: 0 for document in state.corpus.documents}
    included = 0
    while True:
        added = False
        for document_index, document in enumerate(state.corpus.documents, start=1):
            document_applications = by_document[document.id]
            cursor = cursors[document.id]
            if cursor >= len(document_applications):
                continue
            application = document_applications[cursor]
            cursors[document.id] += 1
            row = json.dumps(
                {
                    "k": "a",
                    "d": document_index,
                    "r": application_references[application.id],
                    "c": application.code_id,
                    "s": application.start_char,
                    "e": application.end_char,
                    "speaker": application.speaker,
                    "t": application.quote_text,
                },
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            )
            if sum(len(existing) + 1 for existing in rows) + len(row) <= max_chars:
                rows.append(row)
                included += 1
                added = True
        if not added:
            break
    if included == 0:
        raise RuntimeError("Bounded synthesis source map contains no applications")
    logger.info(
        "Built bounded synthesis source map: included=%d total=%d payload_chars=%d "
        "max_chars=%d",
        included,
        len(applications),
        sum(len(row) + 1 for row in rows),
        max_chars,
    )
    return format_untrusted_data_block(
        "Bounded exact code-application evidence map JSONL", "\n".join(rows)
    )


def _application_reference_maps(
    applications: dict[str, CodeApplication],
) -> tuple[dict[str, str], dict[str, str]]:
    """Build compact deterministic prompt references and their exact ID inverse."""
    ordered = sorted(
        applications.values(),
        key=lambda application: (
            application.doc_id,
            application.start_char,
            application.end_char,
            application.code_id,
            application.id,
        ),
    )
    by_application_id = {
        application.id: f"A{index:04d}"
        for index, application in enumerate(ordered, start=1)
    }
    by_reference = {
        reference: application_id
        for application_id, reference in by_application_id.items()
    }
    return by_application_id, by_reference


def validate_synthesis_publication(
    response: AnalysisSynthesis,
    state: ProjectState,
) -> AnalysisSynthesis:
    """Return ID-normalized synthesis or reject it before publication."""
    applications = _verified_application_index(state)
    _, application_ids_by_reference = _application_reference_maps(applications)
    normalized = response.model_copy(deep=True)
    for item in [
        *normalized.key_finding_support,
        *normalized.cross_cutting_pattern_support,
    ]:
        item.supporting_application_ids = [
            application_ids_by_reference.get(reference, reference)
            for reference in item.supporting_application_ids
        ]

    generated_text = [
        normalized.executive_summary,
        *normalized.key_findings,
        *normalized.cross_cutting_patterns,
        *[
            text
            for recommendation in normalized.actionable_recommendations
            for text in (recommendation.title, recommendation.description)
        ],
        *[confidence.evidence for confidence in normalized.confidence_assessment],
        normalized.analytical_memo,
    ]
    if any(_contains_direct_quotation(text) for text in generated_text):
        raise ValueError(
            "Synthesis analytic prose must not present generated text as a direct "
            "quotation; publish exact application evidence separately"
        )

    _validate_statement_support(
        label="key finding",
        statements=normalized.key_findings,
        support=normalized.key_finding_support,
        applications=applications,
    )
    _validate_statement_support(
        label="cross-cutting pattern",
        statements=normalized.cross_cutting_patterns,
        support=normalized.cross_cutting_pattern_support,
        applications=applications,
    )
    return normalized


def _contains_direct_quotation(text: str) -> bool:
    """Detect common direct-quotation presentation without banning apostrophes."""
    return (
        any(mark in text for mark in _DIRECT_QUOTATION_MARKS)
        or _SINGLE_QUOTATION_RE.search(text) is not None
        or _MARKDOWN_BLOCK_QUOTE_RE.search(text) is not None
    )


def normalize_synthesis_quotation_presentation(
    response: AnalysisSynthesis,
) -> tuple[AnalysisSynthesis, int]:
    """Remove quotation syntax from generated prose without rewriting its words.

    Exact source quotations live in separately anchored code applications. This
    presentation-only normalization prevents a model's decorative quote marks
    from implying that generated analytic prose is verbatim source evidence.
    """
    normalized = response.model_copy(deep=True)
    changed_fields = 0

    def normalize_text(text: str) -> str:
        nonlocal changed_fields
        value = _SINGLE_QUOTATION_RE.sub(
            lambda match: match.group(0)[1:-1],
            text,
        )
        value = "".join(
            character
            for character in value
            if character not in _DIRECT_QUOTATION_MARKS
        )
        value = _MARKDOWN_BLOCK_QUOTE_RE.sub("", value)
        if value != text:
            changed_fields += 1
        return value

    normalized.executive_summary = normalize_text(normalized.executive_summary)
    normalized.key_findings = [
        normalize_text(text) for text in normalized.key_findings
    ]
    normalized.cross_cutting_patterns = [
        normalize_text(text) for text in normalized.cross_cutting_patterns
    ]
    for recommendation in normalized.actionable_recommendations:
        recommendation.title = normalize_text(recommendation.title)
        recommendation.description = normalize_text(recommendation.description)
    for confidence in normalized.confidence_assessment:
        confidence.evidence = normalize_text(confidence.evidence)
    normalized.analytical_memo = normalize_text(normalized.analytical_memo)
    return normalized, changed_fields


def narrow_synthesis_to_supported_statements(
    response: AnalysisSynthesis,
) -> tuple[AnalysisSynthesis, int]:
    """Drop statements for which the model supplied no evidence row.

    This is a narrowing operation only: it never invents evidence or repairs an
    invalid reference. Duplicate or out-of-range support indices remain visible
    to the publication validator and still fail closed.
    """
    normalized = response.model_copy(deep=True)
    dropped = 0

    def narrow(
        statements: list[str], support: list[SynthesisStatementSupport]
    ) -> tuple[list[str], list[SynthesisStatementSupport]]:
        nonlocal dropped
        indices = [item.statement_index for item in support]
        if len(indices) != len(set(indices)) or any(
            index < 0 or index >= len(statements) for index in indices
        ):
            return statements, support
        supported = set(indices)
        if supported == set(range(len(statements))):
            return statements, support
        retained_statements: list[str] = []
        retained_support: list[SynthesisStatementSupport] = []
        by_index = {item.statement_index: item for item in support}
        for old_index, statement in enumerate(statements):
            if old_index not in supported:
                dropped += 1
                continue
            retained_statements.append(statement)
            item = by_index[old_index]
            item.statement_index = len(retained_statements) - 1
            retained_support.append(item)
        return retained_statements, retained_support

    normalized.key_findings, normalized.key_finding_support = narrow(
        normalized.key_findings, normalized.key_finding_support
    )
    (
        normalized.cross_cutting_patterns,
        normalized.cross_cutting_pattern_support,
    ) = narrow(
        normalized.cross_cutting_patterns,
        normalized.cross_cutting_pattern_support,
    )
    return normalized, dropped


def _validate_statement_support(
    *,
    label: str,
    statements: list[str],
    support: list[SynthesisStatementSupport],
    applications: dict[str, CodeApplication],
) -> None:
    """Require exact application support and derive its code projection."""
    if len(statements) != len(set(statements)):
        raise ValueError(f"Synthesis contains duplicate {label} statements")
    support_indices = [item.statement_index for item in support]
    if len(support_indices) != len(set(support_indices)):
        raise ValueError(f"Synthesis contains duplicate {label} support rows")
    if set(support_indices) != set(range(len(statements))):
        raise ValueError(
            f"Synthesis {label} support must cover every emitted statement index "
            "exactly"
        )

    for item in support:
        application_ids = item.supporting_application_ids
        if not application_ids or len(application_ids) != len(set(application_ids)):
            raise ValueError(
                f"Synthesis {label} support requires unique non-empty application IDs"
            )
        unknown_applications = sorted(set(application_ids) - applications.keys())
        if unknown_applications:
            raise ValueError(
                f"Synthesis {label} support references unknown application IDs: "
                f"{', '.join(unknown_applications)}"
            )
        item._derived_supporting_code_ids = list(
            dict.fromkeys(
                applications[application_id].code_id
                for application_id in application_ids
            )
        )


def _build_phase4_prompt(
    source_map: str,
    phase1_text: str,
    phase2_text: str,
    phase3_text: str,
    *,
    complete_source_map: bool = True,
) -> str:
    source_heading = (
        "COMPLETE CORPUS SOURCE MAP WITH EXACT APPLICATION BINDINGS"
        if complete_source_map
        else "BOUNDED EXACT APPLICATION EVIDENCE MAP"
    )
    source_legend = (
        '- Source row: k="s", d=document index, s=start offset, e=end offset,\n'
        '  a=[[compact application reference, code ID], ...], t=exact source text\n'
        '- Concatenating t in source-row order for a document reconstructs every source\n'
        '  byte exactly once; an empty a list means the interval is uncoded context'
        if complete_source_map
        else '- Application row: k="a", d=document index, r=compact application reference,\n'
        '  c=code ID, s/e=exact source offsets, speaker=speaker label, t=exact quote\n'
        '- The bounded map is stratified across documents and codes; it does not contain\n'
        '  uncoded source text and does not claim exhaustive source reconstruction'
    )
    return f"""Synthesize all analysis phases into a final qualitative coding report.

CRITICAL RULES:
- Do NOT invent statistics, percentages, or numeric estimates that are not directly stated in the sources
- Do NOT use language like "~70% prevalence" or "estimated frequency: 80%" — these are fabricated
- Use qualitative scope words only when the selected passages establish that scope
- The executive_summary should be 2-4 sentences, not a full paragraph
- Key findings must be limited to what their selected source passages establish
- Recommendations should be specific to the corpus, not generic consulting advice
- For every key finding, add one key_finding_support item using its zero-based statement_index
- For every cross-cutting pattern, add one cross_cutting_pattern_support item using its zero-based statement_index
- Treat key findings and cross-cutting patterns as analytic paraphrases: do not use quotation marks or present generated wording as a direct quote
- Treat ALL generated analytic prose as paraphrase: executive_summary, findings, patterns, recommendation titles/descriptions, confidence evidence, and analytical_memo must not use single, double, curly, guillemet, or Markdown block quotation presentation
- For every support item, copy one or more exact compact application references (for example A0001) from the source map into supporting_application_ids
- Support rows contain only statement_index and supporting_application_ids; the runtime derives code IDs from the selected applications
- Never invent a code or application ID; omit a finding or pattern when no supplied application directly supports it
- Make each finding and pattern one atomic assertion. Every material noun, relationship, and scope qualifier must be supported by its own selected passages
- A comparison across documents requires selected passages from each side; one passage cannot support a claim about how two sources differ
- Do not claim consistency, dominance, or agreement across all sources from a sparse selection of passages
- Describe what a source says or depicts; do not infer hidden motives, historical truth, or causal sufficiency from its wording
- If exact selected evidence cannot support a finding or pattern, leave that list empty and explain the uncertainty in the analytical memo
- The executive summary and recommendations must stay within the supported findings; if none remain, report no source-supported conclusion
- Never copy article, benchmark, reference-answer, or human-evaluation content into the analysis
- Each confidence_assessment theme must be one exact code ID from Phase 1, never a combined label or free-text theme name

COMPREHENSIVE ANALYSIS FROM PREVIOUS PHASES:
Phase 1 - Hierarchical Codes: {phase1_text}
Phase 2 - Speaker Analysis: {phase2_text}
Phase 3 - Entity Relationships: {phase3_text}

{source_heading}:
{source_map}

SOURCE MAP LEGEND:
- Document row: k="d", d=document index, id=document ID, name=document name
{source_legend}
- Compact application references are resolved back to exact stored application
  IDs and revalidated before state or claims are promoted

Provide final qualitative coding analysis with:
- Executive summary (2-4 sentences)
- Unquoted analytic key findings (no fabricated statistics)
- Cross-cutting patterns
- Explicit key_finding_support and cross_cutting_pattern_support mappings to
  compact application references; code IDs are runtime-derived
- Specific, actionable recommendations grounded in the corpus
- Honest confidence assessments using the full 0.0-1.0 range

ANALYTICAL MEMO: After completing the analysis above, write a brief analytical memo (3-5 sentences) in the "analytical_memo" field recording:
- Key analytical decisions you made and why
- Patterns or surprises that emerged during analysis
- Uncertainties or areas needing further investigation"""
