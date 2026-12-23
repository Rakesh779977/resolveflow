from __future__ import annotations

import email
import hashlib
import re
from dataclasses import dataclass, field
from io import BytesIO
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfReader

from app.config import get_settings

SUPPORTED_SUFFIXES = {".pdf", ".docx", ".txt", ".md", ".csv", ".eml", ".png", ".jpg", ".jpeg", ".webp"}

_MIME = {
    ".pdf": {"application/pdf", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
        "application/zip",
    },
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/markdown", "text/plain", "application/octet-stream"},
    ".csv": {"text/csv", "text/plain", "application/octet-stream"},
    ".eml": {"message/rfc822", "text/plain", "application/octet-stream"},
    ".png": {"image/png", "application/octet-stream"},
    ".jpg": {"image/jpeg", "application/octet-stream"},
    ".jpeg": {"image/jpeg", "application/octet-stream"},
    ".webp": {"image/webp", "application/octet-stream"},
}


@dataclass
class ExtractedDocument:
    text: str
    pages: list[dict]
    warnings: list[str] = field(default_factory=list)


def safe_filename(filename: str) -> str:
    base = Path(filename or "upload").name
    cleaned = re.sub(r"[^A-Za-z0-9._ -]", "_", base).strip(" .")[:180]
    return cleaned or "upload"


def content_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _magic_ok(suffix: str, content: bytes) -> bool:
    if suffix == ".pdf":
        return content.startswith(b"%PDF")
    if suffix == ".png":
        return content.startswith(b"\x89PNG")
    if suffix in {".jpg", ".jpeg"}:
        return content.startswith(b"\xff\xd8")
    if suffix == ".docx":
        return content.startswith(b"PK")
    if suffix == ".webp":
        return content[0:4] == b"RIFF" and content[8:12] == b"WEBP"
    return b"\x00" not in content[:4096]


def validate_upload(filename: str, content: bytes, content_type: str | None) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_SUFFIXES:
        raise ValueError(f"Unsupported file type '{suffix}'. Supported: {', '.join(sorted(SUPPORTED_SUFFIXES))}")
    declared = (content_type or "application/octet-stream").split(";")[0].strip().lower()
    if declared not in _MIME[suffix]:
        raise ValueError(f"Content type {declared} does not match {suffix}.")
    if not _magic_ok(suffix, content):
        raise ValueError("File contents do not match the declared type.")
    return suffix


def _ocr_image(content: bytes) -> str:
    try:
        import pytesseract
        from PIL import Image
    except ImportError as exc:
        raise ValueError("Image OCR requires Pillow and pytesseract, plus the Tesseract executable.") from exc
    try:
        image = Image.open(BytesIO(content))
        return pytesseract.image_to_string(image)
    except Exception as exc:
        raise ValueError(f"Could not OCR image: {exc}") from exc


def _eml_text(content: bytes) -> str:
    message = email.message_from_bytes(content)
    parts: list[str] = []
    subject = message.get("subject", "")
    sender = message.get("from", "")
    date = message.get("date", "")
    if subject or sender or date:
        parts.append(f"From: {sender}\nDate: {date}\nSubject: {subject}")
    if message.is_multipart():
        for part in message.walk():
            if part.get_content_type() == "text/plain":
                payload = part.get_payload(decode=True) or b""
                charset = part.get_content_charset() or "utf-8"
                parts.append(payload.decode(charset, errors="replace"))
    else:
        payload = message.get_payload(decode=True) or b""
        parts.append(payload.decode(message.get_content_charset() or "utf-8", errors="replace"))
    return "\n\n".join(parts)


def extract_document(filename: str, content: bytes, content_type: str | None = None) -> ExtractedDocument:
    suffix = validate_upload(filename, content, content_type)
    warnings: list[str] = []
    pages: list[dict] = []
    if suffix == ".pdf":
        reader = PdfReader(BytesIO(content))
        for index, page in enumerate(reader.pages, start=1):
            pages.append({"page": index, "text": page.extract_text() or ""})
        if not any(page["text"].strip() for page in pages):
            warnings.append("No text layer was found. Scanned PDF OCR needs a local Tesseract install and is not assumed.")
    elif suffix == ".docx":
        doc = DocxDocument(BytesIO(content))
        pieces = [paragraph.text for paragraph in doc.paragraphs]
        for table in doc.tables:
            for row in table.rows:
                pieces.append(" | ".join(cell.text for cell in row.cells))
        pages = [{"page": 1, "text": "\n".join(pieces)}]
    elif suffix in {".png", ".jpg", ".jpeg", ".webp"}:
        pages = [{"page": 1, "text": _ocr_image(content)}]
        warnings.append("Image text comes from OCR and can be incomplete.")
    elif suffix == ".eml":
        pages = [{"page": 1, "text": _eml_text(content)}]
    else:
        pages = [{"page": 1, "text": content.decode("utf-8-sig", errors="replace")}]

    max_chars = get_settings().max_document_chars
    text = "\n\n".join(f"[page {page['page']}]\n{page['text']}" for page in pages if page["text"].strip()).strip()
    if len(text) > max_chars:
        text = text[:max_chars]
        warnings.append("Extracted text was truncated to the configured character limit.")
    return ExtractedDocument(text=text, pages=pages, warnings=warnings)


def extract_text(filename: str, content: bytes, content_type: str | None = None) -> str:
    if content_type is None and Path(filename).suffix.lower() in {".txt", ".md", ".csv"}:
        content_type = "text/plain"
    return extract_document(filename, content, content_type).text


def split_into_chunks(text: str, chunk_size: int = 1100, overlap: int = 160) -> list[str]:
    return [item["text"] for item in chunk_pages([{"page": 1, "text": text}], chunk_size, overlap)]


def chunk_pages(pages: list[dict], chunk_size: int | None = None, overlap: int | None = None) -> list[dict]:
    settings = get_settings()
    chunk_size = chunk_size or settings.chunk_size
    overlap = overlap or settings.chunk_overlap
    chunks: list[dict] = []
    for page in pages:
        text = " ".join(str(page.get("text", "")).split())
        if not text:
            continue
        start = 0
        page_number = int(page.get("page") or 1)
        while start < len(text):
            end = min(len(text), start + chunk_size)
            if end < len(text):
                boundary = text.rfind(" ", start + chunk_size // 2, end)
                if boundary > start:
                    end = boundary
            piece = text[start:end].strip()
            if piece:
                chunks.append({"text": piece, "page": page_number, "content_hash": content_hash(piece.encode("utf-8"))})
            if end >= len(text):
                break
            start = max(end - overlap, start + 1)
    for index, chunk in enumerate(chunks):
        chunk["chunk_index"] = index
    return chunks
