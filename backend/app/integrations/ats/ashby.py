from __future__ import annotations

from datetime import datetime

import httpx

from app.core.config import get_settings
from app.integrations.ats.base import JobSourceAdapter, RawJobPosting


def _parse_iso(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class AshbyAdapter(JobSourceAdapter):
    """Official public Ashby Job Board JSON API."""

    source_type = "ashby"

    def fetch_jobs(
        self,
        board_token: str,
        *,
        company_name: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> list[RawJobPosting]:
        url = f"https://api.ashbyhq.com/posting-api/job-board/{board_token}"
        settings = get_settings()
        owns = http_client is None
        client = http_client or httpx.Client(timeout=15.0)
        try:
            resp = client.get(url, headers={"User-Agent": settings.user_agent})
            resp.raise_for_status()
            data = resp.json()
        finally:
            if owns:
                client.close()

        jobs: list[RawJobPosting] = []
        for item in data.get("jobs") or []:
            apply_url = item.get("applyUrl") or item.get("jobUrl") or ""
            title = item.get("title") or ""
            if not apply_url or not title:
                continue
            comp = item.get("compensation") or {}
            comp_raw = comp.get("compensationTierSummary")
            work_mode = "remote" if item.get("isRemote") else None
            jobs.append(
                RawJobPosting(
                    company_name=company_name or board_token.replace("-", " ").title(),
                    external_id=str(item.get("id")) if item.get("id") else None,
                    title=title,
                    description_raw=item.get("descriptionHtml")
                    or item.get("descriptionPlain")
                    or "",
                    location_raw=item.get("location"),
                    work_mode=work_mode,
                    compensation_raw=comp_raw,
                    posted_at=_parse_iso(item.get("publishedAt")),
                    apply_url=apply_url,
                    source_url=url,
                    source_type=self.source_type,
                )
            )
        return jobs
