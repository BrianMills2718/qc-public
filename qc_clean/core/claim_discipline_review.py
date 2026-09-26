"""Independent review of synthesis findings against a project's frozen non-claims.

The analytic goal lists what a run must not claim (for example population
prevalence, causal effects, or recommendations inferred from theme frequency),
but nothing checked the written findings against that list after synthesis. On
the NYC six-hearing Describe the synthesis still called opposition "dominant"
and a demand "near-consensus" about self-selected hearing testimony.

This module asks a reviewer model from a different family than the producer to
judge each finding against every non-claim and to propose a bounded rewording.
It never edits the finding: the original text, its hash, the verdict and the
proposed rewording are kept side by side in a separate typed artifact, so a
human reviewer sees both and decides.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from typing import Awaitable, Callable, Literal

from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.domain import ClaimKind, ProjectState

ARTIFACT_VERSION = "claim_discipline_review/v1"


class FindingVerdict(BaseModel):
    """Reviewer judgment for one finding."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str = Field(description="Exact finding_id copied from the input")
    verdict: Literal["compliant", "violates"]
    violated_non_claims: list[str] = Field(
        default_factory=list,
        description="Exact non-claim sentences this finding breaks; empty when compliant",
    )
    problem_phrases: list[str] = Field(
        default_factory=list,
        description="Verbatim phrases from the finding that carry the violation",
    )
    bounded_rewording: str = Field(
        description="The finding rewritten to stay within every non-claim; repeat it unchanged when compliant",
    )
    rationale: str = Field(description="One or two sentences explaining the verdict")


class ReviewResponse(BaseModel):
    """Structured reviewer output for a batch of findings."""

    model_config = ConfigDict(extra="forbid")

    verdicts: list[FindingVerdict]


class ReviewedFinding(BaseModel):
    """One finding with its immutable identity and the reviewer's judgment."""

    model_config = ConfigDict(extra="forbid")

    finding_id: str
    original_text: str
    original_sha256: str
    verdict: FindingVerdict


class ClaimDisciplineReview(BaseModel):
    """Persisted review artifact; the project's findings are left untouched."""

    model_config = ConfigDict(extra="forbid")

    artifact_version: Literal["claim_discipline_review/v1"] = ARTIFACT_VERSION
    project_id: str
    reviewer_model: str
    producer_model: str
    trace_id: str
    reviewed_at: str
    corpus_description: str
    non_claims: list[str]
    findings: list[ReviewedFinding]
    violation_count: int


class ClaimReviewError(RuntimeError):
    """Raised when the reviewer output does not cover exactly the submitted findings."""


StructuredCall = Callable[[str, type[BaseModel]], Awaitable[BaseModel]]


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def synthesis_findings(state: ProjectState) -> list[tuple[str, str, list[str]]]:
    """Return (finding_id, text, supporting quotes) for every live synthesis finding."""
    findings = []
    for claim in state.claims:
        if claim.claim_kind != ClaimKind.SYNTHESIS_FINDING:
            continue
        quotes = [anchor.quote_text for anchor in claim.supporting_anchors if anchor.quote_text]
        findings.append((claim.id, claim.claim_text, quotes))
    return findings


def build_review_prompt(
    findings: list[tuple[str, str, list[str]]],
    *,
    non_claims: list[str],
    corpus_description: str,
) -> str:
    """Render the reviewer prompt for one batch."""
    rendered = []
    for finding_id, text, quotes in findings:
        quote_block = "\n".join(f"  - {' '.join(quote.split())[:300]}" for quote in quotes[:3]) or "  - (none)"
        rendered.append(f"finding_id={finding_id}\ntext: {text}\nsupporting quotes:\n{quote_block}")
    return (
        "You are an independent methods reviewer. You did not write these findings.\n\n"
        f"CORPUS: {corpus_description}\n\n"
        "NON-CLAIMS the analysis committed to (a finding must not assert any of these):\n"
        + "\n".join(f"- {item}" for item in non_claims)
        + "\n\nFor EACH finding below, decide whether its wording asserts something a non-claim rules out. "
        "Treat wording that implies how common a view is among a population, or how representative "
        "the speakers are, as a prevalence claim even when no number is given. Describing what speakers "
        "in these hearings said, or that a view was raised in several hearings, is allowed. "
        "Return one verdict per finding, copying finding_id exactly. When a finding violates a non-claim, "
        "quote the problem phrases verbatim and give a bounded rewording that keeps the substantive "
        "content. When it is compliant, repeat the text unchanged as bounded_rewording.\n\n"
        + format_untrusted_data_block("Findings to review", "\n\n".join(rendered))
    )


async def review_findings(
    state: ProjectState,
    *,
    call: StructuredCall,
    reviewer_model: str,
    trace_id: str,
    corpus_description: str,
    batch_size: int = 12,
) -> ClaimDisciplineReview:
    """Review every synthesis finding in batches and return the typed artifact."""
    goal = state.last_run_analytic_goal
    non_claims = list(goal.goal.non_claims) if goal is not None else []
    if not non_claims:
        raise ClaimReviewError("project has no frozen analytic-goal non_claims to review against")
    findings = synthesis_findings(state)
    if not findings:
        raise ClaimReviewError("project has no synthesis findings to review")

    reviewed: list[ReviewedFinding] = []
    for start in range(0, len(findings), batch_size):
        batch = findings[start:start + batch_size]
        prompt = build_review_prompt(batch, non_claims=non_claims, corpus_description=corpus_description)
        response = await call(prompt, ReviewResponse)
        if not isinstance(response, ReviewResponse):
            raise ClaimReviewError(f"reviewer returned {type(response).__name__}, expected ReviewResponse")
        by_id = {verdict.finding_id: verdict for verdict in response.verdicts}
        expected = [finding_id for finding_id, _, _ in batch]
        if sorted(by_id) != sorted(expected) or len(response.verdicts) != len(expected):
            raise ClaimReviewError(
                f"reviewer returned verdicts for {sorted(by_id)} but batch was {sorted(expected)}"
            )
        for finding_id, text, _ in batch:
            reviewed.append(ReviewedFinding(
                finding_id=finding_id,
                original_text=text,
                original_sha256=_sha256(text),
                verdict=by_id[finding_id],
            ))

    return ClaimDisciplineReview(
        project_id=state.id,
        reviewer_model=reviewer_model,
        producer_model=state.config.model_name,
        trace_id=trace_id,
        reviewed_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        corpus_description=corpus_description,
        non_claims=non_claims,
        findings=reviewed,
        violation_count=sum(1 for item in reviewed if item.verdict.verdict == "violates"),
    )
