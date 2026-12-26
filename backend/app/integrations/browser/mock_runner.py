from __future__ import annotations

import secrets

from app.core.exceptions import AtomError
from app.integrations.browser.base import (
    BrowserApplicationRunner,
    FormField,
    FormPreview,
    SubmitReceipt,
)

# In-memory record of dry-run/mock submissions for test verification (zero real portals hit).
MOCK_SUBMITTED_APPLICATIONS: list[dict[str, object]] = []


class MockBrowserRunner(BrowserApplicationRunner):
    """Offline dry-run runner for dev/CI simulating Greenhouse, Lever, Ashby, and portals."""

    def __init__(self, *, fail_submit: bool = False, require_captcha: bool = False) -> None:
        self.fail_submit = fail_submit
        self.require_captcha = require_captcha

    def inspect_form(self, apply_url: str, *, portal_type: str = "custom") -> FormPreview:
        if self.require_captcha or "captcha" in apply_url.lower() or "otp" in apply_url.lower():
            return FormPreview(
                portal_type=portal_type,
                fields=[],
                handoff_required=True,
                handoff_reason=(
                    "CAPTCHA / OTP / authentication gate detected on portal. "
                    "Complete this step manually; ATOM never bypasses security checks."
                ),
            )
        return FormPreview(
            portal_type=portal_type,
            fields=[
                FormField(field_key="full_name", field_label="Full Name", is_required=True),
                FormField(field_key="email", field_label="Email Address", is_required=True),
                FormField(field_key="university", field_label="University", is_required=True),
                FormField(field_key="degree", field_label="Degree Program", is_required=True),
                FormField(
                    field_key="graduation_date", field_label="Expected Graduation", is_required=True
                ),
                FormField(field_key="github", field_label="GitHub Profile", field_type="url"),
                FormField(field_key="linkedin", field_label="LinkedIn Profile", field_type="url"),
                FormField(
                    field_key="start_availability",
                    field_label="Earliest available start date (required)",
                    field_type="text",
                    is_required=True,
                ),
                FormField(
                    field_key="work_auth_question",
                    field_label="Will you require visa sponsorship for this location?",
                    field_type="select",
                    is_required=True,
                ),
            ],
        )

    def submit_form(
        self,
        apply_url: str,
        *,
        answers: dict[str, str],
        resume_filename: str | None = None,
        resume_bytes: bytes | None = None,
    ) -> SubmitReceipt:
        if self.fail_submit:
            raise AtomError(
                "Simulated browser automation failure during submission.",
                code="browser_submit_failed",
                status_code=502,
            )
        ext_id = f"mock-app-{secrets.token_hex(6)}"
        MOCK_SUBMITTED_APPLICATIONS.append(
            {
                "external_application_id": ext_id,
                "apply_url": apply_url,
                "answers": answers,
                "resume_filename": resume_filename,
                "resume_size": len(resume_bytes) if resume_bytes else 0,
            }
        )
        return SubmitReceipt(
            external_application_id=ext_id,
            confirmation_text="Dry-run application recorded (BROWSER_SUBMIT_MODE=dry_run).",
            provider="mock_dry_run",
        )
