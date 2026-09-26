from __future__ import annotations

import asyncio
from types import SimpleNamespace

import scripts.run_neutral_theory_roundtrip as roundtrip
from scripts.run_neutral_theory_roundtrip import (
    HeldoutCase,
    ReconstructionAnswer,
    ReconstructionBatch,
    SemanticQuestion,
    build_encoder_prompt,
    build_reviewer_prompt,
    score_reconstruction,
)
from tests.test_theory_model_prototype import (
    TPB_SPINE_CONTRACT,
    change_theory_fixture,
    concept,
    tpb_spine_fixture,
)


def _case() -> HeldoutCase:
    return HeldoutCase(
        case_id="test-case",
        source_title="Test source",
        source_url="https://example.test/source",
        authoritative_excerpt="A" * 100,
        inclusion_rationale="Exercises a directed relation and a structurally valid control.",
        concept_inventory=[concept("intention"), concept("behaviour")],
        expected_contract=TPB_SPINE_CONTRACT,
        control_representation=change_theory_fixture(corrupt=True),
        questions=[
            SemanticQuestion(
                id="q1",
                prompt="What relation is encoded?",
                options=["directed influence", "transition qualification"],
                expected_intact="directed influence",
                expected_control="transition qualification",
            ),
            SemanticQuestion(
                id="q2",
                prompt="Is a relation itself qualified?",
                options=["yes", "no"],
                expected_intact="no",
                expected_control="yes",
            ),
        ],
    )


def _review(*, intact_first: bool, correct: bool = True) -> ReconstructionBatch:
    case = _case()
    answers: list[ReconstructionAnswer] = []
    for packet_index in (1, 2):
        packet_is_intact = (packet_index == 1) == intact_first
        for question in case.questions:
            selected = question.expected_intact if packet_is_intact else question.expected_control
            if not correct and packet_index == 1 and question.id == "q1":
                selected = next(option for option in question.options if option != selected)
            answers.append(
                ReconstructionAnswer(
                    packet_id=f"packet-{packet_index}",
                    question_id=question.id,
                    selected_option=selected,
                    rationale="Literal structured reading.",
                )
            )
    return ReconstructionBatch(answers=answers)


def test_blind_prompt_excludes_answer_key_and_source() -> None:
    case = _case()
    prompt = build_reviewer_prompt(
        case, tpb_spine_fixture(), label="A", intact_first=True
    )
    assert case.authoritative_excerpt not in prompt
    assert "expected_intact" not in prompt
    assert "expected_control" not in prompt


def test_encoder_prompt_includes_general_canonical_profile() -> None:
    case = _case()
    prompt = build_encoder_prompt(case, "guide", label="A")
    assert '"constitutes"' in prompt
    assert '"namespace": "core"' in prompt
    assert '"interacts_with"' in prompt
    assert '"descriptive_bundle"' in prompt
    assert '"intention"' in prompt
    assert "expected_intact" not in prompt


def test_reconstruction_score_handles_both_packet_orders() -> None:
    case = _case()
    assert score_reconstruction(case, _review(intact_first=True), intact_first=True) == []
    assert score_reconstruction(case, _review(intact_first=False), intact_first=False) == []


def test_reconstruction_score_fails_wrong_answer() -> None:
    failures = score_reconstruction(
        _case(), _review(intact_first=True, correct=False), intact_first=True
    )
    assert failures == ["packet-1:q1"]


def test_call_uses_shared_client_contract(monkeypatch) -> None:
    calls = []

    async def fake_call(model, messages, response_model, **kwargs):
        calls.append((model, messages, response_model, kwargs))
        receipt = SimpleNamespace(
            model=model,
            requested_model=model,
            resolved_model=model,
            execution_model=model,
            logical_call_id="test-call",
            usage={},
            cost=0.0,
            billing_mode="subscription",
            marginal_cost=0.0,
            cost_source="test",
            cache_hit=False,
            finish_reason="stop",
        )
        return _review(intact_first=True), receipt

    monkeypatch.setattr(roundtrip, "acall_llm_structured", fake_call)
    parsed, receipt = asyncio.run(
        roundtrip._call(
            "codex/gpt-5.6-terra",
            "encode this",
            ReconstructionBatch,
            reasoning_effort="medium",
            trace_id="test/trace",
            task="test-task",
            max_budget=0.5,
        )
    )

    model, messages, response_model, kwargs = calls[0]
    assert model == "codex/gpt-5.6-terra"
    assert messages[-1] == {"role": "user", "content": "encode this"}
    assert response_model is ReconstructionBatch
    assert kwargs["model_reasoning_effort"] == "medium"
    assert kwargs["codex_transport"] == "cli"
    assert kwargs["trace_id"] == "test/trace"
    assert parsed.answers
    assert receipt["logical_call_id"] == "test-call"
