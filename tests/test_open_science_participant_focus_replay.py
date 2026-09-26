from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest

from qc_clean.core.open_science_participant_focus_execution import (
    Packet47CallReceipt,
    Packet47ExecutionArtifact,
    Packet47ExecutionLedger,
    Packet47ExecutionManifest,
    Packet47ExecutionResult,
    Packet47FrozenModelOutput,
    Packet47RouteReadiness,
    Packet47SignoffReceipt,
    Packet47ThresholdReadout,
    certify_packet47_route_readiness,
    evaluate_packet47_thresholds,
    freeze_packet47_model_output,
    read_packet47_execution_ledger,
    verify_packet47_execution_artifacts,
    verify_packet47_signoff_receipt,
)
from qc_clean.core.open_science_end_to_end_comparison import ExactRegionComparison
from qc_clean.core.open_science_participant_focus_replay import (
    Packet47FrozenContract,
    _codebook_sha256,
    build_packet47_candidate_state,
    compile_packet47a,
    source_corpus_sha256,
    verify_packet47a_artifacts,
    write_packet47a_artifacts,
    zero_retry_packet47_application_selector,
)
from qc_clean.core.thematic_coverage import CodingContext, GraphPrimaryCodingUnit
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageDecision,
)
from qc_clean.schemas.domain import Code, Codebook, Corpus, Document, ProjectState


def _sha_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _sha_text(value: str) -> str:
    return _sha_bytes(value.encode("utf-8"))


def _write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def _write_model(path: Path, value) -> str:
    serialized = json.dumps(
        value.model_dump(mode="json"),
        ensure_ascii=False,
        indent=2,
        sort_keys=True,
    ) + "\n"
    path.write_text(serialized, encoding="utf-8")
    return _sha_bytes(serialized.encode("utf-8"))


def _fixture(tmp_path: Path):
    raw_text = "INTERVIEWER: What helped?\r\n\r\nPARTICIPANT: Staff listened."
    canonical_text = raw_text.replace("\r\n", "\n")
    state = ProjectState(
        id="fixture-project",
        name="Fixture",
        corpus=Corpus(
            documents=[
                Document(
                    id="open-science-interview-a01",
                    name="A01",
                    content=canonical_text,
                )
            ]
        ),
        codebook=Codebook(codes=[Code(id="TRUST", name="Trust")]),
    )
    state_path = tmp_path / "state.json"
    state_path.write_text(state.model_dump_json(), encoding="utf-8")
    human_path = tmp_path / "human.json"
    human_path.write_bytes(b'{"not":"parsed"}')
    downloads = tmp_path / "downloads"
    downloads.mkdir()
    (downloads / "A01.txt").write_text(raw_text, encoding="utf-8", newline="")
    bundles = tmp_path / "bundles"
    bundle_dir = bundles / "A01"
    bundle_dir.mkdir(parents=True)
    (bundle_dir / "manifest.json").write_text("fixture-manifest", encoding="utf-8")

    first_text = "INTERVIEWER: What helped?"
    second_text = "PARTICIPANT: Staff listened."
    second_raw_start = raw_text.index(second_text)
    atom_one = SimpleNamespace(
        atom_id="atom-interviewer",
        locator={
            "start_char": 0,
            "end_char": len(first_text),
            "source_unit_kind": "interviewer_turn",
        },
        exact_text=first_text,
        text_sha256=_sha_text(first_text),
    )
    atom_two = SimpleNamespace(
        atom_id="atom-participant",
        locator={
            "start_char": second_raw_start,
            "end_char": second_raw_start + len(second_text),
            "source_unit_kind": "participant_turn",
        },
        exact_text=second_text,
        text_sha256=_sha_text(second_text),
    )
    graph_unit = GraphPrimaryCodingUnit(
        unit_id="focus-target",
        doc_id="source-doc",
        primary_text=second_text,
        source_atom_ids=("atom-participant",),
        context_packet_id="packet-target",
        source_document_atom_ids=("atom-interviewer", "atom-participant"),
        speaker="P01",
        context=(
            CodingContext(
                source_unit_id="atom-interviewer",
                relationship="explicit_context",
                text=first_text,
            ),
        ),
    )
    handoff = SimpleNamespace(
        source_document=SimpleNamespace(
            source_ref="fixture/A01.txt",
            source_content_sha256=_sha_text(raw_text),
            atoms=(atom_one, atom_two),
        ),
        focus_view=SimpleNamespace(
            focus_units=(
                SimpleNamespace(
                    disposition="non_target_context",
                    atom_ids=("atom-interviewer",),
                ),
                SimpleNamespace(
                    disposition="target",
                    atom_ids=("atom-participant",),
                ),
            ),
            target_focus_unit_ids=("focus-target",),
        ),
        units=(graph_unit,),
        manifest=SimpleNamespace(bundle_digest="a" * 64),
    )
    contract = Packet47FrozenContract(
        transcript_ids=("A01",),
        expected_bundle_digests={"A01": "a" * 64},
        expected_state_sha256=_sha_bytes(state_path.read_bytes()),
        expected_human_package_sha256=_sha_bytes(human_path.read_bytes()),
        expected_source_corpus_sha256=source_corpus_sha256(state.corpus.documents),
        expected_codebook_sha256=_codebook_sha256(state.codebook),
        expected_atom_count=2,
        expected_target_count=1,
        expected_non_target_count=1,
        model_name="openrouter/deepseek/deepseek-v4-flash",
        reasoning_effort="none",
        temperature=0.0,
        batch_size=24,
        expected_call_count=1,
        max_output_tokens_per_call=6000,
        max_budget_usd=0.10,
        budget_reservation_usd=0.05,
        trace_id="fixture-trace",
    )
    return state_path, human_path, downloads, bundles, handoff, contract


