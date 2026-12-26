from __future__ import annotations

from abc import ABC, abstractmethod

from pydantic import BaseModel, Field


class FormField(BaseModel):
    field_key: str
    field_label: str
    field_type: str = "text"  # text | textarea | select | radio | checkbox | file | url
    is_required: bool = False


class FormPreview(BaseModel):
    portal_type: str
    fields: list[FormField] = Field(default_factory=list)
    handoff_required: bool = False
    handoff_reason: str | None = None
    screenshot_bytes: bytes | None = None


class SubmitReceipt(BaseModel):
    external_application_id: str
    confirmation_text: str
    provider: str


class BrowserApplicationRunner(ABC):
    """Portals adapter. Never bypasses OTP/CAPTCHA/auth; submits only via ExecutionService."""

    @abstractmethod
    def inspect_form(self, apply_url: str, *, portal_type: str = "custom") -> FormPreview:
        raise NotImplementedError

    @abstractmethod
    def submit_form(
        self,
        apply_url: str,
        *,
        answers: dict[str, str],
        resume_filename: str | None = None,
        resume_bytes: bytes | None = None,
    ) -> SubmitReceipt:
        raise NotImplementedError
