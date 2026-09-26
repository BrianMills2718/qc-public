import asyncio
import json
from pathlib import Path

import pytest

from llm_client import ObservabilityContentPolicy, OpenRouterRoutePolicyV1
from qc_clean.core.narrow_evidence import (
    NarrowEvidenceTarget,
    build_narrow_evidence_prompt,
    run_narrow_evidence_async,
    validate_narrow_evidence_targets,
)
from qc_clean.core.thematic_coverage import PrimaryCodingUnit
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageDecision,
    ThematicEvidenceReadjudicationBatchResponse,
    ThematicEvidenceReadjudicationDecision,
    ThematicNarrowEvidenceBatchResponse,
    ThematicNarrowEvidenceIndexDecision,
    ThematicQuotedEvidenceSpan,
)
from qc_clean.schemas.domain import Code, Codebook


def _units() -> list[PrimaryCodingUnit]:
    return [
        PrimaryCodingUnit(f"u{i}", "d", f"Claim {i} has narrow evidence.", i * 100, i * 100 + 28)
        for i in range(3)
    ]


def _decisions() -> list[ThematicCoverageDecision]:
    return [
        ThematicCoverageDecision(unit_id=f"u{i}", code_ids=["C"])
        for i in range(3)
    ]


async def _selector(**kwargs):
    return ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=index,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C", start_char=0, end_char=7,
                        quote_text=kwargs["targets"][index].unit.primary_text[:7],
                        key_phrases=[kwargs["targets"][index].unit.primary_text[:7]],
                    )
                ],
            )
            for index, _target in enumerate(kwargs["targets"])
        ]
    )


