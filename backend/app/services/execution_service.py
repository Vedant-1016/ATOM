from __future__ import annotations

import secrets
from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AtomError, ForbiddenError
from app.integrations.gmail.client import build_raw_mime
from app.integrations.gmail.oauth import get_valid_access_token
from app.models.approval import Approval, IdempotencyKey
from app.models.email import EmailDraft
from app.models.resume import Resume
from app.models.user import User
from app.security.approval_guard import AuthorizedExecutionToken
from app.services.audit_service import log_activity
from app.services.storage import get_storage_backend

_GMAIL_API = "https://gmail.googleapis.com/gmail/v1/users/me"

# In-memory sent log for GMAIL_MODE=mock (verified by tests; zero real emails ever sent).
MOCK_SENT_EMAILS: list[dict[str, object]] = []


class ExecutionService:
    """SOLE backend service permitted to execute approved external side effects."""

    @staticmethod
    def _assert_authentic_token(token: object, expected_scope: str) -> AuthorizedExecutionToken:
        if (
            not isinstance(token, AuthorizedExecutionToken)
            or not token.is_authentic()
            or token.permission_scope != expected_scope
        ):
            raise ForbiddenError(
                "External execution blocked: valid ApprovalGuard token required.",
                details={"expected_scope": expected_scope},
            )
        return token

    @classmethod
    def execute_email_send(
        cls,
        db: Session,
        user: User,
        token: AuthorizedExecutionToken,
        *,
        http_client: httpx.Client | None = None,
    ) -> dict[str, object]:
        valid = cls._assert_authentic_token(token, "email_send")
        approval = db.get(Approval, valid.approval_id)
        draft = db.get(EmailDraft, valid.entity_id)
        idem = db.get(IdempotencyKey, valid.idempotency_key)
        if not approval or not draft:
            raise AtomError("Approval or draft missing during execution.", status_code=404)

        settings = get_settings()
        now = datetime.now(UTC)

        attachment_name: str | None = None
        attachment_bytes: bytes | None = None
        if draft.resume_id:
            resume = db.get(Resume, draft.resume_id)
            if resume:
                try:
                    attachment_bytes = get_storage_backend().get_bytes(resume.storage_key)
                    attachment_name = resume.original_filename
                except Exception:
                    attachment_bytes = None
                    attachment_name = None

        try:
            if settings.gmail_mode == "mock":
                message_id = f"mock-sent-{secrets.token_hex(6)}"
                MOCK_SENT_EMAILS.append(
                    {
                        "message_id": message_id,
                        "approval_id": approval.id,
                        "idempotency_key": valid.idempotency_key,
                        "to_email": draft.to_email,
                        "subject": draft.subject,
                        "body_text": draft.body_text,
                        "attachment": attachment_name,
                        "sent_at": now.isoformat(),
                    }
                )
                receipt = {"provider": "mock_gmail", "message_id": message_id}
            else:
                access_token = get_valid_access_token(db, user_id=user.id)
                raw = build_raw_mime(
                    to_email=draft.to_email,
                    subject=draft.subject,
                    body_text=draft.body_text,
                    cc_emails=draft.cc_emails,
                    bcc_emails=draft.bcc_emails,
                    attachment_filename=attachment_name,
                    attachment_bytes=attachment_bytes,
                )
                owns = http_client is None
                client = http_client or httpx.Client(timeout=20.0)
                try:
                    resp = client.post(
                        f"{_GMAIL_API}/messages/send",
                        headers={
                            "Authorization": f"Bearer {access_token}",
                            "Content-Type": "application/json",
                        },
                        json={"raw": raw},
                    )
                    if resp.status_code >= 400:
                        raise AtomError(
                            f"Gmail send API returned HTTP {resp.status_code}.",
                            code="gmail_send_failed",
                            status_code=502,
                        )
                    data = resp.json()
                    receipt = {
                        "provider": "gmail",
                        "message_id": data.get("id"),
                        "thread_id": data.get("threadId"),
                    }
                finally:
                    if owns:
                        client.close()

            approval.status = "executed"
            approval.executed_at = now
            approval.execution_result = receipt
            draft.status = "sent"
            draft.gmail_message_id = str(receipt.get("message_id") or "")
            draft.sent_at = now
            if idem:
                idem.status = "completed"
                idem.response_snapshot = receipt

            log_activity(
                db,
                user_id=user.id,
                actor_type="executor",
                actor_name="ExecutionService",
                event_type="email_sent_approved",
                entity_type="email_draft",
                entity_id=draft.id,
                approval_id=approval.id,
                summary=(
                    f"Executed approved email send to {draft.to_email} ({receipt['provider']})."
                ),
                details=receipt,
            )
            db.commit()
            return receipt
        except Exception as exc:
            approval.status = "failed"
            approval.failure_reason = str(exc)
            if idem:
                idem.status = "failed"
            log_activity(
                db,
                user_id=user.id,
                actor_type="executor",
                actor_name="ExecutionService",
                event_type="email_send_failed",
                entity_type="email_draft",
                entity_id=draft.id,
                approval_id=approval.id,
                severity="error",
                summary=f"Approved email send failed: {exc}",
            )
            db.commit()
            raise
