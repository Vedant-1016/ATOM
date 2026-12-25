from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    website_url: str | None = None
    careers_url: str | None = None
    ats_provider: Literal["greenhouse", "lever", "ashby", "custom", "none"] = "none"
    ats_board_token: str | None = Field(default=None, max_length=150)
    industry: str | None = None
    company_type: str | None = None
    hq_location: str | None = None
    description: str | None = None


class CompanyUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    website_url: str | None = None
    careers_url: str | None = None
    ats_provider: Literal["greenhouse", "lever", "ashby", "custom", "none"] | None = None
    ats_board_token: str | None = None
    industry: str | None = None
    company_type: str | None = None
    hq_location: str | None = None
    description: str | None = None


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    canonical_domain: str | None = None
    website_url: str | None = None
    careers_url: str | None = None
    ats_provider: str
    ats_board_token: str | None = None
    industry: str | None = None
    company_type: str | None = None
    hq_location: str | None = None
    description: str | None = None
    last_researched_at: datetime | None = None
    created_at: datetime


class WatchlistCreate(BaseModel):
    company_id: str | None = None
    company: CompanyCreate | None = None
    career_track_id: str | None = None
    priority: Literal["low", "medium", "high", "critical"] = "medium"
    check_interval_minutes: int = Field(default=360, ge=15, le=10080)
    preference_boost: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: str | None = None


class WatchlistUpdate(BaseModel):
    priority: Literal["low", "medium", "high", "critical"] | None = None
    is_active: bool | None = None
    check_interval_minutes: int | None = Field(default=None, ge=15, le=10080)
    preference_boost: float | None = Field(default=None, ge=0.0, le=1.0)
    notes: str | None = None


class WatchlistOut(BaseModel):
    id: str
    company_id: str
    company_name: str
    ats_provider: str
    ats_board_token: str | None = None
    careers_url: str | None = None
    career_track_id: str | None = None
    priority: str
    is_active: bool
    check_interval_minutes: int
    preference_boost: float
    notes: str | None = None
    last_checked_at: datetime | None = None
    last_status: str | None = None


class JobPreferenceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=150)
    career_track_id: str | None = None
    desired_roles: list[str] = Field(default_factory=list)
    required_keywords: list[str] = Field(default_factory=list)
    excluded_keywords: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    industries: list[str] = Field(default_factory=list)
    locations: list[str] = Field(default_factory=list)
    work_modes: list[str] = Field(default_factory=list)
    job_types: list[str] = Field(default_factory=list)
    min_compensation: float | None = None
    compensation_currency: str = "USD"
    scoring_weights: dict[str, float] | None = None
    min_shortlist_score: float = Field(default=65.0, ge=0.0, le=100.0)
    is_active: bool = True


class JobPreferenceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=150)
    desired_roles: list[str] | None = None
    required_keywords: list[str] | None = None
    excluded_keywords: list[str] | None = None
    preferred_skills: list[str] | None = None
    locations: list[str] | None = None
    work_modes: list[str] | None = None
    job_types: list[str] | None = None
    min_shortlist_score: float | None = Field(default=None, ge=0.0, le=100.0)
    is_active: bool | None = None


class JobPreferenceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    career_track_id: str | None = None
    name: str
    desired_roles: list[str]
    required_keywords: list[str]
    excluded_keywords: list[str]
    preferred_skills: list[str]
    industries: list[str]
    locations: list[str]
    work_modes: list[str]
    job_types: list[str]
    min_compensation: float | None = None
    compensation_currency: str
    scoring_weights: dict[str, Any]
    min_shortlist_score: float
    is_active: bool


class DiscoveryRunRequest(BaseModel):
    mode: Literal["company_first", "role_first", "both"] = "both"


class JobOpeningOut(BaseModel):
    id: str
    company_id: str
    company_name: str
    title: str
    description_clean: str | None = None
    required_skills: list[str]
    preferred_skills: list[str]
    location_raw: str | None = None
    work_mode: str | None = None
    job_type: str | None = None
    compensation_raw: str | None = None
    posted_at: datetime | None = None
    deadline_at: datetime | None = None
    apply_url: str
    source_url: str
    source_type: str
    discovery_mode: str
    status: str
    raw_injection_flag: bool
    last_verified_at: datetime | None = None
    created_at: datetime


class JobStatusUpdate(BaseModel):
    status: Literal["active", "expired", "closed", "unreachable"]
