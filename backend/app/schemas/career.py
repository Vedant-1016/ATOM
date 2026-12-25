from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class CareerTrackCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    slug: str = Field(min_length=1, max_length=100, pattern=r"^[a-z0-9-]+$")
    description: str | None = None
    target_roles: list[str] = Field(default_factory=list)
    priority: int = Field(default=1, ge=1, le=20)
    is_active: bool = True
    default_resume_id: str | None = None


class CareerTrackUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    description: str | None = None
    target_roles: list[str] | None = None
    priority: int | None = Field(default=None, ge=1, le=20)
    is_active: bool | None = None
    default_resume_id: str | None = None


class CareerTrackOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    slug: str
    description: str | None = None
    target_roles: list[str]
    priority: int
    is_active: bool
    default_resume_id: str | None = None
    created_at: datetime


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    category: str = Field(default="tool", max_length=50)
    proficiency: str = Field(default="intermediate", max_length=32)
    evidence_note: str | None = None


class SkillUpdate(BaseModel):
    category: str | None = None
    proficiency: str | None = None
    verified: bool | None = None
    evidence_note: str | None = None


class SkillOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: str
    proficiency: str
    source: str
    verified: bool
    evidence_note: str | None = None


class ProjectCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    summary: str = Field(min_length=1)
    tech_stack: list[str] = Field(default_factory=list)
    role: str | None = None
    impact_metrics: str | None = None
    repo_url: str | None = None
    demo_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    track_ids: list[str] = Field(default_factory=list)


class ProjectUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    summary: str | None = None
    tech_stack: list[str] | None = None
    role: str | None = None
    impact_metrics: str | None = None
    repo_url: str | None = None
    demo_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    track_ids: list[str] | None = None


class ProjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    summary: str
    tech_stack: list[str]
    role: str | None = None
    impact_metrics: str | None = None
    repo_url: str | None = None
    demo_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    track_ids: list[str]
    verified: bool
    created_at: datetime


class ExperienceCreate(BaseModel):
    exp_type: str = Field(default="research", max_length=50)
    organization: str = Field(min_length=1, max_length=200)
    title: str = Field(min_length=1, max_length=200)
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool = False
    highlights: list[str] = Field(default_factory=list)
    tech_stack: list[str] = Field(default_factory=list)


class ExperienceUpdate(BaseModel):
    exp_type: str | None = None
    organization: str | None = None
    title: str | None = None
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool | None = None
    highlights: list[str] | None = None
    tech_stack: list[str] | None = None


class ExperienceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    exp_type: str
    organization: str
    title: str
    location: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_current: bool
    highlights: list[str]
    tech_stack: list[str]
    verified: bool
    created_at: datetime


class ResumeOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    label: str
    version_tag: str
    storage_backend: str
    original_filename: str
    file_sha256: str
    file_size_bytes: int
    mime_type: str
    parse_status: str
    parse_error: str | None = None
    parsed_structured: dict[str, Any]
    missing_fields: list[str]
    target_track_ids: list[str]
    role_keywords: list[str]
    is_default: bool
    is_archived: bool
    embedding_model: str | None = None
    embedding_dim: int | None = None
    created_at: datetime
    updated_at: datetime


class ResumeUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=200)
    version_tag: str | None = Field(default=None, max_length=64)
    target_track_ids: list[str] | None = None
    role_keywords: list[str] | None = None
    is_default: bool | None = None


class ApplyParsedProfileRequest(BaseModel):
    """Explicit user confirmation before applying Agent A extracted suggestions."""

    confirm_apply: bool = False
    apply_skills: list[str] = Field(default_factory=list)
    apply_graduation_date: bool = False
    apply_gpa: bool = False
    apply_github_url: bool = False
    apply_linkedin_url: bool = False


class ResumeRecommendRequest(BaseModel):
    job_text: str = Field(min_length=10)
    track_id: str | None = None


class ActivityLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_type: str
    actor_name: str
    event_type: str
    entity_type: str | None = None
    entity_id: str | None = None
    approval_id: str | None = None
    severity: str
    summary: str
    details: dict[str, Any]
    source_url: str | None = None
    created_at: datetime


class PauseRequest(BaseModel):
    reason: str = Field(default="Paused manually by user", max_length=300)


class SystemSettingsOut(BaseModel):
    app_env: str
    llm_mode: str
    llm_base_url: str
    llm_model_primary: str
    llm_model_light: str
    embedding_mode: str
    embedding_model: str
    embedding_dim: int
    storage_backend: str
    discovery_mode: str
    gmail_mode: str
    browser_submit_mode: str
    automation_paused: bool
    automation_paused_reason: str | None = None
