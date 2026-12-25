from __future__ import annotations

import secrets
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.models.approval import Approval
from app.models.contact import RecruiterContact
from app.models.email import EmailDraft
from app.models.intelligence import Feedback
from app.models.resume import Resume
from app.models.user import User
from app.security.snapshots import build_email_snapshot, compute_snapshot_hash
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
