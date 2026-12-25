from __future__ import annotations

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import PortableStringList, PortableUUID, PortableVector, new_uuid


class CareerTrack(Base, TimestampMixin):
    __tablename__ = "career_tracks"
    __table_args__ = (UniqueConstraint("user_id", "slug", name="uq_career_track_user_slug"),)

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    target_roles: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    priority: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    default_resume_id: Mapped[str | None] = mapped_column(
        PortableUUID(),
        ForeignKey(
            "resumes.id", ondelete="SET NULL", use_alter=True, name="fk_track_default_resume"
        ),
        nullable=True,
    )


class Skill(Base, TimestampMixin):
    __tablename__ = "skills"
    __table_args__ = (UniqueConstraint("user_id", "normalized_name", name="uq_skill_user_norm"),)

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    normalized_name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="tool", nullable=False)
    proficiency: Mapped[str] = mapped_column(String(32), default="intermediate", nullable=False)
    source: Mapped[str] = mapped_column(String(32), default="user", nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    evidence_note: Mapped[str | None] = mapped_column(Text, nullable=True)


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    tech_stack: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    role: Mapped[str | None] = mapped_column(String(150), nullable=True)
    impact_metrics: Mapped[str | None] = mapped_column(Text, nullable=True)
    repo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    demo_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    track_ids: Mapped[list[str]] = mapped_column(PortableStringList(), default=list, nullable=False)
    verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(768), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)


class Experience(Base, TimestampMixin):
    __tablename__ = "experiences"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    exp_type: Mapped[str] = mapped_column(String(50), default="research", nullable=False)
    organization: Mapped[str] = mapped_column(String(200), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(150), nullable=True)
    start_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    end_date: Mapped[str | None] = mapped_column(String(32), nullable=True)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    highlights: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    tech_stack: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    verified: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(768), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
