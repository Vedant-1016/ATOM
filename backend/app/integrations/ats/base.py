from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime

from pydantic import BaseModel, Field


class RawJobPosting(BaseModel):
    company_name: str
    company_domain: str | None = None
    company_website: str | None = None
    company_industry: str | None = None
    company_type: str | None = None
    external_id: str | None = None
    title: str
    description_raw: str = ""
    location_raw: str | None = None
    work_mode: str | None = None
    job_type: str | None = None
    compensation_raw: str | None = None
    posted_at: datetime | None = None
    deadline_at: datetime | None = None
    apply_url: str
    source_url: str
    source_type: str
    eligibility_text: str | None = None
    preferred_skills: list[str] = Field(default_factory=list)
    required_skills: list[str] = Field(default_factory=list)


class JobSourceAdapter(ABC):
    source_type: str

    @abstractmethod
    def fetch_jobs(
        self, board_token: str, *, company_name: str | None = None
    ) -> list[RawJobPosting]:
        raise NotImplementedError
