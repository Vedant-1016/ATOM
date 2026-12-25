from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.company import Company
from app.models.job import JobOpening
from app.models.user import User
from app.schemas.discovery import JobOpeningOut, JobStatusUpdate
from app.services.audit_service import log_activity
from app.services.liveness import check_job_liveness

router = APIRouter(prefix="/jobs", tags=["jobs"])


def _to_out(job: JobOpening, company: Company | None) -> JobOpeningOut:
    return JobOpeningOut(
        id=job.id,
        company_id=job.company_id,
        company_name=company.name if company else "Unknown",
        title=job.title,
        description_clean=job.description_clean,
        required_skills=job.required_skills or [],
        preferred_skills=job.preferred_skills or [],
        location_raw=job.location_raw,
        work_mode=job.work_mode,
        job_type=job.job_type,
        compensation_raw=job.compensation_raw,
        posted_at=job.posted_at,
        deadline_at=job.deadline_at,
        apply_url=job.apply_url,
        source_url=job.source_url,
        source_type=job.source_type,
        discovery_mode=job.discovery_mode,
        status=job.status,
        raw_injection_flag=job.raw_injection_flag,
        last_verified_at=job.last_verified_at,
        created_at=job.created_at,
    )


@router.get("", response_model=list[JobOpeningOut])
def list_jobs(
    q: str | None = None,
    status: str | None = None,
    work_mode: str | None = None,
    job_type: str | None = None,
    discovery_mode: str | None = None,
    company_id: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(JobOpening, Company).join(Company, JobOpening.company_id == Company.id)
    if status:
        stmt = stmt.where(JobOpening.status == status)
    if work_mode:
        stmt = stmt.where(JobOpening.work_mode == work_mode)
    if job_type:
        stmt = stmt.where(JobOpening.job_type == job_type)
    if discovery_mode:
        stmt = stmt.where(JobOpening.discovery_mode == discovery_mode)
    if company_id:
        stmt = stmt.where(JobOpening.company_id == company_id)
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                JobOpening.title.ilike(like),
                Company.name.ilike(like),
                JobOpening.description_clean.ilike(like),
            )
        )
    rows = db.execute(stmt.order_by(JobOpening.created_at.desc()).limit(limit)).all()
    return [_to_out(job, company) for job, company in rows]


@router.get("/{job_id}", response_model=JobOpeningOut)
def get_job(job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(JobOpening, job_id)
    if not job:
        raise NotFoundError("Job opening not found.")
    return _to_out(job, db.get(Company, job.company_id))


@router.post("/{job_id}/verify-active")
def verify_job_active(
    job_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(JobOpening, job_id)
    if not job:
        raise NotFoundError("Job opening not found.")
    result = check_job_liveness(
        apply_url=job.apply_url,
        deadline_at=job.deadline_at,
        current_status=job.status,
    )
    job.status = result.status
    job.last_verified_at = datetime.now(UTC)
    log_activity(
        db,
        user_id=user.id,
        actor_type="system",
        actor_name="LivenessChecker",
        event_type="job_liveness_checked",
        entity_type="job_opening",
        entity_id=job.id,
        summary=f"Checked active status for '{job.title}': {result.status} ({result.reason}).",
        source_url=job.apply_url,
    )
    db.commit()
    return {
        "job_id": job.id,
        "status": result.status,
        "reason": result.reason,
        "http_status": result.http_status,
    }


@router.patch("/{job_id}/status", response_model=JobOpeningOut)
def update_job_status(
    job_id: str,
    payload: JobStatusUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(JobOpening, job_id)
    if not job:
        raise NotFoundError("Job opening not found.")
    job.status = payload.status
    job.last_verified_at = datetime.now(UTC)
    db.commit()
    return _to_out(job, db.get(Company, job.company_id))
