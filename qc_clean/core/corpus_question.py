"""Evidence-audited questions over accepted public analytic objects."""

from __future__ import annotations

import json
from typing import Annotated, Literal
from uuid import uuid4

from llm_client import (
    ObservabilityContentPolicy,
    OpenRouterRoutePolicyV1,
    acall_llm_structured,
)
from pydantic import BaseModel, ConfigDict, Field

from qc_clean.core.analytic_depth import AnalyticDepthRead
from qc_clean.core.participant_typology import ParticipantTypologyRead
from qc_clean.core.prompting import format_untrusted_data_block
from qc_clean.schemas.domain import ProjectState


class _StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class CorpusQuestionError(RuntimeError):
    """The corpus question could not produce a contract-valid answer."""


class CorpusQuestionRequest(_StrictModel):
    question: str = Field(min_length=5, max_length=500)


class CorpusAnswerClaim(_StrictModel):
    statement: str = Field(min_length=1, max_length=700)
    basis_object_ids: list[str] = Field(min_length=1, max_length=8)


class SupportedCorpusAnswer(_StrictModel):
    kind: Literal["supported"]
    summary: str = Field(min_length=1, max_length=1_000)
    claims: list[CorpusAnswerClaim] = Field(min_length=1, max_length=12)


class InsufficientCorpusAnswer(_StrictModel):
    kind: Literal["insufficient_evidence"]
    explanation: str = Field(min_length=1, max_length=700)
    related_object_ids: list[str] = Field(default_factory=list, max_length=20)


CorpusAnswer = Annotated[
    SupportedCorpusAnswer | InsufficientCorpusAnswer,
    Field(discriminator="kind"),
]


class CorpusAnswerProposal(_StrictModel):
    answer: CorpusAnswer


class CorpusAnswerEvidenceRead(_StrictModel):
    application_id: str
    document_name: str
    code_name: str
    quote_text: str


class CorpusAnswerClaimRead(_StrictModel):
    statement: str
    basis_labels: list[str]
    evidence: list[CorpusAnswerEvidenceRead]


class CorpusAnswerRead(_StrictModel):
    question: str
    kind: Literal["supported", "insufficient_evidence"]
    summary: str
    claims: list[CorpusAnswerClaimRead]
    model_name: str
    reasoning_effort: str


def _catalog(
    depth: AnalyticDepthRead,
    typology: ParticipantTypologyRead,
) -> tuple[list[dict[str, object]], dict[str, set[str]], dict[str, str]]:
    objects: list[dict[str, object]] = []
    allowed: dict[str, set[str]] = {}
    labels: dict[str, str] = {}

    def add(
        object_id: str,
        label: str,
        object_type: str,
        statement: str,
        evidence_ids: list[str],
    ) -> None:
        objects.append(
            {
                "object_id": object_id,
                "type": object_type,
                "label": label,
                "statement": statement,
                "evidence_ids": evidence_ids,
            }
        )
        allowed[object_id] = set(evidence_ids)
        labels[object_id] = label

    for boundary in depth.concept_boundaries:
        for facet in boundary.facets:
            add(
                f"boundary:{boundary.boundary_id}:{facet.facet_id}",
                f"{boundary.concept} — {facet.label}",
                f"concept_{facet.kind}",
                facet.statement,
                [item.application_id for item in facet.evidence],
            )
    for trajectory in depth.trajectories:
        for stage in trajectory.stages:
            add(
                f"trajectory:{trajectory.trajectory_id}:{stage.phase}",
                f"{trajectory.title} — {stage.phase.replace('_', ' ')}",
                "trajectory_stage",
                stage.statement,
                [item.application_id for item in stage.evidence],
            )
    for chain in depth.mechanism_chains:
        evidence = (
            chain.supporting_evidence
            + chain.qualifying_evidence
            + chain.contradictory_evidence
        )
        add(
            f"mechanism:{chain.chain_id}",
            chain.title,
            "mechanism_chain",
            (
                f"Context: {chain.context} Resource or condition: "
                f"{chain.resource_or_condition} Mechanism: "
                f"{chain.reasoning_or_mechanism} Response: {chain.response} "
                f"Outcome: {chain.outcome}"
            ),
            [item.application_id for item in evidence],
        )
    for position_map in typology.position_maps:
        for position in position_map.positions:
            evidence_ids = list(
                dict.fromkeys(
                    item.application_id
                    for member in position.members
                    for item in member.evidence
                )
            )
            add(
                f"position:{position_map.map_id}:{position.position_id}",
                f"{position_map.question} — {position.label}",
                "participant_position_group",
                (
                    f"{position.description} This evidenced position includes "
                    f"{len(position.members)} interview(s)."
                ),
                evidence_ids,
            )
    return objects, allowed, labels


