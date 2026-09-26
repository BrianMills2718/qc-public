"""Provider-free contract tests for the synthesis semantic-entailment boundary."""

from __future__ import annotations

import hashlib

import pytest
from pydantic import ValidationError

from qc_clean.core.pipeline.stages.synthesis import (
    build_synthesis_entailment_prompt,
    build_synthesis_entailment_request,
    promote_entailment_verified_synthesis_response,
    validate_synthesis_entailment_identity,
    validate_synthesis_entailment_response,
)
from qc_clean.core.pipeline.pipeline_engine import (
    PipelineContext,
    SynthesisEntailmentVerifierConfig,
)
from qc_clean.schemas.analysis_schemas import (
    AnalysisSynthesis,
    SynthesisClauseEntailmentVerdict,
    SynthesisEntailmentResponse,
    SynthesisEvidenceVerdict,
    SynthesisStatementSupport,
)
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    ProjectState,
)


def _state_with_applications(*texts: str) -> ProjectState:
    content = "\n".join(texts)
    document = Document(id="doc-1", name="interview.txt", content=content)
    applications = []
    search_from = 0
    for index, text in enumerate(texts, start=1):
        start_char = content.index(text, search_from)
        end_char = start_char + len(text)
        search_from = end_char
        applications.append(
            CodeApplication(
                id=f"app-{index}",
                code_id="OPENNESS",
                doc_id=document.id,
                quote_text=text,
                start_char=start_char,
                end_char=end_char,
                quote_hash=hashlib.sha256(text.encode("utf-8")).hexdigest(),
            )
        )
    return ProjectState(
        name="entailment-fixture",
        corpus=Corpus(documents=[document]),
        codebook=Codebook(
            codes=[
                Code(
                    id="OPENNESS",
                    name="Openness",
                    description="Open-research experiences",
                )
            ]
        ),
        code_applications=applications,
    )


def _candidate(
    *,
    findings: list[str],
    application_references: list[list[str]],
) -> AnalysisSynthesis:
    return AnalysisSynthesis(
        executive_summary="Bounded synthesis.",
        key_findings=findings,
        key_finding_support=[
            SynthesisStatementSupport(
                statement_index=index,
                supporting_application_ids=references,
            )
            for index, references in enumerate(application_references)
        ],
    )


def _supported_response(request) -> SynthesisEntailmentResponse:
    return SynthesisEntailmentResponse(
        candidate_digest=request.candidate_digest,
        verdicts=[
            SynthesisClauseEntailmentVerdict(
                clause_id=clause.clause_id,
                disposition="supported",
                evidence_verdicts=[
                    SynthesisEvidenceVerdict(
                        application_id=evidence.application_id,
                        disposition="contributes",
                    )
                    for evidence in clause.evidence
                ],
                rationale="Every selected passage contributes to the bounded clause.",
            )
            for clause in request.clauses
        ],
    )


def test_entailment_request_resolves_exact_evidence_and_is_deterministic():
    state = _state_with_applications(
        "Obtaining funding for open access required applications to many funders."
    )
    candidate = _candidate(
        findings=["Obtaining open-access funding was difficult."],
        application_references=[["A0001"]],
    )

    first = build_synthesis_entailment_request(candidate, state)
    second = build_synthesis_entailment_request(candidate, state)

    assert first == second
    assert first.candidate_digest == second.candidate_digest
    assert [clause.clause_id for clause in first.clauses] == [
        "finding:0:clause:0"
    ]
    evidence = first.clauses[0].evidence[0]
    assert evidence.application_id == "app-1"
    assert evidence.code_id == "OPENNESS"
    assert evidence.document_id == "doc-1"
    assert evidence.exact_text == state.code_applications[0].quote_text
    assert evidence.quote_hash == state.code_applications[0].quote_hash


