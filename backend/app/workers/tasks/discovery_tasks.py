from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.discovery_agent import JobDiscoveryAgent
from app.core.exceptions import ForbiddenError
from app.db.session import SessionLocal
from app.models.job import JobOpening
from app.models.user import User
from app.services.liveness import check_job_liveness
from app.workers.celery_app import celery_app


def execute_scheduled_discovery(
    db: Session,
    mode: Literal["company_first", "role_first", "both"] = "both",
) -> dict[str, object]:
    """Core discovery runner shared by Celery workers and unit tests."""
    agent = JobDiscoveryAgent()
    users = db.scalars(select(User).where(User.is_active.is_(True))).all()
    results: list[dict[str, object]] = []
    for user in users:
        if user.automation_paused:
            results.append({"user_id": user.id, "skipped": True, "reason": "automation_paused"})
            continue
        try:
            summary = agent.run(db, user, mode=mode)
            results.append({"user_id": user.id, "skipped": False, "summary": summary.model_dump()})
        except ForbiddenError:
            results.append({"user_id": user.id, "skipped": True, "reason": "automation_paused"})
        except Exception as exc:
            results.append({"user_id": user.id, "skipped": False, "error": str(exc)})
    return {"mode": mode, "results": results}


def execute_liveness_sweep(db: Session, *, limit: int = 100) -> dict[str, int]:
    """Verify deadline/liveness for active job openings."""
    jobs = db.scalars(select(JobOpening).where(JobOpening.status == "active").limit(limit)).all()
    now = datetime.now(UTC)
    checked = 0
    changed = 0
    for job in jobs:
        res = check_job_liveness(
            apply_url=job.apply_url,
            deadline_at=job.deadline_at,
            current_status=job.status,
        )
        job.last_verified_at = now
        checked += 1
        if res.status != job.status:
            job.status = res.status
            changed += 1
    db.commit()
    return {"checked": checked, "changed": changed}


if celery_app is not None:

    @celery_app.task(
        name="atom.discovery.run_scheduled",
        autoretry_for=(Exception,),
        retry_backoff=True,
        max_retries=3,
    )
    def run_scheduled_discovery(mode: Literal["company_first", "role_first", "both"] = "both"):
        with SessionLocal() as db:
            return execute_scheduled_discovery(db, mode=mode)

    @celery_app.task(
        name="atom.discovery.verify_active_jobs",
        autoretry_for=(Exception,),
        retry_backoff=True,
        max_retries=2,
    )
    def verify_active_jobs():
        with SessionLocal() as db:
            return execute_liveness_sweep(db)
