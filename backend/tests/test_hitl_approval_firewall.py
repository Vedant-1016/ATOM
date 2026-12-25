from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ForbiddenError
from app.models.approval import Approval
from app.models.email import EmailDraft
from app.models.intelligence import Feedback
from app.models.user import User
from app.security.approval_guard import AuthorizedExecutionToken
from app.services.execution_service import MOCK_SENT_EMAILS, ExecutionService


def _setup_gmail_draft(auth_client: TestClient) -> dict:
    MOCK_SENT_EMAILS.clear()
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
    saved = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/save-to-gmail").json()
    return saved


def test_direct_execution_without_guard_token_blocked(test_env):
    _, SessionFactory, _ = test_env
    forged = AuthorizedExecutionToken(
        approval_id="fake",
        user_id="fake",
        action_type="email_send",
        permission_scope="email_send",
        entity_type="email_draft",
        entity_id="fake",
        snapshot_hash="0" * 64,
        idempotency_key="fake",
        _mint_marker=object(),  # NOT _GUARD_MINT_SECRET!
    )
    with SessionFactory() as db:
        user = db.query(User).first()
        with pytest.raises(ForbiddenError):
            ExecutionService.execute_email_send(db, user, forged)


def test_unauthorized_email_send_modified_replay_and_expiry(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    draft = _setup_gmail_draft(auth_client)

    # 1. Request approval
    appr_resp = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval")
    assert appr_resp.status_code == 201, appr_resp.text
    appr = appr_resp.json()
    assert appr["status"] == "pending"
    snap_hash = appr["snapshot_hash"]

    # 2. Missing confirm=true -> blocked!
    no_confirm = auth_client.post(
        f"/api/v1/approvals/{appr['id']}/approve",
        json={"snapshot_hash": snap_hash, "confirm": False},
    )
    assert no_confirm.status_code == 403
    assert len(MOCK_SENT_EMAILS) == 0

    # 3. Wrong echoed snapshot hash -> INVALIDATED, zero sent!
    bad_hash = auth_client.post(
        f"/api/v1/approvals/{appr['id']}/approve",
        json={"snapshot_hash": "a" * 64, "confirm": True},
    )
    assert bad_hash.status_code == 409
    assert auth_client.get(f"/api/v1/approvals/{appr['id']}").json()["status"] == "invalidated"
    assert len(MOCK_SENT_EMAILS) == 0

    # 4. Direct DB tamper of draft body AFTER approval request -> INVALIDATED, zero sent!
    appr2 = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval").json()
    with SessionFactory() as db:
        d = db.get(EmailDraft, draft["id"])
        d.body_text = d.body_text + "\n[TAMPERED]"
        db.commit()
    tampered = auth_client.post(
        f"/api/v1/approvals/{appr2['id']}/approve",
        json={"snapshot_hash": appr2["snapshot_hash"], "confirm": True},
    )
    assert tampered.status_code == 409
    assert len(MOCK_SENT_EMAILS) == 0

    # 5. Expired approval -> EXPIRED, zero sent!
    appr3 = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval").json()
    with SessionFactory() as db:
        a = db.get(Approval, appr3["id"])
        a.expires_at = datetime.now(UTC) - timedelta(minutes=5)
        db.commit()
    expired = auth_client.post(
        f"/api/v1/approvals/{appr3['id']}/approve",
        json={"snapshot_hash": appr3["snapshot_hash"], "confirm": True},
    )
    assert expired.status_code == 409
    assert auth_client.get(f"/api/v1/approvals/{appr3['id']}").json()["status"] == "expired"
    assert len(MOCK_SENT_EMAILS) == 0

    # 6. Paused automation blocks valid approval!
    appr4 = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval").json()
    auth_client.post("/api/v1/settings/automation/pause", json={"reason": "Hold"})
    paused = auth_client.post(
        f"/api/v1/approvals/{appr4['id']}/approve",
        json={"snapshot_hash": appr4["snapshot_hash"], "confirm": True},
    )
    assert paused.status_code == 403
    assert len(MOCK_SENT_EMAILS) == 0
    auth_client.post("/api/v1/settings/automation/resume")

    # 7. Valid approve executes ONCE via MockGmail
    ok = auth_client.post(
        f"/api/v1/approvals/{appr4['id']}/approve",
        json={"snapshot_hash": appr4["snapshot_hash"], "confirm": True},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "executed"
    assert len(MOCK_SENT_EMAILS) == 1
    assert auth_client.get(f"/api/v1/emails/drafts/{draft['id']}").json()["status"] == "sent"

    # 8. Replay attempt MUST fail with 409 and send count MUST remain 1!
    replay = auth_client.post(
        f"/api/v1/approvals/{appr4['id']}/approve",
        json={"snapshot_hash": appr4["snapshot_hash"], "confirm": True},
    )
    assert replay.status_code == 409
    assert len(MOCK_SENT_EMAILS) == 1


def test_reject_approval_resets_draft_and_logs_feedback(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    draft = _setup_gmail_draft(auth_client)
    appr = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval").json()

    rej = auth_client.post(
        f"/api/v1/approvals/{appr['id']}/reject",
        json={"reason": "Want to refine tone"},
    )
    assert rej.status_code == 200
    assert rej.json()["status"] == "rejected"
    assert auth_client.get(f"/api/v1/emails/drafts/{draft['id']}").json()["status"] == "draft_local"

    with SessionFactory() as db:
        fb = db.query(Feedback).filter(Feedback.target_id == appr["id"]).first()
        assert fb is not None
        assert fb.signal == "reject"
