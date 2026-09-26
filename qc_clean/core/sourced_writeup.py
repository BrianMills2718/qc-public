"""Deterministic, source-verified analytic write-up projection."""

from __future__ import annotations

import hashlib
import json

from qc_clean.core.grounding import verify_anchor
from qc_clean.core.analytic_goal import analytic_goal_statement
from qc_clean.schemas.domain import CodeApplication, ProjectState
from qc_clean.schemas.sourced_writeup import (
    SourcedWriteupCitation,
    SourcedWriteupCounts,
    SourcedWriteupGoalRead,
    SourcedWriteupRead,
    SourcedWriteupScopeRead,
    SourcedWriteupSection,
    UnresolvedWriteupProposition,
)


CAUTION = "This write-up reports analysis of the loaded corpus with exact source citations."


class SourcedWriteupError(ValueError):
    """Base error for a write-up that cannot be projected honestly."""


class SourcedWriteupUnavailableError(SourcedWriteupError):
    """Raised when the project has no canonical synthesis to write up."""


class SourcedWriteupIntegrityError(SourcedWriteupError):
    """Raised when declared support cannot be re-verified from current state."""


def project_sourced_writeup(state: ProjectState) -> SourcedWriteupRead:
    """Build one complete source-cited write-up from canonical propositions."""
    if state.synthesis is None or not state.synthesis.propositions:
        raise SourcedWriteupUnavailableError(
            "Sourced write-up requires canonical synthesis propositions"
        )

    applications = _unique_by_id(state.code_applications, "application")
    codes = _unique_by_id(state.codebook.codes, "code")
    documents = _unique_by_id(state.corpus.documents, "document")
    active_codes = {
        code_id: code
        for code_id, code in codes.items()
        if not code.deprecated
    }
    citation_by_application: dict[str, SourcedWriteupCitation] = {}
    sections: list[SourcedWriteupSection] = []
    unresolved: list[UnresolvedWriteupProposition] = []
    kind_counts = {
        "key_finding": 0,
        "cross_cutting_pattern": 0,
    }

    for proposition in state.synthesis.propositions:
        unknown_support_codes = [
            code_id
            for code_id in proposition.supporting_code_ids
            if code_id not in active_codes
        ]
        if unknown_support_codes:
            raise SourcedWriteupIntegrityError(
                f"Proposition {proposition.id!r} references unknown or inactive "
                f"supporting codes: {', '.join(unknown_support_codes)}"
            )
        if not proposition.supporting_application_ids:
            unresolved.append(
                UnresolvedWriteupProposition(
                    proposition_id=proposition.id,
                    kind=proposition.kind,
                    text=proposition.text,
                    reason="no_exact_application_support",
                )
            )
            continue

        markers: list[str] = []
        group_index_by_span: dict[tuple[str, int, int], int] = {}
        citation_groups: list[list[str]] = []
        for application_id in proposition.supporting_application_ids:
            citation = citation_by_application.get(application_id)
            if citation is None:
                application = applications.get(application_id)
                if application is None:
                    raise SourcedWriteupIntegrityError(
                        f"Proposition {proposition.id!r} references unknown "
                        f"application {application_id!r}"
                    )
                citation = _citation(
                    application,
                    marker=f"Q{len(citation_by_application) + 1}",
                    active_codes=active_codes,
                    documents=documents,
                    codebook_version=state.codebook.version,
                )
                citation_by_application[application_id] = citation
            if citation.code_id not in proposition.supporting_code_ids:
                raise SourcedWriteupIntegrityError(
                    f"Proposition {proposition.id!r} does not declare citation "
                    f"code {citation.code_id!r} in supporting_code_ids"
                )
            markers.append(citation.marker)
            span = (citation.document_id, citation.start_char, citation.end_char)
            group_index = group_index_by_span.get(span)
            if group_index is None:
                group_index_by_span[span] = len(citation_groups)
                citation_groups.append([citation.marker])
            else:
                citation_groups[group_index].append(citation.marker)

        kind_counts[proposition.kind] += 1
        section_number = kind_counts[proposition.kind]
        sections.append(
            SourcedWriteupSection(
                proposition_id=proposition.id,
                kind=proposition.kind,
                heading=(
                    f"Finding {section_number}"
                    if proposition.kind == "key_finding"
                    else f"Cross-cutting pattern {section_number}"
                ),
                text=proposition.text,
                supporting_code_ids=list(proposition.supporting_code_ids),
                citation_markers=markers,
                citation_groups=citation_groups,
            )
        )

    citations = list(citation_by_application.values())
    warnings = list(state.data_warnings)
    if state.stale_recode_required:
        warnings.append(
            "Analysis is stale: recoding is required before treating this write-up as current."
        )
    scope_statement = _scope_statement(state)
    if state.last_run_analytic_goal is None:
        goal_statement = "No frozen analytic goal was recorded for this run."
        goal_sha256 = None
        goal_read = None
    else:
        goal = state.last_run_analytic_goal.goal
        goal_statement = analytic_goal_statement(goal)
        goal_sha256 = state.last_run_analytic_goal.goal_sha256
        goal_read = SourcedWriteupGoalRead(
            research_questions=list(goal.research_questions),
            analytic_profile=goal.analytic_profile,
            category_development=goal.category_development,
            intended_use=goal.intended_use,
            requested_outputs=list(goal.requested_outputs),
            interpretive_focus=goal.interpretive_focus,
            non_claims=list(goal.non_claims),
        )
    scope = state.corpus_scope
    scope_read = SourcedWriteupScopeRead(
        document_count=state.corpus.num_documents,
        phenomenon=scope.phenomenon if scope else "",
        population=scope.population if scope else "",
        sampling_frame=scope.sampling_frame if scope else "",
        inclusion_criteria=list(scope.inclusion_criteria) if scope else [],
        exclusion_criteria=list(scope.exclusion_criteria) if scope else [],
        notes=scope.notes if scope else "",
    )
    source_state_sha256 = hashlib.sha256(
        json.dumps(
            state.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()
    read = SourcedWriteupRead(
        project_id=state.id,
        project_name=state.name,
        source_state_sha256=source_state_sha256,
        title=f"Sourced Analysis — {state.name}",
        corpus_scope_statement=scope_statement,
        analytic_goal_statement=goal_statement,
        analytic_goal_sha256=goal_sha256,
        analytic_goal=goal_read,
        corpus_scope=scope_read,
        sections=sections,
        unresolved=unresolved,
        citations=citations,
        counts=SourcedWriteupCounts(
            sourced_sections=len(sections),
            unresolved_propositions=len(unresolved),
            unique_citations=len(citations),
        ),
        warnings=warnings,
        caution=CAUTION,
        markdown="",
    )
    return read.model_copy(update={"markdown": render_sourced_writeup_markdown(read)})


def render_sourced_writeup_markdown(read: SourcedWriteupRead) -> str:
    """Render Markdown only from an already validated write-up contract."""
    citations = {citation.marker: citation for citation in read.citations}
    lines = [f"# {read.title}", "", *_context_markdown(read), f"> {read.caution}", ""]
    if read.warnings:
        lines.extend(["## Warnings", ""])
        lines.extend(f"- {warning}" for warning in read.warnings)
        lines.append("")

    lines.extend(["## Sourced findings", ""])
    if not read.sections:
        lines.extend(["No proposition currently has exact application support.", ""])
    for section in read.sections:
        markers = " ".join(f"[{marker}]" for marker in section.citation_markers)
        lines.extend(
            [
                f"### {section.heading}",
                "",
                f"{section.text} {markers}".rstrip(),
                "",
                "#### Analytic quotations",
                "",
            ]
        )
        for group in section.citation_groups:
            first = citations[group[0]]
            quote_lines = first.quote_text.splitlines() or [first.quote_text]
            lines.extend(f"> {line}" for line in quote_lines)
            attribution = first.speaker or "speaker not recorded"
            code_tags = "; ".join(
                f"{citations[marker].code_name} [{marker}]" for marker in group
            )
            lines.extend(
                [
                    ">",
                    (
                        f"> — {attribution}, `{first.document_name}` "
                        f"chars {first.start_char}–{first.end_char}; "
                        f"{code_tags}"
                    ),
                    "",
                ]
            )

    lines.extend(["## Needs evidence", ""])
    if read.unresolved:
        lines.extend(
            f"- {item.text} (`{item.proposition_id}`: no exact application support)"
            for item in read.unresolved
        )
    else:
        lines.append("Every canonical proposition has exact application support.")
    lines.extend(["", "## Citation index", ""])
    for citation in read.citations:
        lines.append(
            f"- **[{citation.marker}]** `{citation.application_id}` — "
            f"`{citation.document_name}` chars {citation.start_char}–"
            f"{citation.end_char}; code `{citation.code_id}`; "
            f"SHA-256 `{citation.quote_hash}`"
        )
    lines.extend(
        [
            "",
            f"*Source state SHA-256: `{read.source_state_sha256}`*",
            "",
        ]
    )
    return "\n".join(lines)


def _context_markdown(read: SourcedWriteupRead) -> list[str]:
    lines = ["## Research goal", ""]
    if read.analytic_goal is None:
        lines.extend([read.analytic_goal_statement, ""])
    else:
        goal = read.analytic_goal
        lines.extend(["### Research questions", ""])
        lines.extend(
            f"{index}. {question}"
            for index, question in enumerate(goal.research_questions, start=1)
        )
        lines.extend(
            [
                "",
                "### Analysis configuration",
                "",
                f"- **Approach:** {_humanize(goal.analytic_profile)}",
                f"- **Category development:** {_humanize(goal.category_development)}",
                f"- **Intended use:** {_humanize(goal.intended_use)}",
                "",
                "### Requested outputs",
                "",
            ]
        )
        lines.extend(f"- {_humanize(output)}" for output in goal.requested_outputs)
        if goal.interpretive_focus:
            lines.extend(["", "### Interpretive focus", "", goal.interpretive_focus])
        if goal.non_claims:
            lines.extend(["", "### Declared limits", ""])
            lines.extend(f"- {item}" for item in goal.non_claims)

    scope = read.corpus_scope
    lines.extend(["", "## Corpus scope", "", f"- **Documents:** {scope.document_count}"])
    for label, value in (
        ("Phenomenon", scope.phenomenon),
        ("Population or cases", scope.population),
        ("Sampling frame", scope.sampling_frame),
    ):
        if value:
            lines.append(f"- **{label}:** {value}")
    for heading, items in (
        ("Inclusion criteria", scope.inclusion_criteria),
        ("Exclusion criteria", scope.exclusion_criteria),
    ):
        if items:
            lines.extend(["", f"### {heading}", ""])
            lines.extend(f"- {item}" for item in items)
    if scope.notes:
        lines.extend(["", "### Scope notes", "", scope.notes])
    lines.append("")
    return lines


def _humanize(value: str) -> str:
    return value.replace("_", " ").strip().capitalize()


def _citation(
    application: CodeApplication,
    *,
    marker: str,
    active_codes: dict,
    documents: dict,
    codebook_version: int,
) -> SourcedWriteupCitation:
    code = active_codes.get(application.code_id)
    if code is None:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} references unknown or inactive "
            f"code {application.code_id!r}"
        )
    if application.codebook_version != codebook_version:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} uses stale codebook version "
            f"{application.codebook_version}; current version is {codebook_version}"
        )
    document = documents.get(application.doc_id)
    if document is None:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} references unknown document "
            f"{application.doc_id!r}"
        )
    if application.start_char is None or application.end_char is None:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} lacks exact source offsets"
        )
    if application.quote_hash is None:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} lacks a quote hash"
        )
    if not verify_anchor(
        document.content,
        application.start_char,
        application.end_char,
        application.quote_hash,
    ):
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} source anchor or quote hash is invalid"
        )
    source_text = document.content[application.start_char : application.end_char]
    if source_text != application.quote_text:
        raise SourcedWriteupIntegrityError(
            f"Application {application.id!r} quote text does not match source"
        )
    return SourcedWriteupCitation(
        marker=marker,
        application_id=application.id,
        code_id=code.id,
        code_name=code.name,
        document_id=document.id,
        document_name=document.name,
        speaker=application.speaker,
        start_char=application.start_char,
        end_char=application.end_char,
        quote_text=source_text,
        quote_hash=application.quote_hash,
    )


def _unique_by_id(items: list, label: str) -> dict:
    by_id = {item.id: item for item in items}
    if len(by_id) != len(items):
        raise SourcedWriteupIntegrityError(f"Project contains duplicate {label} IDs")
    return by_id


def _scope_statement(state: ProjectState) -> str:
    scope = state.corpus_scope
    if scope is None:
        return f"These {state.corpus.num_documents} loaded documents only."
    parts = []
    if scope.phenomenon:
        parts.append(f"phenomenon: {scope.phenomenon}")
    if scope.population:
        parts.append(f"population: {scope.population}")
    if scope.sampling_frame:
        parts.append(f"sampling frame: {scope.sampling_frame}")
    return "; ".join(parts) or f"These {state.corpus.num_documents} loaded documents only."
