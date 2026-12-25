from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import PortableJSON, PortableUUID, new_uuid


class Application(Base, TimestampMixin):
    __tablename__ = "applications"
    __table_args__ = (
        UniqueConstraint("user_id", "job_opening_id", name="uq_application_user_job"),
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
    resume_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    job_match_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("job_matches.id", ondelete="SET NULL"), nullable=True
    )
    portal_type: Mapped[str] = mapped_column(String(50), default="custom", nullable=False)
    application_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    lifecycle_status: Mapped[str] = mapped_column(
        String(50), default="discovered", nullable=False, index=True
    )
    orchestration_state: Mapped[str] = mapped_column(
        String(32), default="DISCOVERED", nullable=False
    )
    external_application_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    confirmation_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    preview_screenshot_key: Mapped[str | None] = mapped_column(String(500), nullable=True)
    form_schema_snapshot: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    handoff_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    handoff_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    response_received_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    interview_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ApplicationAnswer(Base, TimestampMixin):
    __tablename__ = "application_answers"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    application_id: Mapped[str] = mapped_column(
        PortableUUID(),
        ForeignKey("applications.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    field_key: Mapped[str] = mapped_column(String(200), nullable=False)
    field_label: Mapped[str] = mapped_column(String(500), nullable=False)
    field_type: Mapped[str] = mapped_column(String(50), default="text", nullable=False)
    is_required: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    proposed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    value_source: Mapped[str] = mapped_column(String(50), default="unknown", nullable=False)
    needs_user_input: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    uncertainty_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    user_confirmed_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
