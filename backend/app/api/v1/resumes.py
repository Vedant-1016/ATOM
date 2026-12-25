from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, File, Form, Response, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.profile_agent import CareerProfileAgent, ResumeRecommendation
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.db.session import get_db
from app.db.types import new_uuid
from app.models.career import CareerTrack, Skill
from app.models.governance import AgentRun
from app.models.resume import Resume, ResumeChunk
from app.models.user import User, UserProfile
from app.schemas.career import (
    ApplyParsedProfileRequest,
    ResumeOut,
    ResumeRecommendRequest,
    ResumeUpdate,
)
from app.security.file_validation import validate_pdf_upload
from app.services.audit_service import log_activity
from app.services.embeddings import EmbeddingService
from app.services.pdf_parser import chunk_resume_text, extract_pdf_text
from app.services.storage import get_storage_backend

router = APIRouter(prefix="/resumes", tags=["resumes"])


def _parse_and_index_resume(db: Session, user: User, resume: Resume, content: bytes) -> None:
    agent = CareerProfileAgent()
    embed_svc = EmbeddingService()
    started = datetime.now(UTC)

    try:
        parsed_text = extract_pdf_text(content)
        candidate, in_tok, out_tok = agent.analyze_resume(parsed_text)
        chunks = chunk_resume_text(parsed_text)

        # Replace existing chunks cleanly on reparse.
        for existing_chunk in list(resume.chunks):
            db.delete(existing_chunk)
        db.flush()

        for ch in chunks:
            c_vec, c_model, _ = embed_svc.embed(ch.chunk_text)
            db.add(
                ResumeChunk(
                    resume_id=resume.id,
                    section=ch.section,
                    chunk_text=ch.chunk_text,
                    chunk_index=ch.chunk_index,
                    embedding=c_vec,
                    embedding_model=c_model,
                )
            )

        if parsed_text.strip():
            r_vec, r_model, r_dim = embed_svc.embed(parsed_text)
            resume.embedding = r_vec
            resume.embedding_model = r_model
            resume.embedding_dim = r_dim

        resume.parsed_text = parsed_text
        resume.parsed_structured = candidate.model_dump()
        resume.missing_fields = candidate.missing_fields
        resume.parse_status = "parsed"
        resume.parse_error = None

        db.add(
            AgentRun(
                user_id=user.id,
                agent_name="Agent A (Career Profile)",
                trigger_type="resume_upload",
                model_used=candidate.model_used,
                input_tokens=in_tok,
                output_tokens=out_tok,
                estimated_cost_usd=0.0,  # Open-source / free-tier model
                status="completed",
                started_at=started,
                finished_at=datetime.now(UTC),
            )
        )
    except Exception as exc:
        resume.parse_status = "failed"
        resume.parse_error = str(exc)
        db.add(
            AgentRun(
                user_id=user.id,
                agent_name="Agent A (Career Profile)",
                trigger_type="resume_upload",
                status="failed",
                error_message=str(exc),
                started_at=started,
                finished_at=datetime.now(UTC),
            )
        )


