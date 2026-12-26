from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.models.application import Application, ApplicationAnswer
from app.models.approval import Approval, ApprovalBatch
from app.models.contact import RecruiterContact
from app.models.email import EmailDraft
from app.models.intelligence import Feedback
from app.models.resume import Resume
from app.models.user import User
from app.security.snapshots import (
    build_application_snapshot,
    build_email_snapshot,
    compute_snapshot_hash,
)
from app.services.audit_service import log_activity


def create_email_send_approval(db: Session, user: User, draft_id: str) -> Approval:
    draft = db.scalar(
        select(EmailDraft).where(EmailDraft.id == draft_id, EmailDraft.user_id == user.id)
    )
    if not draft:
        raise NotFoundError("Email draft not found.")
    if draft.status == "sent":
        raise ConflictError("Email draft has already been sent.")

    if draft.recipient_contact_id:
        contact = db.get(RecruiterContact, draft.recipient_contact_id)
        if contact and (contact.do_not_contact or contact.verification_status == "unverified"):
            raise ForbiddenError(
                "Cannot request send approval for an UNVERIFIED or blocked contact."
            )

    # Invalidate any prior stale pending approval for this same draft.
    for old in db.scalars(
        select(Approval).where(
            Approval.entity_type == "email_draft",
            Approval.entity_id == draft.id,
            Approval.status == "pending",
        )
    ).all():
        old.status = "invalidated"

    resume = db.get(Resume, draft.resume_id) if draft.resume_id else None
    snapshot = build_email_snapshot(draft, resume)
    snap_hash = compute_snapshot_hash(snapshot)
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.approval_ttl_email_hours)

    approval = Approval(
        user_id=user.id,
        action_type="email_send",
        permission_scope="email_send",
        entity_type="email_draft",
        entity_id=draft.id,
        title=f"Send email to {draft.to_email}: {draft.subject[:80]}",
        rationale=(
            f"Prepared {draft.email_type.replace('_', ' ')} outreach grounded in your "
            "verified profile and source-backed contact evidence."
        ),
        uncertainty_summary={
            "confidence": draft.confidence,
            "uncertainty_notes": draft.uncertainty_notes,
            "contact_verification": (draft.source_evidence or {}).get(
                "contact_verification_status", "unknown"
            ),
        },
        expected_outcome=(
            f"Dispatches this exact email once to {draft.to_email} "
            f"via {settings.gmail_mode} adapter and updates lifecycle status to 'sent'."
        ),
        action_snapshot=snapshot,
        snapshot_hash=snap_hash,
        status="pending",
        idempotency_key=f"email_send:{draft.id}:{secrets.token_hex(8)}",
        expires_at=expires_at,
    )
    db.add(approval)
    db.flush()

    draft.status = "awaiting_approval"
    draft.approval_id = approval.id

    log_activity(
        db,
        user_id=user.id,
        actor_type="agent",
        actor_name="ApprovalService",
        event_type="approval_requested",
        entity_type="approval",
        entity_id=approval.id,
        approval_id=approval.id,
        summary=f"Requested human approval to send email to {draft.to_email}.",
        details={"snapshot_hash": snap_hash, "expires_at": expires_at.isoformat()},
    )
    db.commit()
    db.refresh(approval)
    return approval


def reject_approval(
    db: Session, user: User, approval_id: str, reason: str | None = None
) -> Approval:
    approval = db.scalar(
        select(Approval).where(Approval.id == approval_id, Approval.user_id == user.id)
    )
    if not approval:
        raise NotFoundError("Approval not found.")
    if approval.status != "pending":
        raise ConflictError(f"Only pending approvals can be rejected (status: {approval.status}).")

    approval.status = "rejected"
    approval.decided_at = datetime.now(UTC)
    approval.decision_note = reason

    if approval.entity_type == "email_draft":
        draft = db.get(EmailDraft, approval.entity_id)
        if draft and draft.status == "awaiting_approval":
            draft.status = "draft_local"
            draft.approval_id = None
    elif approval.entity_type == "application":
        app_row = db.get(Application, approval.entity_id)
        if app_row and app_row.orchestration_state == "AWAITING_APPROVAL":
            app_row.orchestration_state = "PREPARED"
            app_row.lifecycle_status = "application_prepared"

    db.add(
        Feedback(
            user_id=user.id,
            target_type="approval",
            target_id=approval.id,
            signal="reject",
            comment=reason,
            before_state={"action_type": approval.action_type, "title": approval.title},
            after_state={"status": "rejected"},
        )
    )
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="approval_rejected",
        entity_type="approval",
        entity_id=approval.id,
        approval_id=approval.id,
        summary=f"Rejected approval '{approval.title}'.{f' Reason: {reason}' if reason else ''}",
    )
    db.commit()
    db.refresh(approval)
    return approval


