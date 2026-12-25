from __future__ import annotations

import hashlib
import json
from typing import Any

from app.models.application import Application, ApplicationAnswer
from app.models.email import EmailDraft
from app.models.resume import Resume


def canonical_json(data: dict[str, Any]) -> str:
    """Deterministic sorted-key compact UTF-8 JSON for cryptographic snapshot hashing."""
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def compute_snapshot_hash(snapshot: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(snapshot).encode("utf-8")).hexdigest()


def build_email_snapshot(draft: EmailDraft, resume: Resume | None = None) -> dict[str, Any]:
    """Bind approval strictly to exact recipient, cc/bcc, subject, body, draft ID, and resume."""
    return {
        "action": "email_send",
        "draft_id": draft.id,
        "draft_version": draft.version,
        "gmail_draft_id": draft.gmail_draft_id or "",
        "to_email": draft.to_email.strip().lower(),
        "cc_emails": sorted(e.strip().lower() for e in (draft.cc_emails or [])),
        "bcc_emails": sorted(e.strip().lower() for e in (draft.bcc_emails or [])),
        "subject": draft.subject,
        "body_text": draft.body_text,
        "resume_id": resume.id if resume else "",
        "attachment_filename": resume.original_filename if resume else "",
        "attachment_sha256": resume.file_sha256 if resume else "",
    }


def build_application_snapshot(
    application: Application,
    answers: list[ApplicationAnswer],
    resume: Resume | None = None,
) -> dict[str, Any]:
    """Bind approval strictly to portal URL, resume SHA-256, and every exact field answer."""
    ordered_answers = [
        {
            "field_key": a.field_key,
            "field_label": a.field_label,
            "value": (
                a.user_confirmed_value
                if a.user_confirmed_value is not None
                else (a.proposed_value or "")
            ),
        }
        for a in sorted(answers, key=lambda row: row.field_key)
    ]
    return {
        "action": "application_submit",
        "application_id": application.id,
        "application_version": application.version,
        "job_opening_id": application.job_opening_id,
        "portal_type": application.portal_type,
        "application_url": application.application_url,
        "resume_id": resume.id if resume else "",
        "resume_sha256": resume.file_sha256 if resume else "",
        "answers": ordered_answers,
    }
