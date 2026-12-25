from __future__ import annotations

from typing import Any

from sqlalchemy import Boolean, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin
from app.db.types import PortableJSON, PortableStringList, PortableUUID, PortableVector, new_uuid


class Resume(Base, TimestampMixin):
    __tablename__ = "resumes"
    __table_args__ = (UniqueConstraint("user_id", "file_sha256", name="uq_resume_user_sha256"),)

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    user_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    label: Mapped[str] = mapped_column(String(200), nullable=False)
    version_tag: Mapped[str] = mapped_column(String(64), default="v1", nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    storage_backend: Mapped[str] = mapped_column(String(32), default="local", nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    file_sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    file_size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(100), default="application/pdf", nullable=False)

    parsed_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    parsed_structured: Mapped[dict[str, Any]] = mapped_column(
        PortableJSON(), default=dict, nullable=False
    )
    parse_status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)
    parse_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    missing_fields: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )

    target_track_ids: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    role_keywords: Mapped[list[str]] = mapped_column(
        PortableStringList(), default=list, nullable=False
    )
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_archived: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(768), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)
    embedding_dim: Mapped[int | None] = mapped_column(Integer, nullable=True)

    chunks: Mapped[list[ResumeChunk]] = relationship(
        back_populates="resume", cascade="all, delete-orphan"
    )


class ResumeChunk(Base, TimestampMixin):
    __tablename__ = "resume_chunks"

    id: Mapped[str] = mapped_column(PortableUUID(), primary_key=True, default=new_uuid)
    resume_id: Mapped[str] = mapped_column(
        PortableUUID(), ForeignKey("resumes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    section: Mapped[str] = mapped_column(String(64), default="general", nullable=False)
    chunk_text: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(Integer, nullable=False)
    embedding: Mapped[list[float] | None] = mapped_column(PortableVector(768), nullable=True)
    embedding_model: Mapped[str | None] = mapped_column(String(150), nullable=True)

    resume: Mapped[Resume] = relationship(back_populates="chunks")
