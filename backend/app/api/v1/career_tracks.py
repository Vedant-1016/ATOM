from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.exceptions import ConflictError, NotFoundError
from app.db.session import get_db
from app.models.career import CareerTrack, Experience, Project, Skill
from app.models.user import User
from app.schemas.career import (
    CareerTrackCreate,
    CareerTrackOut,
    CareerTrackUpdate,
    ExperienceCreate,
    ExperienceOut,
    ExperienceUpdate,
    ProjectCreate,
    ProjectOut,
    ProjectUpdate,
    SkillCreate,
    SkillOut,
    SkillUpdate,
)
from app.services.audit_service import log_activity
from app.services.embeddings import EmbeddingService

router = APIRouter(tags=["career"])


# --- Career Tracks ---
@router.get("/career-tracks", response_model=list[CareerTrackOut])
def list_tracks(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(CareerTrack)
        .where(CareerTrack.user_id == user.id)
        .order_by(CareerTrack.priority.asc(), CareerTrack.name.asc())
    ).all()
    return [CareerTrackOut.model_validate(r) for r in rows]


@router.post("/career-tracks", response_model=CareerTrackOut, status_code=201)
def create_track(
    payload: CareerTrackCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    existing = db.scalar(
        select(CareerTrack).where(CareerTrack.user_id == user.id, CareerTrack.slug == payload.slug)
    )
    if existing:
        raise ConflictError(f"Career track with slug '{payload.slug}' already exists.")
    track = CareerTrack(user_id=user.id, **payload.model_dump())
    db.add(track)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="career_track_created",
        entity_type="career_track",
        entity_id=track.id,
        summary=f"Created career track '{track.name}'.",
    )
    db.commit()
    db.refresh(track)
    return CareerTrackOut.model_validate(track)


