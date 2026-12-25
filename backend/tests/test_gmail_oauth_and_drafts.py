from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import AtomError
from app.integrations.gmail.client import GmailClient, build_raw_mime
from app.integrations.gmail.mock_client import MockGmailClient
from app.integrations.gmail.oauth import (
    PHASE5_GMAIL_SCOPES,
    get_valid_access_token,
    store_oauth_tokens,
)
from app.models.user import OAuthCredential, User


def test_gmail_oauth_pkce_flow_encrypts_tokens_and_handles_failures(
    auth_client: TestClient, test_env
):
    _, SessionFactory, _ = test_env

    # Initially disconnected
    st = auth_client.get("/api/v1/settings/gmail/status").json()
    assert st["connected"] is False
    assert st["send_enabled"] is False
    assert "gmail.send" not in " ".join(PHASE5_GMAIL_SCOPES)

    # Start PKCE connect
    conn = auth_client.post("/api/v1/settings/gmail/connect").json()
    state = conn["state"]

    # Bad CSRF state rejected
    bad_state = auth_client.get("/api/v1/settings/gmail/callback?code=ok&state=wrong-state")
    assert bad_state.status_code == 422

    # Simulated OAuth failure rejected
    fail_cb = auth_client.get(f"/api/v1/settings/gmail/callback?code=fail&state={state}")
    assert fail_cb.status_code == 502

    # Valid PKCE flow succeeds & encrypts tokens at rest
    conn2 = auth_client.post("/api/v1/settings/gmail/connect").json()
    cb = auth_client.get(
        f"/api/v1/settings/gmail/callback?code=mock-ok&state={conn2['state']}"
        "&account_email=sandbox@example.com"
    )
    assert cb.status_code == 200
    assert cb.json()["connected"] is True

    with SessionFactory() as db:
        cred = db.query(OAuthCredential).first()
        assert cred is not None
        # Raw plaintext token MUST NOT be stored unencrypted
        assert b"mock-access-" not in cred.encrypted_access_token
        assert b"mock-refresh-" not in (cred.encrypted_refresh_token or b"")

        # Expired token refreshes cleanly in mock mode
        cred.expires_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()
        refreshed = get_valid_access_token(db, user_id=cred.user_id)
        assert refreshed.startswith("mock-refreshed-")

    # Disconnect revokes token
    disc = auth_client.post("/api/v1/settings/gmail/disconnect")
    assert disc.status_code == 200
    assert auth_client.get("/api/v1/settings/gmail/status").json()["connected"] is False


def test_gmail_draft_creation_and_failure_handling(auth_client: TestClient):
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    sal = next(
        c for c in auth_client.get("/api/v1/companies").json() if c["name"] == "Sample AI Lab"
    )
    auth_client.post(f"/api/v1/companies/{sal['id']}/research")
    verified = auth_client.get(f"/api/v1/companies/{sal['id']}/contacts").json()[0]

    draft = auth_client.post(
        "/api/v1/emails/drafts/generate",
        json={
            "company_id": sal["id"],
            "recipient_contact_id": verified["id"],
            "email_type": "research_internship",
        },
    ).json()

    saved = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/save-to-gmail")
    assert saved.status_code == 200, saved.text
    assert saved.json()["status"] == "draft_gmail"
    assert saved.json()["gmail_draft_id"].startswith("mock-draft-")

    # Simulated Gmail draft creation failure surfaces 502 cleanly
    failing = MockGmailClient(fail_draft=True)
    with patch("app.api.v1.emails.get_gmail_draft_client", return_value=failing):
        err = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/save-to-gmail")
        assert err.status_code == 502


def test_gmail_rest_client_builds_mime_and_handles_http_errors():
    raw = build_raw_mime(
        to_email="recruiter@acme.ai",
        subject="Research Intern",
        body_text="Hello",
        attachment_filename="cv.pdf",
        attachment_bytes=b"%PDF-1.4",
    )
    assert len(raw) > 20

    mock_http = MagicMock()
    ok_resp = MagicMock()
    ok_resp.status_code = 200
    ok_resp.json.return_value = {"id": "d-123", "message": {"id": "m-1", "threadId": "t-1"}}
    mock_http.post.return_value = ok_resp
    client = GmailClient("tok", http_client=mock_http)
    res = client.create_draft(to_email="recruiter@acme.ai", subject="Hi", body_text="Test")
    assert res.draft_id == "d-123"

    err_resp = MagicMock()
    err_resp.status_code = 500
    mock_http.post.return_value = err_resp
    with pytest.raises(AtomError):
        client.create_draft(to_email="recruiter@acme.ai", subject="Hi", body_text="Test")


def test_missing_refresh_token_raises_error(test_env):
    _, SessionFactory, _ = test_env
    with SessionFactory() as db:
        user = db.query(User).first()
        store_oauth_tokens(
            db,
            user_id=user.id,
            account_email="norefresh@example.com",
            access_token="expired",
            refresh_token=None,
            scopes=PHASE5_GMAIL_SCOPES,
            expires_in_seconds=-60,
        )
        db.commit()
        with pytest.raises(AtomError) as exc:
            get_valid_access_token(db, user_id=user.id)
        assert exc.value.code == "oauth_refresh_required"
