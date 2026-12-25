from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready(db: Session = Depends(get_db)) -> dict[str, object]:
    settings = get_settings()
    db.execute(text("SELECT 1"))
    return {
        "status": "ready",
        "env": settings.app_env,
        "llm_mode": settings.llm_mode,
        "embedding_mode": settings.embedding_mode,
        "storage_backend": settings.storage_backend,
        "gmail_mode": settings.gmail_mode,
        "browser_submit_mode": settings.browser_submit_mode,
    }