@router.patch("/career-tracks/{track_id}", response_model=CareerTrackOut)
def update_track(
    track_id: str,
    payload: CareerTrackUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    track = db.scalar(
        select(CareerTrack).where(CareerTrack.id == track_id, CareerTrack.user_id == user.id)
    )
    if not track:
        raise NotFoundError("Career track not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(track, k, v)
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="career_track_updated",
        entity_type="career_track",
        entity_id=track.id,
        summary=f"Updated career track '{track.name}'.",
    )
    db.commit()
    db.refresh(track)
    return CareerTrackOut.model_validate(track)


@router.delete("/career-tracks/{track_id}", status_code=204)
def delete_track(
    track_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    track = db.scalar(
        select(CareerTrack).where(CareerTrack.id == track_id, CareerTrack.user_id == user.id)
    )
    if not track:
        raise NotFoundError("Career track not found.")
    db.delete(track)
    db.commit()
    return Response(status_code=204)


# --- Skills ---
@router.get("/skills", response_model=list[SkillOut])
def list_skills(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Skill).where(Skill.user_id == user.id).order_by(Skill.category, Skill.name)
    ).all()
    return [SkillOut.model_validate(r) for r in rows]


@router.post("/skills", response_model=SkillOut, status_code=201)
def create_skill(
    payload: SkillCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    norm = payload.name.strip().lower()
    existing = db.scalar(
        select(Skill).where(Skill.user_id == user.id, Skill.normalized_name == norm)
    )
    if existing:
        raise ConflictError(f"Skill '{payload.name}' already exists.")
    skill = Skill(
        user_id=user.id,
        name=payload.name.strip(),
        normalized_name=norm,
        category=payload.category,
        proficiency=payload.proficiency,
        source="user",
        verified=True,
        evidence_note=payload.evidence_note,
    )
    db.add(skill)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="skill_added",
        entity_type="skill",
        entity_id=skill.id,
        summary=f"Added verified skill '{skill.name}'.",
    )
    db.commit()
    db.refresh(skill)
    return SkillOut.model_validate(skill)


@router.patch("/skills/{skill_id}", response_model=SkillOut)
def update_skill(
    skill_id: str,
    payload: SkillUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skill = db.scalar(select(Skill).where(Skill.id == skill_id, Skill.user_id == user.id))
    if not skill:
        raise NotFoundError("Skill not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(skill, k, v)
    db.commit()
    db.refresh(skill)
    return SkillOut.model_validate(skill)


@router.delete("/skills/{skill_id}", status_code=204)
def delete_skill(
    skill_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    skill = db.scalar(select(Skill).where(Skill.id == skill_id, Skill.user_id == user.id))
    if not skill:
        raise NotFoundError("Skill not found.")
    db.delete(skill)
    db.commit()
    return Response(status_code=204)


# --- Projects ---
@router.get("/projects", response_model=list[ProjectOut])
def list_projects(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Project).where(Project.user_id == user.id).order_by(Project.created_at.desc())
    ).all()
    return [ProjectOut.model_validate(r) for r in rows]


@router.post("/projects", response_model=ProjectOut, status_code=201)
def create_project(
    payload: ProjectCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    embed_svc = EmbeddingService()
    vec, model_name, _ = embed_svc.embed(
        f"{payload.title}\n{payload.summary}\n{' '.join(payload.tech_stack)}"
    )
    project = Project(
        user_id=user.id,
        **payload.model_dump(),
        verified=True,
        embedding=vec,
        embedding_model=model_name,
    )
    db.add(project)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="project_added",
        entity_type="project",
        entity_id=project.id,
        summary=f"Added verified project '{project.title}'.",
    )
    db.commit()
    db.refresh(project)
    return ProjectOut.model_validate(project)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
def update_project(
    project_id: str,
    payload: ProjectUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    if not project:
        raise NotFoundError("Project not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(project, k, v)
    embed_svc = EmbeddingService()
    vec, model_name, _ = embed_svc.embed(
        f"{project.title}\n{project.summary}\n{' '.join(project.tech_stack or [])}"
    )
    project.embedding = vec
    project.embedding_model = model_name
    db.commit()
    db.refresh(project)
    return ProjectOut.model_validate(project)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(
    project_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    project = db.scalar(select(Project).where(Project.id == project_id, Project.user_id == user.id))
    if not project:
        raise NotFoundError("Project not found.")
    db.delete(project)
    db.commit()
    return Response(status_code=204)


# --- Experiences ---
@router.get("/experiences", response_model=list[ExperienceOut])
def list_experiences(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Experience)
        .where(Experience.user_id == user.id)
        .order_by(Experience.created_at.desc())
    ).all()
    return [ExperienceOut.model_validate(r) for r in rows]


@router.post("/experiences", response_model=ExperienceOut, status_code=201)
def create_experience(
    payload: ExperienceCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    embed_svc = EmbeddingService()
    vec, model_name, _ = embed_svc.embed(
        f"{payload.title} at {payload.organization}\n"
        f"{' '.join(payload.highlights)}\n"
        f"{' '.join(payload.tech_stack)}"
    )
    exp = Experience(
        user_id=user.id,
        **payload.model_dump(),
        verified=True,
        embedding=vec,
        embedding_model=model_name,
    )
    db.add(exp)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="experience_added",
        entity_type="experience",
        entity_id=exp.id,
        summary=f"Added experience '{exp.title}' at {exp.organization}.",
    )
    db.commit()
    db.refresh(exp)
    return ExperienceOut.model_validate(exp)


@router.patch("/experiences/{exp_id}", response_model=ExperienceOut)
def update_experience(
    exp_id: str,
    payload: ExperienceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.scalar(
        select(Experience).where(Experience.id == exp_id, Experience.user_id == user.id)
    )
    if not exp:
        raise NotFoundError("Experience not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(exp, k, v)
    db.commit()
    db.refresh(exp)
    return ExperienceOut.model_validate(exp)


@router.delete("/experiences/{exp_id}", status_code=204)
def delete_experience(
    exp_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exp = db.scalar(
        select(Experience).where(Experience.id == exp_id, Experience.user_id == user.id)
    )
    if not exp:
        raise NotFoundError("Experience not found.")
    db.delete(exp)
    db.commit()
    return Response(status_code=204)
