from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.discovery_agent import DiscoveryRunSummary, JobDiscoveryAgent
from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError, ValidationError
from app.db.session import get_db
from app.models.job import JobPreference
from app.models.user import User
from app.schemas.discovery import (
    DiscoveryRunRequest,
    JobPreferenceCreate,
    JobPreferenceOut,
    JobPreferenceUpdate,
)

router = APIRouter(tags=["discovery"])


@router.get("/preferences", response_model=list[JobPreferenceOut])
def list_preferences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(JobPreference).where(JobPreference.user_id == user.id)).all()
    return [JobPreferenceOut.model_validate(r) for r in rows]


@router.post("/preferences", response_model=JobPreferenceOut, status_code=201)
def create_preference(
    payload: JobPreferenceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    data = payload.model_dump()
    weights = data.get("scoring_weights")
    if weights is not None:
        total = sum(weights.values())
        if abs(total - 1.0) > 0.02:
            raise ValidationError(
                f"Scoring weights must sum to 1.0 (got {total:.3f}).",
                details={"sum": total},
            )
    else:
        data.pop("scoring_weights", None)

    pref = JobPreference(user_id=user.id, **data)
    db.add(pref)
    db.commit()
    db.refresh(pref)
    return JobPreferenceOut.model_validate(pref)


@router.patch("/preferences/{pref_id}", response_model=JobPreferenceOut)
def update_preference(
    pref_id: str,
    payload: JobPreferenceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.scalar(
        select(JobPreference).where(JobPreference.id == pref_id, JobPreference.user_id == user.id)
    )
    if not pref:
        raise NotFoundError("Job preference not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(pref, k, v)
    db.commit()
    db.refresh(pref)
    return JobPreferenceOut.model_validate(pref)


@router.delete("/preferences/{pref_id}", status_code=204)
def delete_preference(
    pref_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = db.scalar(
        select(JobPreference).where(JobPreference.id == pref_id, JobPreference.user_id == user.id)
    )
    if not pref:
        raise NotFoundError("Job preference not found.")
    db.delete(pref)
    db.commit()
    return Response(status_code=204)


@router.post("/discovery/run", response_model=DiscoveryRunSummary)
def run_discovery(
    payload: DiscoveryRunRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return JobDiscoveryAgent().run(db, user, mode=payload.mode)
