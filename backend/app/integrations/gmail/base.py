from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class GmailDraftResult:
    draft_id: str
    thread_id: str | None = None
    message_id: str | None = None


@dataclass
class GmailThreadMessage:
    thread_id: str
    subject: str
    sender: str
    snippet: str
    received_at: str
    message_count: int = 1
    metadata: dict[str, str] = field(default_factory=dict)


class GmailDraftClient(ABC):
    """Drafts & read-only Gmail interface. Sending is intentionally segregated for Phase 6."""

    @abstractmethod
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
        raise NotImplementedError

    @abstractmethod
    def list_threads(self, *, query: str = "", max_results: int = 20) -> list[GmailThreadMessage]:
        raise NotImplementedError
