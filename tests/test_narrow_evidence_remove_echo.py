"""Replays the claude-code/sonnet narrow-evidence decision shape observed 2026-09-14.

In trace qualitative_coding/workspace/daad5b41-..., a remove decision came back as
{"target_index": 3, "code_ids": [], "support_status": "unsupported"} and the whole
run failed with "changed the atomic frozen code".
"""

import pytest

from qc_clean.core.narrow_evidence import NarrowEvidenceTarget, _partition_narrow_evidence_targets
from qc_clean.core.thematic_coverage import PrimaryCodingUnit
from qc_clean.schemas.analysis_schemas import ThematicNarrowEvidenceBatchResponse


def _targets() -> list[NarrowEvidenceTarget]:
    text = "Publishing models reward closed data."
    unit = PrimaryCodingUnit("u", "d", text, 0, len(text))
    return [
        NarrowEvidenceTarget(unit=unit, code_id="PUBLISHING_MODEL_CRITIQUE"),
        NarrowEvidenceTarget(unit=unit, code_id="AWARENESS_AND_LEARNING_PATHWAYS"),
    ]


def _response(second: dict) -> ThematicNarrowEvidenceBatchResponse:
    return ThematicNarrowEvidenceBatchResponse.model_validate({"decisions": [
        {"target_index": 0, "code_ids": ["PUBLISHING_MODEL_CRITIQUE"], "support_status": "supported",
         "evidence_spans": [{"code_id": "PUBLISHING_MODEL_CRITIQUE", "start_char": 0, "end_char": 17,
                             "quote_text": "Publishing models", "key_phrases": ["Publishing models"]}]},
        {"target_index": 1, **second},
    ]})


def test_remove_without_code_echo_is_treated_as_unsupported() -> None:
    bound, unsupported = _partition_narrow_evidence_targets(
        _response({"code_ids": [], "support_status": "unsupported", "unsupported_reason": "not about awareness"}),
        batch=_targets(),
    )
    assert [target.code_id for target in unsupported] == ["AWARENESS_AND_LEARNING_PATHWAYS"]
    assert len(bound) == 1


@pytest.mark.parametrize(
    "second",
    [
        {"code_ids": ["PUBLISHING_MODEL_CRITIQUE"], "support_status": "unsupported", "unsupported_reason": "wrong code"},
        {"code_ids": [], "support_status": "supported"},
    ],
)
def test_other_echo_mismatches_still_fail(second: dict) -> None:
    with pytest.raises(ValueError, match="changed the atomic frozen code"):
        _partition_narrow_evidence_targets(_response(second), batch=_targets())
