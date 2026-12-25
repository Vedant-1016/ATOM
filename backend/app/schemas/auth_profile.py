from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    role: str
    is_active: bool
    onboarding_completed: bool
    automation_paused: bool
    automation_paused_reason: str | None = None
    automation_paused_at: datetime | None = None
    created_at: datetime


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=200)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=200)
    full_name: str = Field(min_length=1, max_length=200)


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    user_id: str
    full_name: str
    degree: str | None = None
    university: str | None = None
    graduation_date: str | None = None
    gpa: str | None = None
    location: str | None = None
    work_authorization: str | None = None
    bio: str | None = None
    phone: str | None = None
    academic_interests: list[str] = Field(default_factory=list)
    technical_interests: list[str] = Field(default_factory=list)
    links: dict[str, Any] = Field(default_factory=dict)
    notification_preferences: dict[str, Any] = Field(default_factory=dict)
    extra_facts: dict[str, Any] = Field(default_factory=dict)
    version: int
    updated_at: datetime


class ProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=200)
    degree: str | None = Field(default=None, max_length=200)
    university: str | None = Field(default=None, max_length=250)
    graduation_date: str | None = Field(default=None, max_length=50)
    gpa: str | None = Field(default=None, max_length=32)
    location: str | None = Field(default=None, max_length=200)
    work_authorization: str | None = Field(default=None, max_length=200)
    bio: str | None = None
    phone: str | None = Field(default=None, max_length=50)
    academic_interests: list[str] | None = None
    technical_interests: list[str] | None = None
    links: dict[str, Any] | None = None
    notification_preferences: dict[str, Any] | None = None
    extra_facts: dict[str, Any] | None = None


class OnboardingStatusOut(BaseModel):
    onboarding_completed: bool
    completeness_score: int
    missing_fields: list[str]
    counts: dict[str, int]
