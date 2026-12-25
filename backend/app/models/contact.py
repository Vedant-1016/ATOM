from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin
from app.db.types import PortableUUID, new_uuid


class RecruiterContact(Base, TimestampMixin):
    __tablename__ = "recruiter_contacts"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    company_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("companies.id", ondelete="CASCADE"), nullable=False, index=True
    )
    full_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    department: Mapped[str | None] = mapped_column(String(150), nullable=True)
    team_name: Mapped[str | None] = mapped_column(String(150), nullable=True)
    email: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    email_domain: Mapped[str | None] = mapped_column(String(255), nullable=True)
    linkedin_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    contact_type: Mapped[str] = mapped_column(String(50), default="recruiter", nullable=False)
    verification_status: Mapped[str] = mapped_column(
        String(32), default="unverified", nullable=False
    )
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_evidence: Mapped[str] = mapped_column(Text, nullable=False)
    domain_matches_company: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    do_not_contact: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
