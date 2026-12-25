from __future__ import annotations

import re
from html.parser import HTMLParser
from urllib.parse import urljoin

import httpx

from app.core.config import get_settings
from app.core.exceptions import AtomError
from app.integrations.ats.base import RawJobPosting
from app.security.url_policy import extract_canonical_domain, validate_external_url

_PROTECTION_SIGS = ("captcha", "verify you are human", "access denied", "cf-chl-")
_ROLE_LINK_RE = re.compile(
    r"(intern|engineer|research|quant|scientist|ml|ai|developer|fellow)", re.I
)


class _AnchorExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: list[tuple[str, str]] = []
        self._href: str | None = None
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            attr_map = dict(attrs)
            self._href = attr_map.get("href")
            self._buf = []

    def handle_data(self, data: str) -> None:
        if self._href is not None:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "a" and self._href is not None:
            text = " ".join(" ".join(self._buf).split())
            if text:
                self.links.append((self._href, text))
            self._href = None
            self._buf = []


def fetch_career_page_jobs(
    url: str,
    *,
    company_name: str,
    http_client: httpx.Client | None = None,
) -> list[RawJobPosting]:
    """Politely extract job links from a public official career page.

    Strictly refuses to bypass CAPTCHAs, login gates, or 403/429 responses.
    """
    safe_url = validate_external_url(url, resolve_dns=True)
    settings = get_settings()
    owns = http_client is None
    client = http_client or httpx.Client(timeout=12.0, follow_redirects=True, max_redirects=3)
    try:
        resp = client.get(safe_url, headers={"User-Agent": settings.user_agent})
        if resp.status_code in {401, 403, 429}:
            raise AtomError(
                f"Career page denied access (HTTP {resp.status_code}). "
                "ATOM does not bypass access restrictions.",
                code="access_restricted",
                status_code=503,
            )
        resp.raise_for_status()
        body = resp.text
    finally:
        if owns:
            client.close()

    lower = body[:20000].lower()
    if any(sig in lower for sig in _PROTECTION_SIGS):
        raise AtomError(
            "Anti-bot/CAPTCHA gate detected on career page; skipped without bypassing.",
            code="captcha_detected",
            status_code=503,
        )

    parser = _AnchorExtractor()
    parser.feed(body)

    seen_urls: set[str] = set()
    domain = extract_canonical_domain(safe_url)
    jobs: list[RawJobPosting] = []
    for href, label in parser.links:
        if len(label) < 6 or len(label) > 140:
            continue
        if not _ROLE_LINK_RE.search(label):
            continue
        full_url = urljoin(safe_url, href)
        if full_url in seen_urls or not full_url.startswith(("http://", "https://")):
            continue
        seen_urls.add(full_url)
        jobs.append(
            RawJobPosting(
                company_name=company_name,
                company_domain=domain,
                title=label,
                description_raw="",
                apply_url=full_url,
                source_url=safe_url,
                source_type="career_page",
            )
        )
    return jobs
