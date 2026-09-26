from __future__ import annotations

import hashlib
from functools import lru_cache
from pathlib import Path

import pytest

from qc_clean.core.nyc_crz_corpus import (
    ANCHOR_CONTEXT_SHA256,
    ANCHOR_PDF_PAGE_INDEX,
    ANCHOR_SELECTED_TEXT_SHA256,
    HEARINGS,
)
from qc_clean.core.nyc_crz_describe import (
    EXPECTED_PAGE_UNITS,
    EXPECTED_PRINTED_LINE_ATOMS,
    CanaryPageCorpus,
    MedicalAccessCanaryReceipt,
    PrintedLineLocator,
    assert_no_prohibited_claim_text,
    default_medical_access_protocol,
    load_protocol,
    preflight_canary,
    run_medical_access_canary_async,
)
from qc_clean.core.nyc_crz_transcript import (
    CORPUS_RECEIPT_SHA256,
    DocumentSourceUnitReceipt,
    SourceUnitReceipt,
)
from qc_clean.core.thematic_coverage import PrimaryCodingUnit
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageBatchResponse,
    ThematicCoverageIndexDecision,
    ThematicNarrowEvidenceBatchResponse,
    ThematicNarrowEvidenceIndexDecision,
    ThematicQuotedEvidenceSpan,
)

_SELECTED = (
    "the EA concedes that some vulnerable populations would incur additional "
    "costs, especially those accessing medical appointments."
)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def _source_receipt() -> SourceUnitReceipt:
    return SourceUnitReceipt(
        schema_version="qc.nyc_crz_source_unit_receipt.v1",
        corpus_id="NYC-CRZ-MVP-v1-six-hearing-corpus",
        corpus_receipt_sha256=CORPUS_RECEIPT_SHA256,
        extraction_engine="pypdf",
        extraction_engine_version="test",
        documents=tuple(
            DocumentSourceUnitReceipt(
                artifact_id=spec.artifact_id,
                source_sha256=spec.sha256,
                pages=spec.pages,
                printed_line_atoms=spec.pages * 25,
                pages_with_printed_label=max(0, spec.pages - 1),
                atom_manifest_sha256="a" * 64,
            )
            for spec in HEARINGS
        ),
        document_count=6,
        total_pages=EXPECTED_PAGE_UNITS,
        total_printed_line_atoms=EXPECTED_PRINTED_LINE_ATOMS,
        atom_set_sha256="b" * 64,
        accepted_anchor_context_sha256=ANCHOR_CONTEXT_SHA256,
        page_line_validation="exactly_1_through_25_on_every_page",
        turn_derivation="deferred_unlabelled_and_heterogeneous_speaker_boundaries",
        failures=(),
        source_text_persisted=False,
        speaker_identity_persisted=False,
    )


@lru_cache(maxsize=1)
def _fake_corpus() -> CanaryPageCorpus:
    units = []
    locators = []
    for spec in HEARINGS:
        for page_index in range(1, spec.pages + 1):
            is_anchor = (
                spec.artifact_id == HEARINGS[0].artifact_id
                and page_index == ANCHOR_PDF_PAGE_INDEX
            )
            text = f"prefix {_SELECTED} suffix" if is_anchor else "irrelevant page"
            unit_id = f"{spec.artifact_id}:pdf-page-{page_index:06d}"
            units.append(
                PrimaryCodingUnit(
                    unit_id=unit_id,
                    doc_id=spec.artifact_id,
                    primary_text=text,
                    start_char=0,
                    end_char=len(text),
                )
            )
            for line in range(1, 26):
                start = 7 if is_anchor and line == 13 else 0
                end = start + len(_SELECTED) if is_anchor and line == 13 else 0
                locators.append(
                    PrintedLineLocator(
                        atom_id=f"{unit_id}:printed-line-{line:02d}",
                        artifact_id=spec.artifact_id,
                        source_sha256=spec.sha256,
                        pdf_page_index=page_index,
                        printed_page_label=str(page_index),
                        printed_line_number=line,
                        doc_char_start=start,
                        doc_char_end=end,
                        exact_text_sha256=_sha(_SELECTED if end else ""),
                    )
                )
    return CanaryPageCorpus(
        units=tuple(units),
        locators=tuple(locators),
        source_unit_receipt=_source_receipt(),
        unit_set_sha256="c" * 64,
        locator_set_sha256="d" * 64,
        total_source_chars=sum(len(unit.primary_text) for unit in units),
        max_page_chars=max(len(unit.primary_text) for unit in units),
    )


def test_frozen_protocol_file_replays_exact_digest() -> None:
    path = (
        Path(__file__).resolve().parents[1]
        / "docs/benchmarks/nyc_crz_describe_v1_2026_08_14/medical_access_protocol.json"
    )
    assert load_protocol(path) == default_medical_access_protocol()


def test_protocol_builds_byte_deterministic_human_codebook() -> None:
    protocol = default_medical_access_protocol()
    first = protocol.codebook().model_dump_json()
    second = protocol.codebook().model_dump_json()
    assert first == second
    assert protocol.codebook().methodology == "qualitative_content_analysis"
    assert protocol.codebook().created_by.value == "human"
    assert protocol.codebook().created_at == "2026-08-14T00:00:00Z"


