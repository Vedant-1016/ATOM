from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from app.core.logging import redact_value
from app.models.governance import ActivityLog


def log_activity(
    db: Session,
    *,
    user_id: str,
    actor_type: str,
    actor_name: str,
    event_type: str,
    summary: str,
    entity_type: str | None = None,
    entity_id: str | None = None,
    approval_id: str | None = None,
    severity: str = "info",
    details: dict[str, Any] | None = None,
    source_url: str | None = None,
) -> ActivityLog:
    """Append an immutable audit record with automatic secret redaction."""
    entry = ActivityLog(
        user_id=user_id,
        actor_type=actor_type,
        actor_name=actor_name,
        event_type=event_type,
        entity_type=entity_type,
        entity_id=entity_id,
        approval_id=approval_id,
        severity=severity,
        summary=summary,
        details=redact_value(details or {}),
        source_url=source_url,
    )
    db.add(entry)
    return entry
