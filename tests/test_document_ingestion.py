from __future__ import annotations

from io import BytesIO

import pytest

from qc_clean.core.ingestion import (
    DocumentIngestionError,
    ingest_document_bytes,
)


def test_plain_text_and_markdown_are_normalized_with_provenance() -> None:
    text = ingest_document_bytes("../interview.txt", b"  Participant: yes.\n")
    markdown = ingest_document_bytes("notes.md", b"# Observation\n\nA pattern")

    assert text.name == "interview.txt"
    assert text.content == "Participant: yes."
    assert text.source_sha256 != text.content_sha256
    assert text.byte_count == 20
    assert markdown.source_format == "md"
    assert "A pattern" in markdown.content


def test_docx_and_rtf_extract_real_text() -> None:
    docx = pytest.importorskip("docx")
    document = docx.Document()
    document.add_paragraph("Participant: collaboration mattered.")
    buffer = BytesIO()
    document.save(buffer)

    word = ingest_document_bytes("interview.docx", buffer.getvalue())
    rich_text = ingest_document_bytes(
        "interview.rtf",
        rb"{\rtf1\ansi Participant: trust developed slowly.\par}",
    )

    assert "collaboration mattered" in word.content
    assert "trust developed slowly" in rich_text.content


def test_pdf_extracts_text_and_records_page_count() -> None:
    reportlab = pytest.importorskip(
        "reportlab.pdfgen.canvas", reason="reportlab not installed"
    )
    buffer = BytesIO()
    canvas = reportlab.Canvas(buffer)
    canvas.drawString(72, 720, "Participant: coding fidelity matters.")
    canvas.save()

    result = ingest_document_bytes("interview.pdf", buffer.getvalue())

    assert "coding fidelity matters" in result.content
    assert result.page_count == 1


@pytest.mark.parametrize("filename", ["legacy.doc", "table.csv", "no-extension"])
def test_unsupported_document_types_fail_visibly(filename: str) -> None:
    with pytest.raises(DocumentIngestionError, match="Unsupported document type"):
        ingest_document_bytes(filename, b"content")


def test_empty_or_unreadable_documents_fail_visibly() -> None:
    with pytest.raises(DocumentIngestionError, match="empty"):
        ingest_document_bytes("empty.txt", b"")
    with pytest.raises(DocumentIngestionError, match="Could not read"):
        ingest_document_bytes("broken.docx", b"not a zip file")