def test_entailment_packet_is_frozen_after_digest_creation():
    state = _state_with_applications("Open-access funding was difficult.")
    candidate = _candidate(
        findings=["Open-access funding was difficult."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)

    with pytest.raises(ValidationError, match="frozen"):
        request.clauses[0].text = "Altered."


@pytest.mark.parametrize(
    "config",
    [
        {"enabled": True},
        {"enabled": False, "model_name": "gpt-5.6-luna"},
        {"enabled": True, "model_name": " ", "model_justification": "x", "max_budget": 0.01, "max_output_tokens": 100},
    ],
)
def test_entailment_verifier_configuration_rejects_incomplete_or_disabled_values(
    config,
):
    with pytest.raises(ValidationError):
        SynthesisEntailmentVerifierConfig(**config)


def test_entailment_verifier_options_are_separate_and_zero_retry():
    ctx = PipelineContext(
        task_prefix="qc-test",
        trace_id="trace-1",
        max_budget=0.05,
        synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
            enabled=True,
            model_name="gpt-5.6-luna",
            model_justification="Independent source-bound semantic review.",
            max_budget=0.02,
            max_output_tokens=800,
            timeout_seconds=90,
        ),
    )

    assert ctx.synthesis_entailment_call_options() == {
        "task": "qc-test.synthesis_entailment",
        "trace_id": "trace-1",
        "max_budget": 0.02,
        "timeout": 90,
        "max_tokens": 800,
        "num_retries": 0,
    }


def test_entailment_verifier_budget_cannot_exceed_pipeline_per_call_cap():
    ctx = PipelineContext(
        max_budget=0.01,
        synthesis_entailment_verifier=SynthesisEntailmentVerifierConfig(
            enabled=True,
            model_name="gpt-5.6-luna",
            model_justification="Independent source-bound semantic review.",
            max_budget=0.02,
            max_output_tokens=800,
        ),
    )

    with pytest.raises(ValueError, match="cannot exceed"):
        ctx.synthesis_entailment_call_options()