async def answer_corpus_question(
    *,
    state: ProjectState,
    depth: AnalyticDepthRead,
    typology: ParticipantTypologyRead,
    request: CorpusQuestionRequest,
    model_name: str,
    max_budget: float = 0.05,
) -> CorpusAnswerRead:
    """Answer from accepted analytic objects and validate every citation."""
    objects, source_allowed, source_labels = _catalog(depth, typology)
    object_aliases = {
        item["object_id"]: f"o{ordinal:04d}"
        for ordinal, item in enumerate(objects, start=1)
    }
    allowed = {
        object_aliases[object_id]: evidence_ids
        for object_id, evidence_ids in source_allowed.items()
    }
    ordered_allowed = {
        object_aliases[str(item["object_id"])]: list(item["evidence_ids"])
        for item in objects
    }
    labels = {
        object_aliases[object_id]: label
        for object_id, label in source_labels.items()
    }
    payload = [
        {
            **{
                key: value
                for key, value in item.items()
                if key not in {"object_id", "evidence_ids"}
            },
            "object_id": object_aliases[item["object_id"]],
            "evidence_count": len(item["evidence_ids"]),
        }
        for item in objects
    ]
    trace_id = f"qualitative_coding/public-demo/ask-corpus/{uuid4().hex}"
    try:
        parsed, _ = await acall_llm_structured(
            model_name,
            [
                {
                    "role": "system",
                    "content": (
                        "Answer only from the supplied accepted qualitative-analysis "
                        "objects. Return JSON matching the schema."
                    ),
                },
                {
                    "role": "user",
                    "content": (
                        "Answer the visitor's question by synthesizing the accepted "
                        "analytic objects. Every supported claim must cite the exact "
                        "short o#### object IDs it uses. The server will attach exact "
                        "source passages already accepted for those objects. Distinguish "
                        "variation and conditions. Prefer 3 to 6 strong, nonredundant "
                        "claims; "
                        "do not turn corpus counts into population claims or claim causal "
                        "effects. If the objects do not answer the question, return "
                        "insufficient_evidence rather than using outside knowledge.\n\n"
                        f"Visitor question: {request.question}\n\n"
                        + format_untrusted_data_block(
                            "Accepted source-audited analytic objects",
                            json.dumps(payload, ensure_ascii=False),
                        )
                    ),
                },
            ],
            response_model=CorpusAnswerProposal,
            model_justification=(
                "A visitor's free-text question requires semantic selection and "
                "synthesis over accepted qualitative objects; deterministic code "
                "validates citations."
            ),
            model_reasoning_effort="none",
            reasoning_effort="none",
            task="qualitative_coding.ask_corpus",
            trace_id=trace_id,
            max_budget=max_budget,
            max_tokens=2_500,
            num_retries=1,
            timeout=90,
            openrouter_route_policy=OpenRouterRoutePolicyV1(
                data_collection="deny",
                zero_data_retention=True,
                allow_provider_fallbacks=True,
            ),
            observability_content_policy=ObservabilityContentPolicy(
                mode="metadata_only"
            ),
        )
    except Exception as error:
        raise CorpusQuestionError(
            "The model did not return a valid corpus answer. Please try again."
        ) from error
    answer = parsed.answer
    if answer.kind == "insufficient_evidence":
        unknown = set(answer.related_object_ids) - set(allowed)
        if unknown:
            raise ValueError("Corpus answer cites unknown related objects")
        return CorpusAnswerRead(
            question=request.question,
            kind=answer.kind,
            summary=answer.explanation,
            claims=[],
            model_name=model_name,
            reasoning_effort="none",
        )
    applications = {item.id: item for item in state.code_applications}
    documents = {item.id: item.name for item in state.corpus.documents}
    codes = {item.id: item.name for item in state.codebook.codes}
    claims = []
    for claim in answer.claims:
        unknown_objects = set(claim.basis_object_ids) - set(allowed)
        if unknown_objects:
            raise ValueError("Corpus answer cites unknown analytic objects")
        resolved_basis_ids = list(dict.fromkeys(claim.basis_object_ids))
        evidence_ids: list[str] = []
        evidence_rank = 0
        while len(evidence_ids) < 8:
            added = False
            for object_id in resolved_basis_ids:
                candidates = ordered_allowed[object_id]
                if evidence_rank >= len(candidates):
                    continue
                candidate = candidates[evidence_rank]
                if candidate not in evidence_ids:
                    evidence_ids.append(candidate)
                    added = True
                if len(evidence_ids) == 8:
                    break
            if not added:
                break
            evidence_rank += 1
        claims.append(
            CorpusAnswerClaimRead(
                statement=claim.statement,
                basis_labels=[labels[item] for item in resolved_basis_ids],
                evidence=[
                    CorpusAnswerEvidenceRead(
                        application_id=application_id,
                        document_name=documents[applications[application_id].doc_id],
                        code_name=codes[applications[application_id].code_id],
                        quote_text=applications[application_id].quote_text,
                    )
                    for application_id in evidence_ids
                ],
            )
        )
    return CorpusAnswerRead(
        question=request.question,
        kind=answer.kind,
        summary=answer.summary,
        claims=claims,
        model_name=model_name,
        reasoning_effort="none",
    )