def test_packet47a_compiles_crlf_offsets_without_search_and_writes_artifacts(
    tmp_path: Path,
) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    compilation = compile_packet47a(
        state_path=state_path,
        human_package_path=human_path,
        downloads_dir=downloads,
        bundles_root=bundles,
        contract=contract,
        handoff_loader=lambda _path: handoff,
    )

    target = compilation.targets[0]
    assert target.start_char == compilation.state.corpus.documents[0].content.index(
        "PARTICIPANT"
    )
    assert compilation.state.corpus.documents[0].content[
        target.start_char : target.end_char
    ] == "PARTICIPANT: Staff listened."
    assert compilation.preflight.provider_calls_made == 0
    assert compilation.preflight.human_package_parsed is False
    assert compilation.preflight.expected_call_count == 1

    output = tmp_path / "output"
    write_packet47a_artifacts(compilation, output_dir=output)
    preflight = json.loads((output / "preflight.json").read_text(encoding="utf-8"))
    assert preflight["provider_calls_made"] == 0
    assert _sha_bytes((output / "prompts/batch-001.txt").read_bytes()) == (
        preflight["prompt_records"][0]["prompt_sha256"]
    )
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert [item["filename"] for item in manifest["artifacts"]] == [
        "preflight.json",
        "prompts/batch-001.txt",
    ]
    for item in manifest["artifacts"]:
        assert _sha_bytes((output / item["filename"]).read_bytes()) == item["sha256"]
    assert verify_packet47a_artifacts(output) == compilation.preflight

    (output / "prompts/batch-001.txt").write_text("corrupt", encoding="utf-8")
    with pytest.raises(ValueError, match="packet47_artifact_digest_mismatch"):
        verify_packet47a_artifacts(output)


def test_packet47a_artifact_manifest_rejects_unsafe_or_duplicate_names(
    tmp_path: Path,
) -> None:
    output = tmp_path / "output"
    output.mkdir()
    manifest_path = output / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "packet": "plan333-packet4.7a",
                "artifacts": [
                    {"filename": "preflight.json", "sha256": "a" * 64},
                    {"filename": "../outside.txt", "sha256": "b" * 64},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="packet47_artifact_manifest_invalid"):
        verify_packet47a_artifacts(output)

    manifest_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "packet": "plan333-packet4.7a",
                "artifacts": [
                    {"filename": "preflight.json", "sha256": "a" * 64},
                    {"filename": "preflight.json", "sha256": "a" * 64},
                ],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="packet47_artifact_manifest_invalid"):
        verify_packet47a_artifacts(output)


