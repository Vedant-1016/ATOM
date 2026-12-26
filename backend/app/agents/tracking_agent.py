from __future__ import annotations

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.email_agent import ColdEmailAgent
from app.integrations.gmail.base import GmailDraftClient
from app.integrations.gmail.factory import get_gmail_draft_client
from app.models.application import Application
from app.models.email import EmailDraft, EmailThread
from app.models.intelligence import Notification
from app.models.user import User
from app.services.audit_service import log_activity


class SyncSummary(BaseModel):
    threads_synced: int = 0
    replies_classified: int = 0
    applications_updated: int = 0
    notifications_created: int = 0


def classify_reply_text(subject: str, snippet: str) -> str:
    """Deterministically classify recruitment-related email thread replies."""
    text = f"{subject} {snippet}".lower()
    if any(w in text for w in ("out of office", "auto-reply", "automatic reply", "vacation")):
        return "auto_reply"
    if any(w in text for w in ("offer letter", "pleased to offer", "extending an offer")):
        return "offer"
    if any(
        w in text
        for w in (
            "interview",
            "technical screen",
            "schedule a call",
            "coding challenge",
            "availability for a chat",
        )
    ):
        return "interview_invite"
    if any(
        w in text
        for w in (
            "unfortunately",
            "not moving forward",
            "other candidates",
            "regret to inform",
            "decided not to proceed",
        )
    ):
        return "rejection"
    if any(
        w in text
        for w in ("thank you for reaching out", "happy to connect", "sounds great", "love to")
    ):
        return "reply_positive"
    if any(w in text for w in ("received your application", "under review", "application status")):
        return "reply_neutral"
    return "unrelated"


def _lifecycle_for_classification(classification: str) -> str | None:
    return {
        "interview_invite": "interview_scheduled",
        "offer": "offer_received",
        "rejection": "rejected",
        "reply_positive": "response_received",
        "reply_neutral": "response_received",
    }.get(classification)


class ApplicationTrackingAgent:
    """Agent G: Tracks thread replies & prepares follow-up drafts (NEVER auto-sends)."""

    def sync_threads(
        self,
        db: Session,
        user: User,
        *,
        gmail_client: GmailDraftClient | None = None,
    ) -> SyncSummary:
        client = gmail_client or get_gmail_draft_client(db, user_id=user.id)
        remote_threads = client.list_threads(max_results=30)
        summary = SyncSummary()
        now = datetime.now(UTC)

        for msg in remote_threads:
            classification = classify_reply_text(msg.subject, msg.snippet)
            thread = db.scalar(
                select(EmailThread).where(
                    EmailThread.user_id == user.id,
                    EmailThread.gmail_thread_id == msg.thread_id,
                )
            )
            linked_draft = db.scalar(
                select(EmailDraft).where(
                    EmailDraft.user_id == user.id,
                    EmailDraft.gmail_thread_id == msg.thread_id,
                )
            )
            linked_app: Application | None = None
            if linked_draft and linked_draft.job_opening_id:
                linked_app = db.scalar(
                    select(Application).where(
                        Application.user_id == user.id,
                        Application.job_opening_id == linked_draft.job_opening_id,
                    )
                )

            if thread:
                thread.classification = classification
                thread.summary = msg.snippet[:500]
                thread.last_sender = msg.sender
                thread.message_count = msg.message_count
                thread.last_synced_at = now
                thread.needs_follow_up = classification == "reply_positive"
            else:
                thread = EmailThread(
                    user_id=user.id,
                    gmail_thread_id=msg.thread_id,
                    company_id=linked_draft.company_id if linked_draft else None,
                    application_id=linked_app.id if linked_app else None,
                    email_draft_id=linked_draft.id if linked_draft else None,
                    subject=msg.subject or "(No subject)",
                    last_sender=msg.sender,
                    last_message_at=now,
                    message_count=msg.message_count,
                    classification=classification,
                    summary=msg.snippet[:500],
                    needs_follow_up=classification == "reply_positive",
                    last_synced_at=now,
                )
                db.add(thread)

            summary.threads_synced += 1
            if classification != "unrelated":
                summary.replies_classified += 1
                new_state = _lifecycle_for_classification(classification)
                if linked_app and new_state:
                    linked_app.lifecycle_status = new_state
                    linked_app.response_received_at = now
                    if new_state == "interview_scheduled":
                        linked_app.interview_at = now
                    summary.applications_updated += 1

                db.add(
                    Notification(
                        user_id=user.id,
                        notification_type="email_reply",
                        title=f"Recruiter Update: {classification.replace('_', ' ').title()}",
                        body=f"{msg.subject}: {msg.snippet[:200]}",
                        entity_type="email_thread",
                        entity_id=msg.thread_id,
                    )
                )
                summary.notifications_created += 1

        log_activity(
            db,
            user_id=user.id,
            actor_type="agent",
            actor_name="Agent G (Application Tracking)",
            event_type="email_threads_synced",
            summary=(
                f"Synced {summary.threads_synced} thread(s), "
                f"{summary.replies_classified} recruitment reply(ies)."
            ),
            details=summary.model_dump(),
        )
        db.commit()
        return summary

    def prepare_follow_up_drafts(
        self,
        db: Session,
        user: User,
        *,
        older_than_days: int = 7,
    ) -> list[EmailDraft]:
        """Prepare DRAFT-ONLY follow-ups for stale sent emails (never sends automatically!)."""
        cutoff = datetime.now(UTC) - timedelta(days=older_than_days)
        sent_drafts = db.scalars(
            select(EmailDraft).where(
                EmailDraft.user_id == user.id,
                EmailDraft.status == "sent",
                EmailDraft.sent_at.is_not(None),
            )
        ).all()

        agent_e = ColdEmailAgent()
        created: list[EmailDraft] = []
        for draft in sent_drafts:
            sent_at = draft.sent_at
            if sent_at is None:
                continue
            if sent_at.tzinfo is None:
                sent_at = sent_at.replace(tzinfo=UTC)
            if sent_at > cutoff:
                continue
            already_has_followup = db.scalar(
                select(EmailDraft).where(
                    EmailDraft.user_id == user.id,
                    EmailDraft.parent_draft_id == draft.id,
                )
            )
            if already_has_followup or not draft.recipient_contact_id:
                continue
            fu = agent_e.generate_draft(
                db,
                user,
                company_id=draft.company_id,
                recipient_contact_id=draft.recipient_contact_id,
                email_type="follow_up",
                job_opening_id=draft.job_opening_id,
                resume_id=draft.resume_id,
                parent_draft_id=draft.id,
            )
            db.add(
                Notification(
                    user_id=user.id,
                    notification_type="follow_up_due",
                    title=f"Follow-up draft ready for {draft.to_email}",
                    body="Prepared as a local draft only. Review and approve before sending.",
                    entity_type="email_draft",
                    entity_id=fu.id,
                )
            )
            created.append(fu)
        db.commit()
        return created
