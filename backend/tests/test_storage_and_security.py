from __future__ import annotations

from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from app.core.exceptions import StorageError
from app.core.logging import redact_value
from app.security.auth import hash_password, verify_password
from app.security.crypto import decrypt_secret, encrypt_secret
from app.services.storage import LocalStorageBackend, S3StorageBackend


def test_password_hash_and_verify():
    hashed = hash_password("SuperSecret!99")
    assert hashed != "SuperSecret!99"
    assert verify_password("SuperSecret!99", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_fernet_encryption_roundtrip():
    token = encrypt_secret("oauth-refresh-token-value")
    assert b"oauth-refresh-token-value" not in token
    assert decrypt_secret(token) == "oauth-refresh-token-value"


def test_secret_redaction_in_logs():
    raw = {
        "api_key": "sk-1234567890abcdef123456",
        "note": "Authorization Bearer abcdef1234567890",
        "safe": "hello",
    }
    redacted = redact_value(raw)
    assert redacted["api_key"] == "[REDACTED]"
    assert "[REDACTED]" in redacted["note"]
    assert redacted["safe"] == "hello"


def test_local_storage_blocks_path_traversal(tmp_path: Path):
    store = LocalStorageBackend(str(tmp_path))
    with pytest.raises(StorageError):
        store.put_bytes("../escape.pdf", b"%PDF-1.4")

    key = store.put_bytes("resumes/u1/test.pdf", b"%PDF-1.4 ok")
    assert store.get_bytes(key) == b"%PDF-1.4 ok"
    store.delete(key)
    with pytest.raises(StorageError):
        store.get_bytes(key)


def test_s3_cloudflare_r2_backend_mocked():
    mock_client = MagicMock()
    mock_client.get_object.return_value = {"Body": BytesIO(b"%PDF-1.4 r2")}

    with patch("app.services.storage.boto3.client", return_value=mock_client):
        store = S3StorageBackend(
            bucket="atom-resumes",
            endpoint_url="https://account.r2.cloudflarestorage.com",
            region="auto",
            access_key_id="fake-key",
            secret_access_key="fake-secret",
        )
        key = store.put_bytes("resumes/u1/cv.pdf", b"%PDF-1.4 r2")
        assert key == "resumes/u1/cv.pdf"
        mock_client.put_object.assert_called_once()
        assert store.get_bytes(key) == b"%PDF-1.4 r2"
        store.delete(key)
        mock_client.delete_object.assert_called_once()
