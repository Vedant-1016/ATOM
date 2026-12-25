from __future__ import annotations

from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.integrations.ats.base import JobSourceAdapter, RawJobPosting


class LeverAdapter(JobSourceAdapter):
    """Official public Lever Postings JSON API."""

    source_type = "lever"

    def fetch_jobs(
        self,
        board_token: str,
        *,
        company_name: str | None = None,
        http_client: httpx.Client | None = None,
    ) -> list[RawJobPosting]:
        url = f"https://api.lever.co/v0/postings/{board_token}?mode=json"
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
        for item in data if isinstance(data, list) else []:
            apply_url = item.get("applyUrl") or item.get("hostedUrl") or ""
            title = item.get("text") or ""
            if not apply_url or not title:
                continue
            categories = item.get("categories") or {}
            created_ms = item.get("createdAt")
            posted_at = (
                datetime.fromtimestamp(created_ms / 1000, tz=UTC)
                if isinstance(created_ms, (int, float))
                else None
            )
            desc = item.get("descriptionPlain") or item.get("description") or ""
            jobs.append(
                RawJobPosting(
                    company_name=company_name or board_token.replace("-", " ").title(),
                    external_id=str(item.get("id")) if item.get("id") else None,
                    title=title,
                    description_raw=desc,
                    location_raw=categories.get("location"),
                    work_mode=item.get("workplaceType"),
                    posted_at=posted_at,
                    apply_url=apply_url,
                    source_url=url,
                    source_type=self.source_type,
                )
            )
        return jobs
