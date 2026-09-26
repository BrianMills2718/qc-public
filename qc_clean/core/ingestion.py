"""Typed, in-memory ingestion for documents submitted through product surfaces."""

from __future__ import annotations

import hashlib
from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from pydantic import BaseModel, ConfigDict, Field
from pypdf import PdfReader
from striprtf.striprtf import rtf_to_text


SUPPORTED_DOCUMENT_EXTENSIONS = frozenset({".txt", ".md", ".docx", ".pdf", ".rtf"})


class DocumentIngestionError(ValueError):
    """Raised when an uploaded document cannot produce analyzable text."""


class IngestedDocument(BaseModel):
    """Normalized text plus provenance needed by downstream consumers."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=160)
    source_format: str
    content: str = Field(min_length=1)
    source_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    byte_count: int = Field(ge=1)
    character_count: int = Field(ge=1)
    page_count: int | None = Field(default=None, ge=1)
    warnings: list[str] = Field(default_factory=list)


def _decode_plain_text(payload: bytes, warnings: list[str]) -> str:
    try:
        return payload.decode("utf-8")
    except UnicodeDecodeError:
        warnings.append("Source was decoded as Latin-1 because it was not valid UTF-8.")
        return payload.decode("latin-1")


def ingest_document_bytes(filename: str, payload: bytes) -> IngestedDocument:
    """Extract analyzable text from a supported document held in memory."""

    name = Path(filename).name.strip()
    if not name or name in {".", ".."}:
        raise DocumentIngestionError("Each uploaded document must have a filename")
    if len(name) > 160:
        raise DocumentIngestionError(f"Filename is longer than 160 characters: {name}")
    if not payload:
        raise DocumentIngestionError(f"Uploaded document is empty: {name}")

    extension = Path(name).suffix.lower()
    if extension not in SUPPORTED_DOCUMENT_EXTENSIONS:
        supported = ", ".join(sorted(SUPPORTED_DOCUMENT_EXTENSIONS))
        raise DocumentIngestionError(
            f"Unsupported document type for {name}. Supported types: {supported}"
        )

    warnings: list[str] = []
    page_count: int | None = None
    try:
        if extension in {".txt", ".md"}:
            content = _decode_plain_text(payload, warnings)
        elif extension == ".docx":
            document = DocxDocument(BytesIO(payload))
            content = "\n".join(paragraph.text for paragraph in document.paragraphs)
        elif extension == ".pdf":
            reader = PdfReader(BytesIO(payload))
            page_count = len(reader.pages)
            content = "\n\n".join((page.extract_text() or "") for page in reader.pages)
        else:
            decoded = payload.decode("utf-8", errors="replace")
            if "\ufffd" in decoded:
                warnings.append(
                    "Some RTF bytes could not be decoded as UTF-8 and were replaced."
                )
            content = rtf_to_text(decoded)
    except Exception as error:
        raise DocumentIngestionError(
            f"Could not read {name} as {extension.removeprefix('.').upper()}: {error}"
        ) from error

    content = content.strip()
    if not content:
        detail = (
            " The PDF may contain scanned images and requires OCR."
            if extension == ".pdf"
            else ""
        )
        raise DocumentIngestionError(
            f"No extractable text was found in {name}.{detail}"
        )

    return IngestedDocument(
        name=name,
        source_format=extension.removeprefix("."),
        content=content,
        source_sha256=hashlib.sha256(payload).hexdigest(),
        content_sha256=hashlib.sha256(content.encode("utf-8")).hexdigest(),
        byte_count=len(payload),
        character_count=len(content),
        page_count=page_count,
        warnings=warnings,
    )
