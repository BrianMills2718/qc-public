from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter

from qc_clean.core.nyc_crz_corpus import (
    ANCHOR_CONTEXT_SHA256,
    ANCHOR_SELECTED_TEXT_SHA256,
    ACCEPTED_SOURCE_UNITS_SHA256,
    EXPECTED_TOTAL_BYTES,
    EXPECTED_TOTAL_PAGES,
    HEARINGS,
    HUMAN_DISPOSITION_SHA256,
    NycCrzCorpusError,
    SOURCE_MANIFEST_SHA256,
    HearingSpec,
    _recover_printed_lines,
    load_workbench_blob,
    verify_authority_payloads,
    verify_hearing,
)


def test_frozen_denominator_is_exactly_six_hearings() -> None:
    assert [spec.artifact_id for spec in HEARINGS] == [
        "hearing_2022_08_25",
        "hearing_2022_08_27",
        "hearing_2022_08_28",
        "hearing_2022_08_29",
        "hearing_2022_08_30",
        "hearing_2022_08_31",
    ]
    assert sum(spec.pages for spec in HEARINGS) == EXPECTED_TOTAL_PAGES == 2_179
    assert sum(spec.bytes for spec in HEARINGS) == EXPECTED_TOTAL_BYTES == 8_973_152


def test_missing_frozen_document_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(NycCrzCorpusError, match="missing_frozen_document"):
        verify_hearing(tmp_path / HEARINGS[0].filename, HEARINGS[0])


def test_mutated_frozen_document_fails_before_pdf_parsing(tmp_path: Path) -> None:
    path = tmp_path / HEARINGS[0].filename
    path.write_bytes(b"mutated")
    with pytest.raises(NycCrzCorpusError, match="source_byte_count_mismatch"):
        verify_hearing(path, HEARINGS[0])


def test_unreadable_digest_matching_document_fails_closed(tmp_path: Path) -> None:
    content = b"not a pdf"
    path = tmp_path / "hearing_2022_08_25.pdf"
    path.write_bytes(content)
    spec = HearingSpec(
        artifact_id="hearing_2022_08_25",
        official_url="https://example.invalid/frozen.pdf",
        sha256=hashlib.sha256(content).hexdigest(),
        bytes=len(content),
        pages=1,
    )
    with pytest.raises(NycCrzCorpusError, match="unreadable_pdf"):
        verify_hearing(path, spec)


def test_page_count_drift_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "hearing_2022_08_25.pdf"
    writer = PdfWriter()
    writer.add_blank_page(width=72, height=72)
    with path.open("wb") as handle:
        writer.write(handle)
    content = path.read_bytes()
    spec = HearingSpec(
        artifact_id="hearing_2022_08_25",
        official_url="https://example.invalid/frozen.pdf",
        sha256=hashlib.sha256(content).hexdigest(),
        bytes=len(content),
        pages=2,
    )
    with pytest.raises(NycCrzCorpusError, match="pdf_page_count_mismatch"):
        verify_hearing(path, spec)


def test_atomic_printed_line_locator_preserves_exact_anchor_hashes() -> None:
    page_text = "\n".join(
        [
            "12 preceding line",
            "13 Two, the EA concedes that some",
            "14 vulnerable populations would incur",
            "15 additional costs, especially those",
            "16 accessing medical appointments.  This",
            "17 is problematic.",
            "18 following line",
        ]
    )
    context = _recover_printed_lines(page_text, 13, 17)
    selected = (
        "the EA concedes that some vulnerable populations would incur additional "
        "costs, especially those accessing medical appointments."
    )
    assert hashlib.sha256(context.encode()).hexdigest() == ANCHOR_CONTEXT_SHA256
    assert hashlib.sha256(selected.encode()).hexdigest() == ANCHOR_SELECTED_TEXT_SHA256
    assert context.count(selected) == 1


def _authority_payloads() -> tuple[bytes, bytes, bytes]:
    manifest = {
        "documents": [
            {
                "artifact_id": spec.artifact_id,
                "url": spec.official_url,
                "sha256": spec.sha256,
                "bytes": spec.bytes,
                "pages": spec.pages,
            }
            for spec in HEARINGS
        ]
    }
    disposition = {
        "status": "current",
        "dispositions": [
            {
                "item_id": "prediction-reevaluation-2-objective-2",
                "decision": "accepted_for_downstream_method_owned_analysis",
            },
            {
                "item_id": "concern-hearing-2022-08-25-medical-access",
                "decision": "accepted_for_downstream_method_owned_analysis",
                "selected_text_sha256": ANCHOR_SELECTED_TEXT_SHA256,
            },
            {
                "item_id": "nyc-crz-predicted-observed-audit-v1",
                "decision": "accepted_for_policy_integration_input",
            },
        ],
    }
    anchor = {
        "source_units": [
            {
                "source_unit_id": "hearing_2022_08_25:pdf-page-82:printed-lines-13-17",
                "artifact_id": "hearing_2022_08_25",
                "pdf_page_index": 82,
                "printed_page_label": "82",
                "structural_locator": "printed lines 13-17; public speaker turn",
                "context_text_sha256": ANCHOR_CONTEXT_SHA256,
            }
        ],
        "anchors": [
            {
                "anchor_id": "anchor-concern-hearing-2022-08-25-medical-access",
                "source_unit_id": "hearing_2022_08_25:pdf-page-82:printed-lines-13-17",
                "source_artifact_sha256": HEARINGS[0].sha256,
                "context_text_sha256": ANCHOR_CONTEXT_SHA256,
                "selected_text_sha256": ANCHOR_SELECTED_TEXT_SHA256,
            }
        ],
    }
    return tuple(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
        for value in (manifest, disposition, anchor)
    )  # type: ignore[return-value]


def test_mutated_authority_blob_fails_digest_verification() -> None:
    manifest, disposition, anchor = _authority_payloads()
    with pytest.raises(NycCrzCorpusError, match="authority_digest_mismatch"):
        verify_authority_payloads(
            manifest + b"mutation",
            disposition,
            anchor,
            source_manifest_sha256=SOURCE_MANIFEST_SHA256,
            human_disposition_sha256=HUMAN_DISPOSITION_SHA256,
            accepted_anchor_sha256=ACCEPTED_SOURCE_UNITS_SHA256,
        )


def test_unsafe_workbench_blob_ref_is_rejected_before_git(tmp_path: Path) -> None:
    with pytest.raises(NycCrzCorpusError, match="unsafe_workbench_blob_ref"):
        load_workbench_blob(tmp_path, "revision", "../source_manifest.json")
