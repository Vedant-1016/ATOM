from __future__ import annotations

import base64
from email.message import EmailMessage

import httpx

from app.core.exceptions import AtomError
from app.integrations.gmail.base import GmailDraftClient, GmailDraftResult, GmailThreadMessage

_GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"


def build_raw_mime(
    *,
    to_email: str,
    subject: str,
    body_text: str,
    cc_emails: list[str] | None = None,
    bcc_emails: list[str] | None = None,
    attachment_filename: str | None = None,
    attachment_bytes: bytes | None = None,
) -> str:
    msg = EmailMessage()
    msg["To"] = to_email
    if cc_emails:
        msg["Cc"] = ", ".join(cc_emails)
    if bcc_emails:
        msg["Bcc"] = ", ".join(bcc_emails)
    msg["Subject"] = subject
    msg.set_content(body_text)
    if attachment_filename and attachment_bytes:
        msg.add_attachment(
            attachment_bytes,
            maintype="application",
            subtype="pdf",
            filename=attachment_filename,
        )
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


class GmailClient(GmailDraftClient):
    """REST client for Gmail Drafts & read-only thread sync using OAuth bearer token."""

    def __init__(self, access_token: str, *, http_client: httpx.Client | None = None) -> None:
        self._access_token = access_token
        self._http_client = http_client

    def _headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }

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
        raw = build_raw_mime(
            to_email=to_email,
            subject=subject,
            body_text=body_text,
            cc_emails=cc_emails,
            bcc_emails=bcc_emails,
            attachment_filename=attachment_filename,
            attachment_bytes=attachment_bytes,
        )
        owns = self._http_client is None
        client = self._http_client or httpx.Client(timeout=20.0)
        try:
            resp = client.post(
                f"{_GMAIL_API}/drafts",
                headers=self._headers(),
                json={"message": {"raw": raw}},
            )
            if resp.status_code >= 400:
                raise AtomError(
                    f"Gmail draft creation failed (HTTP {resp.status_code}).",
                    code="gmail_draft_failed",
                    status_code=502,
                )
            data = resp.json()
            msg = data.get("message") or {}
            return GmailDraftResult(
                draft_id=data["id"],
                thread_id=msg.get("threadId"),
                message_id=msg.get("id"),
            )
        except httpx.HTTPError as exc:
            raise AtomError(
                f"Gmail draft network error: {exc}",
                code="gmail_draft_failed",
                status_code=502,
            ) from exc
        finally:
            if owns:
                client.close()

    def list_threads(self, *, query: str = "", max_results: int = 20) -> list[GmailThreadMessage]:
        owns = self._http_client is None
        client = self._http_client or httpx.Client(timeout=20.0)
        try:
            params: dict[str, object] = {"maxResults": max_results}
            if query:
                params["q"] = query
            resp = client.get(f"{_GMAIL_API}/threads", headers=self._headers(), params=params)
            if resp.status_code >= 400:
                raise AtomError(
                    f"Gmail thread sync failed (HTTP {resp.status_code}).",
                    code="gmail_sync_failed",
                    status_code=502,
                )
            items = resp.json().get("threads") or []
            return [
                GmailThreadMessage(
                    thread_id=t["id"],
                    subject="",
                    sender="",
                    snippet=t.get("snippet", ""),
                    received_at="",
                )
                for t in items
            ]
        finally:
            if owns:
                client.close()
