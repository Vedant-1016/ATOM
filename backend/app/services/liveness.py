from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

import httpx

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError, ValidationError
from app.security.url_policy import validate_external_url

_CLOSED_MARKERS = (
    "no longer accepting applications",
    "this job is no longer available",
    "this position has been filled",
    "this position has been closed",
    "role is closed",
    "job posting has expired",
)

_PROTECTION_MARKERS = (
    "captcha",
    "verify you are human",
    "cloudflare",
    "access denied",
    "please sign in to continue",
)


@dataclass
class LivenessResult:
    status: str  # active | expired | closed | unreachable
    reason: str
    http_status: int | None = None


def check_job_liveness(
    *,
    apply_url: str,
    deadline_at: datetime | None,
    current_status: str = "active",
    http_client: httpx.Client | None = None,
    perform_network_check: bool | None = None,
) -> LivenessResult:
    """Verify whether a job opening appears active without circumventing protections."""
    now = datetime.now(UTC)

    # Check deadline deterministically first.
    if deadline_at is not None:
        dl = deadline_at if deadline_at.tzinfo else deadline_at.replace(tzinfo=UTC)
        if dl < now:
            return LivenessResult(status="expired", reason="Application deadline has passed.")

    if current_status in {"expired", "closed"}:
        return LivenessResult(status=current_status, reason="Previously marked inactive.")

    settings = get_settings()
    do_http = (
        perform_network_check
        if perform_network_check is not None
        else settings.discovery_mode == "live"
    )
    if not do_http:
        return LivenessResult(
            status="active",
            reason="Verified against deadline only (DISCOVERY_MODE=fixtures).",
        )

    try:
        safe_url = validate_external_url(apply_url, resolve_dns=True)
    except (ForbiddenError, ValidationError) as exc:
        return LivenessResult(status="unreachable", reason=f"URL rejected by policy: {exc.message}")

    headers = {"User-Agent": settings.user_agent if hasattr(settings, "user_agent") else "ATOM/0.1"}
    owns_client = http_client is None
    client = http_client or httpx.Client(timeout=10.0, follow_redirects=True, max_redirects=3)
    try:
        response = client.get(safe_url, headers=headers)
        if response.status_code in {404, 410}:
            return LivenessResult(
                status="closed",
                reason=f"Official posting returned HTTP {response.status_code}.",
                http_status=response.status_code,
            )
        if response.status_code in {401, 403, 429}:
            return LivenessResult(
                status="unreachable",
                reason=(
                    f"Source returned HTTP {response.status_code}; "
                    "ATOM never bypasses access controls."
                ),
                http_status=response.status_code,
            )
        if response.status_code >= 500:
            return LivenessResult(
                status="unreachable",
                reason=f"Source server error HTTP {response.status_code}.",
                http_status=response.status_code,
            )

        body_lower = response.text[:15000].lower()
        for marker in _PROTECTION_MARKERS:
            if marker in body_lower:
                return LivenessResult(
                    status="unreachable",
                    reason=(
                        f"Access check detected ('{marker}'); manual check required. "
                        "ATOM never bypasses protections."
                    ),
                    http_status=response.status_code,
                )
        for marker in _CLOSED_MARKERS:
            if marker in body_lower:
                return LivenessResult(
                    status="closed",
                    reason=f"Posting text indicates closure ('{marker}').",
                    http_status=response.status_code,
                )
        return LivenessResult(
            status="active",
            reason="Official posting returned HTTP 200 with no closure markers.",
            http_status=response.status_code,
        )
    except httpx.HTTPError as exc:
        return LivenessResult(status="unreachable", reason=f"Network error: {exc}")
    finally:
        if owns_client:
            client.close()
