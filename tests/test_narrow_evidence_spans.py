import pytest
import hashlib

from qc_clean.core.thematic_coverage import PrimaryCodingUnit, validate_narrow_evidence_batch
from qc_clean.schemas.analysis_schemas import (
    ThematicCoverageBatchResponse,
    ThematicCoverageIndexDecision,
    ThematicNarrowEvidenceBatchResponse,
    ThematicNarrowEvidenceIndexDecision,
    ThematicQuotedEvidenceSpan,
)


def _unit() -> PrimaryCodingUnit:
    text = "A narrow supporting claim."
    return PrimaryCodingUnit("u", "d", text, 100, 100 + len(text))


def _response(spans):
    return ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=["CODE"],
                evidence_spans=spans,
            )
        ]
    )


def _validate(response):
    return validate_narrow_evidence_batch(
        response,
        batch=[_unit()],
        valid_code_ids={"CODE"},
        expected_code_ids_by_unit={"u": {"CODE"}},
    )


def test_default_coverage_schema_has_no_evidence_surface() -> None:
    schema = ThematicCoverageBatchResponse.model_json_schema()
    assert "evidence_spans" not in str(schema)
    with pytest.raises(Exception):
        ThematicCoverageBatchResponse(
            decisions=[
                ThematicCoverageIndexDecision(
                    target_index=0,
                    code_ids=["CODE"],
                    evidence_spans=[],
                )
            ]
        )


def test_narrow_evidence_binds_local_offsets() -> None:
    bound = _validate(
        _response(
            [ThematicQuotedEvidenceSpan(
                code_id="CODE", start_char=2, end_char=8, quote_text="narrow",
                key_phrases=["narrow"],
            )]
        )
    )
    assert bound[0].unit_id == "u"
    assert bound[0].code_id == "CODE"
    assert (bound[0].start_char, bound[0].end_char) == (102, 108)
    assert bound[0].quote_text == "narrow"
    assert bound[0].quote_sha256 == hashlib.sha256(b"narrow").hexdigest()


@pytest.mark.parametrize("span, match", [
    (ThematicQuotedEvidenceSpan(
        code_id="CODE", start_char=0, end_char=len(_unit().primary_text),
        quote_text=_unit().primary_text,
        key_phrases=["narrow supporting claim"],
    ), "whole primary"),
    (ThematicQuotedEvidenceSpan(
        code_id="OTHER", start_char=2, end_char=8, quote_text="narrow",
        key_phrases=["narrow"],
    ), "unknown or unselected"),
    (ThematicQuotedEvidenceSpan(
        code_id="CODE", start_char=0, end_char=0, quote_text="not present",
        key_phrases=["not present"],
    ), "does not uniquely resolve"),
])
def test_narrow_evidence_rejects_invalid_spans(span, match) -> None:
    with pytest.raises(ValueError, match=match):
        _validate(_response([span]))


def test_narrow_evidence_rejects_duplicate_and_missing_code_evidence() -> None:
    span = ThematicQuotedEvidenceSpan(
        code_id="CODE", start_char=2, end_char=8, quote_text="narrow",
        key_phrases=["narrow"],
    )
    with pytest.raises(ValueError, match="duplicated"):
        _validate(_response([span, span]))
    with pytest.raises(ValueError, match="requires narrow evidence"):
        _validate(_response([]))


def test_narrow_evidence_accepts_zero_offset_hints_when_exact_quote_is_unique() -> None:
    bound = _validate(
        _response(
            [ThematicQuotedEvidenceSpan(
                code_id="CODE", start_char=0, end_char=0, quote_text="narrow",
                key_phrases=["narrow"],
            )]
        )
    )
    assert (bound[0].start_char, bound[0].end_char) == (102, 108)


def test_no_code_decision_rejects_evidence() -> None:
    response = ThematicNarrowEvidenceBatchResponse(
        decisions=[
            ThematicNarrowEvidenceIndexDecision(
                target_index=0,
                code_ids=[],
                evidence_spans=[
                    ThematicQuotedEvidenceSpan(
                        code_id="CODE", start_char=2, end_char=8,
                        quote_text="narrow",
                        key_phrases=["narrow"],
                    )
                ],
            )
        ]
    )
    with pytest.raises(ValueError, match="unknown or unselected"):
        validate_narrow_evidence_batch(
            response,
            batch=[_unit()],
            valid_code_ids={"CODE"},
            expected_code_ids_by_unit={"u": set()},
        )


def test_narrow_evidence_cannot_change_frozen_code_decision() -> None:
    with pytest.raises(ValueError, match="changed the frozen code decision"):
        validate_narrow_evidence_batch(
            _response(
                [ThematicQuotedEvidenceSpan(
                    code_id="CODE", start_char=2, end_char=8, quote_text="narrow",
                    key_phrases=["narrow"],
                )]
            ),
            batch=[_unit()],
            valid_code_ids={"CODE"},
            expected_code_ids_by_unit={"u": set()},
        )