def test_preflight_accounts_for_all_2179_pages_without_provider() -> None:
    preflight = preflight_canary(_fake_corpus(), default_medical_access_protocol())
    assert preflight.page_unit_count == 2_179
    assert preflight.printed_line_atom_count == 54_475
    assert preflight.application_call_count == 91
    assert preflight.provider_calls_executed is False


@pytest.mark.asyncio
@pytest.mark.parametrize("quote_offset", [0, 22])
async def test_native_canary_completes_all_decisions_and_recovers_exact_anchor(
    quote_offset: int,
    tmp_path: Path,
) -> None:
    corpus = _fake_corpus()
    anchor_id = f"{HEARINGS[0].artifact_id}:pdf-page-{ANCHOR_PDF_PAGE_INDEX:06d}"

    async def coverage_selector(**kwargs):
        return ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(
                    target_index=index,
                    code_ids=(
                        ["MEDICAL_ACCESS_COST_OR_BURDEN"]
                        if unit.unit_id == anchor_id
                        else []
                    ),
                )
                for index, unit in enumerate(kwargs["units"])
            ]
        )

    async def narrow_selector(**kwargs):
        assert len(kwargs["targets"]) == 1
        assert kwargs["model_name"] == "test/narrow-model"
        assert kwargs["model_justification"] == "Exact-evidence selection route."
        return ThematicNarrowEvidenceBatchResponse(
            decisions=[
                ThematicNarrowEvidenceIndexDecision(
                    target_index=0,
                    code_ids=["MEDICAL_ACCESS_COST_OR_BURDEN"],
                    evidence_spans=[
                        ThematicQuotedEvidenceSpan(
                            code_id="MEDICAL_ACCESS_COST_OR_BURDEN",
                            start_char=7 + quote_offset,
                            end_char=7 + len(_SELECTED),
                            quote_text=_SELECTED[quote_offset:],
                            key_phrases=[_SELECTED[quote_offset:]],
                        )
                    ],
                )
            ]
        )

    result = await run_medical_access_canary_async(
        corpus,
        default_medical_access_protocol(),
        model_name="test/model",
        model_justification="Injected provider-free test route.",
        narrow_model_name="test/narrow-model",
        narrow_model_justification="Exact-evidence selection route.",
        trace_id="test/nyc-medical-access",
        max_budget=1.0,
        budget_reservation=0.1,
        coverage_checkpoint=tmp_path / "coverage.json",
        narrow_checkpoint=tmp_path / "narrow.json",
        corpus_receipt_ref="corpus_receipt.json",
        corpus_receipt_sha256="e" * 64,
        source_unit_receipt_ref="source_unit_receipt.json",
        application_selector=coverage_selector,
        narrow_selector=narrow_selector,
    )
    assert len(result.coverage.decisions) == EXPECTED_PAGE_UNITS
    assert result.receipt.positive_page_count == 1
    anchor = result.receipt.accepted_anchor
    # Recovery is landing inside the human-accepted printed lines. An exact
    # boundary match is reported, not required: the live model selects a
    # shorter sub-span of the accepted sentence and must still be recovered.
    assert anchor.recovered is True
    assert anchor.printed_line_start == 13
    assert anchor.exact_quote_match is (quote_offset == 0)
    if quote_offset == 0:
        assert anchor.evidence_span_sha256 == ANCHOR_SELECTED_TEXT_SHA256
    else:
        assert anchor.evidence_span_sha256 != ANCHOR_SELECTED_TEXT_SHA256
    assert 0.0 < anchor.accepted_anchor_char_coverage <= 1.0
    assert result.receipt.status == "needs_human_review"
    assert result.receipt.model_name == "test/model"
    assert result.receipt.narrow_model_name == "test/narrow-model"
    with pytest.raises(ValueError, match="status"):
        MedicalAccessCanaryReceipt.model_validate(
            result.receipt.model_dump(mode="json") | {"status": "retained"}
        )


@pytest.mark.asyncio
@pytest.mark.parametrize("mode", ["missing", "unknown"])
async def test_native_coverage_refuses_missing_or_unknown_decisions(
    tmp_path: Path, mode: str
) -> None:
    corpus = _fake_corpus()

    async def bad_selector(**kwargs):
        decisions = [
            ThematicCoverageIndexDecision(target_index=index, code_ids=[])
            for index, _ in enumerate(kwargs["units"])
        ]
        if mode == "missing":
            decisions.pop()
        else:
            decisions[0] = ThematicCoverageIndexDecision(
                target_index=0, code_ids=["UNKNOWN_CODE"]
            )
        return ThematicCoverageBatchResponse(decisions=decisions)

    with pytest.raises(ValueError):
        await run_medical_access_canary_async(
            corpus,
            default_medical_access_protocol(),
            model_name="test/model",
            model_justification="Injected provider-free test route.",
            trace_id=f"test/{mode}",
            max_budget=1.0,
            budget_reservation=0.1,
            coverage_checkpoint=tmp_path / f"{mode}-coverage.json",
            narrow_checkpoint=tmp_path / f"{mode}-narrow.json",
            corpus_receipt_ref="corpus_receipt.json",
            corpus_receipt_sha256="e" * 64,
            source_unit_receipt_ref="source_unit_receipt.json",
            application_selector=bad_selector,
        )


def test_prevalence_language_and_false_human_retention_are_rejected() -> None:
    with pytest.raises(ValueError, match="prohibited_claim_language"):
        assert_no_prohibited_claim_text(
            ["These hearings establish population prevalence of the concern."]
        )
