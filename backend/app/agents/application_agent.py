from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.profile_agent import CareerProfileAgent
from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationError
from app.integrations.browser.base import BrowserApplicationRunner
from app.integrations.browser.factory import get_browser_runner
from app.models.application import Application, ApplicationAnswer
from app.models.job import JobMatch, JobOpening
from app.models.resume import Resume
from app.models.user import User, UserProfile
from app.services.audit_service import log_activity


class JobApplicationAgent:
    """Agent F: Prepares portal applications honestly without fabricating or auto-submitting."""

    def __init__(self, runner: BrowserApplicationRunner | None = None) -> None:
        self.runner = runner
        self.profile_agent = CareerProfileAgent()

    def _detect_portal_type(self, apply_url: str) -> str:
        u = apply_url.lower()
        if "greenhouse.io" in u:
            return "greenhouse"
        if "lever.co" in u:
            return "lever"
        if "ashbyhq.com" in u:
            return "ashby"
        return "custom"

    def _resolve_field_value(
        self,
        field_key: str,
        profile: UserProfile | None,
        user: User,
    ) -> tuple[str | None, str, bool, str | None]:
        """Return (proposed_value, value_source, needs_user_input, uncertainty_note)."""
        links = profile.links if profile and isinstance(profile.links, dict) else {}
        mapping: dict[str, str | None] = {
            "full_name": profile.full_name if profile else None,
            "email": user.email,
            "phone": profile.phone if profile else None,
            "university": profile.university if profile else None,
            "degree": profile.degree if profile else None,
            "graduation_date": profile.graduation_date if profile else None,
            "gpa": profile.gpa if profile else None,
            "location": profile.location if profile else None,
            "github": links.get("github") or None,
            "linkedin": links.get("linkedin") or None,
            "website": links.get("website") or None,
            "work_auth_question": profile.work_authorization if profile else None,
        }
        if field_key in mapping and mapping[field_key]:
            return str(mapping[field_key]), "profile", False, None
        return (
            None,
            "unknown",
            True,
            "Information not present in verified profile; explicit user input required.",
        )

    def prepare_application(
        self,
        db: Session,
        user: User,
        *,
        job_opening_id: str,
        resume_id: str | None = None,
    ) -> Application:
        if user.automation_paused:
            raise ForbiddenError("Automation is paused. Resume before preparing applications.")

        job = db.get(JobOpening, job_opening_id)
        if not job:
            raise NotFoundError("Job opening not found.")
        if job.status in {"expired", "closed"}:
            raise ValidationError(f"Cannot prepare application for {job.status} job opening.")

        # Duplicate application prevention lock
        dup = db.scalar(
            select(Application).where(
                Application.user_id == user.id,
                Application.job_opening_id == job.id,
            )
        )
        if dup:
            raise ConflictError(
                "An application record already exists for this job opening.",
                details={"existing_application_id": dup.id, "status": dup.lifecycle_status},
            )

        profile = db.scalar(select(UserProfile).where(UserProfile.user_id == user.id))
        resumes = db.scalars(
            select(Resume).where(Resume.user_id == user.id, Resume.is_archived.is_(False))
        ).all()
        match = db.scalar(
            select(JobMatch)
            .where(JobMatch.user_id == user.id, JobMatch.job_opening_id == job.id)
            .order_by(JobMatch.overall_score.desc())
        )

        selected_resume_id = resume_id or (match.recommended_resume_id if match else None)
        if not selected_resume_id and resumes:
            rec = self.profile_agent.recommend_resume(
                job_text=f"{job.title} {job.description_clean or ''}",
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
                    for r in resumes
                ],
            )
            selected_resume_id = rec.resume_id

        portal_type = self._detect_portal_type(job.apply_url)
        runner = self.runner or get_browser_runner()
        preview = runner.inspect_form(job.apply_url, portal_type=portal_type)

        app_row = Application(
            user_id=user.id,
            job_opening_id=job.id,
            resume_id=selected_resume_id,
            job_match_id=match.id if match else None,
            portal_type=portal_type,
            application_url=job.apply_url,
            lifecycle_status="application_prepared",
            orchestration_state="PREPARED",
            form_schema_snapshot={"fields": [f.model_dump() for f in preview.fields]},
            handoff_required=preview.handoff_required,
            handoff_reason=preview.handoff_reason,
            version=1,
        )
        db.add(app_row)
        db.flush()

        flagged_count = 0
        for field in preview.fields:
            proposed, source, needs_input, note = self._resolve_field_value(
                field.field_key, profile, user
            )
            if not field.is_required and needs_input:
                needs_input = False
                note = "Optional field not in profile."
            if needs_input:
                flagged_count += 1
            db.add(
                ApplicationAnswer(
                    application_id=app_row.id,
                    field_key=field.field_key,
                    field_label=field.field_label,
                    field_type=field.field_type,
                    is_required=field.is_required,
                    proposed_value=proposed,
                    value_source=source,
                    needs_user_input=needs_input,
                    uncertainty_note=note,
                )
            )

        log_activity(
            db,
            user_id=user.id,
            actor_type="agent",
            actor_name="Agent F (Job Application)",
            event_type="application_prepared",
            entity_type="application",
            entity_id=app_row.id,
            severity="warning" if preview.handoff_required else "info",
            summary=(
                f"Prepared application preview for '{job.title}' ({portal_type}). "
                f"{flagged_count} required question(s) need user input."
                + (" Manual handoff required (OTP/CAPTCHA)." if preview.handoff_required else "")
            ),
            source_url=job.apply_url,
        )
        db.commit()
        db.refresh(app_row)
        return app_row
