from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.matching_agent import JobMatchingAgent
from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.career import CareerTrack
from app.models.company import Company
from app.models.intelligence import Feedback
from app.models.job import JobMatch, JobOpening
from app.models.resume import Resume
from app.models.user import User
from app.schemas.matching import EvaluateJobRequest, JobMatchOut, MatchOverrideRequest
from app.services.audit_service import log_activity

router = APIRouter(tags=["matching"])


def _to_out(db: Session, match: JobMatch) -> JobMatchOut:
    job = db.get(JobOpening, match.job_opening_id)
    company = db.get(Company, job.company_id) if job else None
    resume = db.get(Resume, match.recommended_resume_id) if match.recommended_resume_id else None
    return JobMatchOut(
        id=match.id,
        job_opening_id=match.job_opening_id,
        job_title=job.title if job else "Unknown",
        company_name=company.name if company else "Unknown",
        job_status=job.status if job else "unknown",
        career_track_id=match.career_track_id,
        recommended_resume_id=match.recommended_resume_id,
        recommended_resume_label=resume.label if resume else None,
        overall_score=match.overall_score,
        score_breakdown=match.score_breakdown or {},
        semantic_similarity=match.semantic_similarity,
        eligibility_passed=match.eligibility_passed,
        eligibility_concerns=match.eligibility_concerns or [],
        match_reasons=match.match_reasons or [],
        missing_skills=match.missing_skills or [],
        recommended_action=match.recommended_action,
        confidence=match.confidence,
        uncertainty_notes=match.uncertainty_notes,
        scoring_weights_snapshot=match.scoring_weights_snapshot or {},
        model_used=match.model_used,
        evaluated_at=match.evaluated_at,
        user_override_status=match.user_override_status,
    )


@router.get("/matches", response_model=list[JobMatchOut])
def list_matches(
    recommended_action: str | None = None,
    eligibility_passed: bool | None = None,
    min_score: float = Query(default=0.0, ge=0.0, le=100.0),
    limit: int = Query(default=50, ge=1, le=200),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(JobMatch).where(
        JobMatch.user_id == user.id,
        JobMatch.overall_score >= min_score,
    )
    if recommended_action:
        stmt = stmt.where(JobMatch.recommended_action == recommended_action)
    if eligibility_passed is not None:
        stmt = stmt.where(JobMatch.eligibility_passed.is_(eligibility_passed))
    rows = db.scalars(stmt.order_by(JobMatch.overall_score.desc()).limit(limit)).all()
    return [_to_out(db, m) for m in rows]


@router.post("/jobs/{job_id}/re-evaluate", response_model=JobMatchOut)
def re_evaluate_job(
    job_id: str,
    payload: EvaluateJobRequest | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(JobOpening, job_id)
    if not job:
        raise NotFoundError("Job opening not found.")
    track: CareerTrack | None = None
    if payload and payload.career_track_id:
        track = db.scalar(
            select(CareerTrack).where(
                CareerTrack.id == payload.career_track_id,
                CareerTrack.user_id == user.id,
            )
        )
        if not track:
            raise NotFoundError("Career track not found.")
    match = JobMatchingAgent().evaluate_job(db, user, job, track=track)
    db.commit()
    db.refresh(match)
    return _to_out(db, match)


@router.post("/matching/evaluate-all", response_model=list[JobMatchOut])
def evaluate_all_matches(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    matches = JobMatchingAgent().evaluate_all_active(db, user)
    return [_to_out(db, m) for m in matches]


@router.patch("/matches/{match_id}/override", response_model=JobMatchOut)
def override_match(
    match_id: str,
    payload: MatchOverrideRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    match = db.scalar(select(JobMatch).where(JobMatch.id == match_id, JobMatch.user_id == user.id))
    if not match:
        raise NotFoundError("Job match not found.")
    before = match.user_override_status or match.recommended_action
    match.user_override_status = payload.override_status

    db.add(
        Feedback(
            user_id=user.id,
            target_type="job_match",
            target_id=match.id,
            signal=f"override_{payload.override_status}",
            comment=payload.comment,
            before_state={"action": before, "score": match.overall_score},
            after_state={"override_status": payload.override_status},
        )
    )
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="match_overridden",
        entity_type="job_match",
        entity_id=match.id,
        summary=f"Overrode match decision from '{before}' to '{payload.override_status}'.",
    )
    db.commit()
    db.refresh(match)
    return _to_out(db, match)