@pytest.mark.asyncio
async def test_unsupported_target_is_readjudicated_removed_and_resumes(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "readjudicated.json"
    calls = {"narrow": 0, "readjudication": 0}

    async def unsupported_selector(**kwargs):
        calls["narrow"] += 1
        return ThematicNarrowEvidenceBatchResponse(
            decisions=[
                ThematicNarrowEvidenceIndexDecision(
                    target_index=index,
                    code_ids=[target.code_id],
                    support_status="unsupported",
                    unsupported_reason="The text does not make this claim.",
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    async def remove_readjudicator(**kwargs):
        calls["readjudication"] += 1
        return ThematicEvidenceReadjudicationBatchResponse(
            decisions=[
                ThematicEvidenceReadjudicationDecision(
                    target_index=index,
                    code_id=target.code_id,
                    action="remove",
                    reasoning="The frozen code is not supported by this unit.",
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    result = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="readjudication",
        max_budget=1,
        checkpoint_file=checkpoint,
        selector=unsupported_selector,
        readjudicator=remove_readjudicator,
    )
    assert result.spans == ()
    assert result.removed_targets == (("u0", "C"), ("u1", "C"), ("u2", "C"))
    assert result.run_report["removed_target_count"] == 3
    assert result.run_report["no_code_unit_count"] == 3
    assert calls == {"narrow": 1, "readjudication": 1}

    async def must_not_call(**_kwargs):
        raise AssertionError("completed semantic outcomes must resume without calls")

    resumed = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="readjudication-resume",
        max_budget=1,
        checkpoint_file=checkpoint,
        selector=must_not_call,
        readjudicator=must_not_call,
    )
    assert resumed.removed_targets == result.removed_targets
    assert resumed.run_report["resumed_target_count"] == 3


@pytest.mark.asyncio
async def test_unbindable_readjudicated_retain_is_removed(tmp_path: Path) -> None:
    async def unsupported_selector(**kwargs):
        return ThematicNarrowEvidenceBatchResponse(
            decisions=[
                ThematicNarrowEvidenceIndexDecision(
                    target_index=index,
                    code_ids=[target.code_id],
                    support_status="unsupported",
                    unsupported_reason="Initial evidence pass was uncertain.",
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    async def invalid_retain(**kwargs):
        return ThematicEvidenceReadjudicationBatchResponse(
            decisions=[
                ThematicEvidenceReadjudicationDecision(
                    target_index=index,
                    code_id=target.code_id,
                    action="retain",
                    reasoning="Claims support, but supplies text that is absent.",
                    evidence_spans=[
                        ThematicQuotedEvidenceSpan(
                            code_id=target.code_id,
                            start_char=0,
                            end_char=0,
                            quote_text="absent evidence",
                            key_phrases=["absent evidence"],
                        )
                    ],
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    result = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="invalid-retain",
        max_budget=1,
        checkpoint_file=tmp_path / "invalid-retain.json",
        selector=unsupported_selector,
        readjudicator=invalid_retain,
    )

    assert result.spans == ()
    assert len(result.removed_targets) == 3
    checkpoint = json.loads((tmp_path / "invalid-retain.json").read_text())
    assert all(
        "exact evidence could not be bound" in row["reasoning"]
        for row in checkpoint["removed_targets"]
    )


@pytest.mark.asyncio
async def test_unbindable_claimed_support_is_semantically_readjudicated(
    tmp_path: Path,
) -> None:
    async def unbindable_selector(**kwargs):
        return ThematicNarrowEvidenceBatchResponse(
            decisions=[
                ThematicNarrowEvidenceIndexDecision(
                    target_index=index,
                    code_ids=[target.code_id],
                    evidence_spans=[
                        ThematicQuotedEvidenceSpan(
                            code_id=target.code_id,
                            start_char=0,
                            end_char=0,
                            quote_text="invented support",
                            key_phrases=["invented support"],
                        )
                    ],
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    async def remove_readjudicator(**kwargs):
        return ThematicEvidenceReadjudicationBatchResponse(
            decisions=[
                ThematicEvidenceReadjudicationDecision(
                    target_index=index,
                    code_id=target.code_id,
                    action="remove",
                    reasoning="No exact passage supports this code.",
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    result = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="unbindable-support",
        max_budget=1,
        checkpoint_file=tmp_path / "unbindable.json",
        selector=unbindable_selector,
        readjudicator=remove_readjudicator,
    )
    assert result.spans == ()
    assert len(result.removed_targets) == 3


@pytest.mark.asyncio
async def test_narrow_runner_propagates_typed_privacy_policy(
    tmp_path: Path,
) -> None:
    route_policy = OpenRouterRoutePolicyV1(
        data_collection="deny",
        zero_data_retention=True,
    )
    content_policy = ObservabilityContentPolicy(mode="metadata_only")
    observed = {}

    async def selector(**kwargs):
        observed.update(kwargs)
        return await _selector(**kwargs)

    await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="privacy-trace",
        max_budget=1,
        checkpoint_file=tmp_path / "narrow-privacy.json",
        openrouter_route_policy=route_policy,
        observability_content_policy=content_policy,
        selector=selector,
    )

    assert observed["openrouter_route_policy"] is route_policy
    assert observed["observability_content_policy"] is content_policy


@pytest.mark.asyncio
async def test_narrow_runner_checkpoints_and_resumes(tmp_path: Path) -> None:
    checkpoint = tmp_path / "narrow.json"
    codebook = Codebook(codes=[Code(id="C", name="Claim")])
    first = await run_narrow_evidence_async(
        _units(), _decisions(), codebook=codebook, model_name="fixture",
        trace_id="trace", max_budget=1, checkpoint_file=checkpoint,
        selector=_selector, batch_size=2,
    )
    assert len(first.spans) == 3
    assert all(span.emphasis[0].exact_text == span.quote_text for span in first.spans)
    assert first.run_report["executed_batch_count"] == 2

    async def must_not_call(**_kwargs):
        raise AssertionError("complete checkpoint must make zero calls")

    resumed = await run_narrow_evidence_async(
        _units(), _decisions(), codebook=codebook, model_name="fixture",
        trace_id="trace-2", max_budget=1, checkpoint_file=checkpoint,
        selector=must_not_call, batch_size=2,
    )
    assert resumed.run_report["executed_batch_count"] == 0
    assert resumed.run_report["resumed_target_count"] == 3


@pytest.mark.asyncio
async def test_narrow_runner_bounds_parallel_batches(tmp_path: Path) -> None:
    active = 0
    maximum_active = 0

    async def delayed_selector(**kwargs):
        nonlocal active, maximum_active
        active += 1
        maximum_active = max(maximum_active, active)
        await asyncio.sleep(0.01)
        active -= 1
        return await _selector(**kwargs)

    result = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="parallel",
        max_budget=1,
        checkpoint_file=tmp_path / "parallel.json",
        selector=delayed_selector,
        batch_size=1,
        max_concurrency=2,
    )

    assert maximum_active == 2
    assert result.run_report["max_batch_concurrency"] == 2
    assert result.run_report["executed_batch_count"] == 3


def test_repeated_model_selected_phrase_binds_every_exact_occurrence() -> None:
    text = "same distinction, then the same distinction again"
    primary_text = f"Prefix: {text}."
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=0,
                        end_char=0,
                        quote_text=text,
                        key_phrases=["same distinction"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert [item.exact_text for item in bound[0].emphasis] == [
        "same distinction",
        "same distinction",
    ]


def test_exact_key_phrase_recovers_from_cleaned_context_quote() -> None:
    primary_text = "It's easier. It's easier um with written data."
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=0,
                        end_char=0,
                        quote_text="It's easier with written data.",
                        key_phrases=["written data"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert len(bound) == 1
    assert bound[0].quote_text == "written data"
    assert bound[0].binding_mode == "key_phrase_recovery"
    assert bound[0].emphasis[0].exact_text == "written data"


def test_exact_quote_recovers_key_phrase_from_same_primary_unit() -> None:
    primary_text = "The setup was difficult, but written data made it easier."
    quote_text = "The setup was difficult"
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=0,
                        end_char=len(quote_text),
                        quote_text=quote_text,
                        key_phrases=["written data"],
                    )
                ],
            )
        ]
    )

    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )

    assert len(bound) == 1
    assert bound[0].quote_text == "written data"
    assert bound[0].binding_mode == "key_phrase_recovery"
    assert bound[0].emphasis[0].exact_text == "written data"


def test_overlapping_model_selected_phrases_merge_to_one_exact_interval() -> None:
    primary_text = "Prefix: written working with written data."
    quote_text = "written working with written data"
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=8,
                        end_char=41,
                        quote_text=quote_text,
                        key_phrases=["written working", quote_text],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert len(bound[0].emphasis) == 1
    assert bound[0].emphasis[0].exact_text == quote_text


def test_casefold_alignment_retains_exact_source_casing_and_provenance() -> None:
    quote_text = "We used Open Science Framework for that."
    primary_text = f"Prefix: {quote_text}"
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=8,
                        end_char=8 + len(quote_text),
                        quote_text=quote_text,
                        key_phrases=["Used Open Science Framework"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert bound[0].emphasis[0].exact_text == "used Open Science Framework"
    assert bound[0].emphasis[0].binding_mode == "casefold_alignment"


def test_whitespace_alignment_retains_exact_wrapped_source_and_offsets() -> None:
    selected_text = "limited staffing made individualized\nsupport difficult"
    primary_text = f"The librarian said {selected_text} during busy sessions."
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=0,
                        end_char=0,
                        quote_text="limited staffing made individualized support difficult",
                        key_phrases=[
                            "limited staffing made individualized support difficult"
                        ],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert bound[0].quote_text == selected_text
    assert bound[0].emphasis[0].exact_text == selected_text
    assert bound[0].emphasis[0].binding_mode == "whitespace_alignment"


def test_whole_unit_context_recovers_to_smaller_exact_key_phrase() -> None:
    primary_text = "Only the decisive phrase matters here."
    unit = PrimaryCodingUnit("u", "d", primary_text, 100, 100 + len(primary_text))
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=0,
                        end_char=len(primary_text),
                        quote_text=primary_text,
                        key_phrases=["decisive phrase"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert len(bound) == 1
    assert bound[0].quote_text == "decisive phrase"
    assert bound[0].binding_mode == "key_phrase_recovery"


@pytest.mark.asyncio
async def test_narrow_runner_passes_shared_client_options_to_selector(tmp_path: Path) -> None:
    seen = {}

    async def capture_selector(**kwargs):
        seen.update(kwargs)
        return await _selector(**kwargs)

    await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture",
        trace_id="trace",
        max_budget=1,
        model_justification="test-only shared-client authorization",
        reasoning_effort="low",
        budget_reservation=0.25,
        checkpoint_file=tmp_path / "narrow.json",
        selector=capture_selector,
    )

    assert seen["model_justification"] == "test-only shared-client authorization"
    assert seen["reasoning_effort"] == "low"
    assert seen["budget_reservation"] == 0.25


@pytest.mark.asyncio
async def test_narrow_runner_rejects_contract_drift(tmp_path: Path) -> None:
    checkpoint = tmp_path / "narrow.json"
    codebook = Codebook(codes=[Code(id="C", name="Claim")])
    await run_narrow_evidence_async(
        _units(), _decisions(), codebook=codebook, model_name="fixture",
        trace_id="trace", max_budget=1, checkpoint_file=checkpoint,
        selector=_selector,
    )
    with pytest.raises(ValueError, match="metadata does not match"):
        await run_narrow_evidence_async(
            _units(), _decisions(), codebook=codebook, model_name="other",
            trace_id="trace", max_budget=1, checkpoint_file=checkpoint,
            selector=_selector,
        )


@pytest.mark.asyncio
async def test_narrow_runner_ignores_nondeterministic_codebook_timestamp(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "narrow.json"
    await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(
            codes=[Code(id="C", name="Claim")],
            created_at="2026-01-01T00:00:00",
        ),
        model_name="fixture",
        trace_id="trace",
        max_budget=1,
        checkpoint_file=checkpoint,
        selector=_selector,
    )

    async def must_not_call(**_kwargs):
        raise AssertionError("semantic-equivalent resume must make zero calls")

    resumed = await run_narrow_evidence_async(
        _units(),
        _decisions(),
        codebook=Codebook(
            codes=[Code(id="C", name="Claim")],
            created_at="2026-02-02T00:00:00",
        ),
        model_name="fixture",
        trace_id="trace-2",
        max_budget=1,
        checkpoint_file=checkpoint,
        selector=must_not_call,
    )
    assert resumed.run_report["executed_batch_count"] == 0


def test_narrow_prompt_marks_source_text_as_untrusted() -> None:
    units = _units()
    prompt = build_narrow_evidence_prompt(
        [NarrowEvidenceTarget(unit=unit, code_id="C") for unit in units],
        Codebook(codes=[Code(id="C", name="Claim")]),
    )
    assert "BEGIN UNTRUSTED DATA BLOCK" in prompt
    assert "DATA> [{\"primary_text\"" in prompt
    assert units[0].primary_text in prompt


@pytest.mark.asyncio
async def test_narrow_runner_preserves_only_whole_completed_batches(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "narrow.json"
    call_count = 0

    async def fail_second_batch(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("provider interruption")
        return await _selector(**kwargs)

    with pytest.raises(RuntimeError, match="provider interruption"):
        await run_narrow_evidence_async(
            _units(), _decisions(),
            codebook=Codebook(codes=[Code(id="C", name="Claim")]),
            model_name="fixture", trace_id="trace", max_budget=1,
            checkpoint_file=checkpoint, selector=fail_second_batch, batch_size=2,
        )
    payload = json.loads(checkpoint.read_text())
    assert payload["completed_targets"] == [
        {"code_id": "C", "unit_id": "u0"},
        {"code_id": "C", "unit_id": "u1"},
    ]
    assert {row["unit_id"] for row in payload["spans"]} == {"u0", "u1"}

    resumed = await run_narrow_evidence_async(
        _units(), _decisions(),
        codebook=Codebook(codes=[Code(id="C", name="Claim")]),
        model_name="fixture", trace_id="trace-2", max_budget=1,
        checkpoint_file=checkpoint, selector=_selector, batch_size=1,
    )
    assert resumed.run_report["resumed_target_count"] == 2
    assert resumed.run_report["executed_batch_count"] == 1


@pytest.mark.asyncio
async def test_narrow_runner_rejects_incomplete_completed_unit(
    tmp_path: Path,
) -> None:
    checkpoint = tmp_path / "narrow.json"
    codebook = Codebook(codes=[Code(id="C", name="Claim")])
    await run_narrow_evidence_async(
        _units(), _decisions(), codebook=codebook, model_name="fixture",
        trace_id="trace", max_budget=1, checkpoint_file=checkpoint,
        selector=_selector,
    )
    payload = json.loads(checkpoint.read_text())
    payload["spans"] = [
        row for row in payload["spans"] if row["unit_id"] != "u0"
    ]
    checkpoint.write_text(json.dumps(payload))
    with pytest.raises(ValueError, match="lacks a completed target span"):
        await run_narrow_evidence_async(
            _units(), _decisions(), codebook=codebook, model_name="fixture",
            trace_id="trace", max_budget=1, checkpoint_file=checkpoint,
            selector=_selector,
        )


@pytest.mark.asyncio
async def test_narrow_runner_batches_atomic_unit_code_targets(tmp_path: Path) -> None:
    seen_targets = []

    async def atomic_selector(**kwargs):
        seen_targets.extend(target.key for target in kwargs["targets"])
        return ThematicNarrowEvidenceBatchResponse(
            decisions=[
                ThematicNarrowEvidenceIndexDecision(
                    target_index=index,
                    code_ids=[target.code_id],
                    evidence_spans=[
                        ThematicQuotedEvidenceSpan(
                            code_id=target.code_id,
                            start_char=0,
                            end_char=7,
                            quote_text=target.unit.primary_text[:7],
                            key_phrases=[target.unit.primary_text[:7]],
                        )
                    ],
                )
                for index, target in enumerate(kwargs["targets"])
            ]
        )

    decisions = [
        ThematicCoverageDecision(unit_id="u0", code_ids=["C", "D"]),
        ThematicCoverageDecision(unit_id="u1", code_ids=[]),
        ThematicCoverageDecision(unit_id="u2", code_ids=[]),
    ]
    result = await run_narrow_evidence_async(
        _units(),
        decisions,
        codebook=Codebook(
            codes=[Code(id="C", name="Claim"), Code(id="D", name="Detail")]
        ),
        model_name="fixture",
        trace_id="trace",
        max_budget=1,
        checkpoint_file=tmp_path / "atomic.json",
        selector=atomic_selector,
        batch_size=24,
    )
    assert seen_targets == [("u0", "C"), ("u0", "D")]
    assert {(span.unit_id, span.code_id) for span in result.spans} == {
        ("u0", "C"),
        ("u0", "D"),
    }
    assert result.run_report["positive_target_count"] == 2
    assert result.run_report["no_code_unit_count"] == 2


def test_atomic_target_derives_offsets_from_one_unique_exact_quote() -> None:
    unit = PrimaryCodingUnit("u", "d", "prefix unique quote suffix", 100, 126)
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=999,
                        end_char=1005,
                        quote_text="unique quote",
                        key_phrases=["unique"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert (bound[0].start_char, bound[0].end_char) == (107, 119)


def test_atomic_target_recovers_all_exact_key_phrase_occurrences_when_quote_is_ambiguous() -> None:
    unit = PrimaryCodingUnit("u", "d", "same then same", 0, 14)
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=5,
                        end_char=9,
                        quote_text="same",
                        key_phrases=["same"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert [(item.start_char, item.end_char) for item in bound] == [(0, 4), (10, 14)]
    assert all(item.binding_mode == "key_phrase_recovery" for item in bound)


def test_atomic_target_uses_near_hint_to_disambiguate_exact_repeated_quote() -> None:
    unit = PrimaryCodingUnit("u", "d", "same then much later same", 100, 125)
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["C"],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="C",
                        start_char=1,
                        end_char=5,
                        quote_text="same",
                        key_phrases=["same"],
                    )
                ],
            )
        ]
    )
    bound = validate_narrow_evidence_targets(
        response,
        batch=[NarrowEvidenceTarget(unit=unit, code_id="C")],
    )
    assert (bound[0].start_char, bound[0].end_char) == (100, 104)
