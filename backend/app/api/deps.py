from __future__ import annotations

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import UnauthorizedError
from app.db.session import get_db
from app.models.user import User
from app.security.auth import decode_access_token


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    settings = get_settings()
    token: str | None = None

    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
    elif settings.cookie_name in request.cookies:
        token = request.cookies[settings.cookie_name]

    if not token:
        raise UnauthorizedError("Authentication required")

    payload = decode_access_token(token)
    user = db.get(User, payload["sub"])
    if not user or not user.is_active:
        raise UnauthorizedError("User account is inactive or missing")
    return user
