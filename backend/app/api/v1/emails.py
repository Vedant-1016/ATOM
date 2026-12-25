from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.email_agent import ColdEmailAgent
from app.api.deps import get_current_user
from app.core.exceptions import ForbiddenError, NotFoundError
from app.db.session import get_db
from app.models.approval import Approval
from app.models.email import EmailDraft
from app.models.user import User
from app.schemas.outreach import EmailDraftGenerateRequest, EmailDraftOut, EmailDraftUpdate
from app.services.audit_service import log_activity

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
