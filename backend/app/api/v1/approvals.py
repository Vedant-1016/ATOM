from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import ConflictError, NotFoundError
from app.db.session import get_db
from app.models.application import Application, ApplicationAnswer
from app.models.approval import Approval, ApprovalBatch
from app.models.email import EmailDraft
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import (
    ApprovalBatchOut,
    BatchApprovalCreateRequest,
    BatchApproveRequest,
)
from app.schemas.approval import ApprovalOut, ApproveRequest, RejectRequest
from app.security.approval_guard import ApprovalGuard
from app.security.snapshots import build_application_snapshot, build_email_snapshot
from app.services.approval_service import (
    create_application_batch,
    create_email_send_approval,
    reject_approval,
)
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
    elif appr.action_type == "application_submit":
        app_row = db.get(Application, appr.entity_id)
        if not app_row:
            raise ConflictError("Target application no longer exists.")
        answers = db.scalars(
            select(ApplicationAnswer).where(ApplicationAnswer.application_id == app_row.id)
        ).all()
        resume = db.get(Resume, app_row.resume_id) if app_row.resume_id else None
        live_snapshot = build_application_snapshot(app_row, list(answers), resume)
        token = ApprovalGuard.verify_and_consume(
            db,
            user=user,
            approval_id=approval_id,
            expected_scope="application_submit",
            client_snapshot_hash=payload.snapshot_hash,
            live_snapshot=live_snapshot,
            confirm=payload.confirm,
        )
        ExecutionService.execute_application_submit(db, user, token)
    else:
        raise ConflictError(f"Unsupported action_type for single approve: {appr.action_type}")

    db.refresh(appr)
    return ApprovalOut.model_validate(appr)


@router.get("/approvals/batches", response_model=list[ApprovalBatchOut])
def list_batches(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    batches = db.scalars(
        select(ApprovalBatch)
        .where(ApprovalBatch.user_id == user.id)
        .order_by(ApprovalBatch.created_at.desc())
    ).all()
    out: list[ApprovalBatchOut] = []
    for b in batches:
        items = db.scalars(select(Approval).where(Approval.batch_id == b.id)).all()
        out.append(
            ApprovalBatchOut(
                id=b.id,
                title=b.title,
                item_count=b.item_count,
                status=b.status,
                expires_at=b.expires_at,
                approvals=[
                    {
                        "id": a.id,
                        "entity_id": a.entity_id,
                        "title": a.title,
                        "snapshot_hash": a.snapshot_hash,
                        "status": a.status,
                    }
                    for a in items
                ],
            )
        )
    return out


@router.post("/approvals/batches", response_model=ApprovalBatchOut, status_code=201)
def create_batch(
    payload: BatchApprovalCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    batch, approvals = create_application_batch(
        db, user, title=payload.title, application_ids=payload.application_ids
    )
    return ApprovalBatchOut(
        id=batch.id,
        title=batch.title,
        item_count=batch.item_count,
        status=batch.status,
        expires_at=batch.expires_at,
        approvals=[
            {
                "id": a.id,
                "entity_id": a.entity_id,
                "title": a.title,
                "snapshot_hash": a.snapshot_hash,
                "status": a.status,
            }
            for a in approvals
        ],
    )


@router.post("/approvals/batches/{batch_id}/approve")
def approve_batch(
    batch_id: str,
    payload: BatchApproveRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    batch = db.scalar(
        select(ApprovalBatch).where(ApprovalBatch.id == batch_id, ApprovalBatch.user_id == user.id)
    )
    if not batch:
        raise NotFoundError("Approval batch not found.")

    results: list[dict[str, object]] = []
    executed_count = 0
    for item in payload.items:
        appr = db.scalar(
            select(Approval).where(Approval.id == item.approval_id, Approval.batch_id == batch.id)
        )
        if not appr:
            results.append({"approval_id": item.approval_id, "status": "not_in_batch"})
            continue
        try:
            app_row = db.get(Application, appr.entity_id)
            if not app_row:
                results.append({"approval_id": appr.id, "status": "missing_target"})
                continue
            answers = db.scalars(
                select(ApplicationAnswer).where(ApplicationAnswer.application_id == app_row.id)
            ).all()
            resume = db.get(Resume, app_row.resume_id) if app_row.resume_id else None
            live_snapshot = build_application_snapshot(app_row, list(answers), resume)
            token = ApprovalGuard.verify_and_consume(
                db,
                user=user,
                approval_id=appr.id,
                expected_scope="application_submit",
                client_snapshot_hash=item.snapshot_hash,
                live_snapshot=live_snapshot,
                confirm=payload.confirm,
            )
            ExecutionService.execute_application_submit(db, user, token)
            executed_count += 1
            results.append({"approval_id": appr.id, "status": "executed"})
        except Exception as exc:
            results.append({"approval_id": appr.id, "status": "error", "error": str(exc)})

    batch.status = "executed" if executed_count == batch.item_count else "partially_approved"
    batch.approved_at = datetime.now(UTC)
    db.commit()
    return {"batch_id": batch.id, "status": batch.status, "results": results}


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
