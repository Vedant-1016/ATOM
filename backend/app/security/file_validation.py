from __future__ import annotations

import hashlib
import re
from pathlib import PurePath

from app.core.exceptions import ValidationError

_PDF_MAGIC = b"%PDF-"
_ALLOWED_MIME_TYPES = {"application/pdf", "application/x-pdf", "application/octet-stream"}
_SAFE_NAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    base = PurePath(filename.replace("\\", "/")).name.strip()
    if not base or base in {".", ".."}:
        return "resume.pdf"
    cleaned = _SAFE_NAME_RE.sub("_", base).strip("._")
    if not cleaned:
        cleaned = "resume"
    if not cleaned.lower().endswith(".pdf"):
        cleaned = f"{cleaned}.pdf"
    return cleaned[:120]


def validate_pdf_upload(
    content: bytes,
    filename: str,
    content_type: str | None,
    *,
    max_bytes: int,
) -> tuple[str, str]:
    """Validate uploaded PDF by size, MIME header, and magic bytes.

    Returns (sanitized_filename, sha256_hex).
    """
    if not content:
        raise ValidationError("Uploaded file is empty.", details={"field": "file"})

    if len(content) > max_bytes:
        raise ValidationError(
            f"Resume exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.",
            details={"size_bytes": len(content), "max_bytes": max_bytes},
        )

    if content_type and content_type.split(";")[0].strip().lower() not in _ALLOWED_MIME_TYPES:
        raise ValidationError(
            "Only PDF resume uploads are supported.",
            details={"content_type": content_type},
        )

    # Allow minimal leading whitespace/BOM before %PDF- magic header per spec tolerance.
    if not content[:1024].lstrip().startswith(_PDF_MAGIC):
        raise ValidationError(
            "Invalid PDF file: missing %PDF- magic header.",
            details={"filename": sanitize_filename(filename)},
        )

    # Ensure path traversal cannot happen via caller filename.
    safe_name = sanitize_filename(filename)
    sha256_hex = hashlib.sha256(content).hexdigest()
    return safe_name, sha256_hex
