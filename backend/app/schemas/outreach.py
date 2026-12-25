from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ContactCreate(BaseModel):
    company_id: str
    full_name: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    department: str | None = None
    team_name: str | None = None
    email: str = Field(min_length=3, max_length=255)
    linkedin_url: str | None = None
    contact_type: Literal["recruiter", "hr", "hiring_manager", "researcher", "general"] = (
        "recruiter"
    )
    source_url: str = Field(default="", max_length=1000)
    source_evidence: str = Field(default="", max_length=2000)


class ContactUpdate(BaseModel):
    do_not_contact: bool | None = None
    full_name: str | None = None
    title: str | None = None
    department: str | None = None
    team_name: str | None = None


class ContactOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    company_id: str
    full_name: str | None = None
    title: str | None = None
    department: str | None = None
    team_name: str | None = None
    email: str | None = None
    email_domain: str | None = None
    linkedin_url: str | None = None
    contact_type: str
    verification_status: str
    source_url: str
    source_evidence: str
    domain_matches_company: bool
    confidence: float
    verified_at: datetime | None = None
    do_not_contact: bool


class EmailDraftGenerateRequest(BaseModel):
    company_id: str
    recipient_contact_id: str
    job_opening_id: str | None = None
    resume_id: str | None = None
    email_type: Literal[
        "internship",
        "research_internship",
        "ai_ml",
        "quant",
        "recruiter",
        "hiring_manager",
        "follow_up",
    ] = "internship"


class EmailDraftUpdate(BaseModel):
    subject: str | None = Field(default=None, min_length=1, max_length=500)
    body_text: str | None = Field(default=None, min_length=1)
    resume_id: str | None = None


class EmailDraftOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    job_opening_id: str | None = None
    company_id: str
    recipient_contact_id: str | None = None
    resume_id: str | None = None
    email_type: str
    to_email: str
    cc_emails: list[str]
    bcc_emails: list[str]
    subject: str
    body_text: str
    supporting_links: list[str]
    source_evidence: dict[str, Any]
    confidence: float
    uncertainty_notes: str | None = None
    gmail_draft_id: str | None = None
    status: str
    version: int
    approval_id: str | None = None
    sent_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