def create_application_submit_approval(
    db: Session,
    user: User,
    application_id: str,
    *,
    batch_id: str | None = None,
) -> Approval:
    app_row = db.scalar(
        select(Application).where(Application.id == application_id, Application.user_id == user.id)
    )
    if not app_row:
        raise NotFoundError("Application not found.")
    if app_row.lifecycle_status == "application_submitted":
        raise ConflictError("Application has already been submitted.")
    if app_row.handoff_required:
        raise ForbiddenError(
            "Cannot request submission approval while OTP/CAPTCHA/login handoff is required.",
            details={"reason": app_row.handoff_reason},
        )

    answers = db.scalars(
        select(ApplicationAnswer).where(ApplicationAnswer.application_id == app_row.id)
    ).all()
    unresolved = [
        a.field_label
        for a in answers
        if a.is_required and a.needs_user_input and not (a.user_confirmed_value or "").strip()
    ]
    if unresolved:
        raise ValidationError(
            "Resolve all flagged required questions before requesting approval.",
            details={"unresolved_fields": unresolved},
        )

    for old in db.scalars(
        select(Approval).where(
            Approval.entity_type == "application",
            Approval.entity_id == app_row.id,
            Approval.status == "pending",
        )
    ).all():
        old.status = "invalidated"

    resume = db.get(Resume, app_row.resume_id) if app_row.resume_id else None
    snapshot = build_application_snapshot(app_row, list(answers), resume)
    snap_hash = compute_snapshot_hash(snapshot)
    settings = get_settings()
    expires_at = datetime.now(UTC) + timedelta(hours=settings.approval_ttl_app_hours)

    approval = Approval(
        user_id=user.id,
        batch_id=batch_id,
        action_type="application_submit",
        permission_scope="application_submit",
        entity_type="application",
        entity_id=app_row.id,
        title=f"Submit {app_row.portal_type} application ({app_row.application_url[:60]})",
        rationale="All required application fields are verified and no CAPTCHA/OTP gate is active.",
        uncertainty_summary={"unresolved_required": 0, "handoff_required": False},
        expected_outcome=(
            f"Submits this exact snapshot once via {settings.browser_submit_mode} runner "
            "and captures confirmation ID."
        ),
        action_snapshot=snapshot,
        snapshot_hash=snap_hash,
        status="pending",
        idempotency_key=f"application_submit:{app_row.id}:{secrets.token_hex(8)}",
        expires_at=expires_at,
    )
    db.add(approval)
    db.flush()
    app_row.orchestration_state = "AWAITING_APPROVAL"
    app_row.lifecycle_status = "awaiting_approval"

    log_activity(
        db,
        user_id=user.id,
        actor_type="agent",
        actor_name="ApprovalService",
        event_type="application_approval_requested",
        entity_type="approval",
        entity_id=approval.id,
        approval_id=approval.id,
        summary=f"Requested submission approval for application {app_row.id}.",
        details={"batch_id": batch_id, "snapshot_hash": snap_hash},
    )
    db.commit()
    db.refresh(approval)
    return approval


def create_application_batch(
    db: Session,
    user: User,
    *,
    title: str,
    application_ids: list[str],
) -> tuple[ApprovalBatch, list[Approval]]:
    unique_ids = list(dict.fromkeys(application_ids))
    settings = get_settings()
    batch = ApprovalBatch(
        user_id=user.id,
        batch_type="application_submit",
        title=title,
        item_count=len(unique_ids),
        status="pending",
        expires_at=datetime.now(UTC) + timedelta(hours=settings.approval_ttl_app_hours),
    )
    db.add(batch)
    db.flush()

    created: list[Approval] = []
    for app_id in unique_ids:
        created.append(create_application_submit_approval(db, user, app_id, batch_id=batch.id))
    db.refresh(batch)
    return batch, created
