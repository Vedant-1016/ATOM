from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.email_agent import ColdEmailAgent
from app.api.deps import get_current_user
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.session import get_db
from app.integrations.gmail.factory import get_gmail_draft_client
from app.models.approval import Approval
from app.models.contact import RecruiterContact
from app.models.email import EmailDraft, EmailThread
from app.models.resume import Resume
from app.models.user import User
from app.schemas.outreach import EmailDraftGenerateRequest, EmailDraftOut, EmailDraftUpdate
from app.services.audit_service import log_activity
from app.services.storage import get_storage_backend

router = APIRouter(prefix="/emails", tags=["emails"])


def _invalidate_linked_approvals(db: Session, user: User, draft: EmailDraft) -> None:
    """Any post-request edit to a draft invalidates pending/approved approvals immediately."""
    approvals = db.scalars(
        select(Approval).where(
            Approval.entity_type == "email_draft",
            Approval.entity_id == draft.id,
            Approval.status.in_(("pending", "approved")),
        )
    ).all()
    for appr in approvals:
        appr.status = "invalidated"
        log_activity(
            db,
            user_id=user.id,
            actor_type="system",
            actor_name="ApprovalGuard",
            event_type="approval_invalidated_by_mutation",
            entity_type="approval",
            entity_id=appr.id,
            approval_id=appr.id,
            severity="warning",
            summary=f"Approval invalidated because email draft '{draft.subject}' was modified.",
        )
    if approvals and draft.status in {"awaiting_approval", "approved"}:
        draft.status = "draft_local"
        draft.approval_id = None


@router.get("/drafts", response_model=list[EmailDraftOut])
def list_drafts(
    company_id: str | None = None,
    status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(EmailDraft).where(EmailDraft.user_id == user.id)
    if company_id:
        stmt = stmt.where(EmailDraft.company_id == company_id)
    if status:
        stmt = stmt.where(EmailDraft.status == status)
    rows = db.scalars(stmt.order_by(EmailDraft.created_at.desc())).all()
    return [EmailDraftOut.model_validate(r) for r in rows]


@router.post("/drafts/generate", response_model=EmailDraftOut, status_code=201)
def generate_draft(
    payload: EmailDraftGenerateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = ColdEmailAgent().generate_draft(
        db,
        user,
        company_id=payload.company_id,
        recipient_contact_id=payload.recipient_contact_id,
        email_type=payload.email_type,
        job_opening_id=payload.job_opening_id,
        resume_id=payload.resume_id,
    )
    return EmailDraftOut.model_validate(draft)


@router.get("/drafts/{draft_id}", response_model=EmailDraftOut)
def get_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user.id)
    )
    if not draft:
        raise NotFoundError("Email draft not found.")
    return EmailDraftOut.model_validate(draft)


@router.patch("/drafts/{draft_id}", response_model=EmailDraftOut)
def update_draft(
    draft_id: str,
    payload: EmailDraftUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user.id)
    )
    if not draft:
        raise NotFoundError("Email draft not found.")
    if draft.status == "sent":
        raise ForbiddenError("Sent emails cannot be modified.")

    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return EmailDraftOut.model_validate(draft)

    for k, v in updates.items():
        setattr(draft, k, v)
    draft.version += 1
    _invalidate_linked_approvals(db, user, draft)
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="email_draft_edited",
        entity_type="email_draft",
        entity_id=draft.id,
        summary=f"Edited email draft '{draft.subject}' (v{draft.version}).",
    )
    db.commit()
    db.refresh(draft)
    return EmailDraftOut.model_validate(draft)


@router.delete("/drafts/{draft_id}", status_code=204)
def delete_draft(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user.id)
    )
    if not draft:
        raise NotFoundError("Email draft not found.")
    if draft.status == "sent":
        raise ForbiddenError("Sent emails cannot be deleted.")
    _invalidate_linked_approvals(db, user, draft)
    db.delete(draft)
    db.commit()
    return Response(status_code=204)


@router.post("/drafts/{draft_id}/save-to-gmail", response_model=EmailDraftOut)
def save_draft_to_gmail(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user.id)
    )
    if not draft:
        raise NotFoundError("Email draft not found.")
    if draft.status == "sent":
        raise ForbiddenError("Cannot re-draft an already sent email.")

    # Double-check recipient verification before pushing to Gmail Drafts.
    if draft.recipient_contact_id:
        contact = db.get(RecruiterContact, draft.recipient_contact_id)
        if contact and (contact.do_not_contact or contact.verification_status == "unverified"):
            raise ForbiddenError("Cannot create Gmail draft for unverified/blocked recipient.")

    attachment_name: str | None = None
    attachment_bytes: bytes | None = None
    if draft.resume_id:
        resume = db.get(Resume, draft.resume_id)
        if resume:
            try:
                attachment_bytes = get_storage_backend().get_bytes(resume.storage_key)
                attachment_name = resume.original_filename
            except Exception:
                # Proceed without crashing if dev storage file was moved; log warning.
                attachment_bytes = None
                attachment_name = None

    client = get_gmail_draft_client(db, user_id=user.id)
    result = client.create_draft(
        to_email=draft.to_email,
        subject=draft.subject,
        body_text=draft.body_text,
        cc_emails=draft.cc_emails,
        bcc_emails=draft.bcc_emails,
        attachment_filename=attachment_name,
        attachment_bytes=attachment_bytes,
    )
    draft.gmail_draft_id = result.draft_id
    draft.gmail_thread_id = result.thread_id
    draft.gmail_message_id = result.message_id
    draft.status = "draft_gmail"

    log_activity(
        db,
        user_id=user.id,
        actor_type="system",
        actor_name="GmailDrafts",
        event_type="gmail_draft_created",
        entity_type="email_draft",
        entity_id=draft.id,
        summary=f"Saved draft '{draft.subject}' to Gmail Drafts (NOT sent).",
        details={"gmail_draft_id": result.draft_id, "attachment": attachment_name},
    )
    db.commit()
    db.refresh(draft)
    return EmailDraftOut.model_validate(draft)


@router.get("/threads")
def list_email_threads(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = db.scalars(
        select(EmailThread)
        .where(EmailThread.user_id == user.id)
        .order_by(EmailThread.last_message_at.desc())
    ).all()
    return [
        {
            "id": r.id,
            "gmail_thread_id": r.gmail_thread_id,
            "subject": r.subject,
            "classification": r.classification,
            "summary": r.summary,
            "needs_follow_up": r.needs_follow_up,
        }
        for r in rows
    ]
