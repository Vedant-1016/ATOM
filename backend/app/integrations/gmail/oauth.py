from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AtomError, ValidationError
from app.models.user import OAuthCredential
from app.security.crypto import decrypt_secret, encrypt_secret

# Least-privilege scopes for Phase 5 (drafts + reply monitoring).
# gmail.send is intentionally NOT requested until Phase 6 explicitly enables live sending.
PHASE5_GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.readonly",
]

_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
_TOKEN_URL = "https://oauth2.googleapis.com/token"


def generate_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest())
        .decode("ascii")
        .rstrip("=")
    )
    return verifier, challenge


def build_authorization_url(
    *, state: str, code_challenge: str, scopes: list[str] | None = None
) -> str:
    settings = get_settings()
    if settings.gmail_mode == "mock":
        return f"{settings.google_redirect_uri}?code=mock-auth-code&state={state}"
    if not settings.google_client_id:
        raise ValidationError(
            "GOOGLE_CLIENT_ID is not configured. Set credentials in .env or use GMAIL_MODE=mock."
        )
    params = {
        "client_id": settings.google_client_id,
        "redirect_uri": settings.google_redirect_uri,
        "response_type": "code",
        "scope": " ".join(scopes or PHASE5_GMAIL_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
    }
    return f"{_AUTH_URL}?{urlencode(params)}"


def store_oauth_tokens(
    db: Session,
    *,
    user_id: str,
    account_email: str,
    access_token: str,
    refresh_token: str | None,
    scopes: list[str],
    expires_in_seconds: int = 3600,
) -> OAuthCredential:
    existing = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.user_id == user_id,
            OAuthCredential.provider == "gmail",
            OAuthCredential.account_email == account_email.lower(),
        )
    )
    expires_at = datetime.now(UTC) + timedelta(seconds=expires_in_seconds)
    enc_access = encrypt_secret(access_token)
    enc_refresh = encrypt_secret(refresh_token) if refresh_token else None

    if existing:
        existing.encrypted_access_token = enc_access
        if enc_refresh is not None:
            existing.encrypted_refresh_token = enc_refresh
        existing.scopes = scopes
        existing.expires_at = expires_at
        existing.revoked_at = None
        cred = existing
    else:
        cred = OAuthCredential(
            user_id=user_id,
            provider="gmail",
            account_email=account_email.lower(),
            encrypted_access_token=enc_access,
            encrypted_refresh_token=enc_refresh,
            scopes=scopes,
            expires_at=expires_at,
        )
        db.add(cred)
    db.flush()
    return cred


def exchange_auth_code(
    *,
    code: str,
    code_verifier: str,
    http_client: httpx.Client | None = None,
) -> dict[str, object]:
    settings = get_settings()
    if settings.gmail_mode == "mock":
        if code == "fail":
            raise AtomError(
                "Simulated Gmail OAuth exchange failure.", code="oauth_failed", status_code=502
            )
        return {
            "access_token": f"mock-access-{secrets.token_hex(8)}",
            "refresh_token": f"mock-refresh-{secrets.token_hex(8)}",
            "expires_in": 3600,
            "scope": " ".join(PHASE5_GMAIL_SCOPES),
        }

    if not settings.google_client_id or not settings.google_client_secret:
        raise ValidationError("Google OAuth client credentials are missing.")

    owns = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.post(
            _TOKEN_URL,
            data={
                "code": code,
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "redirect_uri": settings.google_redirect_uri,
                "grant_type": "authorization_code",
                "code_verifier": code_verifier,
            },
        )
        if resp.status_code >= 400:
            raise AtomError(
                f"Gmail OAuth token exchange failed (HTTP {resp.status_code}).",
                code="oauth_failed",
                status_code=502,
            )
        return resp.json()
    except httpx.HTTPError as exc:
        raise AtomError(
            f"Gmail OAuth network error: {exc}", code="oauth_failed", status_code=502
        ) from exc
    finally:
        if owns:
            client.close()


def get_valid_access_token(
    db: Session,
    *,
    user_id: str,
    http_client: httpx.Client | None = None,
) -> str:
    cred = db.scalar(
        select(OAuthCredential).where(
            OAuthCredential.user_id == user_id,
            OAuthCredential.provider == "gmail",
            OAuthCredential.revoked_at.is_(None),
        )
    )
    if not cred:
        raise AtomError(
            "Gmail account is not connected. Connect OAuth in Settings first.",
            code="gmail_not_connected",
            status_code=400,
        )

    now = datetime.now(UTC)
    exp = cred.expires_at
    if exp is not None and exp.tzinfo is None:
        exp = exp.replace(tzinfo=UTC)

    if exp is None or exp > now + timedelta(seconds=60):
        return decrypt_secret(cred.encrypted_access_token)

    # Attempt refresh when expired
    if not cred.encrypted_refresh_token:
        raise AtomError(
            "Gmail access token expired and no refresh token is stored. Reconnect OAuth.",
            code="oauth_refresh_required",
            status_code=401,
        )

    settings = get_settings()
    refresh_tok = decrypt_secret(cred.encrypted_refresh_token)
    if settings.gmail_mode == "mock":
        new_tok = f"mock-refreshed-{secrets.token_hex(6)}"
        cred.encrypted_access_token = encrypt_secret(new_tok)
        cred.expires_at = now + timedelta(hours=1)
        db.commit()
        return new_tok

    owns = http_client is None
    client = http_client or httpx.Client(timeout=15.0)
    try:
        resp = client.post(
            _TOKEN_URL,
            data={
                "client_id": settings.google_client_id,
                "client_secret": settings.google_client_secret,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            },
        )
        if resp.status_code >= 400:
            raise AtomError(
                "Failed to refresh Gmail OAuth token. Reconnect your account.",
                code="oauth_refresh_failed",
                status_code=401,
            )
        data = resp.json()
        new_access = data["access_token"]
        cred.encrypted_access_token = encrypt_secret(new_access)
        cred.expires_at = now + timedelta(seconds=int(data.get("expires_in", 3600)))
        db.commit()
        return new_access
    except httpx.HTTPError as exc:
        raise AtomError(
            f"Token refresh error: {exc}", code="oauth_refresh_failed", status_code=502
        ) from exc
    finally:
        if owns:
            client.close()
