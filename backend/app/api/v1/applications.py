from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.application_agent import JobApplicationAgent
from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.application import Application, ApplicationAnswer
from app.models.approval import Approval
from app.models.company import Company
from app.models.job import JobOpening
from app.models.resume import Resume
from app.models.user import User
from app.schemas.application import (
    ApplicationAnswerOut,
    ApplicationAnswersUpdate,
    ApplicationOut,
    ApplicationPrepareRequest,
    LifecycleUpdateRequest,
)
from app.schemas.approval import ApprovalOut
from app.services.approval_service import create_application_submit_approval
from app.services.audit_service import log_activity

router = APIRouter(prefix="/applications", tags=["applications"])


def _to_out(db: Session, app_row: Application) -> ApplicationOut:
    job = db.get(JobOpening, app_row.job_opening_id)
    company = db.get(Company, job.company_id) if job else None
    resume = db.get(Resume, app_row.resume_id) if app_row.resume_id else None
    answers = db.scalars(
        select(ApplicationAnswer)
        .where(ApplicationAnswer.application_id == app_row.id)
        .order_by(ApplicationAnswer.is_required.desc(), ApplicationAnswer.field_key.asc())
    ).all()
    unresolved = sum(
        1
        for a in answers
        if a.is_required and a.needs_user_input and not (a.user_confirmed_value or "").strip()
    )
    return ApplicationOut(
        id=app_row.id,
        job_opening_id=app_row.job_opening_id,
        job_title=job.title if job else "Unknown",
        company_name=company.name if company else "Unknown",
        resume_id=app_row.resume_id,
        resume_label=resume.label if resume else None,
        portal_type=app_row.portal_type,
        application_url=app_row.application_url,
        lifecycle_status=app_row.lifecycle_status,
        orchestration_state=app_row.orchestration_state,
        external_application_id=app_row.external_application_id,
        confirmation_text=app_row.confirmation_text,
        handoff_required=app_row.handoff_required,
        handoff_reason=app_row.handoff_reason,
        submitted_at=app_row.submitted_at,
        last_error=app_row.last_error,
        version=app_row.version,
        answers=[ApplicationAnswerOut.model_validate(a) for a in answers],
        unresolved_required_count=unresolved,
        created_at=app_row.created_at,
        updated_at=app_row.updated_at,
    )


def _invalidate_app_approvals(db: Session, user: User, app_row: Application) -> None:
    approvals = db.scalars(
        select(Approval).where(
            Approval.entity_type == "application",
            Approval.entity_id == app_row.id,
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
            summary="Invalidated application approval because answers were modified.",
        )
    if approvals and app_row.orchestration_state == "AWAITING_APPROVAL":
        app_row.orchestration_state = "PREPARED"
        app_row.lifecycle_status = "application_prepared"


@router.get("", response_model=list[ApplicationOut])
def list_applications(
    lifecycle_status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Application).where(Application.user_id == user.id)
    if lifecycle_status:
        stmt = stmt.where(Application.lifecycle_status == lifecycle_status)
    rows = db.scalars(stmt.order_by(Application.updated_at.desc())).all()
    return [_to_out(db, r) for r in rows]


@router.get("/{application_id}", response_model=ApplicationOut)
def get_application(
    application_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_row = db.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user.id)
    )
    if not app_row:
        raise NotFoundError("Application not found.")
    return _to_out(db, app_row)


@router.post("/prepare", response_model=ApplicationOut, status_code=201)
def prepare_application(
    payload: ApplicationPrepareRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_row = JobApplicationAgent().prepare_application(
        db, user, job_opening_id=payload.job_opening_id, resume_id=payload.resume_id
    )
    return _to_out(db, app_row)


@router.patch("/{application_id}/answers", response_model=ApplicationOut)
def update_answers(
    application_id: str,
    payload: ApplicationAnswersUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_row = db.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user.id)
    )
    if not app_row:
        raise NotFoundError("Application not found.")

    now = datetime.now(UTC)
    existing = {
        a.field_key: a
        for a in db.scalars(
            select(ApplicationAnswer).where(ApplicationAnswer.application_id == app_row.id)
        ).all()
    }
    for item in payload.answers:
        ans = existing.get(item.field_key)
        if not ans:
            continue
        ans.user_confirmed_value = item.value.strip()
        ans.value_source = "user_input"
        ans.needs_user_input = False if item.value.strip() else ans.is_required
        ans.confirmed_at = now

    app_row.version += 1
    _invalidate_app_approvals(db, user, app_row)
    db.commit()
    db.refresh(app_row)
    return _to_out(db, app_row)


@router.post("/{application_id}/request-approval", response_model=ApprovalOut, status_code=201)
def request_application_approval(
    application_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    appr = create_application_submit_approval(db, user, application_id)
    return ApprovalOut.model_validate(appr)


@router.patch("/{application_id}/lifecycle", response_model=ApplicationOut)
def update_lifecycle(
    application_id: str,
    payload: LifecycleUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    app_row = db.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user.id)
    )
    if not app_row:
        raise NotFoundError("Application not found.")
    app_row.lifecycle_status = payload.lifecycle_status
    db.commit()
    db.refresh(app_row)
    return _to_out(db, app_row)
