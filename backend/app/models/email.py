from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import PortableJSON, PortableStringList, PortableUUID, new_uuid


class EmailDraft(Base, TimestampMixin):
    __tablename__ = "email_drafts"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    job_opening_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("job_openings.id", ondelete="SET NULL"), nullable=True
    )
    company_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False
    )
    recipient_contact_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("recruiter_contacts.id", ondelete="SET NULL"), nullable=True
    )
    resume_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("resumes.id", ondelete="SET NULL"), nullable=True
    )
    email_type: Mapped[str] = mapped_column(String(50), default="internship", nullable=False)
    to_email: Mapped[str] = mapped_column(String(255), nullable=False)
    cc_emails: Mapped[list[str]] = mapped_column(PortableStringList(), default=list, nullable=False)
    bcc_emails: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    body_text: Mapped[str] = mapped_column(Text, nullable=False)
    body_html: Mapped[str | None] = mapped_column(Text, nullable=True)
    supporting_links: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    source_evidence: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    confidence: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    uncertainty_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    gmail_draft_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gmail_thread_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    gmail_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), default="draft_local", nullable=False, index=True
    )
    parent_draft_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("email_drafts.id", ondelete="SET NULL"), nullable=True
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    approval_id: Mapped[str | None] = mapped_column(PortableUUID(), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class EmailThread(Base, TimestampMixin):
    __tablename__ = "email_threads"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    gmail_thread_id: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    company_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("companies.id", ondelete="SET NULL"), nullable=True
    )
    application_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("applications.id", ondelete="SET NULL"), nullable=True
    )
    email_draft_id: Mapped[str | None] = mapped_column(
        PortableUUID(), ForeignKey("email_drafts.id", ondelete="SET NULL"), nullable=True
    )
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sender: Mapped[str | None] = mapped_column(String(255), nullable=True)
    message_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    classification: Mapped[str] = mapped_column(String(50), default="unrelated", nullable=False)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    needs_follow_up: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recommended_follow_up_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
