from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.db.session import get_db
from app.models.user import User
from app.schemas.career import PauseRequest, SystemSettingsOut
from app.services.audit_service import log_activity

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=SystemSettingsOut)
def get_system_settings(user: User = Depends(get_current_user)) -> SystemSettingsOut:
    s = get_settings()
    return SystemSettingsOut(
        app_env=s.app_env,
        llm_mode=s.llm_mode,
        llm_base_url=s.llm_base_url,
        llm_model_primary=s.llm_model_primary,
        llm_model_light=s.llm_model_light,
        embedding_mode=s.embedding_mode,
        embedding_model=s.embedding_model,
        embedding_dim=s.embedding_dim,
        storage_backend=s.storage_backend,
        discovery_mode=s.discovery_mode,
        gmail_mode=s.gmail_mode,
        browser_submit_mode=s.browser_submit_mode,
        automation_paused=user.automation_paused,
        automation_paused_reason=user.automation_paused_reason,
    )


@router.post("/automation/pause")
def pause_automation(
    payload: PauseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    db_user = db.get(User, user.id)
    assert db_user is not None
    db_user.automation_paused = True
    db_user.automation_paused_reason = payload.reason
    db_user.automation_paused_at = datetime.now(UTC)
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="automation_paused",
        entity_type="user",
        entity_id=user.id,
        severity="warning",
        summary=f"Automation paused: {payload.reason}",
    )
    db.commit()
    return {"automation_paused": True, "reason": payload.reason}


@router.post("/automation/resume")
def resume_automation(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    db_user = db.get(User, user.id)
    assert db_user is not None
    db_user.automation_paused = False
    db_user.automation_paused_reason = None
    db_user.automation_paused_at = None
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="automation_resumed",
        entity_type="user",
        entity_id=user.id,
        summary="Automation resumed by user.",
    )
    db.commit()
    return {"automation_paused": False}
