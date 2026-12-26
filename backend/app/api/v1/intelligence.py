from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.learning_agent import FeedbackLearningAgent
from app.agents.tracking_agent import ApplicationTrackingAgent, SyncSummary
from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.intelligence import Feedback, LearnedPreference, Notification
from app.models.user import User
from app.services.analytics_service import (
    get_funnel_metrics,
    get_overview_kpis,
    get_token_telemetry,
)

router = APIRouter(tags=["intelligence"])


class FeedbackCreate(BaseModel):
    target_type: str = Field(max_length=64)
    target_id: str = Field(max_length=64)
    signal: str = Field(max_length=50)
    reason_category: str | None = None
    comment: str | None = None


class LearnedPrefUpdate(BaseModel):
    status: Literal["suggested", "active", "disabled"]


# --- Tracking (Agent G) ---
@router.post("/emails/sync", response_model=SyncSummary)
def sync_emails(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return ApplicationTrackingAgent().sync_threads(db, user)


@router.post("/tracking/follow-ups/prepare")
def prepare_follow_ups(
    older_than_days: int = 7,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    created = ApplicationTrackingAgent().prepare_follow_up_drafts(
        db, user, older_than_days=older_than_days
    )
    return {"created_draft_ids": [d.id for d in created], "count": len(created)}


# --- Feedback & Learning (Agent H) ---
@router.post("/feedback", status_code=201)
def submit_feedback(
    payload: FeedbackCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    fb = Feedback(user_id=user.id, **payload.model_dump())
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return {"id": fb.id, "status": "recorded"}


@router.get("/learned-preferences")
def list_learned_preferences(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> list[dict[str, object]]:
    rows = db.scalars(
        select(LearnedPreference)
        .where(LearnedPreference.user_id == user.id)
        .order_by(LearnedPreference.evidence_count.desc())
    ).all()
    return [
        {
            "id": r.id,
            "preference_type": r.preference_type,
            "key": r.key,
            "value": r.value,
            "confidence": r.confidence,
            "evidence_count": r.evidence_count,
            "status": r.status,
        }
        for r in rows
    ]


@router.post("/learned-preferences/run")
def run_learning_agent(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, int]:
    updated = FeedbackLearningAgent().process_feedback(db, user)
    return {"updated_count": len(updated)}


@router.patch("/learned-preferences/{pref_id}")
def update_learned_preference(
    pref_id: str,
    payload: LearnedPrefUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    pref = db.scalar(
        select(LearnedPreference).where(
            LearnedPreference.id == pref_id, LearnedPreference.user_id == user.id
        )
    )
    if not pref:
        raise NotFoundError("Learned preference not found.")
    pref.status = payload.status
    pref.user_reviewed_at = datetime.now(UTC)
    db.commit()
    return {"id": pref.id, "status": pref.status}


@router.delete("/learned-preferences/{pref_id}", status_code=204)
def delete_learned_preference(
    pref_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.scalar(
        select(LearnedPreference).where(
            LearnedPreference.id == pref_id, LearnedPreference.user_id == user.id
        )
    )
    if not pref:
        raise NotFoundError("Learned preference not found.")
    db.delete(pref)
    db.commit()
    return Response(status_code=204)


# --- Notifications ---
@router.get("/notifications")
def list_notifications(
    unread_only: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[dict[str, object]]:
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.is_read.is_(False))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(50)).all()
    return [
        {
            "id": n.id,
            "notification_type": n.notification_type,
            "title": n.title,
            "body": n.body,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_read(
    notif_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, bool]:
    notif = db.scalar(
        select(Notification).where(Notification.id == notif_id, Notification.user_id == user.id)
    )
    if not notif:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    notif.read_at = datetime.now(UTC)
    db.commit()
    return {"is_read": True}


@router.post("/notifications/read-all")
def mark_all_read(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, int]:
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.is_read.is_(False))
    ).all()
    now = datetime.now(UTC)
    for n in rows:
        n.is_read = True
        n.read_at = now
    db.commit()
    return {"marked_read": len(rows)}


@router.post("/notifications/daily-summary", status_code=201)
def generate_daily_summary(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    kpis = get_overview_kpis(db, user)
    body = (
        f"Discovered: {kpis['total_jobs_discovered']} | "
        f"Shortlisted: {kpis['shortlisted_opportunities']} | "
        f"Pending Approvals: {kpis['pending_approvals']} | "
        f"Submitted: {kpis['applications_submitted']} | "
        f"Responses: {kpis['recruiter_responses']}"
    )
    notif = Notification(
        user_id=user.id,
        notification_type="daily_summary",
        title="ATOM Daily Career Summary",
        body=body,
    )
    db.add(notif)
    db.commit()
    db.refresh(notif)
    return {"id": notif.id, "title": notif.title, "body": notif.body}


# --- Analytics ---
@router.get("/analytics/overview")
def analytics_overview(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, int]:
    return get_overview_kpis(db, user)


@router.get("/analytics/funnel")
def analytics_funnel(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    return get_funnel_metrics(db, user)


@router.get("/analytics/tokens")
def analytics_tokens(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    return get_token_telemetry(db, user)
