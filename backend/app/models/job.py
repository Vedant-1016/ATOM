from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import PortableJSON, PortableStringList, PortableUUID, PortableVector, new_uuid


class JobPreference(Base, TimestampMixin):
    __tablename__ = "job_preferences"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    career_track_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("career_tracks.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    desired_roles: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    required_keywords: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    excluded_keywords: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    preferred_skills: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    industries: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    locations: Mapped[list[str]] = mapped_column(PortableStringList(), default=list, nullable=False)
    work_modes: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    job_types: Mapped[list[str]] = mapped_column(PortableStringList(), default=list, nullable=False)
    min_compensation: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str] = mapped_column(String(10), default="USD", nullable=False)
    eligibility_constraints: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    scoring_weights: Mapped[dict[str, float]] = mapped_column(
        PortableJSON(),
        default=lambda: {
            "technical_skill": 0.30,
            "career_alignment": 0.25,
            "eligibility": 0.15,
            "location": 0.15,
            "company_preference": 0.10,
            "compensation": 0.05,
        },
        nullable=False,
    )
    min_shortlist_score: Mapped[float] = mapped_column(Float, default=65.0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class JobOpening(Base, TimestampMixin):
    __tablename__ = "job_openings"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    company_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    external_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    canonical_hash: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    description_raw: Mapped[str | None] = mapped_column(Text, nullable=True)
    description_clean: Mapped[str | None] = mapped_column(Text, nullable=True)
    required_skills: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    preferred_skills: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    eligibility_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    experience_level: Mapped[str | None] = mapped_column(String(64), nullable=True)
    min_years_exp: Mapped[float | None] = mapped_column(Float, nullable=True)
    location_raw: Mapped[str | None] = mapped_column(String(300), nullable=True)
    locations_normalized: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    work_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    job_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    compensation_min: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_max: Mapped[float | None] = mapped_column(Float, nullable=True)
    compensation_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    compensation_raw: Mapped[str | None] = mapped_column(String(200), nullable=True)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    apply_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_type: Mapped[str] = mapped_column(String(50), nullable=False)
    discovery_mode: Mapped[str] = mapped_column(String(32), default="role_first", nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="active", nullable=False, index=True)
    last_verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    raw_injection_flag: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(768), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)


class JobMatch(Base, TimestampMixin):
    __tablename__ = "job_matches"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "job_opening_id", "career_track_id", name="uq_match_user_job_track"
        ),
    )

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_opening_id: Mapped[str] = mapped_column(
        PortableUUID(),
        ForeignKey("job_openings.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    career_track_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("career_tracks.id", ondelete="SET NULL"), nullable=True
    )
    recommended_resume_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    overall_score: Mapped[float] = mapped_column(Float, nullable=False, index=True)
    score_breakdown: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    semantic_similarity: Mapped[float | None] = mapped_column(Float, nullable=True)
    eligibility_passed: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    eligibility_concerns: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    match_reasons: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    missing_skills: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    recommended_action: Mapped[str] = mapped_column(String(32), default="monitor", nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    uncertainty_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    scoring_weights_snapshot: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    model_used: Mapped[str | None] = mapped_column(String(150), nullable=True)
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_override_status: Mapped[str | None] = mapped_column(String(32), nullable=True)
