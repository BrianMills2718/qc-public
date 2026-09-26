"""Tests for exact external-input closure at the F1 measurement boundary."""

from __future__ import annotations

import json
from pathlib import Path

from qc_clean.core.f1_framing_inputs import F1InputClosureManifest, _window_text

FIXTURE = Path("docs/fixtures/f1/input_closure_v1.json")


def test_committed_input_closure_preserves_exact_denominators() -> None:
    """The portable fixture records all 74 windows and the OCR custody block."""

    manifest = F1InputClosureManifest.model_validate_json(FIXTURE.read_text())

    assert sum(row.window_count for row in manifest.instruments) == 74
    assert [row.resource_id for row in manifest.instruments] == [
        "odni-2024-08-19-joint",
        "odni-2024-09-18-joint",
        "doj-2024-09-26-indictment",
        "treasury-2024-09-27-sanctions",
    ]
    doj = next(
        row for row in manifest.instruments if row.resource_id == "doj-2024-09-26-indictment"
    )
    assert doj.coding_allowed is False
    assert doj.coding_blocker == (
        "The only available source view is unreviewed OCR; emit not_observable."
    )


def test_input_closure_contains_no_source_content() -> None:
    """The local fixture is identity/denominator evidence, not copied source text."""

    raw = json.loads(FIXTURE.read_text())

    assert raw["restricted_source_bytes_included"] is False
    assert "text" not in json.dumps(raw).lower().replace("context", "")


def test_window_reconstruction_uses_governed_locator_boundaries() -> None:
    """Paragraph and OCR locators exclude file separators from hashed content."""

    assert _window_text(
        window={"locator_kind": "paragraph", "locator_value": "2"},
        view_text="first\n\nsecond\n",
    ) == "second"
    assert _window_text(
        window={"locator_kind": "pdf_page_ocr", "locator_value": "2"},
        view_text="--- PAGE 1 ---\none\n--- PAGE 2 ---\ntwo\n",
    ) == "two"
