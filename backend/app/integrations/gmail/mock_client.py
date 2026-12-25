from __future__ import annotations

import secrets

from app.core.exceptions import AtomError
from app.integrations.gmail.base import GmailDraftClient, GmailDraftResult, GmailThreadMessage


class MockGmailClient(GmailDraftClient):
    """Safe offline Gmail adapter used in dev/CI — never touches any real Gmail account."""

    def __init__(self, *, fail_draft: bool = False) -> None:
        self.fail_draft = fail_draft
        self.created_drafts: list[dict[str, object]] = []
        self.threads: list[GmailThreadMessage] = []

    def create_draft(
        self,
        *,
        to_email: str,
        subject: str,
        body_text: str,
        cc_emails: list[str] | None = None,
        bcc_emails: list[str] | None = None,
        attachment_filename: str | None = None,
        attachment_bytes: bytes | None = None,
    ) -> GmailDraftResult:
        if self.fail_draft:
            raise AtomError(
                "Simulated Gmail draft creation failure.",
                code="gmail_draft_failed",
                status_code=502,
            )
        draft_id = f"mock-draft-{secrets.token_hex(6)}"
        thread_id = f"mock-thread-{secrets.token_hex(6)}"
        self.created_drafts.append(
            {
                "draft_id": draft_id,
                "to_email": to_email,
                "subject": subject,
                "body_text": body_text,
                "cc_emails": cc_emails or [],
                "bcc_emails": bcc_emails or [],
                "attachment_filename": attachment_filename,
                "attachment_size": len(attachment_bytes) if attachment_bytes else 0,
            }
        )
        return GmailDraftResult(draft_id=draft_id, thread_id=thread_id)

    def list_threads(self, *, query: str = "", max_results: int = 20) -> list[GmailThreadMessage]:
        return self.threads[:max_results]