@router.get("", response_model=list[ResumeOut])
def list_resumes(
    include_archived: bool = False,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(Resume).where(Resume.user_id == user.id)
    if not include_archived:
        stmt = stmt.where(Resume.is_archived.is_(False))
    rows = db.scalars(stmt.order_by(Resume.is_default.desc(), Resume.created_at.desc())).all()
    return [ResumeOut.model_validate(r) for r in rows]


@router.post("/upload", response_model=ResumeOut, status_code=201)
async def upload_resume(
    file: UploadFile = File(...),
    label: str = Form(...),
    version_tag: str = Form("v1"),
    role_keywords: str = Form(""),
    target_track_ids: str = Form(""),
    is_default: bool = Form(False),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    content = await file.read()
    safe_name, sha256_hex = validate_pdf_upload(
        content,
        file.filename or "resume.pdf",
        file.content_type,
        max_bytes=settings.max_resume_upload_bytes,
    )

    dup = db.scalar(
        select(Resume).where(Resume.user_id == user.id, Resume.file_sha256 == sha256_hex)
    )
    if dup:
        raise ConflictError(
            "This exact resume PDF has already been uploaded.",
            details={"existing_resume_id": dup.id, "label": dup.label},
        )

    storage = get_storage_backend()
    storage_key = f"resumes/{user.id}/{new_uuid()}.pdf"
    stored_key = storage.put_bytes(storage_key, content, content_type="application/pdf")

    if is_default:
        for existing in db.scalars(select(Resume).where(Resume.user_id == user.id)).all():
            existing.is_default = False

    kw_list = [k.strip() for k in role_keywords.split(",") if k.strip()]
    track_list = [t.strip() for t in target_track_ids.split(",") if t.strip()]

    resume = Resume(
        user_id=user.id,
        label=label.strip()[:200],
        version_tag=version_tag.strip()[:64] or "v1",
        storage_key=stored_key,
        storage_backend=storage.backend_name,
        original_filename=safe_name,
        file_sha256=sha256_hex,
        file_size_bytes=len(content),
        mime_type="application/pdf",
        target_track_ids=track_list,
        role_keywords=kw_list,
        is_default=is_default,
    )
    db.add(resume)
    db.flush()

    _parse_and_index_resume(db, user, resume, content)

    log_activity(
        db,
        user_id=user.id,
        actor_type="agent",
        actor_name="Agent A (Career Profile)",
        event_type="resume_uploaded_and_parsed",
        entity_type="resume",
        entity_id=resume.id,
        summary=(
            f"Uploaded & analyzed resume '{resume.label}' ({resume.parse_status}). "
            "No verified profile fields were modified automatically."
        ),
        details={
            "sha256": sha256_hex,
            "size_bytes": len(content),
            "missing_fields": resume.missing_fields,
            "storage_backend": storage.backend_name,
        },
    )
    db.commit()
    db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.get("/{resume_id}", response_model=ResumeOut)
def get_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if not resume:
        raise NotFoundError("Resume not found.")
    return ResumeOut.model_validate(resume)


@router.patch("/{resume_id}", response_model=ResumeOut)
def update_resume(
    resume_id: str,
    payload: ResumeUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if not resume:
        raise NotFoundError("Resume not found.")

    updates = payload.model_dump(exclude_unset=True)
    if updates.get("is_default"):
        for other in db.scalars(select(Resume).where(Resume.user_id == user.id)).all():
            other.is_default = False

    if "target_track_ids" in updates and updates["target_track_ids"] is not None:
        valid_ids = set(
            db.scalars(select(CareerTrack.id).where(CareerTrack.user_id == user.id)).all()
        )
        invalid = [tid for tid in updates["target_track_ids"] if tid not in valid_ids]
        if invalid:
            raise ValidationError(
                "Invalid career track IDs supplied.", details={"invalid": invalid}
            )

    for k, v in updates.items():
        setattr(resume, k, v)

    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="resume_updated",
        entity_type="resume",
        entity_id=resume.id,
        summary=f"Updated metadata/track mapping for resume '{resume.label}'.",
    )
    db.commit()
    db.refresh(resume)
    return ResumeOut.model_validate(resume)


@router.post("/{resume_id}/apply-parsed", response_model=dict)
def apply_parsed_suggestions(
    resume_id: str,
    payload: ApplyParsedProfileRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicit human confirmation gate before merging Agent A parsed fields."""
    if not payload.confirm_apply:
        raise ValidationError(
            "Explicit confirmation (confirm_apply=true) is required to update profile facts."
        )

    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if not resume:
        raise NotFoundError("Resume not found.")

    parsed = resume.parsed_structured or {}
    profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
    if not profile:
        raise NotFoundError("User profile not found.")

    applied: list[str] = []
    if payload.apply_graduation_date and parsed.get("graduation_date"):
        profile.graduation_date = str(parsed["graduation_date"])
        applied.append("graduation_date")
    if payload.apply_gpa and parsed.get("gpa"):
        profile.gpa = str(parsed["gpa"])
        applied.append("gpa")
    if payload.apply_github_url and parsed.get("github_url"):
        links = dict(profile.links or {})
        links["github"] = str(parsed["github_url"])
        profile.links = links
        applied.append("links.github")
    if payload.apply_linkedin_url and parsed.get("linkedin_url"):
        links = dict(profile.links or {})
        links["linkedin"] = str(parsed["linkedin_url"])
        profile.links = links
        applied.append("links.linkedin")

    added_skills: list[str] = []
    parsed_skills_by_norm = {
        s["name"].lower(): s
        for s in (parsed.get("skills") or [])
        if isinstance(s, dict) and s.get("name")
    }
    for skill_name in payload.apply_skills:
        norm = skill_name.strip().lower()
        if norm not in parsed_skills_by_norm:
            continue
        exists = db.scalar(
            select(Skill).where(Skill.user_id == user.id, Skill.normalized_name == norm)
        )
        if not exists:
            meta = parsed_skills_by_norm[norm]
            db.add(
                Skill(
                    user_id=user.id,
                    name=meta["name"],
                    normalized_name=norm,
                    category=meta.get("category", "tool"),
                    proficiency="intermediate",
                    source="resume_confirmed",
                    verified=True,
                    evidence_note=f"Confirmed by user from resume '{resume.label}'.",
                )
            )
            added_skills.append(meta["name"])

    if applied:
        profile.version += 1

    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="parsed_profile_confirmed",
        entity_type="resume",
        entity_id=resume.id,
        summary=f"Confirmed & merged Agent A suggestions from '{resume.label}'.",
        details={"profile_fields": applied, "skills_added": added_skills},
    )
    db.commit()
    return {"applied_fields": applied, "skills_added": added_skills}


@router.post("/recommend", response_model=ResumeRecommendation)
def recommend_resume(
    payload: ResumeRecommendRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Resume).where(Resume.user_id == user.id, Resume.is_archived.is_(False))
    ).all()
    agent = CareerProfileAgent()
    return agent.recommend_resume(
        job_text=payload.job_text,
        track_id=payload.track_id,
        resumes=[
            {
                "id": r.id,
                "label": r.label,
                "target_track_ids": r.target_track_ids,
                "role_keywords": r.role_keywords,
                "embedding": r.embedding,
                "embedding_model": r.embedding_model,
                "is_default": r.is_default,
            }
            for r in rows
        ],
    )


@router.get("/{resume_id}/download")
def download_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if not resume:
        raise NotFoundError("Resume not found.")
    data = get_storage_backend().get_bytes(resume.storage_key)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{resume.original_filename}"'},
    )


@router.delete("/{resume_id}", status_code=204)
def archive_resume(
    resume_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    resume = db.scalar(select(Resume).where(Resume.id == resume_id, Resume.user_id == user.id))
    if not resume:
        raise NotFoundError("Resume not found.")
    resume.is_archived = True
    resume.is_default = False
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="resume_archived",
        entity_type="resume",
        entity_id=resume.id,
        summary=f"Archived resume '{resume.label}'.",
    )
    db.commit()
    return Response(status_code=204)