def test_packet47a_rejects_source_corruption(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    (downloads / "A01.txt").write_text("corrupt", encoding="utf-8")

    with pytest.raises(ValueError, match="packet47_canonical_source_mismatch"):
        compile_packet47a(
            state_path=state_path,
            human_package_path=human_path,
            downloads_dir=downloads,
            bundles_root=bundles,
            contract=contract,
            handoff_loader=lambda _path: handoff,
        )


def test_packet47a_rejects_context_promoted_to_target(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    handoff.focus_view.focus_units[0].disposition = "target"

    with pytest.raises(ValueError, match="packet47_nonparticipant_target"):
        compile_packet47a(
            state_path=state_path,
            human_package_path=human_path,
            downloads_dir=downloads,
            bundles_root=bundles,
            contract=contract,
            handoff_loader=lambda _path: handoff,
        )


def test_packet47a_rejects_atom_coordinate_corruption(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    handoff.source_document.atoms[1].locator["start_char"] += 1

    with pytest.raises(ValueError, match="packet47_raw_atom_text_mismatch"):
        compile_packet47a(
            state_path=state_path,
            human_package_path=human_path,
            downloads_dir=downloads,
            bundles_root=bundles,
            contract=contract,
            handoff_loader=lambda _path: handoff,
        )


def test_packet47a_rejects_codebook_digest_drift(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    payload = json.loads(state_path.read_text(encoding="utf-8"))
    payload["codebook"]["codes"][0]["name"] = "Changed"
    state_path.write_text(json.dumps(payload), encoding="utf-8")
    drift_contract = contract.model_copy(
        update={"expected_state_sha256": _sha_bytes(state_path.read_bytes())}
    )

    with pytest.raises(ValueError, match="packet47_codebook_sha256_mismatch"):
        compile_packet47a(
            state_path=state_path,
            human_package_path=human_path,
            downloads_dir=downloads,
            bundles_root=bundles,
            contract=drift_contract,
            handoff_loader=lambda _path: handoff,
        )


def test_packet47a_rejects_bundle_policy_drift(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    handoff.manifest.bundle_digest = "b" * 64

    with pytest.raises(ValueError, match="packet47_bundle_digest_mismatch:A01"):
        compile_packet47a(
            state_path=state_path,
            human_package_path=human_path,
            downloads_dir=downloads,
            bundles_root=bundles,
            contract=contract,
            handoff_loader=lambda _path: handoff,
        )


def test_packet47_candidate_state_binds_only_primary_source(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    compilation = compile_packet47a(
        state_path=state_path,
        human_package_path=human_path,
        downloads_dir=downloads,
        bundles_root=bundles,
        contract=contract,
        handoff_loader=lambda _path: handoff,
    )
    candidate = build_packet47_candidate_state(
        compilation,
        [ThematicCoverageDecision(unit_id="focus-target", code_ids=["TRUST"])],
    )

    assert len(candidate.code_applications) == 1
    application = candidate.code_applications[0]
    assert application.quote_text == "PARTICIPANT: Staff listened."
    assert "INTERVIEWER" not in application.quote_text
    document = candidate.corpus.documents[0]
    assert document.content[application.start_char : application.end_char] == (
        application.quote_text
    )
    assert application.quote_hash == _sha_text(application.quote_text)
    assert candidate.code_relationships == []
    assert candidate.synthesis is None


@pytest.mark.asyncio
async def test_packet47_selector_forwards_zero_retries_and_does_not_recover(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[dict] = []

    async def fail_once(self, prompt, schema, **kwargs):
        calls.append(kwargs)
        raise RuntimeError("simulated provider failure")

    monkeypatch.setattr(
        "qc_clean.core.llm.llm_handler.LLMHandler.extract_structured",
        fail_once,
    )
    with pytest.raises(RuntimeError, match="simulated provider failure"):
        await zero_retry_packet47_application_selector(
            prompt="fixture",
            model_name="openrouter/deepseek/deepseek-v4-flash",
            trace_id="fixture-trace",
            max_budget=0.10,
            budget_reservation=0.05,
            reasoning_effort="none",
        )

    assert len(calls) == 1
    assert calls[0]["num_retries"] == 0
    assert calls[0]["require_native_json_schema"] is True


def test_packet47_candidate_state_requires_complete_decisions(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    compilation = compile_packet47a(
        state_path=state_path,
        human_package_path=human_path,
        downloads_dir=downloads,
        bundles_root=bundles,
        contract=contract,
        handoff_loader=lambda _path: handoff,
    )

    with pytest.raises(ValueError, match="packet47_decision_set_mismatch"):
        build_packet47_candidate_state(compilation, [])

    with pytest.raises(ValueError, match="packet47_unknown_decision_codes"):
        build_packet47_candidate_state(
            compilation,
            [ThematicCoverageDecision(unit_id="focus-target", code_ids=["UNKNOWN"])],
        )


def _readiness() -> Packet47RouteReadiness:
    return Packet47RouteReadiness(
        model_name="openrouter/deepseek/deepseek-v4-flash",
        credential_environment_valid=True,
        provider_key_read_succeeded=True,
        model_catalog_present=True,
        native_response_format_declared=True,
        max_completion_tokens_declared=True,
        context_length=1_048_576,
        available_credit_usd=1.0,
        packet_ceiling_usd=0.10,
        packet_ceiling_covered=True,
    )


def test_packet47_route_readiness_uses_authenticated_provider_state(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "fixture-secret")
    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "inspect_openrouter_key_environment_v1",
        lambda: SimpleNamespace(key_count=1, rotation_sources_absent=True),
    )
    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "observe_openrouter_key_limit_v1",
        lambda **_kwargs: object(),
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["Authorization"] == "Bearer fixture-secret"
        if request.url.path.endswith("/models"):
            return httpx.Response(
                200,
                json={
                    "data": [
                        {
                            "id": "deepseek/deepseek-v4-flash",
                            "context_length": 1_048_576,
                            "supported_parameters": ["response_format", "max_tokens"],
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={"data": {"total_credits": 2.0, "total_usage": 0.5}},
        )

    result = certify_packet47_route_readiness(
        transport=httpx.MockTransport(handler)
    )

    assert result.packet_ceiling_covered is True
    assert result.available_credit_usd == 1.5


def test_packet47_freezes_complete_model_output_before_scoring(tmp_path: Path) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    compilation = compile_packet47a(
        state_path=state_path,
        human_package_path=human_path,
        downloads_dir=downloads,
        bundles_root=bundles,
        contract=contract,
        handoff_loader=lambda _path: handoff,
    )
    preflight_path = tmp_path / "preflight.json"
    preflight_path.write_text(
        compilation.preflight.model_dump_json(),
        encoding="utf-8",
    )
    decision = ThematicCoverageDecision(
        unit_id="focus-target",
        code_ids=["TRUST"],
    )
    run = SimpleNamespace(
        decisions=(decision,),
        run_report={
            "executed_batch_count": 1,
            "resumed_decision_count": 0,
            "batch_prompt_hashes": {
                record.batch_id: record.prompt_sha256
                for record in compilation.preflight.prompt_records
            },
        },
    )
    output = tmp_path / "execution"

    frozen, candidate = freeze_packet47_model_output(
        compilation=compilation,
        run=run,
        route_readiness=_readiness(),
        preflight_path=preflight_path,
        output_dir=output,
    )

    assert frozen.decisions == (decision,)
    assert len(candidate.code_applications) == 1
    assert (output / "model_output.json").is_file()
    assert (output / "candidate_state.json").is_file()
    assert (output / "route_readiness.json").is_file()


def _write_ledger(path: Path, *, retry_count: int = 0) -> None:
    connection = sqlite3.connect(path)
    connection.execute(
        """
        CREATE TABLE llm_calls (
            id INTEGER, timestamp TEXT, model TEXT, task TEXT,
            logical_call_id TEXT, prompt_tokens INTEGER,
            completion_tokens INTEGER, total_tokens INTEGER,
            reasoning_tokens INTEGER, cost REAL, marginal_cost REAL,
            latency_s REAL, retry_count INTEGER, cache_hit INTEGER,
            error TEXT, schema_hash TEXT, response_format_type TEXT,
            finish_reason TEXT, call_fingerprint TEXT,
            validation_errors TEXT, trace_id TEXT
        )
        """
    )
    for index in range(2):
        connection.execute(
            """
            INSERT INTO llm_calls VALUES (
                ?, 'now', 'openrouter/deepseek/deepseek-v4-flash',
                'qualitative_coding.thematic_coding.coverage_application',
                ?, 100, 10, 110, 0, 0.01, 0.01, 1.0, ?, 0, NULL,
                'schema', 'json_schema', 'stop', ?, NULL,
                'qualitative_coding/open-science-packet4-7-v1'
            )
            """,
            (index + 1, f"call-{index}", retry_count, f"fingerprint-{index}"),
        )
    connection.commit()
    connection.close()


def test_packet47_ledger_requires_two_zero_retry_attempts(tmp_path: Path) -> None:
    database = tmp_path / "observability.db"
    _write_ledger(database)

    result = read_packet47_execution_ledger(observability_db=database)

    assert result.physical_attempt_count == 2
    assert result.successful_call_count == 2
    assert result.retry_count == 0
    assert result.cost_usd == pytest.approx(0.02)

    retry_database = tmp_path / "retry.db"
    _write_ledger(retry_database, retry_count=1)
    with pytest.raises(ValueError, match="packet47_trace_contains_retry"):
        read_packet47_execution_ledger(observability_db=retry_database)


def _empty_comparison() -> ExactRegionComparison:
    return ExactRegionComparison.model_validate(
        {
            "application_counts": {
                "human_total": 0,
                "human_overlapping_any_system": 0,
                "human_exact_boundary_any_system": 0,
                "system_total": 0,
                "system_overlapping_any_human": 0,
                "system_exact_boundary_any_human": 0,
                "system_unanchored_or_invalid": 0,
            },
            "character_union": {
                "human_chars": 0,
                "system_chars": 0,
                "intersection_chars": 0,
                "union_chars": 0,
                "recall": 1.0,
                "precision": 1.0,
                "iou": 1.0,
            },
            "document_rows": [],
            "human_category_rows": [],
            "step_down": {
                "human_exact": [],
                "human_partial": [],
                "human_unmatched": [],
                "system_exact": [],
                "system_partial": [],
                "system_unmatched": [],
                "system_invalid": [],
            },
        }
    )


def test_packet47_thresholds_include_exact_boundaries_and_fail_independently() -> None:
    exact_boundary = _empty_comparison().model_copy(deep=True)
    exact_boundary.character_union.recall = 0.92
    exact_boundary.character_union.precision = 0.82
    exact_boundary.character_union.iou = 0.80

    passed = evaluate_packet47_thresholds(
        exact_boundary,
        system_only_chars=8000,
    )
    assert passed.all_passed is True

    below_recall = exact_boundary.model_copy(deep=True)
    below_recall.character_union.recall = 0.919999
    failed = evaluate_packet47_thresholds(
        below_recall,
        system_only_chars=8000,
    )
    assert failed.model_dump() == {
        "recall_at_least_0_92": False,
        "precision_at_least_0_82": True,
        "iou_at_least_0_80": True,
        "system_only_chars_at_most_8000": True,
    }
    assert failed.all_passed is False


def test_packet47_verifier_and_signoff_bind_cross_file_state(
    tmp_path: Path,
) -> None:
    state_path, human_path, downloads, bundles, handoff, contract = _fixture(tmp_path)
    compilation = compile_packet47a(
        state_path=state_path,
        human_package_path=human_path,
        downloads_dir=downloads,
        bundles_root=bundles,
        contract=contract,
        handoff_loader=lambda _path: handoff,
    )
    output = tmp_path / "execution"
    output.mkdir()
    readiness = _readiness()
    candidate = ProjectState(id="fixture-project")
    candidate_sha = _write_model(output / "candidate_state.json", candidate)
    preflight_sha = _sha_bytes(
        (
            json.dumps(
                compilation.preflight.model_dump(mode="json"),
                ensure_ascii=False,
                indent=2,
                sort_keys=True,
            )
            + "\n"
        ).encode("utf-8")
    )
    model_output = Packet47FrozenModelOutput(
        trace_id=contract.trace_id,
        preflight_sha256=preflight_sha,
        decisions=(
            ThematicCoverageDecision(unit_id="focus-target", code_ids=[]),
        ),
        run_report={},
    )
    model_output_sha = _write_model(output / "model_output.json", model_output)
    _write_model(output / "route_readiness.json", readiness)
    call = Packet47CallReceipt(
        row_id=1,
        timestamp="2026-07-25T12:00:00+00:00",
        model=contract.model_name,
        task="qualitative_coding.thematic_coding.coverage_application",
        logical_call_id="fixture-call",
        prompt_tokens=10,
        completion_tokens=5,
        total_tokens=15,
        reasoning_tokens=0,
        cost_usd=0.001,
        latency_seconds=1.0,
        cache_hit=False,
        schema_hash="schema",
        response_format_type="json_schema",
        finish_reason="stop",
        call_fingerprint="fingerprint",
    )
    comparison = _empty_comparison()
    result = Packet47ExecutionResult(
        preflight=compilation.preflight,
        route_readiness=readiness,
        frozen_model_output_sha256=model_output_sha,
        candidate_state_sha256=candidate_sha,
        candidate_application_count=0,
        coded_target_count=0,
        no_code_target_count=1,
        ledger=Packet47ExecutionLedger(
            trace_id=contract.trace_id,
            physical_attempt_count=1,
            successful_call_count=1,
            failed_attempt_count=0,
            retry_count=0,
            prompt_tokens=10,
            completion_tokens=5,
            total_tokens=15,
            reasoning_tokens=0,
            cost_usd=0.001,
            latency_seconds=1.0,
            calls=(call,),
        ),
        baseline=comparison,
        candidate=comparison,
        baseline_system_only_chars=0,
        candidate_system_only_chars=0,
        system_only_chars_delta=0,
        threshold_readout=Packet47ThresholdReadout(
            recall_at_least_0_92=True,
            precision_at_least_0_82=True,
            iou_at_least_0_80=True,
            system_only_chars_at_most_8000=True,
        ),
        packet45_unmatched_probes=(),
        plan303_unmatched_probes=(),
        proposed_decision="nominate_integration",
    )
    result_sha = _write_model(output / "result.json", result)
    manifest = Packet47ExecutionManifest(
        artifacts=tuple(
            Packet47ExecutionArtifact(
                filename=name,
                sha256=_sha_bytes((output / name).read_bytes()),
            )
            for name in (
                "route_readiness.json",
                "model_output.json",
                "candidate_state.json",
                "result.json",
            )
        )
    )
    _write_model(output / "execution_manifest.json", manifest)
    receipt = Packet47SignoffReceipt(
        verdict="SIGNED-OFF",
        reviewer_id="independent-fixture-reviewer",
        review_date="2026-07-25",
        result_sha256=result_sha,
        candidate_state_sha256=candidate_sha,
        frozen_model_output_sha256=model_output_sha,
        trace_id=contract.trace_id,
        observability_row_ids=(1,),
        verification=("fixture execution verification",),
    )
    receipt_path = tmp_path / "signoff.json"
    _write_model(receipt_path, receipt)

    assert verify_packet47_execution_artifacts(output) == result
    assert verify_packet47_signoff_receipt(output, receipt_path) == receipt

    route_payload = json.loads((output / "route_readiness.json").read_text())
    route_payload["available_credit_usd"] = 0.5
    _write_json(output / "route_readiness.json", route_payload)
    manifest_payload = json.loads((output / "execution_manifest.json").read_text())
    manifest_payload["artifacts"][0]["sha256"] = _sha_bytes(
        (output / "route_readiness.json").read_bytes()
    )
    _write_json(output / "execution_manifest.json", manifest_payload)
    with pytest.raises(ValueError, match="packet47_result_route_readiness_mismatch"):
        verify_packet47_execution_artifacts(output)
