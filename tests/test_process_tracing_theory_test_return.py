from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError
import pytest

from qc_clean.core.process_tracing_theory_test_return import (
    ProcessTracingTheoryTestReturnRead,
)


FIXTURE_PATH = (
    Path(__file__).parents[1]
    / "public_demo_assets"
    / "open_science"
    / "p5_theory_test_return_v1.json"
)


def _payload() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_p5_theory_test_return_preserves_method_owned_boundary() -> None:
    theory_return = ProcessTracingTheoryTestReturnRead.model_validate(_payload())

    assert theory_return.target.proposition_id == "P5"
    assert theory_return.target.theory_version == "p5-v1"
    assert theory_return.method_appraisal.target_status == "indeterminate"
    assert theory_return.method_appraisal.publication_gate.status == "blocked"
    assert theory_return.theory_update.disposition == "retain_unconfirmed"


def test_indeterminate_return_cannot_force_theory_revision() -> None:
    payload = _payload()
    payload["theory_update"]["disposition"] = "revision_required"

    with pytest.raises(
        ValidationError,
        match="publication-blocked PT result cannot force QC theory revision",
    ):
        ProcessTracingTheoryTestReturnRead.model_validate(payload)


def test_theory_findings_cannot_reference_unavailable_evidence() -> None:
    payload = _payload()
    payload["theory_update"]["findings"][0]["evidence_ids"].append("missing-evidence")

    with pytest.raises(
        ValidationError,
        match="Theory update references unavailable selected evidence",
    ):
        ProcessTracingTheoryTestReturnRead.model_validate(payload)
