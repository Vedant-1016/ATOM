from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.career import CareerTrack, Experience, Project, Skill
from app.models.resume import Resume
from app.models.user import User, UserProfile
from app.schemas.auth_profile import OnboardingStatusOut, ProfileOut, ProfileUpdate
from app.services.audit_service import log_activity

router = APIRouter(tags=["profile"])


def _get_or_create_profile(db: Session, user: User) -> UserProfile:
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if not profile:
        profile = UserProfile(user_id=user.id, full_name=user.email.split("@")[0])
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return profile


@router.get("/profile", response_model=ProfileOut)
def get_profile(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> ProfileOut:
    return ProfileOut.model_validate(_get_or_create_profile(db, user))


@router.patch("/profile", response_model=ProfileOut)
def update_profile(
    payload: ProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ProfileOut:
    profile = _get_or_create_profile(db, user)
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return ProfileOut.model_validate(profile)

    for key, value in updates.items():
        if key in {"links", "notification_preferences", "extra_facts"} and isinstance(value, dict):
            current = dict(getattr(profile, key) or {})
            current.update(value)
            setattr(profile, key, current)
        else:
            setattr(profile, key, value)
    profile.version += 1

    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="profile_updated",
        entity_type="user_profile",
        entity_id=profile.id,
        summary=f"Updated profile fields: {', '.join(sorted(updates.keys()))}.",
        details={"updated_fields": sorted(updates.keys()), "version": profile.version},
    )
    db.commit()
    db.refresh(profile)
    return ProfileOut.model_validate(profile)


@router.get("/onboarding/status", response_model=OnboardingStatusOut)
def onboarding_status(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> OnboardingStatusOut:
    profile = _get_or_create_profile(db, user)
    tracks = (
        db.scalar(select(func.count(CareerTrack.id)).where(CareerTrack.user_id == user.id)) or 0
    )
    skills = db.scalar(select(func.count(Skill.id)).where(Skill.user_id == user.id)) or 0
    projects = db.scalar(select(func.count(Project.id)).where(Project.user_id == user.id)) or 0
    experiences = (
        db.scalar(select(func.count(Experience.id)).where(Experience.user_id == user.id)) or 0
    )
    resumes = (
        db.scalar(
            select(func.count(Resume.id)).where(
                Resume.user_id == user.id, Resume.is_archived.is_(False)
            )
        )
        or 0
    )

    missing: list[str] = []
    checks = [
        ("full_name", bool(profile.full_name)),
        ("degree", bool(profile.degree)),
        ("university", bool(profile.university)),
        ("graduation_date", bool(profile.graduation_date)),
        ("gpa", bool(profile.gpa)),
        ("location", bool(profile.location)),
        ("bio", bool(profile.bio)),
        ("github_link", bool((profile.links or {}).get("github"))),
        ("linkedin_link", bool((profile.links or {}).get("linkedin"))),
        ("at_least_one_project", projects > 0),
        ("at_least_one_resume", resumes > 0),
        ("at_least_one_track", tracks > 0),
    ]
    for field_name, passed in checks:
        if not passed:
            missing.append(field_name)

    completeness = round(100 * (len(checks) - len(missing)) / len(checks))
    return OnboardingStatusOut(
        onboarding_completed=user.onboarding_completed,
        completeness_score=completeness,
        missing_fields=missing,
        counts={
            "career_tracks": tracks,
            "skills": skills,
            "projects": projects,
            "experiences": experiences,
            "resumes": resumes,
        },
    )


@router.post("/onboarding/complete")
def complete_onboarding(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, bool]:
    db_user = db.get(User, user.id)
    if not db_user:
        raise NotFoundError("User not found")
    db_user.onboarding_completed = True
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="onboarding_completed",
        entity_type="user",
        entity_id=user.id,
        summary="Completed initial career profile onboarding.",
    )
    db.commit()
    return {"onboarding_completed": True}
