from __future__ import annotations

import io
import re
from dataclasses import dataclass

from pypdf import PdfReader

from app.core.exceptions import ValidationError

_SECTION_HEADERS = {
    "education": re.compile(r"^\s*(education|academics|academic background)\s*:?\s*$", re.I),
    "experience": re.compile(
        r"^\s*(experience|work experience|research experience|internships|leadership)\s*:?\s*$",
        re.I,
    ),
    "projects": re.compile(r"^\s*(projects|selected projects|technical projects)\s*:?\s*$", re.I),
    "skills": re.compile(r"^\s*(skills|technical skills|technologies|tools)\s*:?\s*$", re.I),
    "achievements": re.compile(
        r"^\s*(achievements|honors|awards|hackathons|publications)\s*:?\s*$", re.I
    ),
}


@dataclass
class ResumeChunkData:
    section: str
    chunk_text: str
    chunk_index: int


def extract_pdf_text(content: bytes) -> str:
    """Safely extract plain text from PDF bytes without executing embedded scripts."""
    try:
        reader = PdfReader(io.BytesIO(content))
        pages: list[str] = []
        for page in reader.pages:
            text = page.extract_text() or ""
            if text.strip():
                pages.append(text.strip())
        combined = "\n\n".join(pages).strip()
        return combined
    except Exception as exc:
        raise ValidationError(
            f"Unable to parse PDF resume content: {exc}",
            details={"reason": "corrupt_or_unreadable_pdf"},
        ) from exc


def chunk_resume_text(text: str, *, max_chunk_chars: int = 1200) -> list[ResumeChunkData]:
    """Split resume text into semantic section-labeled chunks for pgvector indexing."""
    if not text.strip():
        return []

    current_section = "general"
    buckets: list[tuple[str, list[str]]] = [(current_section, [])]

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        matched_section: str | None = None
        for section_name, pattern in _SECTION_HEADERS.items():
            if pattern.match(line):
                matched_section = section_name
                break
        if matched_section:
            current_section = matched_section
            buckets.append((current_section, []))
        else:
            buckets[-1][1].append(line)

    chunks: list[ResumeChunkData] = []
    idx = 0
    for section, lines in buckets:
        if not lines:
            continue
        buffer = ""
        for line in lines:
            candidate = f"{buffer}\n{line}".strip() if buffer else line
            if len(candidate) > max_chunk_chars and buffer:
                chunks.append(ResumeChunkData(section=section, chunk_text=buffer, chunk_index=idx))
                idx += 1
                buffer = line
            else:
                buffer = candidate
        if buffer:
            chunks.append(ResumeChunkData(section=section, chunk_text=buffer, chunk_index=idx))
            idx += 1
    return chunks
