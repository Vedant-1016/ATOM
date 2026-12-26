from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.agents.tracking_agent import ApplicationTrackingAgent, classify_reply_text
from app.integrations.gmail.base import GmailThreadMessage
from app.integrations.gmail.mock_client import MockGmailClient
from app.models.email import EmailDraft
from app.models.user import User


def test_reply_classification():
    assert classify_reply_text("Re: Intern", "We'd love to schedule a call!") == "interview_invite"
    assert classify_reply_text("Update", "Unfortunately, not moving forward.") == "rejection"
    assert (
        classify_reply_text("Re: Note", "Thank you for reaching out, happy to connect")
        == "reply_positive"
    )
    assert classify_reply_text("OOO", "Out of office until Monday") == "auto_reply"
    assert classify_reply_text("Newsletter", "Weekly deals inside") == "unrelated"


def test_agent_g_syncs_replies_and_prepares_draft_only_followups(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    sal = next(
        c for c in auth_client.get("/api/v1/companies").json() if c["name"] == "Sample AI Lab"
    )
    auth_client.post(f"/api/v1/companies/{sal['id']}/research")
    verified = auth_client.get(f"/api/v1/companies/{sal['id']}/contacts").json()[0]

    draft = auth_client.post(
        "/api/v1/emails/drafts/generate",
        json={"company_id": sal["id"], "recipient_contact_id": verified["id"]},
    ).json()

    # Mark sent 10 days ago with a thread ID to exercise reply sync + follow-up prep
    with SessionFactory() as db:
        d = db.get(EmailDraft, draft["id"])
        d.status = "sent"
        d.sent_at = datetime.now(UTC) - timedelta(days=10)
        d.gmail_thread_id = "thread-xyz"
        db.commit()

    # Sync mock interview reply
    mock = MockGmailClient()
    mock.threads = [
        GmailThreadMessage(
            thread_id="thread-xyz",
            subject="Re: AI Research Intern",
            sender="recruiter@sample-ai-lab.example",
            snippet="We'd like to schedule a technical screen this week.",
            received_at=datetime.now(UTC).isoformat(),
            message_count=2,
        )
    ]
    with SessionFactory() as db:
        user = db.query(User).first()
        summary = ApplicationTrackingAgent().sync_threads(db, user, gmail_client=mock)
        assert summary.replies_classified == 1
        assert summary.notifications_created == 1

    # Prepare follow-ups -> MUST be draft_local only, never auto-sent!
    fu = auth_client.post("/api/v1/tracking/follow-ups/prepare?older_than_days=7")
    assert fu.status_code == 200
    assert fu.json()["count"] == 1
    fu_draft = auth_client.get(f"/api/v1/emails/drafts/{fu.json()['created_draft_ids'][0]}").json()
    assert fu_draft["email_type"] == "follow_up"
    assert fu_draft["status"] == "draft_local"

    # Second run must not create duplicate follow-up
    fu2 = auth_client.post("/api/v1/tracking/follow-ups/prepare?older_than_days=7")
    assert fu2.json()["count"] == 0


def test_agent_h_learns_reviewable_preferences_without_mutating_profile(auth_client: TestClient):
    before_profile = auth_client.get("/api/v1/profile").json()
    before_skills = auth_client.get("/api/v1/skills").json()

    auth_client.post(
        "/api/v1/feedback",
        json={"target_type": "job_match", "target_id": "j1", "signal": "override_shortlist"},
    )
    auth_client.post(
        "/api/v1/feedback",
        json={"target_type": "job_match", "target_id": "j2", "signal": "override_shortlist"},
    )

    run = auth_client.post("/api/v1/learned-preferences/run")
    assert run.status_code == 200
    assert run.json()["updated_count"] == 1

    prefs = auth_client.get("/api/v1/learned-preferences").json()
    assert len(prefs) == 1
    assert prefs[0]["status"] == "suggested"
    assert prefs[0]["evidence_count"] == 2

    # User activates, then disables/deletes
    act = auth_client.patch(
        f"/api/v1/learned-preferences/{prefs[0]['id']}", json={"status": "active"}
    )
    assert act.json()["status"] == "active"

    # HARD SAFETY CHECK: Verified profile & skills were NEVER altered!
    assert auth_client.get("/api/v1/profile").json()["version"] == before_profile["version"]
    assert auth_client.get("/api/v1/skills").json() == before_skills

    assert auth_client.delete(f"/api/v1/learned-preferences/{prefs[0]['id']}").status_code == 204


def test_notifications_and_analytics_endpoints(auth_client: TestClient):
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    auth_client.post("/api/v1/matching/evaluate-all")

    daily = auth_client.post("/api/v1/notifications/daily-summary")
    assert daily.status_code == 201
    notifs = auth_client.get("/api/v1/notifications?unread_only=true").json()
    assert len(notifs) >= 1
    assert auth_client.post("/api/v1/notifications/read-all").json()["marked_read"] >= 1

    overview = auth_client.get("/api/v1/analytics/overview").json()
    assert overview["total_jobs_discovered"] == 4
    funnel = auth_client.get("/api/v1/analytics/funnel").json()
    assert len(funnel["funnel"]) == 6
    tokens = auth_client.get("/api/v1/analytics/tokens").json()
    assert "by_agent" in tokens
