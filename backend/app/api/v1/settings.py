from __future__ import annotations

import json
import secrets
from datetime import UTC, datetime, timedelta

import httpx
from fastapi import APIRouter, Depends, Query
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.exceptions import ValidationError
from app.db.session import get_db
from app.integrations.gmail.oauth import (
    PHASE5_GMAIL_SCOPES,
    build_authorization_url,
    exchange_auth_code,
    generate_pkce_pair,
    store_oauth_tokens,
)
from app.models.user import OAuthCredential, User
from app.schemas.career import PauseRequest, SystemSettingsOut
from app.security.crypto import decrypt_secret, encrypt_secret
from app.services.audit_service import log_activity

router = APIRouter(prefix="/settings", tags=["settings"])

# Stateless encrypted PKCE state helper so OAuth works reliably across serverless instances.
_PENDING_PKCE: dict[str, tuple[str, str]] = {}


def _encode_oauth_state(user_id: str, verifier: str) -> str:
    payload = {
        "u": user_id,
        "v": verifier,
        "exp": int((datetime.now(UTC) + timedelta(minutes=10)).timestamp()),
        "n": secrets.token_hex(8),
    }
    return encrypt_secret(json.dumps(payload)).decode("ascii")


def _decode_oauth_state(state: str) -> tuple[str, str] | None:
    if state in _PENDING_PKCE:
        return _PENDING_PKCE.pop(state)
    try:
        data = json.loads(decrypt_secret(state.encode("ascii")))
        if int(data["exp"]) < int(datetime.now(UTC).timestamp()):
            return None
        return str(data["u"]), str(data["v"])
    except Exception:
        return None


def _fetch_gmail_profile_email(access_token: str) -> str | None:
    try:
        with httpx.Client(timeout=10.0) as client:
            resp = client.get(
                "https://gmail.googleapis.com/gmail/v1/users/me/profile",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if resp.status_code == 200:
                return resp.json().get("emailAddress")
    except httpx.HTTPError:
        return None
    return None


@router.get("", response_model=SystemSettingsOut)
def get_system_settings(user: User = Depends(get_current_user)) -> SystemSettingsOut:
    s = get_settings()
    return SystemSettingsOut(
        app_env=s.app_env,
        llm_mode=s.llm_mode,
        llm_base_url=s.llm_base_url,
        llm_model_primary=s.llm_model_primary,
        llm_model_light=s.llm_model_light,
        embedding_mode=s.embedding_mode,
        embedding_model=s.embedding_model,
        embedding_dim=s.embedding_dim,
        storage_backend=s.storage_backend,
        discovery_mode=s.discovery_mode,
        gmail_mode=s.gmail_mode,
        browser_submit_mode=s.browser_submit_mode,
        automation_paused=user.automation_paused,
        automation_paused_reason=user.automation_paused_reason,
    )


@router.post("/automation/pause")
def pause_automation(
    payload: PauseRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    db_user = db.get(User, user.id)
    assert db_user is not None
    db_user.automation_paused = True
    db_user.automation_paused_reason = payload.reason
    db_user.automation_paused_at = datetime.now(UTC)
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="automation_paused",
        entity_type="user",
        entity_id=user.id,
        severity="warning",
        summary=f"Automation paused: {payload.reason}",
    )
    db.commit()
    return {"automation_paused": True, "reason": payload.reason}


@router.post("/automation/resume")
def resume_automation(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    db_user = db.get(User, user.id)
    assert db_user is not None
    db_user.automation_paused = False
    db_user.automation_paused_reason = None
    db_user.automation_paused_at = None
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="automation_resumed",
        entity_type="user",
        entity_id=user.id,
        summary="Automation resumed by user.",
    )
    db.commit()
    return {"automation_paused": False}


@router.get("/gmail/status")
def gmail_status(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, object]:
    settings = get_settings()
    cred = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.user_id == user.id,
            OAuthCredential.provider == "gmail",
            OAuthCredential.revoked_at.is_(None),
        )
    )
    return {
        "gmail_mode": settings.gmail_mode,
        "connected": cred is not None,
        "account_email": cred.account_email if cred else None,
        "scopes": cred.scopes if cred else [],
        "expires_at": cred.expires_at.isoformat() if cred and cred.expires_at else None,
        "send_enabled": settings.gmail_mode in {"sandbox", "live"} and cred is not None,
    }


@router.post("/gmail/connect")
def gmail_connect(user: User = Depends(get_current_user)) -> dict[str, object]:
    verifier, challenge = generate_pkce_pair()
    state = _encode_oauth_state(user.id, verifier)
    auth_url = build_authorization_url(
        state=state, code_challenge=challenge, scopes=PHASE5_GMAIL_SCOPES
    )
    return {
        "authorization_url": auth_url,
        "state": state,
        "scopes": PHASE5_GMAIL_SCOPES,
    }


@router.get("/gmail/callback")
def gmail_callback(
    code: str = Query(...),
    state: str = Query(...),
    account_email: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    pending = _decode_oauth_state(state)
    if not pending:
        raise ValidationError("Invalid or expired OAuth state parameter.")
    user_id, verifier = pending
    tokens = exchange_auth_code(code=code, code_verifier=verifier)
    settings = get_settings()
    access_token = str(tokens["access_token"])
    fetched_email = (
        _fetch_gmail_profile_email(access_token) if settings.gmail_mode != "mock" else None
    )
    resolved_email = (
        fetched_email or account_email or settings.gmail_test_account or "mock-sandbox@example.com"
    )
    scopes_raw = str(tokens.get("scope", "")).split() or list(PHASE5_GMAIL_SCOPES)
    cred = store_oauth_tokens(
        db,
        user_id=user_id,
        account_email=resolved_email,
        access_token=access_token,
        refresh_token=str(tokens["refresh_token"]) if tokens.get("refresh_token") else None,
        scopes=scopes_raw,
        expires_in_seconds=int(tokens.get("expires_in", 3600)),
    )
    log_activity(
        db,
        user_id=user_id,
        actor_type="user",
        actor_name=resolved_email,
        event_type="gmail_oauth_connected",
        entity_type="oauth_credential",
        entity_id=cred.id,
        summary=f"Connected Gmail OAuth ({settings.gmail_mode} mode) with least-privilege scopes.",
        details={"scopes": scopes_raw},
    )
    db.commit()
    if settings.gmail_mode != "mock":
        target = f"{settings.frontend_origin.rstrip('/')}/settings?gmail=connected"
        return RedirectResponse(url=target, status_code=302)
    return {
        "connected": True,
        "account_email": cred.account_email,
        "scopes": cred.scopes,
        "gmail_mode": settings.gmail_mode,
    }


@router.post("/gmail/disconnect")
def gmail_disconnect(
    user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, bool]:
    creds = db.scalars(
        select(OAuthCredential).where(
            OAuthCredential.user_id == user.id,
            OAuthCredential.provider == "gmail",
            OAuthCredential.revoked_at.is_(None),
        )
    ).all()
    now = datetime.now(UTC)
    for cred in creds:
        cred.revoked_at = now
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="gmail_oauth_disconnected",
        summary="Revoked stored Gmail OAuth credentials.",
    )
    db.commit()
    return {"connected": False}