def test_entailment_prompt_contains_only_runtime_packet_not_expectations():
    state = _state_with_applications("Open-access funding was difficult.")
    candidate = _candidate(
        findings=["Open-access funding was difficult."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    prompt = build_synthesis_entailment_prompt(request)

    assert request.candidate_digest in prompt
    assert "Open-access funding was difficult." in prompt
    assert "expected_clause_disposition" not in prompt
    assert "publication_eligible" not in prompt


def test_complete_supported_verdict_promotes_copy_without_mutating_input():
    state = _state_with_applications(
        "Copyright restrictions required the research corpus to be deleted."
    )
    candidate = _candidate(
        findings=["Copyright restrictions prevented corpus retention."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = _supported_response(request)
    before = state.model_dump(mode="json")

    promoted = promote_entailment_verified_synthesis_response(
        candidate,
        response,
        state,
    )

    assert state.model_dump(mode="json") == before
    assert promoted is not state
    assert promoted.synthesis is not None
    assert promoted.synthesis.key_findings == [
        "Copyright restrictions prevented corpus retention."
    ]
    assert promoted.synthesis.key_finding_application_support == {
        "Copyright restrictions prevented corpus retention.": ["app-1"]
    }


@pytest.mark.parametrize(
    "disposition",
    ["partial", "unsupported", "ambiguous", "non_atomic"],
)
def test_every_non_supported_disposition_rejects_without_mutation(disposition):
    state = _state_with_applications(
        "Participants described transparency and reproducibility."
    )
    candidate = _candidate(
        findings=["Practices differ markedly across subdisciplines and labs."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = _supported_response(request)
    response = response.model_copy(
        update={
            "verdicts": (
                response.verdicts[0].model_copy(
                    update={"disposition": disposition}
                ),
            )
        }
    )
    before = state.model_dump(mode="json")

    with pytest.raises(ValueError, match=f"rejected clause.*{disposition}"):
        promote_entailment_verified_synthesis_response(
            candidate,
            response,
            state,
        )

    assert state.model_dump(mode="json") == before


def test_plan319_merged_variation_canary_rejects_as_non_atomic():
    state = _state_with_applications(
        "Open science includes transparency and reproducibility.",
        "Open accessibility includes procedures and data needed for replication.",
        "Transparency and access let other researchers learn from the work.",
    )
    candidate = _candidate(
        findings=[
            "Openness is widely endorsed, but practices differ markedly across "
            "subdisciplines and labs."
        ],
        application_references=[["A0001", "A0002", "A0003"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = SynthesisEntailmentResponse(
        candidate_digest=request.candidate_digest,
        verdicts=[
            SynthesisClauseEntailmentVerdict(
                clause_id="finding:0:clause:0",
                disposition="non_atomic",
                evidence_verdicts=[
                    SynthesisEvidenceVerdict(
                        application_id=evidence.application_id,
                        disposition="contributes",
                    )
                    for evidence in request.clauses[0].evidence
                ],
                rationale=(
                    "The selected passages contribute to the openness conjunct, "
                    "but the merged variation conjunct requires an independent "
                    "decision."
                ),
            )
        ],
    )

    assert validate_synthesis_entailment_identity(request, response) is response
    with pytest.raises(ValueError, match="non_atomic"):
        promote_entailment_verified_synthesis_response(candidate, response, state)

    assert state.synthesis is None
    assert state.claims == []
    assert state.memos == []


def test_plan319_variation_clause_canary_rejects_as_unsupported():
    state = _state_with_applications(
        "Open science includes transparency and reproducibility.",
        "Open accessibility includes procedures and data needed for replication.",
        "Transparency and access let other researchers learn from the work.",
    )
    candidate = _candidate(
        findings=[
            "Practices differ markedly across subdisciplines and labs."
        ],
        application_references=[["A0001", "A0002", "A0003"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = SynthesisEntailmentResponse(
        candidate_digest=request.candidate_digest,
        verdicts=[
            SynthesisClauseEntailmentVerdict(
                clause_id="finding:0:clause:0",
                disposition="unsupported",
                evidence_verdicts=[
                    SynthesisEvidenceVerdict(
                        application_id=evidence.application_id,
                        disposition="does_not_support",
                    )
                    for evidence in request.clauses[0].evidence
                ],
                rationale=(
                    "The selected passages do not establish variation across "
                    "subdisciplines or labs."
                ),
            )
        ],
    )

    assert validate_synthesis_entailment_identity(request, response) is response
    with pytest.raises(ValueError, match="unsupported"):
        promote_entailment_verified_synthesis_response(candidate, response, state)

    assert state.synthesis is None
    assert state.claims == []
    assert state.memos == []


def test_verifier_unavailable_and_digest_drift_fail_closed():
    state = _state_with_applications("Open-access funding was difficult.")
    candidate = _candidate(
        findings=["Open-access funding was difficult."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    before = state.model_dump(mode="json")

    with pytest.raises(ValueError, match="verifier is unavailable"):
        promote_entailment_verified_synthesis_response(candidate, None, state)

    response = _supported_response(request)
    response = response.model_copy(update={"candidate_digest": "0" * 64})
    with pytest.raises(ValueError, match="candidate digest mismatch"):
        promote_entailment_verified_synthesis_response(candidate, response, state)

    assert state.model_dump(mode="json") == before


def test_request_content_drift_is_detected_before_verdict_use():
    state = _state_with_applications("Open-access funding was difficult.")
    candidate = _candidate(
        findings=["Open-access funding was difficult."],
        application_references=[["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = _supported_response(request)
    request = request.model_copy(
        update={
            "clauses": (
                request.clauses[0].model_copy(
                    update={"text": "Altered after digest creation."}
                ),
            )
        }
    )

    with pytest.raises(ValueError, match="request digest is corrupt"):
        validate_synthesis_entailment_response(request, response)


def test_missing_or_extra_clause_verdicts_fail_closed():
    state = _state_with_applications("Funding was difficult.")
    candidate = _candidate(
        findings=["Funding was difficult.", "Funding shaped publication."],
        application_references=[["A0001"], ["A0001"]],
    )
    request = build_synthesis_entailment_request(candidate, state)
    response = _supported_response(request)
    response = response.model_copy(update={"verdicts": response.verdicts[:-1]})

    with pytest.raises(ValueError, match="cover every clause exactly"):
        validate_synthesis_entailment_response(request, response)

    response = _supported_response(request)
    response = response.model_copy(
        update={
            "verdicts": response.verdicts
            + (
                response.verdicts[0].model_copy(
                    update={"clause_id": "finding:99:clause:0"}
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="cover every clause exactly"):
        validate_synthesis_entailment_response(request, response)


def test_missing_extra_or_noncontributing_evidence_fails_closed():
    state = _state_with_applications(
        "Funding was difficult.",
        "Three separate sources contributed funding.",
    )
    candidate = _candidate(
        findings=["Funding required several sources."],
        application_references=[["A0001", "A0002"]],
    )
    request = build_synthesis_entailment_request(candidate, state)

    missing = _supported_response(request)
    missing = missing.model_copy(
        update={
            "verdicts": (
                missing.verdicts[0].model_copy(
                    update={
                        "evidence_verdicts": (
                            missing.verdicts[0].evidence_verdicts[:-1]
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="every selected application exactly"):
        validate_synthesis_entailment_response(request, missing)

    extra = _supported_response(request)
    extra = extra.model_copy(
        update={
            "verdicts": (
                extra.verdicts[0].model_copy(
                    update={
                        "evidence_verdicts": (
                            extra.verdicts[0].evidence_verdicts
                            + (
                                SynthesisEvidenceVerdict(
                                    application_id="unknown-app",
                                    disposition="contributes",
                                ),
                            )
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="every selected application exactly"):
        validate_synthesis_entailment_response(request, extra)

    noncontributing = _supported_response(request)
    original_verdict = noncontributing.verdicts[0]
    noncontributing = noncontributing.model_copy(
        update={
            "verdicts": (
                original_verdict.model_copy(
                    update={
                        "evidence_verdicts": (
                            original_verdict.evidence_verdicts[0].model_copy(
                                update={"disposition": "does_not_support"}
                            ),
                            *original_verdict.evidence_verdicts[1:],
                        )
                    }
                ),
            )
        }
    )
    with pytest.raises(ValueError, match="must all contribute"):
        validate_synthesis_entailment_response(request, noncontributing)


@pytest.mark.parametrize(
    ("model", "extra"),
    [
        (
            SynthesisEvidenceVerdict,
            {"application_id": "app-1", "disposition": "contributes"},
        ),
        (
            SynthesisClauseEntailmentVerdict,
            {
                "clause_id": "finding:0:clause:0",
                "disposition": "supported",
                "evidence_verdicts": [
                    {"application_id": "app-1", "disposition": "contributes"}
                ],
                "rationale": "Supported.",
            },
        ),
        (
            SynthesisEntailmentResponse,
            {
                "candidate_digest": "0" * 64,
                "verdicts": [
                    {
                        "clause_id": "finding:0:clause:0",
                        "disposition": "supported",
                        "evidence_verdicts": [
                            {
                                "application_id": "app-1",
                                "disposition": "contributes",
                            }
                        ],
                        "rationale": "Supported.",
                    }
                ],
            },
        ),
    ],
)
def test_entailment_contracts_reject_unknown_fields(model, extra):
    with pytest.raises(ValidationError):
        model.model_validate({**extra, "unexpected": True})


def test_duplicate_clause_and_evidence_verdict_ids_are_rejected():
    verdict = {
        "clause_id": "finding:0:clause:0",
        "disposition": "supported",
        "evidence_verdicts": [
            {"application_id": "app-1", "disposition": "contributes"}
        ],
        "rationale": "Supported.",
    }
    with pytest.raises(ValidationError, match="clause IDs must be unique"):
        SynthesisEntailmentResponse.model_validate(
            {
                "candidate_digest": "0" * 64,
                "verdicts": [verdict, verdict],
            }
        )

    duplicated_evidence = {
        **verdict,
        "evidence_verdicts": [
            {"application_id": "app-1", "disposition": "contributes"},
            {"application_id": "app-1", "disposition": "contributes"},
        ],
    }
    with pytest.raises(
        ValidationError,
        match="evidence verdict IDs must be unique",
    ):
        SynthesisClauseEntailmentVerdict.model_validate(duplicated_evidence)
