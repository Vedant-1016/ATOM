from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import ConflictError, NotFoundError
from app.db.session import get_db
from app.models.approval import Approval
from app.models.email import EmailDraft
from app.models.resume import Resume
from app.models.user import User
from app.schemas.approval import ApprovalOut, ApproveRequest, RejectRequest
from app.security.approval_guard import ApprovalGuard
from app.security.snapshots import build_email_snapshot
from app.services.approval_service import create_email_send_approval, reject_approval
from app.services.execution_service import ExecutionService

router = APIRouter(tags=["approvals"])


@router.post(
    "/emails/drafts/{draft_id}/request-approval", response_model=ApprovalOut, status_code=201
)
def request_email_approval(
    draft_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    approval = create_email_send_approval(db, user, draft_id)
    return ApprovalOut.model_validate(approval)


@router.get("/approvals", response_model=list[ApprovalOut])
def list_approvals(
    status: str | None = None,
    action_type: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Approval).where(Approval.user_id == user.id)
    if status:
        stmt = stmt.where(Approval.status == status)
    if action_type:
        stmt = stmt.where(Approval.action_type == action_type)
    rows = db.scalars(stmt.order_by(Approval.created_at.desc())).all()
    return [ApprovalOut.model_validate(r) for r in rows]


@router.get("/approvals/{approval_id}", response_model=ApprovalOut)
def get_approval(
    approval_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appr = db.scalar(
        select(Approval).where(Approval.id == approval_id, Approval.user_id == user.id)
    )
    if not appr:
        raise NotFoundError("Approval not found.")
    return ApprovalOut.model_validate(appr)


@router.post("/approvals/{approval_id}/approve", response_model=ApprovalOut)
def approve_action(
    approval_id: str,
    payload: ApproveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appr = db.get(Approval, approval_id)
    if not appr:
        raise NotFoundError("Approval not found.")

    if appr.action_type == "email_send":
        draft = db.get(EmailDraft, appr.entity_id)
        if not draft:
            raise ConflictError("Target email draft no longer exists.")
        resume = db.get(Resume, draft.resume_id) if draft.resume_id else None
        live_snapshot = build_email_snapshot(draft, resume)
        token = ApprovalGuard.verify_and_consume(
            db,
            user=user,
            approval_id=approval_id,
            expected_scope="email_send",
            client_snapshot_hash=payload.snapshot_hash,
            live_snapshot=live_snapshot,
            confirm=payload.confirm,
        )
        ExecutionService.execute_email_send(db, user, token)
    else:
        raise ConflictError(f"Unsupported action_type for single approve: {appr.action_type}")

    db.refresh(appr)
    return ApprovalOut.model_validate(appr)


@router.post("/approvals/{approval_id}/reject", response_model=ApprovalOut)
def reject_action(
    approval_id: str,
    payload: RejectRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appr = reject_approval(db, user, approval_id, reason=payload.reason)
    return ApprovalOut.model_validate(appr)


@router.post("/approvals/expire-stale")
def expire_stale_approvals(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    now = datetime.now(UTC)
    pending = db.scalars(
        select(Approval).where(Approval.user_id == user.id, Approval.status == "pending")
    ).all()
    expired = 0
    for appr in pending:
        exp = appr.expires_at if appr.expires_at.tzinfo else appr.expires_at.replace(tzinfo=UTC)
        if exp <= now:
            appr.status = "expired"
            expired += 1
    db.commit()
    return {"expired_count": expired}
