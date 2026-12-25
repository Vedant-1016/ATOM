from __future__ import annotations

import base64
import hashlib

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    raw_key = settings.encryption_key.strip()
    if raw_key:
        key_bytes = raw_key.encode("utf-8")
    else:
        # Derive a deterministic dev key from SECRET_KEY only outside production.
        if settings.app_env == "production":
            raise ValueError("ENCRYPTION_KEY must be explicitly configured in production.")
        digest = hashlib.sha256(settings.effective_secret_key().encode("utf-8")).digest()
        key_bytes = base64.urlsafe_b64encode(digest)
    return Fernet(key_bytes)


def encrypt_secret(plaintext: str) -> bytes:
    return _get_fernet().encrypt(plaintext.encode("utf-8"))


def decrypt_secret(ciphertext: bytes) -> str:
    try:
        return _get_fernet().decrypt(ciphertext).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Failed to decrypt credential: invalid key or corrupted payload.") from exc
