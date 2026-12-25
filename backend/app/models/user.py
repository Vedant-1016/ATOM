from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.types import PortableJSON, PortableStringList, PortableUUID, new_uuid


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="owner", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    onboarding_completed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Global kill-switch / pause control
    automation_paused: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    automation_paused_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    automation_paused_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    profile: Mapped[UserProfile | None] = relationship(
        back_populates="user", uselist=False, cascade="all, delete-orphan"
    )


class UserProfile(Base, TimestampMixin):
    __tablename__ = "user_profiles"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    full_name: Mapped[str] = mapped_column(String(200), default="Vedant Shah", nullable=False)
    degree: Mapped[str | None] = mapped_column(String(200), nullable=True)
    university: Mapped[str | None] = mapped_column(String(250), nullable=True)
    graduation_date: Mapped[str | None] = mapped_column(String(50), nullable=True)
    gpa: Mapped[str | None] = mapped_column(String(32), nullable=True)
    location: Mapped[str | None] = mapped_column(String(200), nullable=True)
    work_authorization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    bio: Mapped[str | None] = mapped_column(Text, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)

    academic_interests: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    technical_interests: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    links: Mapped[dict[str, Any]] = mapped_column(PortableJSON(), default=dict, nullable=False)
    notification_preferences: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(),
        default=lambda: {
            "in_app": True,
            "daily_summary": True,
            "new_opportunity": True,
            "approval_reminders": True,
            "application_confirmations": True,
            "recruiter_replies": True,
            "follow_up_recommendations": True,
        },
        nullable=False,
    )
    extra_facts: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    user: Mapped[User] = relationship(back_populates="profile")


class OAuthCredential(Base, TimestampMixin):
    __tablename__ = "oauth_credentials"
    __table_args__ = (
        UniqueConstraint(
            "user_id", "provider", "account_email", name="uq_oauth_user_provider_email"
        ),
    )

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    account_email: Mapped[str] = mapped_column(String(255), nullable=False)
    encrypted_access_token: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    encrypted_refresh_token: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    scopes: Mapped[list[str]] = mapped_column(PortableStringList(), default=list, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    key_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
