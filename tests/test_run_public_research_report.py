from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path
import shutil
from types import SimpleNamespace

import pytest

from qc_clean.core.public_demo import load_public_research_report
from qc_clean.core.research_report import ResearchReportPackage
from qc_clean.core.public_demo import (
    load_public_case_profiles,
    load_public_evidence_audit,
    load_public_example,
)
from qc_clean.core.research_report import (
    ReportSemanticAudit,
    alias_report_proposal_references,
    compile_report_candidate_catalog,
)
from scripts import run_public_research_report as runner


def test_runner_generates_then_semantically_verifies_before_installing_output(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    fixture = ResearchReportPackage.model_validate_json(
        (
            Path(__file__).resolve().parent
            / "fixtures/research_report/open_science_rq1_partial.json"
        ).read_bytes()
    )
    calls = []

    manifest, state = load_public_example(package)
    audit = load_public_evidence_audit(package, state)
    profiles = load_public_case_profiles(package, state)
    catalog = compile_report_candidate_catalog(
        state,
        audit,
        profiles,
        rq_index=1,
        source_state_sha256=manifest.state_sha256,
    )

    async def fake_call(model, messages, **kwargs):
        calls.append((model, messages, kwargs))
        if kwargs["response_model"] is ReportSemanticAudit:
            return ReportSemanticAudit(is_valid=True, defects=[]), SimpleNamespace(
                logical_call_id="fixture-audit",
                cost=0.001,
                usage={"prompt_tokens": 30, "completion_tokens": 5},
            )
        parsed = kwargs["response_model"].model_validate(
            alias_report_proposal_references(fixture.sections[0], catalog)
        )
        return parsed, SimpleNamespace(
            logical_call_id="fixture-call",
            cost=0.0123,
            usage={"prompt_tokens": 100, "completion_tokens": 50},
        )

    monkeypatch.setattr(runner, "acall_llm_structured", fake_call)
    receipt_path = tmp_path / "receipt.json"
    receipt = asyncio.run(
        runner.run(
            argparse.Namespace(
                package=package,
                rq_index=1,
                model=runner.DEFAULT_MODEL,
                reasoning_effort="none",
                trace_id="qualitative_coding/test/research-report",
                max_budget=0.5,
                max_tokens=5_000,
                receipt=receipt_path,
                replace=True,
            )
        )
    )

    assert len(calls) == 2
    assert calls[0][2]["num_retries"] == 0
    assert calls[0][2]["task"] == "qualitative_coding.research_report"
    assert calls[0][2]["trace_id"] == (
        "qualitative_coding/test/research-report/rq1/generate"
    )
    assert calls[1][2]["trace_id"] == (
        "qualitative_coding/test/research-report/rq1/verify"
    )
    assert calls[0][2]["structured_output_policy"].mode == (
        "require_native_json_schema"
    )
    assert load_public_research_report(package).included_rq_indexes == [1]
    recorded = json.loads(receipt_path.read_text(encoding="utf-8"))
    assert recorded["calls"][0]["logical_call_id"] == "fixture-call"
    assert receipt["calls"][0]["catalog_counts"] == {
        "audited_claims": 42,
        "case_assertions": 199,
        "negative_cases": 5,
        "relationships": 8,
    }


def test_runner_routes_codex_subscription_with_matching_reasoning_and_isolation(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    fixture = ResearchReportPackage.model_validate_json(
        (
            Path(__file__).resolve().parent
            / "fixtures/research_report/open_science_rq1_partial.json"
        ).read_bytes()
    )
    manifest, state = load_public_example(package)
    audit = load_public_evidence_audit(package, state)
    profiles = load_public_case_profiles(package, state)
    catalog = compile_report_candidate_catalog(
        state,
        audit,
        profiles,
        rq_index=1,
        source_state_sha256=manifest.state_sha256,
    )
    captured = {}

    async def fake_call(model, messages, **kwargs):
        captured.update({"model": model, "messages": messages, **kwargs})
        working_directory = Path(kwargs["working_directory"])
        assert working_directory.is_dir()
        assert list(working_directory.iterdir()) == []
        if kwargs["response_model"] is ReportSemanticAudit:
            parsed = ReportSemanticAudit(is_valid=True, defects=[])
        else:
            parsed = kwargs["response_model"].model_validate(
                alias_report_proposal_references(fixture.sections[0], catalog)
            )
        return parsed, SimpleNamespace(
            logical_call_id="codex-fixture-call",
            cost=0.0,
            usage={},
        )

    monkeypatch.setattr(runner, "acall_llm_structured", fake_call)
    asyncio.run(
        runner.run(
            argparse.Namespace(
                package=package,
                rq_index=1,
                model="codex/gpt-5.6-sol",
                reasoning_effort="medium",
                trace_id="qualitative_coding/test/codex-report",
                max_budget=0.25,
                max_tokens=2_200,
                receipt=tmp_path / "codex-receipt.json",
                replace=True,
            )
        )
    )

    assert captured["model"] == "codex/gpt-5.6-sol"
    assert captured["reasoning_effort"] == "medium"
    assert captured["model_reasoning_effort"] == "medium"
    assert captured["codex_transport"] == "cli"
    assert captured["sandbox_mode"] == "read-only"
    assert captured["approval_policy"] == "never"
    assert captured["network_access_enabled"] is False
    assert captured["web_search_enabled"] is False
    assert captured["skip_git_repo_check"] is True
    assert "structured_output_policy" not in captured
    assert not Path(captured["working_directory"]).exists()


def test_runner_builds_complete_report_atomically_across_every_rq(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    fixture = ResearchReportPackage.model_validate_json(
        (
            Path(__file__).resolve().parent
            / "fixtures/research_report/open_science_rq1_partial.json"
        ).read_bytes()
    )
    calls = []
    generated_rqs = 0

    manifest, state = load_public_example(package)
    audit = load_public_evidence_audit(package, state)
    profiles = load_public_case_profiles(package, state)

    async def fake_call(model, messages, **kwargs):
        nonlocal generated_rqs
        calls.append(kwargs)
        if kwargs["response_model"] is ReportSemanticAudit:
            return ReportSemanticAudit(is_valid=True, defects=[]), SimpleNamespace(
                logical_call_id=f"fixture-audit-{generated_rqs}",
                cost=0.0,
                usage={"prompt_tokens": 30, "completion_tokens": 5},
            )
        generated_rqs += 1
        rq_index = generated_rqs
        canonical = fixture.sections[0].model_copy(
            deep=True,
            update={"rq_index": rq_index},
        )
        if rq_index == 3:
            canonical.blocks.append(
                canonical.blocks[0].model_copy(
                    update={
                        "role": "conclusion",
                        "heading": "What the analysis shows",
                        "text": "The evidence supports a bounded cross-case conclusion.",
                        "references": [
                            canonical.answer.references[0],
                            canonical.blocks[1].references[0],
                        ],
                    }
                )
            )
        catalog = compile_report_candidate_catalog(
            state,
            audit,
            profiles,
            rq_index=rq_index,
            source_state_sha256=manifest.state_sha256,
        )
        proposal = alias_report_proposal_references(canonical, catalog)
        parsed = kwargs["response_model"].model_validate(proposal)
        return parsed, SimpleNamespace(
            logical_call_id=f"fixture-call-{rq_index}",
            cost=0.01 * rq_index,
            usage={"prompt_tokens": 100 * rq_index, "completion_tokens": 50},
        )

    monkeypatch.setattr(runner, "acall_llm_structured", fake_call)
    receipt = asyncio.run(
        runner.run(
            argparse.Namespace(
                package=package,
                rq_index=[1, 2, 3],
                model="openrouter/openai/gpt-5.6-terra",
                reasoning_effort="medium",
                trace_id="qualitative_coding/test/complete-report",
                max_budget=0.5,
                max_tokens=5_000,
                receipt=tmp_path / "complete-receipt.json",
                replace=True,
            )
        )
    )

    report = load_public_research_report(package)
    assert report.coverage == "complete"
    assert report.included_rq_indexes == [1, 2, 3]
    assert [section.rq_index for section in report.sections] == [1, 2, 3]
    assert report.sections[-1].blocks[-1].role == "conclusion"
    assert [call["trace_id"] for call in receipt["calls"]] == [
        "qualitative_coding/test/complete-report/rq1/generate",
        "qualitative_coding/test/complete-report/rq1/verify",
        "qualitative_coding/test/complete-report/rq2/generate",
        "qualitative_coding/test/complete-report/rq2/verify",
        "qualitative_coding/test/complete-report/rq3/generate",
        "qualitative_coding/test/complete-report/rq3/verify",
    ]
    assert receipt["observed_cost_usd"] == 0.06


def test_runner_allows_two_bounded_corrections_then_requires_a_clean_audit(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    fixture = ResearchReportPackage.model_validate_json(
        (
            Path(__file__).resolve().parent
            / "fixtures/research_report/open_science_rq1_partial.json"
        ).read_bytes()
    )
    manifest, state = load_public_example(package)
    audit = load_public_evidence_audit(package, state)
    profiles = load_public_case_profiles(package, state)
    catalog = compile_report_candidate_catalog(
        state,
        audit,
        profiles,
        rq_index=1,
        source_state_sha256=manifest.state_sha256,
    )
    phases = []

    async def fake_call(model, messages, **kwargs):
        phase = kwargs["trace_id"].rsplit("/", 1)[-1]
        phases.append(phase)
        if phase in {"verify", "verify-corrected"}:
            parsed = ReportSemanticAudit.model_validate(
                {
                    "is_valid": False,
                    "defects": [
                        {
                            "location": "answer",
                            "defect_kind": "unsupported_clause",
                            "problematic_text": "bad clause",
                            "explanation": "The selected source does not support it.",
                        }
                    ],
                }
            )
        elif phase == "verify-corrected-2":
            parsed = ReportSemanticAudit(is_valid=True, defects=[])
        else:
            parsed = kwargs["response_model"].model_validate(
                alias_report_proposal_references(fixture.sections[0], catalog)
            )
        return parsed, SimpleNamespace(
            logical_call_id=f"fixture-{phase}",
            cost=0.0,
            usage={},
        )

    monkeypatch.setattr(runner, "acall_llm_structured", fake_call)
    receipt = asyncio.run(
        runner.run(
            argparse.Namespace(
                package=package,
                rq_index=1,
                model=runner.DEFAULT_MODEL,
                reasoning_effort="medium",
                trace_id="qualitative_coding/test/corrected-report",
                max_budget=0.5,
                max_tokens=5_000,
                receipt=tmp_path / "corrected-receipt.json",
                replace=True,
            )
        )
    )

    assert phases == [
        "generate",
        "verify",
        "correct",
        "verify-corrected",
        "correct-2",
        "verify-corrected-2",
    ]
    assert [item["phase"] for item in receipt["calls"]] == phases
    assert load_public_research_report(package).included_rq_indexes == [1]


def test_runner_rejects_noncontiguous_partial_report_before_any_call(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)

    async def unexpected_call(*args, **kwargs):
        pytest.fail("noncontiguous report must fail before a provider call")

    monkeypatch.setattr(runner, "acall_llm_structured", unexpected_call)
    with pytest.raises(ValueError, match="contiguous research-question prefix"):
        asyncio.run(
            runner.run(
                argparse.Namespace(
                    package=package,
                    rq_index=[1, 3],
                    model=runner.DEFAULT_MODEL,
                    reasoning_effort=runner.DEFAULT_REASONING_EFFORT,
                    trace_id="qualitative_coding/test/noncontiguous-report",
                    max_budget=runner.DEFAULT_MAX_BUDGET,
                    max_tokens=runner.DEFAULT_MAX_TOKENS,
                    receipt=tmp_path / "unused-receipt.json",
                    replace=True,
                )
            )
        )


def test_runner_does_not_mutate_package_when_a_later_call_fails(
    monkeypatch, tmp_path
) -> None:
    source = Path(__file__).resolve().parents[1] / "public_demo_assets/open_science"
    package = tmp_path / "example"
    shutil.copytree(source, package)
    report_before = (package / "research_report.json").read_bytes()
    manifest_before = (package / "public_example.json").read_bytes()
    fixture = ResearchReportPackage.model_validate_json(report_before)
    call_count = 0
    manifest, state = load_public_example(package)
    audit = load_public_evidence_audit(package, state)
    profiles = load_public_case_profiles(package, state)

    async def fake_call(model, messages, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 2:
            raise RuntimeError("provider failure")
        catalog = compile_report_candidate_catalog(
            state,
            audit,
            profiles,
            rq_index=1,
            source_state_sha256=manifest.state_sha256,
        )
        proposal = alias_report_proposal_references(fixture.sections[0], catalog)
        return kwargs["response_model"].model_validate(proposal), SimpleNamespace(
            logical_call_id="fixture-call",
            cost=0.01,
            usage={"prompt_tokens": 100, "completion_tokens": 50},
        )

    monkeypatch.setattr(runner, "acall_llm_structured", fake_call)
    with pytest.raises(RuntimeError, match="provider failure"):
        asyncio.run(
            runner.run(
                argparse.Namespace(
                    package=package,
                    rq_index=[1, 2, 3],
                    model="openrouter/openai/gpt-5.6-terra",
                    reasoning_effort="medium",
                    trace_id="qualitative_coding/test/failed-complete-report",
                    max_budget=0.5,
                    max_tokens=5_000,
                    receipt=tmp_path / "failed-receipt.json",
                    replace=True,
                )
            )
        )
    assert (package / "research_report.json").read_bytes() == report_before
    assert (package / "public_example.json").read_bytes() == manifest_before
