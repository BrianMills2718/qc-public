from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from qc_clean.core.open_science_demo import (
    DEMO_PROJECT_ID,
    OpenScienceDemoManifest,
    OpenScienceIntegratedWalkthroughRead,
    OpenScienceDemoRunRecord,
    OpenScienceDemoRunRequest,
    install_recovered_participant_focus_recomparison,
    install_signed_off_participant_focus_demo,
    open_science_demo_comparison,
    open_science_demo_evidence,
    open_science_integrated_walkthrough,
    open_science_demo_status,
)
from qc_clean.core.open_science_interview_comparator import (
    HumanAdjudication,
    HumanAnalysisCounts,
    HumanAnalysisPackage,
    HumanApplication,
    HumanCode,
)
from qc_clean.core.persistence.project_store import ProjectStore
from qc_clean.plugins.api.api_server import QCAPIServer
from qc_clean.schemas.domain import (
    Code,
    CodeApplication,
    Codebook,
    Corpus,
    Document,
    PipelineStatus,
    ProjectState,
)
from scripts.build_reviewer_demo import _demo_state
from scripts.prepare_open_science_demo import install_integrated_reviewer_demo


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _json_sha(value: object) -> str:
    payload = json.dumps(
        value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return _sha(payload)


def _prepared_fixture(
    root: Path,
    *,
    status: PipelineStatus = PipelineStatus.COMPLETED,
) -> tuple[ProjectStore, Path]:
    projects = root / "projects"
    comparison = root / "comparison"
    comparison.mkdir(parents=True)
    store = ProjectStore(projects)
    quote = "alpha"
    state = ProjectState(
        id=DEMO_PROJECT_ID,
        name="Open Science fixture",
        pipeline_status=status,
        corpus=Corpus(
            documents=[Document(id="doc-a", name="A14", content="alpha beta")]
        ),
        codebook=Codebook(
            codes=[Code(id="system-code", name="System theme")]
            if status == PipelineStatus.COMPLETED
            else []
        ),
        code_applications=[
            CodeApplication(
                id="system-app",
                code_id="system-code",
                doc_id="doc-a",
                quote_text=quote,
                quote_hash=_sha(quote),
                start_char=0,
                end_char=5,
            )
        ]
        if status == PipelineStatus.COMPLETED
        else [],
    )
    store.save(state)
    human = HumanAnalysisPackage(
        schema_version=1,
        package_type="qualitative_coding.open_science_human_analysis",
        dataset_name="fixture",
        split="public_comparator",
        project_id=DEMO_PROJECT_ID,
        project_state_sha256="1" * 64,
        corpus_sha256="2" * 64,
        normalization="fixture",
        adjudication=HumanAdjudication(
            coder_count=1,
            coder="study author",
            protocol="fixture",
            human_human_agreement="not_available",
            associated_article_doi="fixture",
        ),
        human_codes=[HumanCode(id="human-code", name="Human theme")],
        applications=[
            HumanApplication(
                id="human-app",
                source_row_number=2,
                code_id="human-code",
                doc_id="doc-a",
                start_char=0,
                end_char=5,
                quote_text=quote,
                quote_sha256=_sha(quote),
                imported_start_pos=0,
                imported_end_pos=5,
            )
        ],
        exclusions=[],
        counts=HumanAnalysisCounts(
            document_count=1,
            input_annotation_count=1,
            human_category_count=1,
            accepted_application_count=1,
            exclusion_count=0,
        ),
        caveats=["fixture"],
    )
    human.corpus_sha256 = _json_sha(state.corpus.model_dump(mode="json"))
    human_path = comparison / "human_analysis.json"
    human_path.write_text(human.model_dump_json(indent=2), encoding="utf-8")
    manifest = OpenScienceDemoManifest(
        transcript_ids=["A14"],
        selection_rule="fixture",
        segment_count=1,
        human_application_count=1,
        human_category_count=1,
        source_state_sha256="1" * 64,
        corpus_sha256=_json_sha(state.corpus.model_dump(mode="json")),
        human_package_sha256=_json_sha(human.model_dump(mode="json")),
        claim_boundary=["single coder"],
    )
    (comparison / "manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    if status == PipelineStatus.COMPLETED:
        (comparison / "run_request.json").write_text(
            OpenScienceDemoRunRequest().model_dump_json(indent=2),
            encoding="utf-8",
        )
    return store, comparison


def test_signed_off_participant_focus_installs_on_existing_demo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, comparison_dir = _prepared_fixture(tmp_path)
    candidate = store.load(DEMO_PROJECT_ID)
    execution_dir = tmp_path / "execution"
    execution_dir.mkdir()
    candidate_path = execution_dir / "candidate_state.json"
    candidate_path.write_text(candidate.model_dump_json(indent=2), encoding="utf-8")
    result_path = execution_dir / "result.json"
    result_path.write_text('{"fixture":true}\n', encoding="utf-8")
    receipt_path = execution_dir / "signoff.json"
    receipt_path.write_text('{"fixture":"signoff"}\n', encoding="utf-8")
    human_sha = hashlib.sha256(
        (comparison_dir / "human_analysis.json").read_bytes()
    ).hexdigest()
    result = SimpleNamespace(
        proposed_decision="nominate_integration",
        candidate_state_sha256=hashlib.sha256(candidate_path.read_bytes()).hexdigest(),
        preflight=SimpleNamespace(
            human_package_sha256=human_sha,
            model_name="openrouter/deepseek/deepseek-v4-flash",
            reasoning_effort="none",
            max_budget_usd=0.10,
            budget_reservation_usd=0.05,
            trace_id="packet47-fixture-trace",
        ),
        ledger=SimpleNamespace(
            calls=(SimpleNamespace(timestamp="2026-07-25T12:00:00+00:00"),)
        ),
        model_dump=lambda mode: {"fixture": True},
    )
    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "verify_packet47_execution_artifacts",
        lambda _path: result,
    )
    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "verify_packet47_signoff_receipt",
        lambda _execution, _receipt, **_kwargs: SimpleNamespace(
            verdict="SIGNED-OFF"
        ),
    )

    installed = install_signed_off_participant_focus_demo(
        execution_dir,
        signoff_receipt=receipt_path,
        store=store,
        demo_dir=comparison_dir,
    )

    assert installed.id == DEMO_PROJECT_ID
    assert installed.current_phase == "participant_focus_application"
    assert (
        installed.config.extra["open_science_analysis_condition"]
        == "participant_focus_packet47"
    )
    assert installed.config.extra["open_science_packet47_signoff"] == "SIGNED-OFF"
    assert installed.config.extra["open_science_packet47_signoff_sha256"] == (
        hashlib.sha256(receipt_path.read_bytes()).hexdigest()
    )
    status = open_science_demo_status(store=store, demo_dir=comparison_dir)
    assert status.analysis_condition == "participant_focus_packet47"
    comparison = open_science_demo_comparison(
        store=store, demo_dir=comparison_dir
    )
    assert comparison.analysis_condition == "participant_focus_packet47"


