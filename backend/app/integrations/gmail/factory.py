from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.gmail.base import GmailDraftClient
from app.integrations.gmail.client import GmailClient
from app.integrations.gmail.mock_client import MockGmailClient
from app.integrations.gmail.oauth import get_valid_access_token

_shared_mock_client = MockGmailClient()


def get_gmail_draft_client(db: Session, *, user_id: str) -> GmailDraftClient:
    settings = get_settings()
    if settings.gmail_mode == "mock":
        return _shared_mock_client
    access_token = get_valid_access_token(db, user_id=user_id)
    return GmailClient(access_token)
