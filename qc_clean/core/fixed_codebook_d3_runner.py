"""Bounded fixed-codebook D3 prediction export for adapter-built corpora."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from qc_clean.core.d3_baseline_package import validate_d3_baseline_package_payload
from qc_clean.core.d3_comparison_protocol import validate_d3_comparison_protocol_payload
from qc_clean.core.d3_gold import validate_d3_gold_set_payload
from qc_clean.core.prompting import format_untrusted_data_block


_BASELINE_MODE = "fixed_codebook_utterance_classification"
_TASK = "qualitative_coding.d3_fixed_codebook"
DEFAULT_PROMPT_PROFILE = "annomi_v1"
OTHER_REFLECTION_PROMPT_PROFILE = "annomi_other_reflection_boundary_v2"
_PROMPT_PROFILES = {DEFAULT_PROMPT_PROFILE, OTHER_REFLECTION_PROMPT_PROFILE}


class FixedCodebookDecision(BaseModel):
    """One model decision over a supplied, exact source segment."""

    model_config = ConfigDict(extra="forbid")

    segment_id: str = Field(description="Exact segment_id supplied in the prompt")
    code_id: str = Field(description="One exact allowed code_id for this segment")
    rationale: str = Field(description="Brief reason for the selected label")

    @model_validator(mode="after")
    def require_values(self) -> "FixedCodebookDecision":
        self.segment_id = self.segment_id.strip()
        self.code_id = self.code_id.strip()
        self.rationale = self.rationale.strip()
        if not self.segment_id or not self.code_id or not self.rationale:
            raise ValueError("Fixed-codebook decisions require non-empty fields")
        return self


class FixedCodebookBatchResponse(BaseModel):
    """Strict structured response for one fixed-codebook prompt batch."""

    model_config = ConfigDict(extra="forbid")

    decisions: list[FixedCodebookDecision] = Field(
        description="Exactly one decision for every supplied segment"
    )


class FixedCodebookSingleResponse(BaseModel):
    """Flat live-model response for one segment.

    The runner attaches the already-known segment ID locally. Keeping IDs and
    arrays out of the provider schema avoids needless transcription failures.
    """

    model_config = ConfigDict(extra="forbid")

    code_id: str = Field(description="One exact allowed code_id for this segment")
    rationale: str = Field(description="Brief reason for the selected label")

    @model_validator(mode="after")
    def require_values(self) -> "FixedCodebookSingleResponse":
        self.code_id = self.code_id.strip()
        self.rationale = self.rationale.strip()
        if not self.code_id or not self.rationale:
            raise ValueError("Fixed-codebook responses require non-empty fields")
        return self


@dataclass(frozen=True)
class FixedCodebookRunnerBundle:
    """Prediction, run-provenance, and comparison-protocol outputs."""

    predictions: dict[str, Any]
    run_report: dict[str, Any]
    protocol: dict[str, Any]


BatchSelector = Callable[..., Awaitable[FixedCodebookBatchResponse]]


async def run_fixed_codebook_d3_async(
    comparator_dir: Path | str,
    *,
    model_name: str,
    batch_size: int = 24,
    max_segments: int | None = None,
    trace_id: str = "qualitative_coding/d3-fixed-codebook/annomi-v1",
    max_budget: float = 1.0,
    prompt_profile: str = DEFAULT_PROMPT_PROFILE,
    max_concurrency: int = 8,
    require_provider_parameters: bool = False,
    provider_only: list[str] | None = None,
    checkpoint_file: Path | str | None = None,
    generated_at: str | None = None,
    selector: BatchSelector | None = None,
) -> FixedCodebookRunnerBundle:
    """Classify exact comparator segments using only their allowed code IDs."""
    if not model_name.strip():
        raise ValueError("Fixed-codebook model_name must be non-empty")
    if batch_size < 1:
        raise ValueError("Fixed-codebook batch_size must be at least 1")
    if max_segments is not None and max_segments < 1:
        raise ValueError("Fixed-codebook max_segments must be at least 1 when supplied")
    if max_budget < 0:
        raise ValueError("Fixed-codebook max_budget must be non-negative")
    if max_concurrency < 1:
        raise ValueError("Fixed-codebook max_concurrency must be at least 1")
    if not trace_id.strip():
        raise ValueError("Fixed-codebook trace_id must be non-empty")
    normalized_provider_only = [value.strip() for value in (provider_only or [])]
    if any(not value for value in normalized_provider_only):
        raise ValueError("Fixed-codebook provider_only values must be non-empty")
    if prompt_profile not in _PROMPT_PROFILES:
        raise ValueError(
            f"Unsupported fixed-codebook prompt profile {prompt_profile!r}; "
            f"allowed={sorted(_PROMPT_PROFILES)}"
        )

    root = Path(comparator_dir)
    corpus = _load_json(root / "corpus.json")
    segments = _load_json(root / "segments.json")
    codebook = _load_json(root / "codebook.json")
    gold = validate_d3_gold_set_payload(_load_json(root / "d3_gold.json"))
    source_manifest_path = root / "source_manifest.json"
    source_manifest = _load_json(source_manifest_path)
    documents, all_ordered_segments = _validate_comparator_inputs(
        corpus,
        segments,
        codebook,
        source_manifest,
        expected_corpus_hash=gold.corpus_sha256,
    )
    ordered_segments = [
        segment
        for segment in all_ordered_segments
        if segment.get("evaluation_role", "evaluation") == "evaluation"
    ]
    if not ordered_segments:
        raise ValueError("Fixed-codebook comparator contains no evaluation segments")
    if max_segments is not None:
        ordered_segments = ordered_segments[:max_segments]
    allowed_by_speaker = _allowed_codes_by_speaker(codebook)
    batches = _segment_batches(ordered_segments, batch_size=batch_size)
    batch_selector = selector or _call_live_batch_selector

    checkpoint_path = Path(checkpoint_file) if checkpoint_file is not None else None
    decision_by_segment, checkpoint_trace_ids = _load_fixed_codebook_checkpoint(
        checkpoint_path,
        model_name=model_name.strip(),
        prompt_profile=prompt_profile,
        corpus_sha256=gold.corpus_sha256,
        batch_size=batch_size,
        ordered_segments=ordered_segments,
        allowed_by_speaker=allowed_by_speaker,
    )
    checkpoint_trace_ids.add(trace_id.strip())
    resumed_prediction_count = len(decision_by_segment)
    executed_batch_count = 0
    prompt_hashes: dict[str, str] = {}
    batch_prompt_hashes: dict[str, str] = {}
    for batch_index, batch in enumerate(batches, start=1):
        prompt = build_fixed_codebook_prompt(
            batch,
            documents=documents,
            all_segments=all_ordered_segments,
            allowed_by_speaker=allowed_by_speaker,
            prompt_profile=prompt_profile,
        )
        batch_id = f"batch-{batch_index:03d}"
        batch_prompt_hashes[batch_id] = _sha256_text(prompt)
        single_prompts = [
            build_fixed_codebook_prompt(
                [segment],
                documents=documents,
                all_segments=all_ordered_segments,
                allowed_by_speaker=allowed_by_speaker,
                prompt_profile=prompt_profile,
            )
            for segment in batch
        ]
        prompt_hashes.update(
            {
                segment["id"]: _sha256_text(single_prompt)
                for segment, single_prompt in zip(batch, single_prompts, strict=True)
            }
        )
        completed_ids = {segment["id"] for segment in batch} & set(decision_by_segment)
        if completed_ids:
            if completed_ids != {segment["id"] for segment in batch}:
                raise ValueError(
                    f"Fixed-codebook checkpoint partially covers {batch_id}"
                )
            continue
        response = await batch_selector(
            prompt=prompt,
            single_prompts=single_prompts,
            segments=batch,
            allowed_by_speaker=allowed_by_speaker,
            model_name=model_name.strip(),
            trace_id=trace_id.strip(),
            max_budget=max_budget,
            max_concurrency=max_concurrency,
            require_provider_parameters=require_provider_parameters,
            provider_only=normalized_provider_only,
        )
        executed_batch_count += 1
        validated = FixedCodebookBatchResponse.model_validate(response)
        _validate_batch_decisions(validated.decisions, batch, allowed_by_speaker)
        for decision in validated.decisions:
            if decision.segment_id in decision_by_segment:
                raise ValueError(
                    f"Duplicate fixed-codebook decision across batches: {decision.segment_id}"
                )
            decision_by_segment[decision.segment_id] = decision
        _write_fixed_codebook_checkpoint(
            checkpoint_path,
            model_name=model_name.strip(),
            prompt_profile=prompt_profile,
            corpus_sha256=gold.corpus_sha256,
            batch_size=batch_size,
            ordered_segments=ordered_segments,
            decisions=decision_by_segment,
            trace_ids=checkpoint_trace_ids,
        )

    applications = []
    decision_records = []
    for segment in ordered_segments:
        decision = decision_by_segment[segment["id"]]
        applications.append(
            {
                "code_id": decision.code_id,
                "doc_id": segment["doc_id"],
                "start_char": segment["start_char"],
                "end_char": segment["end_char"],
                "segment_id": segment["id"],
                "quote_text": segment["text"],
            }
        )
        decision_records.append(
            {
                "segment_id": segment["id"],
                "code_id": decision.code_id,
                "rationale": decision.rationale,
            }
        )

    timestamp = generated_at or datetime.now(UTC).isoformat().replace("+00:00", "Z")
    profile_suffix = (
        "" if prompt_profile == DEFAULT_PROMPT_PROFILE else f"_{_slug(prompt_profile)}"
    )
    baseline_name = f"fixed_codebook_{_slug(model_name)}{profile_suffix}"
    notes = (
        "AnnoMI public comparator; public contamination is not ruled out. "
        f"trace_id={trace_id.strip()}; max_budget={max_budget}; batch_size={batch_size}; "
        f"prompt_profile={prompt_profile}; max_concurrency={max_concurrency}; "
        f"require_provider_parameters={require_provider_parameters}."
    )
    prediction_payload = {
        "schema_version": 1,
        "package_type": "qualitative_coding.d3_application_baseline_predictions",
        "application_baseline_run": {
            "project_id": gold.gold_set_id,
            "baseline_mode": _BASELINE_MODE,
            "generated_at": timestamp,
            "model_name": model_name.strip(),
            "application_count": len(applications),
            "notes": notes,
        },
        "application_baselines": [
            {
                "name": baseline_name,
                "description": (
                    "Fixed-codebook utterance classification over the AnnoMI ten-rater "
                    "public comparator."
                ),
                "code_applications": applications,
            }
        ],
    }
    predictions = validate_d3_baseline_package_payload(prediction_payload).model_dump(
        mode="json"
    )
    run_report = {
        "schema_version": 1,
        "package_type": "qualitative_coding.fixed_codebook_d3_run_report",
        "generated_at": timestamp,
        "project_id": gold.gold_set_id,
        "dataset_name": gold.dataset_name,
        "split": gold.split,
        "model_name": model_name.strip(),
        "baseline_name": baseline_name,
        "baseline_mode": _BASELINE_MODE,
        "trace_id": trace_id.strip(),
        "task": _TASK,
        "prompt_profile": prompt_profile,
        "max_budget": max_budget,
        "batch_size": batch_size,
        "max_concurrency": max_concurrency,
        "require_provider_parameters": require_provider_parameters,
        "provider_only": normalized_provider_only,
        "batch_count": len(batches),
        "executed_batch_count": executed_batch_count,
        "resumed_prediction_count": resumed_prediction_count,
        "requested_segment_count": len(ordered_segments),
        "prediction_count": len(applications),
        "corpus_sha256": gold.corpus_sha256,
        "codebook_sha256": _sha256_jsonable(codebook),
        "source_manifest_file_sha256": _sha256_file(source_manifest_path),
        "checkpoint_file_sha256": (
            _sha256_file(checkpoint_path)
            if checkpoint_path is not None and checkpoint_path.exists()
            else None
        ),
        "checkpoint_trace_ids": sorted(checkpoint_trace_ids),
        "prompt_hashes": prompt_hashes,
        "prompt_set_sha256": _sha256_jsonable(prompt_hashes),
        "batch_prompt_hashes": batch_prompt_hashes,
        "decision_records": decision_records,
        "observability": {
            "source": "llm_client",
            "trace_id": trace_id.strip(),
            "cost_latency_query_required": True,
        },
        "caveats": [
            "Public comparator; not held out and model-training contamination is not ruled out.",
            "Human-performed demonstrations, not natural clinical sessions.",
            "No D7, expert-parity, methodological-validity, superiority, or SOTA claim.",
        ],
    }
    protocol_payload = {
        "schema_version": 1,
        "package_type": "qualitative_coding.d3_application_baseline_comparison_protocol",
        "protocol_id": f"annomi-public-comparator-{_slug(model_name)}-v1",
        "project_id": gold.gold_set_id,
        "dataset_name": gold.dataset_name,
        "split": gold.split,
        "gold_set_id": gold.gold_set_id,
        "corpus_sha256": gold.corpus_sha256,
        "project_state_sha256": gold.project_state_sha256,
        "prompt_frozen": gold.prompt_frozen,
        "contamination_checked": gold.contamination_checked,
        "registered_before_run": False,
        "expected_predictions": [
            {
                "baseline_name": baseline_name,
                "baseline_mode": _BASELINE_MODE,
                "model_name": model_name.strip(),
                "application_count": len(applications),
                "trace_id": trace_id.strip(),
                "max_budget": max_budget,
                "prediction_file_sha256": None,
            }
        ],
        "success_criteria": [
            "Report exact public-comparator metrics without a parity or superiority threshold."
        ],
        "metric_criteria": [],
        "caution": (
            "Public-comparator protocol generated with the run; it is not pre-registered, "
            "held-out, contamination-cleared, expert-parity, methodological-validity, "
            "superiority, or SOTA evidence."
        ),
    }
    protocol = validate_d3_comparison_protocol_payload(protocol_payload).model_dump(
        mode="json"
    )
    return FixedCodebookRunnerBundle(
        predictions=predictions,
        run_report=run_report,
        protocol=protocol,
    )


def build_fixed_codebook_prompt(
    segments: list[dict[str, Any]],
    *,
    documents: dict[str, dict[str, Any]],
    all_segments: list[dict[str, Any]],
    allowed_by_speaker: dict[str, list[str]],
    prompt_profile: str = DEFAULT_PROMPT_PROFILE,
) -> str:
    """Render a fixed-label prompt with bounded adjacent-turn context."""
    if prompt_profile not in _PROMPT_PROFILES:
        raise ValueError(
            f"Unsupported fixed-codebook prompt profile {prompt_profile!r}; "
            f"allowed={sorted(_PROMPT_PROFILES)}"
        )
    guidance = (
        "Classify every TARGET utterance using exactly one allowed code_id for its speaker.\n"
        "Therapist labels: reflection=restates or adds meaning to client content; "
        "question=asks for information or exploration; therapist_input=provides information, "
        "advice, options, or goals; other=none of those.\n"
        "Client labels: change=favors movement toward change; sustain=favors the status quo; "
        "neutral=neither change nor sustain.\n"
        "Return exactly one decision for every supplied segment_id. Do not invent IDs. "
        "Keep each rationale to at most 12 words."
    )
    if prompt_profile == OTHER_REFLECTION_PROMPT_PROFILE:
        guidance += (
            "\nBoundary clarification: reflection requires the TARGET to restate, "
            "paraphrase, repeat, or add inferred meaning or emotion to client content. "
            "Supportive acknowledgements, affirmations, facilitation or backchannels, "
            "greetings, and transitions are not reflections solely because they respond "
            "to the client; use other when they are also not questions or therapist_input."
        )
    allowed = "\n".join(
        f"{speaker}: {', '.join(code_ids)}"
        for speaker, code_ids in sorted(allowed_by_speaker.items())
    )
    by_doc: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for segment in all_segments:
        by_doc[segment["doc_id"]].append(segment)
    items = []
    for segment in segments:
        doc_segments = by_doc[segment["doc_id"]]
        position = next(
            i for i, value in enumerate(doc_segments) if value["id"] == segment["id"]
        )
        before = doc_segments[position - 1]["text"] if position else ""
        after = (
            doc_segments[position + 1]["text"]
            if position + 1 < len(doc_segments)
            else ""
        )
        items.append(
            "\n".join(
                [
                    f"segment_id={segment['id']}",
                    f"speaker={segment['speaker']}",
                    f"context_before={before}",
                    f"TARGET={segment['text']}",
                    f"context_after={after}",
                ]
            )
        )
    data = format_untrusted_data_block(
        "AnnoMI utterance classification batch", "\n\n".join(items)
    )
    return f"{guidance}\n\nAllowed code IDs:\n{allowed}\n\n{data}"


async def _call_live_batch_selector(**kwargs: Any) -> FixedCodebookBatchResponse:
    from qc_clean.core.llm.llm_handler import LLMHandler

    llm = LLMHandler(model_name=kwargs["model_name"], temperature=0.0, max_retries=2)
    semaphore = asyncio.Semaphore(kwargs["max_concurrency"])

    async def classify_one(
        segment: dict[str, Any], prompt: str
    ) -> FixedCodebookDecision:
        last_error: Exception | None = None
        for attempt in range(1, 4):
            try:
                async with semaphore:
                    response = await llm.extract_structured(
                        prompt,
                        FixedCodebookSingleResponse,
                        max_tokens=256,
                        task=_TASK,
                        trace_id=kwargs["trace_id"],
                        max_budget=kwargs["max_budget"],
                        provider_preferences=_fixed_codebook_provider_preferences(
                            require_parameters=kwargs["require_provider_parameters"],
                            provider_only=kwargs["provider_only"],
                        ),
                    )
                parsed = FixedCodebookSingleResponse.model_validate(
                    response.model_dump(mode="json")
                )
                allowed = kwargs["allowed_by_speaker"][segment["speaker"]]
                if parsed.code_id not in allowed:
                    raise ValueError(
                        f"model selected {parsed.code_id!r}; allowed={allowed}"
                    )
                return FixedCodebookDecision(
                    segment_id=segment["id"],
                    code_id=parsed.code_id,
                    rationale=parsed.rationale,
                )
            except (
                Exception
            ) as exc:  # provider/schema failures are safe to retry locally
                last_error = exc
                if attempt < 3:
                    await asyncio.sleep(float(attempt))
        raise RuntimeError(
            f"Fixed-codebook classification failed for segment {segment['id']} "
            "after 3 attempts"
        ) from last_error

    decisions = await asyncio.gather(
        *(
            classify_one(segment, prompt)
            for segment, prompt in zip(
                kwargs["segments"], kwargs["single_prompts"], strict=True
            )
        )
    )
    return FixedCodebookBatchResponse(decisions=decisions)


def _fixed_codebook_provider_preferences(
    *,
    require_parameters: bool,
    provider_only: list[str],
) -> dict[str, Any] | None:
    """Build explicit OpenRouter provider filters for a live runner call."""
    preferences: dict[str, Any] = {}
    if require_parameters:
        preferences["require_parameters"] = True
    if provider_only:
        preferences["only"] = list(provider_only)
        preferences["allow_fallbacks"] = False
    return preferences or None


def write_fixed_codebook_runner_bundle(
    bundle: FixedCodebookRunnerBundle, output_dir: Path | str
) -> dict[str, Any]:
    """Write predictions/report/protocol, binding protocol to prediction bytes."""
    root = Path(output_dir)
    if root.exists():
        raise ValueError(f"Fixed-codebook output already exists: {root}")
    root.mkdir(parents=True)
    prediction_bytes = _json_bytes(bundle.predictions)
    prediction_hash = hashlib.sha256(prediction_bytes).hexdigest()
    protocol = json.loads(json.dumps(bundle.protocol))
    protocol["expected_predictions"][0]["prediction_file_sha256"] = prediction_hash
    protocol = validate_d3_comparison_protocol_payload(protocol).model_dump(mode="json")
    payloads = {
        "predictions.json": bundle.predictions,
        "run_report.json": bundle.run_report,
        "protocol.json": protocol,
    }
    hashes = {}
    for name, payload in payloads.items():
        encoded = (
            prediction_bytes if name == "predictions.json" else _json_bytes(payload)
        )
        (root / name).write_bytes(encoded)
        hashes[name] = hashlib.sha256(encoded).hexdigest()
    return {"output_dir": str(root), "files": hashes}


def _validate_comparator_inputs(
    corpus: Any,
    segments: Any,
    codebook: Any,
    source_manifest: Any,
    *,
    expected_corpus_hash: str,
) -> tuple[dict[str, dict[str, Any]], list[dict[str, Any]]]:
    if not isinstance(corpus, list) or not corpus:
        raise ValueError("Fixed-codebook corpus must be a non-empty JSON list")
    if _sha256_jsonable(corpus) != expected_corpus_hash:
        raise ValueError("Fixed-codebook corpus SHA-256 does not match D3 gold")
    if not isinstance(segments, list) or not segments:
        raise ValueError("Fixed-codebook segments must be a non-empty JSON list")
    if not isinstance(codebook, dict) or not isinstance(codebook.get("codes"), list):
        raise ValueError("Fixed-codebook codebook must contain a codes list")
    if not isinstance(source_manifest, dict):
        raise ValueError("Fixed-codebook source manifest must be a JSON object")
    manifest_hash = source_manifest.get("outputs", {}).get("corpus_sha256")
    if manifest_hash != expected_corpus_hash:
        raise ValueError(
            "Fixed-codebook source manifest corpus hash does not match D3 gold"
        )
    documents = {doc["id"]: doc for doc in corpus}
    if len(documents) != len(corpus):
        raise ValueError("Fixed-codebook corpus contains duplicate document IDs")
    seen = set()
    for segment in segments:
        segment_id = segment.get("id")
        if not isinstance(segment_id, str) or not segment_id or segment_id in seen:
            raise ValueError(
                f"Invalid or duplicate fixed-codebook segment ID: {segment_id!r}"
            )
        seen.add(segment_id)
        doc = documents.get(segment.get("doc_id"))
        if doc is None:
            raise ValueError(
                f"Fixed-codebook segment {segment_id} references unknown document"
            )
        start, end, text = (
            segment.get("start_char"),
            segment.get("end_char"),
            segment.get("text"),
        )
        if (
            not isinstance(start, int)
            or not isinstance(end, int)
            or not isinstance(text, str)
        ):
            raise ValueError(
                f"Fixed-codebook segment {segment_id} has invalid anchor fields"
            )
        if doc["content"][start:end] != text:
            raise ValueError(
                f"Fixed-codebook segment {segment_id} does not match source text"
            )
        evaluation_role = segment.get("evaluation_role", "evaluation")
        if evaluation_role not in {"evaluation", "context_only"}:
            raise ValueError(
                f"Fixed-codebook segment {segment_id} has invalid evaluation_role: "
                f"{evaluation_role!r}"
            )
    ordered = sorted(segments, key=lambda item: (item["doc_id"], item["index"]))
    return documents, ordered


def _load_fixed_codebook_checkpoint(
    checkpoint_path: Path | None,
    *,
    model_name: str,
    prompt_profile: str,
    corpus_sha256: str,
    batch_size: int,
    ordered_segments: list[dict[str, Any]],
    allowed_by_speaker: dict[str, list[str]],
) -> tuple[dict[str, FixedCodebookDecision], set[str]]:
    """Load a compatible local checkpoint or return an empty decision map."""
    if checkpoint_path is None or not checkpoint_path.exists():
        return {}, set()
    payload = _load_json(checkpoint_path)
    expected = {
        "schema_version": 1,
        "model_name": model_name,
        "prompt_profile": prompt_profile,
        "corpus_sha256": corpus_sha256,
        "batch_size": batch_size,
        "segment_set_sha256": _sha256_jsonable(
            [segment["id"] for segment in ordered_segments]
        ),
    }
    if not isinstance(payload, dict) or any(
        payload.get(key) != value for key, value in expected.items()
    ):
        raise ValueError("Fixed-codebook checkpoint metadata does not match this run")
    raw_decisions = payload.get("decisions")
    if not isinstance(raw_decisions, list):
        raise ValueError("Fixed-codebook checkpoint decisions must be a list")
    raw_trace_ids = payload.get("trace_ids", [])
    if not isinstance(raw_trace_ids, list) or any(
        not isinstance(value, str) or not value for value in raw_trace_ids
    ):
        raise ValueError("Fixed-codebook checkpoint trace_ids must be strings")
    decisions = [FixedCodebookDecision.model_validate(row) for row in raw_decisions]
    if len({decision.segment_id for decision in decisions}) != len(decisions):
        raise ValueError("Fixed-codebook checkpoint contains duplicate segment IDs")
    segments_by_id = {segment["id"]: segment for segment in ordered_segments}
    for decision in decisions:
        segment = segments_by_id.get(decision.segment_id)
        if segment is None:
            raise ValueError("Fixed-codebook checkpoint contains an unknown segment ID")
        if decision.code_id not in allowed_by_speaker[segment["speaker"]]:
            raise ValueError("Fixed-codebook checkpoint contains a disallowed code ID")
    return (
        {decision.segment_id: decision for decision in decisions},
        set(raw_trace_ids),
    )


def _write_fixed_codebook_checkpoint(
    checkpoint_path: Path | None,
    *,
    model_name: str,
    prompt_profile: str,
    corpus_sha256: str,
    batch_size: int,
    ordered_segments: list[dict[str, Any]],
    decisions: dict[str, FixedCodebookDecision],
    trace_ids: set[str],
) -> None:
    """Atomically persist validated decisions after each completed batch."""
    if checkpoint_path is None:
        return
    checkpoint_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "model_name": model_name,
        "prompt_profile": prompt_profile,
        "corpus_sha256": corpus_sha256,
        "batch_size": batch_size,
        "segment_set_sha256": _sha256_jsonable(
            [segment["id"] for segment in ordered_segments]
        ),
        "decisions": [
            decisions[segment_id].model_dump(mode="json")
            for segment_id in sorted(decisions)
        ],
        "trace_ids": sorted(trace_ids),
    }
    temporary = checkpoint_path.with_name(f".{checkpoint_path.name}.tmp")
    temporary.write_bytes(_json_bytes(payload))
    temporary.replace(checkpoint_path)


def _allowed_codes_by_speaker(codebook: dict[str, Any]) -> dict[str, list[str]]:
    mapping = {"therapist": [], "client": []}
    for code in codebook["codes"]:
        code_id, field = code.get("id"), code.get("annotation_field")
        if not isinstance(code_id, str) or not code_id:
            raise ValueError("Fixed-codebook code IDs must be non-empty strings")
        if field == "main_therapist_behaviour":
            mapping["therapist"].append(code_id)
        elif field == "client_talk_type":
            mapping["client"].append(code_id)
        else:
            raise ValueError(f"Unsupported fixed-codebook annotation field: {field!r}")
    if not all(mapping.values()):
        raise ValueError("Fixed-codebook requires therapist and client code IDs")
    return {speaker: sorted(values) for speaker, values in mapping.items()}


def _segment_batches(
    segments: list[dict[str, Any]], *, batch_size: int
) -> list[list[dict[str, Any]]]:
    batches = []
    for start in range(0, len(segments), batch_size):
        batches.append(segments[start : start + batch_size])
    return batches


def _validate_batch_decisions(
    decisions: list[FixedCodebookDecision],
    segments: list[dict[str, Any]],
    allowed_by_speaker: dict[str, list[str]],
) -> None:
    expected = {segment["id"]: segment for segment in segments}
    actual_ids = [decision.segment_id for decision in decisions]
    duplicates = sorted(
        value for value in set(actual_ids) if actual_ids.count(value) > 1
    )
    missing = sorted(set(expected) - set(actual_ids))
    extra = sorted(set(actual_ids) - set(expected))
    if duplicates or missing or extra:
        raise ValueError(
            "Fixed-codebook response segment mismatch: "
            f"duplicates={duplicates}, missing={missing}, extra={extra}"
        )
    for decision in decisions:
        speaker = expected[decision.segment_id]["speaker"]
        if decision.code_id not in allowed_by_speaker.get(speaker, []):
            raise ValueError(
                f"Fixed-codebook response selected disallowed code_id {decision.code_id!r} "
                f"for {speaker} segment {decision.segment_id}"
            )


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Could not read fixed-codebook input {path}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"Fixed-codebook input {path} is not valid JSON: {exc}"
        ) from exc


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_") or "model"


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_jsonable(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()


def _json_bytes(value: Any) -> bytes:
    return (
        json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    ).encode("utf-8")
