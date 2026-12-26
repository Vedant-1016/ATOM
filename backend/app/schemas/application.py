from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ApplicationPrepareRequest(BaseModel):
    job_opening_id: str
    resume_id: str | None = None


class AnswerResolutionItem(BaseModel):
    field_key: str
    value: str = Field(max_length=4000)


class ApplicationAnswersUpdate(BaseModel):
    answers: list[AnswerResolutionItem]


class ApplicationAnswerOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    field_key: str
    field_label: str
    field_type: str
    is_required: bool
    proposed_value: str | None = None
    value_source: str
    needs_user_input: bool
    uncertainty_note: str | None = None
    user_confirmed_value: str | None = None
    confirmed_at: datetime | None = None


class ApplicationOut(BaseModel):
    id: str
    job_opening_id: str
    job_title: str
    company_name: str
    resume_id: str | None = None
    resume_label: str | None = None
    portal_type: str
    application_url: str
    lifecycle_status: str
    orchestration_state: str
    external_application_id: str | None = None
    confirmation_text: str | None = None
    handoff_required: bool
    handoff_reason: str | None = None
    submitted_at: datetime | None = None
    last_error: str | None = None
    version: int
    answers: list[ApplicationAnswerOut] = Field(default_factory=list)
    unresolved_required_count: int = 0
    created_at: datetime
    updated_at: datetime


class LifecycleUpdateRequest(BaseModel):
    lifecycle_status: Literal[
        "discovered",
        "evaluated",
        "shortlisted",
        "contact_identified",
        "email_drafted",
        "awaiting_approval",
        "email_sent",
        "application_prepared",
        "application_submitted",
        "response_received",
        "interview_scheduled",
        "rejected",
        "offer_received",
        "closed",
    ]


class BatchApprovalCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=250)
    application_ids: list[str] = Field(min_length=1, max_length=25)


class BatchApproveItem(BaseModel):
    approval_id: str
    snapshot_hash: str = Field(min_length=64, max_length=64)


class BatchApproveRequest(BaseModel):
    items: list[BatchApproveItem] = Field(min_length=1)
    confirm: bool = False


class ApprovalBatchOut(BaseModel):
    id: str
    title: str
    item_count: int
    status: str
    expires_at: datetime
    approvals: list[dict[str, Any]] = Field(default_factory=list)
