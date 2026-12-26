from __future__ import annotations

from app.core.config import get_settings
from app.core.exceptions import AtomError
from app.integrations.browser.base import (
    BrowserApplicationRunner,
    FormPreview,
    SubmitReceipt,
)
from app.security.url_policy import validate_external_url

_HANDOFF_MARKERS = ("captcha", "verify you are human", "one-time password", "enter otp", "sign in")


class PlaywrightBrowserRunner(BrowserApplicationRunner):
    """Live Playwright adapter (lazy import; requires playwright + chromium installed)."""

    def inspect_form(self, apply_url: str, *, portal_type: str = "custom") -> FormPreview:
        safe_url = validate_external_url(apply_url, resolve_dns=True)
        try:
            from playwright.sync_api import sync_playwright  # type: ignore
        except ImportError as exc:
            raise AtomError(
                "Playwright is not installed. "
                "Use BROWSER_SUBMIT_MODE=dry_run or install playwright.",
                code="playwright_missing",
                status_code=503,
            ) from exc

        settings = get_settings()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page(user_agent=settings.user_agent)
            try:
                page.goto(safe_url, timeout=20000, wait_until="domcontentloaded")
                body = (page.content() or "")[:20000].lower()
                if any(m in body for m in _HANDOFF_MARKERS):
                    return FormPreview(
                        portal_type=portal_type,
                        fields=[],
                        handoff_required=True,
                        handoff_reason="Portal requires login, OTP, or CAPTCHA verification.",
                    )
                screenshot = page.screenshot(full_page=True)
                return FormPreview(
                    portal_type=portal_type,
                    fields=[],
                    screenshot_bytes=screenshot,
                )
            finally:
                browser.close()

    def submit_form(
        self,
        apply_url: str,
        *,
        answers: dict[str, str],
        resume_filename: str | None = None,
        resume_bytes: bytes | None = None,
    ) -> SubmitReceipt:
        raise AtomError(
            "Live portal form submission requires portal-specific selector verification. "
            "Keep BROWSER_SUBMIT_MODE=dry_run until portal selectors are tested on a sandbox.",
            code="live_submit_not_enabled",
            status_code=501,
        )
