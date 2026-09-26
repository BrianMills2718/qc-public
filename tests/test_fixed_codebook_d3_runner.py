from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest

from qc_clean.core.annomi_public_comparator import (
    FULL_FIELDS,
    SIMPLE_FIELDS,
    build_annomi_public_comparator,
    write_annomi_public_comparator_bundle,
)
from qc_clean.core.d3_baseline_package import validate_d3_baseline_package_payload
from qc_clean.core.d3_comparison_preflight import preflight_d3_comparison_payloads
from qc_clean.core.fixed_codebook_d3_runner import (
    DEFAULT_PROMPT_PROFILE,
    FixedCodebookBatchResponse,
    FixedCodebookDecision,
    OTHER_REFLECTION_PROMPT_PROFILE,
    build_fixed_codebook_prompt,
    run_fixed_codebook_d3_async,
    write_fixed_codebook_runner_bundle,
)


def _write_csv(path: Path, fields: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _comparator_dir(tmp_path: Path) -> Path:
    simple_rows = []
    full_rows = []
    for transcript_number in range(1, 8):
        speaker = "therapist" if transcript_number % 2 else "client"
        simple = {
            "transcript_id": str(transcript_number),
            "mi_quality": "high",
            "video_title": f"Video {transcript_number}",
            "video_url": f"https://example.test/{transcript_number}",
            "topic": "fixture",
            "utterance_id": "0",
            "interlocutor": speaker,
            "timestamp": "00:00",
            "utterance_text": f"Fixture utterance {transcript_number}.",
            "main_therapist_behaviour": "question" if speaker == "therapist" else "n/a",
            "client_talk_type": "neutral" if speaker == "client" else "n/a",
        }
        simple_rows.append(simple)
        for annotator in range(10):
            full_rows.append(
                {
                    **simple,
                    "annotator_id": str(annotator),
                    "therapist_input_exists": "False"
                    if speaker == "therapist"
                    else "n/a",
                    "therapist_input_subtype": "n/a",
                    "reflection_exists": "False" if speaker == "therapist" else "n/a",
                    "reflection_subtype": "n/a",
                    "question_exists": "True" if speaker == "therapist" else "n/a",
                    "question_subtype": "open" if speaker == "therapist" else "n/a",
                }
            )
    full = tmp_path / "full.csv"
    simple = tmp_path / "simple.csv"
    _write_csv(full, FULL_FIELDS, full_rows)
    _write_csv(simple, SIMPLE_FIELDS, simple_rows)
    comparator = tmp_path / "comparator"
    write_annomi_public_comparator_bundle(
        build_annomi_public_comparator(full, simple), comparator
    )
    return comparator


async def _valid_selector(**kwargs) -> FixedCodebookBatchResponse:
    return FixedCodebookBatchResponse(
        decisions=[
            FixedCodebookDecision(
                segment_id=segment["id"],
                code_id=kwargs["allowed_by_speaker"][segment["speaker"]][0],
                rationale="Fixture classification.",
            )
            for segment in kwargs["segments"]
        ]
    )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_emits_exact_validated_predictions(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)

    bundle = await run_fixed_codebook_d3_async(
        comparator,
        model_name="fixture/model",
        batch_size=3,
        generated_at="2026-07-22T00:00:00Z",
        selector=_valid_selector,
    )
    package = validate_d3_baseline_package_payload(bundle.predictions)

    assert package.application_baseline_run.application_count == 7
    assert bundle.run_report["batch_count"] == 3
    assert bundle.run_report["prediction_count"] == 7
    assert bundle.run_report["prompt_profile"] == DEFAULT_PROMPT_PROFILE
    assert bundle.run_report["max_concurrency"] == 8
    assert bundle.run_report["require_provider_parameters"] is False
    assert bundle.run_report["provider_only"] == []
    assert len(bundle.run_report["prompt_hashes"]) == 7
    assert len(bundle.run_report["batch_prompt_hashes"]) == 3
    corpus = {
        row["id"]: row for row in json.loads((comparator / "corpus.json").read_text())
    }
    for anchor in package.application_baselines[0].code_applications:
        assert (
            corpus[anchor.doc_id]["content"][anchor.start_char : anchor.end_char]
            == anchor.quote_text
        )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_skips_context_only_segments(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)
    segments_path = comparator / "segments.json"
    segments = json.loads(segments_path.read_text())
    context_id = segments[0]["id"]
    segments[0]["evaluation_role"] = "context_only"
    segments_path.write_text(json.dumps(segments), encoding="utf-8")

    bundle = await run_fixed_codebook_d3_async(
        comparator,
        model_name="fixture/model",
        generated_at="2026-07-22T00:00:00Z",
        selector=_valid_selector,
    )
    package = validate_d3_baseline_package_payload(bundle.predictions)
    prediction_ids = {
        application.segment_id
        for application in package.application_baselines[0].code_applications
    }

    assert context_id not in prediction_ids
    assert package.application_baseline_run.application_count == 6
    assert bundle.run_report["requested_segment_count"] == 6


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_invalid_evaluation_role(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)
    segments_path = comparator / "segments.json"
    segments = json.loads(segments_path.read_text())
    segments[0]["evaluation_role"] = "maybe"
    segments_path.write_text(json.dumps(segments), encoding="utf-8")

    with pytest.raises(ValueError, match="invalid evaluation_role"):
        await run_fixed_codebook_d3_async(
            comparator,
            model_name="fixture/model",
            selector=_valid_selector,
        )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_missing_decision(tmp_path: Path) -> None:
    comparator = _comparator_dir(tmp_path)

    async def missing_selector(**kwargs):
        return FixedCodebookBatchResponse(
            decisions=[
                FixedCodebookDecision(
                    segment_id=kwargs["segments"][0]["id"],
                    code_id=kwargs["allowed_by_speaker"][
                        kwargs["segments"][0]["speaker"]
                    ][0],
                    rationale="Only one.",
                )
            ]
        )

    with pytest.raises(ValueError, match="missing="):
        await run_fixed_codebook_d3_async(
            comparator,
            model_name="fixture",
            batch_size=2,
            selector=missing_selector,
        )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_disallowed_speaker_code(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)

    async def bad_selector(**kwargs):
        return FixedCodebookBatchResponse(
            decisions=[
                FixedCodebookDecision(
                    segment_id=segment["id"],
                    code_id=kwargs["allowed_by_speaker"][
                        "client" if segment["speaker"] == "therapist" else "therapist"
                    ][0],
                    rationale="Wrong speaker universe.",
                )
                for segment in kwargs["segments"]
            ]
        )

    with pytest.raises(ValueError, match="disallowed code_id"):
        await run_fixed_codebook_d3_async(
            comparator, model_name="fixture", selector=bad_selector
        )


@pytest.mark.asyncio
async def test_fixed_codebook_bundle_hash_locks_and_preflights(tmp_path: Path) -> None:
    comparator = _comparator_dir(tmp_path)
    bundle = await run_fixed_codebook_d3_async(
        comparator,
        model_name="fixture",
        generated_at="2026-07-22T00:00:00Z",
        selector=_valid_selector,
    )
    output = tmp_path / "runner"

    report = write_fixed_codebook_runner_bundle(bundle, output)
    predictions = json.loads((output / "predictions.json").read_text())
    protocol = json.loads((output / "protocol.json").read_text())
    gold = json.loads((comparator / "d3_gold.json").read_text())
    prediction_hash = hashlib.sha256(
        (output / "predictions.json").read_bytes()
    ).hexdigest()
    preflight = preflight_d3_comparison_payloads(
        protocol,
        gold,
        [predictions],
        prediction_file_sha256_by_baseline={
            predictions["application_baselines"][0]["name"]: prediction_hash
        },
    )

    assert report["files"]["predictions.json"] == prediction_hash
    assert (
        protocol["expected_predictions"][0]["prediction_file_sha256"] == prediction_hash
    )
    assert preflight.status == "pass"
    with pytest.raises(ValueError, match="output already exists"):
        write_fixed_codebook_runner_bundle(bundle, output)


def test_fixed_codebook_prompt_profile_is_opt_in_and_bounded() -> None:
    segment = {
        "id": "s1",
        "doc_id": "d1",
        "index": 0,
        "speaker": "therapist",
        "text": "I hear you.",
    }
    kwargs = {
        "segments": [segment],
        "documents": {"d1": {"id": "d1", "content": "I hear you."}},
        "all_segments": [segment],
        "allowed_by_speaker": {
            "client": ["client.change", "client.neutral", "client.sustain"],
            "therapist": [
                "therapist.other",
                "therapist.question",
                "therapist.reflection",
                "therapist.therapist_input",
            ],
        },
    }

    original = build_fixed_codebook_prompt(**kwargs)
    revised = build_fixed_codebook_prompt(
        **kwargs,
        prompt_profile=OTHER_REFLECTION_PROMPT_PROFILE,
    )

    assert "Boundary clarification" not in original
    assert hashlib.sha256(original.encode()).hexdigest() == (
        "6d159e185d8df66e51e8ebc976f37a80ea66f15a6f081e19c3bcfc9df73023c1"
    )
    assert revised.startswith(original.split("\n\nAllowed code IDs:", 1)[0])
    assert "reflection requires the TARGET to restate" in revised
    assert "Supportive acknowledgements, affirmations" in revised
    assert "gold" not in revised.lower()
    assert "vote" not in revised.lower()


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_unknown_prompt_profile(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)

    with pytest.raises(ValueError, match="Unsupported fixed-codebook prompt profile"):
        await run_fixed_codebook_d3_async(
            comparator,
            model_name="fixture",
            prompt_profile="unknown",
            selector=_valid_selector,
        )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_invalid_concurrency(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)

    with pytest.raises(ValueError, match="max_concurrency must be at least 1"):
        await run_fixed_codebook_d3_async(
            comparator,
            model_name="fixture",
            max_concurrency=0,
            selector=_valid_selector,
        )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_resumes_validated_batch_checkpoint(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)
    checkpoint = tmp_path / "checkpoint.json"
    first_calls = 0

    async def failing_second_batch(**kwargs):
        nonlocal first_calls
        first_calls += 1
        if first_calls == 2:
            raise RuntimeError("transient provider failure")
        return await _valid_selector(**kwargs)

    with pytest.raises(RuntimeError, match="transient provider failure"):
        await run_fixed_codebook_d3_async(
            comparator,
            model_name="fixture",
            batch_size=3,
            checkpoint_file=checkpoint,
            selector=failing_second_batch,
        )

    resumed_calls = 0

    async def resumed_selector(**kwargs):
        nonlocal resumed_calls
        resumed_calls += 1
        return await _valid_selector(**kwargs)

    bundle = await run_fixed_codebook_d3_async(
        comparator,
        model_name="fixture",
        batch_size=3,
        checkpoint_file=checkpoint,
        selector=resumed_selector,
    )

    assert first_calls == 2
    assert resumed_calls == 2
    assert bundle.run_report["resumed_prediction_count"] == 3
    assert bundle.run_report["executed_batch_count"] == 2
    assert bundle.run_report["prediction_count"] == 7
    assert (
        bundle.run_report["checkpoint_file_sha256"]
        == hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    )


@pytest.mark.asyncio
async def test_fixed_codebook_runner_rejects_corpus_anchor_drift(
    tmp_path: Path,
) -> None:
    comparator = _comparator_dir(tmp_path)
    corpus_path = comparator / "corpus.json"
    corpus = json.loads(corpus_path.read_text())
    corpus[0]["content"] += " drift"
    corpus_path.write_text(json.dumps(corpus), encoding="utf-8")

    with pytest.raises(ValueError, match="corpus SHA-256 does not match"):
        await run_fixed_codebook_d3_async(
            comparator, model_name="fixture", selector=_valid_selector
        )
