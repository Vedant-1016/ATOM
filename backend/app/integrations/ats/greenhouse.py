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


class GreenhouseAdapter(JobSourceAdapter):
    """Official public Greenhouse Job Board JSON API."""

    source_type = "greenhouse"

    def fetch_jobs(
        self,
        board_token: str,
        *,
        company_name: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> list[RawJobPosting]:
        url = f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true"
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
            location = (item.get("location") or {}).get("name")
            apply_url = item.get("absolute_url") or ""
            if not apply_url or not item.get("title"):
                continue
            jobs.append(
                RawJobPosting(
                    company_name=company_name or board_token.replace("-", " ").title(),
                    external_id=str(item.get("id")) if item.get("id") is not None else None,
                    title=item["title"],
                    description_raw=item.get("content") or "",
                    location_raw=location,
                    posted_at=_parse_iso(item.get("updated_at")),
                    apply_url=apply_url,
                    source_url=url,
                    source_type=self.source_type,
                )
            )
        return jobs
