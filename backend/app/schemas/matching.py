from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class JobMatchOut(BaseModel):
    id: str
    job_opening_id: str
    job_title: str
    company_name: str
    job_status: str
    career_track_id: str | None = None
    recommended_resume_id: str | None = None
    recommended_resume_label: str | None = None
    overall_score: float
    score_breakdown: dict[str, Any]
    semantic_similarity: float | None = None
    eligibility_passed: bool
    eligibility_concerns: list[str]
    match_reasons: list[str]
    missing_skills: list[str]
    recommended_action: str
    confidence: float
    uncertainty_notes: str | None = None
    scoring_weights_snapshot: dict[str, Any]
    model_used: str | None = None
    evaluated_at: datetime | None = None
    user_override_status: str | None = None


class MatchOverrideRequest(BaseModel):
    override_status: Literal["shortlist", "monitor", "skip"]
    comment: str | None = Field(default=None, max_length=500)


class EvaluateJobRequest(BaseModel):
    career_track_id: str | None = None
