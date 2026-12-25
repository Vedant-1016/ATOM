from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.session import get_db
from app.models.governance import ActivityLog
from app.models.user import User
from app.schemas.career import ActivityLogOut

router = APIRouter(prefix="/activity", tags=["activity"])


@router.get("", response_model=list[ActivityLogOut])
def list_activity(
    limit: int = Query(default=50, ge=1, le=200),
    actor_type: str | None = None,
    event_type: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(ActivityLog).where(ActivityLog.user_id == user.id)
    if actor_type:
        stmt = stmt.where(ActivityLog.actor_type == actor_type)
    if event_type:
        stmt = stmt.where(ActivityLog.event_type == event_type)
    rows = db.scalars(stmt.order_by(ActivityLog.created_at.desc()).limit(limit)).all()
    return [ActivityLogOut.model_validate(r) for r in rows]