def test_recovery_recomparison_binds_new_public_human_package(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, comparison_dir = _prepared_fixture(tmp_path)
    installed_state = store.load(DEMO_PROJECT_ID)
    manifest = OpenScienceDemoManifest.model_validate_json(
        (comparison_dir / "manifest.json").read_bytes()
    )
    human = HumanAnalysisPackage.model_validate_json(
        (comparison_dir / "human_analysis.json").read_bytes()
    )
    human.corpus_sha256 = manifest.corpus_sha256
    human_path = comparison_dir / "human_analysis.json"
    human_path.write_text(human.model_dump_json(indent=2), encoding="utf-8")
    manifest.human_package_sha256 = _json_sha(human.model_dump(mode="json"))
    (comparison_dir / "manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    recovery_dir = tmp_path / "recovery"
    recovery_dir.mkdir()
    result_path = recovery_dir / "original_result.json"
    result_path.write_text('{"fixture": true}\n', encoding="utf-8")
    installed_state.config.extra.update(
        {
            "open_science_analysis_condition": "participant_focus_packet47",
            "open_science_packet47_result_sha256": hashlib.sha256(
                result_path.read_bytes()
            ).hexdigest(),
        }
    )
    (recovery_dir / "installed_state.json").write_text(
        installed_state.model_dump_json(indent=2), encoding="utf-8"
    )
    (recovery_dir / "recovery_manifest.json").write_text(
        '{"fixture": "manifest"}\n', encoding="utf-8"
    )

    class FakeExecutionResult:
        @staticmethod
        def model_validate_json(_: bytes) -> SimpleNamespace:
            return SimpleNamespace(
                preflight=SimpleNamespace(
                    human_package_sha256="f" * 64,
                    model_name="openrouter/deepseek/deepseek-v4-flash",
                    reasoning_effort="none",
                    max_budget_usd=0.1,
                    budget_reservation_usd=0.05,
                    trace_id="packet47-recovery-fixture",
                ),
                ledger=SimpleNamespace(
                    calls=(SimpleNamespace(timestamp="2026-07-25T12:00:00+00:00"),)
                ),
            )

    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "verify_packet47_recovery_evidence",
        lambda _path, **_kwargs: SimpleNamespace(
            installed_application_count=1,
            analysis_condition="participant_focus_packet47",
        ),
    )
    monkeypatch.setattr(
        "qc_clean.core.open_science_participant_focus_execution."
        "Packet47ExecutionResult",
        FakeExecutionResult,
    )

    # mock-ok: recovery receipt verification has a dedicated real-evidence check.
    human.corpus_sha256 = "0" * 64
    human_path.write_text(human.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="packet47_recovery_human_corpus_mismatch"):
        install_recovered_participant_focus_recomparison(
            recovery_dir,
            store=store,
            demo_dir=comparison_dir,
        )
    assert "open_science_analysis_condition" not in store.load(
        DEMO_PROJECT_ID
    ).config.extra

    human.corpus_sha256 = manifest.corpus_sha256
    human_path.write_text(human.model_dump_json(indent=2), encoding="utf-8")
    manifest.human_package_sha256 = _json_sha(human.model_dump(mode="json"))
    (comparison_dir / "manifest.json").write_text(
        manifest.model_dump_json(indent=2), encoding="utf-8"
    )
    installed = install_recovered_participant_focus_recomparison(
        recovery_dir,
        store=store,
        demo_dir=comparison_dir,
    )

    assert installed.config.extra["open_science_analysis_condition"] == (
        "participant_focus_packet47_recovery_recomparison"
    )
    recomparison = json.loads(
        (comparison_dir / "recovery_recomparison.json").read_text(encoding="utf-8")
    )
    assert recomparison["original_human_package_sha256"] == "f" * 64
    assert recomparison["recomparison_human_package_sha256"] == hashlib.sha256(
        (comparison_dir / "human_analysis.json").read_bytes()
    ).hexdigest()
    status = open_science_demo_status(store=store, demo_dir=comparison_dir)
    assert status.analysis_condition == "participant_focus_packet47_recovery_recomparison"

    human.human_codes[0].name = "Tampered category"
    human_path.write_text(human.model_dump_json(indent=2), encoding="utf-8")
    with pytest.raises(ValueError, match="open_science_demo_human_package_digest_mismatch"):
        open_science_demo_comparison(store=store, demo_dir=comparison_dir)
    with pytest.raises(ValueError, match="open_science_demo_human_package_digest_mismatch"):
        open_science_demo_evidence(
            "human", "human-app", store=store, demo_dir=comparison_dir
        )
    status = open_science_demo_status(store=store, demo_dir=comparison_dir)
    assert status.status == "failed"
    assert status.error is not None
    assert "open_science_demo_human_package_digest_mismatch" in status.error


def test_status_fails_closed_when_unprepared(tmp_path: Path) -> None:
    status = open_science_demo_status(
        store=ProjectStore(tmp_path / "projects"),
        demo_dir=tmp_path / "comparison",
    )
    assert status.status == "not_prepared"
    assert status.manifest is None


def test_completed_comparison_and_both_evidence_sides(tmp_path: Path) -> None:
    store, comparison_dir = _prepared_fixture(tmp_path)

    comparison = open_science_demo_comparison(
        store=store, demo_dir=comparison_dir
    )
    assert comparison.comparison.character_union.iou == 1.0
    assert comparison.comparison.step_down.human_exact == ["human-app"]
    assert comparison.comparison.step_down.system_exact == ["system-app"]

    human = open_science_demo_evidence(
        "human", "human-app", store=store, demo_dir=comparison_dir
    )
    system = open_science_demo_evidence(
        "system", "system-app", store=store, demo_dir=comparison_dir
    )
    assert human.quote_text == system.quote_text == "alpha"
    assert human.code_name == "Human theme"
    assert system.code_name == "System theme"

    state = store.load(DEMO_PROJECT_ID)
    state.corpus.documents[0].content = "corrupt beta"
    store.save(state)
    with pytest.raises(ValueError, match="open_science_demo_corpus_digest_mismatch"):
        open_science_demo_evidence(
            "human", "human-app", store=store, demo_dir=comparison_dir
        )


def test_integrated_walkthrough_derives_real_and_fixture_availability(
    tmp_path: Path,
) -> None:
    store, comparison_dir = _prepared_fixture(tmp_path)

    without_fixture = open_science_integrated_walkthrough(
        store=store,
        demo_dir=comparison_dir,
    )
    by_id = {step.step_id: step for step in without_fixture.steps}
    assert by_id["real_analysis"].availability == "available"
    assert by_id["real_analysis"].route.endswith("?view=matrix")
    assert by_id["advanced_workspace"].availability == "unavailable"
    assert by_id["advanced_workspace"].route is None
    assert by_id["sourced_writeup"].availability == "unavailable"
    assert by_id["missing_evidence_check"].data_basis == "failure_boundary"

    corrupt = store.load(DEMO_PROJECT_ID)
    corrupt.code_applications[0].quote_hash = "0" * 64
    store.save(corrupt)
    corrupt_walkthrough = open_science_integrated_walkthrough(
        store=store,
        demo_dir=comparison_dir,
    )
    corrupt_by_id = {step.step_id: step for step in corrupt_walkthrough.steps}
    assert corrupt_by_id["real_analysis"].availability == "unavailable"

    store.save(_demo_state())
    with_fixture = open_science_integrated_walkthrough(
        store=store,
        demo_dir=comparison_dir,
    )
    by_id = {step.step_id: step for step in with_fixture.steps}
    assert by_id["advanced_workspace"].availability == "available"
    assert by_id["advanced_workspace"].route == "/graph/reviewer-demo?view=walkthrough"
    assert by_id["sourced_writeup"].availability == "available"
    assert by_id["sourced_writeup"].route == "/graph/reviewer-demo?view=writeup"
    assert [step.order for step in with_fixture.steps] == list(range(1, 9))


def test_integrated_walkthrough_disables_real_steps_before_completion(
    tmp_path: Path,
) -> None:
    store, comparison_dir = _prepared_fixture(
        tmp_path,
        status=PipelineStatus.PENDING,
    )

    walkthrough = open_science_integrated_walkthrough(
        store=store,
        demo_dir=comparison_dir,
    )
    by_id = {step.step_id: step for step in walkthrough.steps}

    assert walkthrough.demo_status == "ready"
    assert by_id["run_or_load"].availability == "available"
    assert by_id["compare_regions"].availability == "unavailable"
    assert by_id["real_analysis"].availability == "unavailable"
    assert by_id["missing_evidence_check"].availability == "unavailable"
    invalid = walkthrough.model_dump(mode="json")
    invalid["steps"][2]["route"] = "/must-not-exist"
    with pytest.raises(ValueError):
        OpenScienceIntegratedWalkthroughRead.model_validate(invalid)


def test_open_science_preparation_installs_integrated_reviewer_fixture(
    tmp_path: Path,
) -> None:
    projects_dir = tmp_path / "projects"

    state = install_integrated_reviewer_demo(tmp_path, projects_dir)

    installed = ProjectStore(projects_dir).load("reviewer-demo")
    assert state.id == installed.id == "reviewer-demo"
    assert installed.synthesis is not None
    assert len(installed.synthesis.propositions) == 7
    assert installed.analysis_subject_configuration is not None


def test_comparison_locked_before_completed_run(tmp_path: Path) -> None:
    store, comparison_dir = _prepared_fixture(
        tmp_path, status=PipelineStatus.PENDING
    )
    with pytest.raises(RuntimeError, match="has not been run"):
        open_science_demo_comparison(store=store, demo_dir=comparison_dir)


def test_status_attributes_usage_only_to_the_persisted_run_trace(
    tmp_path: Path, monkeypatch
) -> None:
    store, comparison_dir = _prepared_fixture(tmp_path)
    trace_id = f"qualitative_coding/demo/{DEMO_PROJECT_ID}/current"
    (comparison_dir / "run_request.json").unlink()
    (comparison_dir / "run_record.json").write_text(
        OpenScienceDemoRunRecord(
            request=OpenScienceDemoRunRequest(),
            trace_id=trace_id,
            started_at=datetime.now(UTC),
        ).model_dump_json(indent=2),
        encoding="utf-8",
    )
    database = tmp_path / "observability.db"
    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            CREATE TABLE llm_calls (
                trace_id TEXT,
                prompt_tokens INTEGER,
                completion_tokens INTEGER,
                reasoning_tokens INTEGER,
                cost REAL,
                error TEXT,
                retry_count INTEGER
            )
            """
        )
        connection.executemany(
            "INSERT INTO llm_calls VALUES (?, ?, ?, ?, ?, ?, ?)",
            [
                (trace_id, 10, 3, 0, 0.01, None, 0),
                (
                    f"qualitative_coding/demo/{DEMO_PROJECT_ID}/previous",
                    999,
                    999,
                    0,
                    9.99,
                    None,
                    0,
                ),
            ],
        )
    monkeypatch.setenv("LLM_OBSERVABILITY_DB", str(database))

    status = open_science_demo_status(store=store, demo_dir=comparison_dir)

    assert status.observed_usage is not None
    assert status.observed_usage.trace_id == trace_id
    assert status.observed_usage.call_count == 1
    assert status.observed_usage.prompt_tokens == 10
    assert status.observed_usage.total_cost_usd == 0.01


def test_demo_api_exposes_setup_status_and_completed_comparison(
    tmp_path: Path, monkeypatch
) -> None:
    _prepared_fixture(tmp_path)
    monkeypatch.setenv("QC_PROJECTS_DIR", str(tmp_path / "projects"))
    monkeypatch.setenv("QC_OPEN_SCIENCE_DEMO_DIR", str(tmp_path / "comparison"))
    server = QCAPIServer(config={"background_processing_enabled": True})
    server._app = FastAPI()
    server._register_default_endpoints()
    client = TestClient(server._app)

    page = client.get("/demo/open-science")
    assert page.status_code == 200
    assert "Run first. Compare only after the model is done." in page.text
    assert "Run 47 segments" in page.text
    assert "Integrated research walkthrough" in page.text
    assert "Synthetic workflow fixture" in page.text

    status = client.get("/demo/open-science/status")
    assert status.status_code == 200
    assert status.json()["status"] == "completed"

    walkthrough = client.get("/demo/open-science/walkthrough")
    assert walkthrough.status_code == 200
    assert walkthrough.json()["steps"][3]["step_id"] == "real_analysis"
    assert walkthrough.json()["steps"][3]["availability"] == "available"

    result = client.get("/demo/open-science/comparison")
    assert result.status_code == 200
    assert result.json()["comparison"]["character_union"]["iou"] == 1.0

    evidence = client.get("/demo/open-science/evidence/human/human-app")
    assert evidence.status_code == 200
    assert evidence.json()["quote_text"] == "alpha"


def test_manifest_json_is_strict() -> None:
    payload = {
        "transcript_ids": ["A14"],
        "selection_rule": "fixture",
        "segment_count": 1,
        "human_application_count": 1,
        "human_category_count": 1,
        "source_state_sha256": "1" * 64,
        "corpus_sha256": "2" * 64,
        "human_package_sha256": "3" * 64,
        "claim_boundary": ["single coder"],
        "unexpected": True,
    }
    with pytest.raises(ValueError, match="unexpected"):
        OpenScienceDemoManifest.model_validate(json.loads(json.dumps(payload)))
