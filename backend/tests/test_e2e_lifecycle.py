from __future__ import annotations

from datetime import UTC, datetime

from fastapi.testclient import TestClient

from app.agents.tracking_agent import ApplicationTrackingAgent
from app.integrations.browser.mock_runner import MOCK_SUBMITTED_APPLICATIONS
from app.integrations.gmail.base import GmailThreadMessage
from app.integrations.gmail.mock_client import MockGmailClient
from app.models.email import EmailDraft
from app.models.user import User
from app.services.execution_service import MOCK_SENT_EMAILS
from tests.conftest import make_minimal_pdf


def test_full_eight_agent_e2e_lifecycle(auth_client: TestClient, test_env):
    """Unbroken end-to-end journey exercising Agents A -> B -> C -> D -> E -> F -> G -> H."""
    _, SessionFactory, _ = test_env
    MOCK_SENT_EMAILS.clear()
    MOCK_SUBMITTED_APPLICATIONS.clear()

    # 1. Editable profile + verified project
    assert (
        auth_client.patch(
            "/api/v1/profile",
            json={
                "graduation_date": "2027",
                "location": "Gandhinagar, India",
                "links": {"github": "https://github.com/Vedant-1016"},
            },
        ).status_code
        == 200
    )
    assert (
        auth_client.post(
            "/api/v1/projects",
            json={
                "title": "Sparse Reasoning Benchmarks",
                "summary": "Built PyTorch evaluation harness for reasoning benchmarks.",
                "tech_stack": ["Python", "PyTorch"],
            },
        ).status_code
        == 201
    )

    # 2. Agent A: Upload & parse PDF resume (no silent overwrite)
    tracks = {t["slug"]: t["id"] for t in auth_client.get("/api/v1/career-tracks").json()}
    pdf = make_minimal_pdf(
        "Vedant Shah\nB.Tech ICT, Dhirubhai Ambani University\nExpected 2027\n"
        "Skills\nPython PyTorch Hugging Face Linear Algebra"
    )
    resume = auth_client.post(
        "/api/v1/resumes/upload",
        data={
            "label": "AI Research Master CV",
            "role_keywords": "AI Research, PyTorch, LLM",
            "target_track_ids": tracks["ai-research"],
            "is_default": "true",
        },
        files={"file": ("vedant_ai.pdf", pdf, "application/pdf")},
    )
    assert resume.status_code == 201
    resume_id = resume.json()["id"]

    # 3. Agent B: Watchlist + dual-mode discovery (dedup + expired + injection caught)
    auth_client.post(
        "/api/v1/watchlist",
        json={
            "company": {
                "name": "Sample AI Lab",
                "website_url": "https://sample-ai-lab.example",
                "ats_provider": "greenhouse",
                "ats_board_token": "sample-ai-lab",
            },
            "priority": "critical",
        },
    )
    disc = auth_client.post("/api/v1/discovery/run", json={"mode": "both"})
    assert disc.status_code == 200
    assert disc.json()["created_count"] == 4
    assert disc.json()["duplicate_skipped_count"] >= 1
    assert disc.json()["injection_flagged_count"] == 1

    # 4. Agent C: Evaluate all active matches
    matches = auth_client.post("/api/v1/matching/evaluate-all").json()
    ai_match = next(m for m in matches if "AI Research Intern" in m["job_title"])
    assert ai_match["eligibility_passed"] is True
    assert ai_match["recommended_resume_id"] == resume_id

    # 5. Agent D: Research Sample AI Lab -> VERIFIED contact
    sal = next(
        c for c in auth_client.get("/api/v1/companies").json() if c["name"] == "Sample AI Lab"
    )
    auth_client.post(f"/api/v1/companies/{sal['id']}/research")
    contact = auth_client.get(f"/api/v1/companies/{sal['id']}/contacts").json()[0]
    assert contact["verification_status"] == "verified"

    # 6. Agent E + Gmail Drafts + Approval Center (email_send)
    draft = auth_client.post(
        "/api/v1/emails/drafts/generate",
        json={
            "company_id": sal["id"],
            "recipient_contact_id": contact["id"],
            "job_opening_id": ai_match["job_opening_id"],
            "email_type": "research_internship",
        },
    ).json()
    assert "Sparse Reasoning Benchmarks" in draft["body_text"]
    gmail_draft = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/save-to-gmail").json()
    assert gmail_draft["status"] == "draft_gmail"

    email_appr = auth_client.post(f"/api/v1/emails/drafts/{draft['id']}/request-approval").json()
    email_exec = auth_client.post(
        f"/api/v1/approvals/{email_appr['id']}/approve",
        json={"snapshot_hash": email_appr["snapshot_hash"], "confirm": True},
    )
    assert email_exec.status_code == 200
    assert len(MOCK_SENT_EMAILS) == 1

    # 7. Agent F + Approval Center (application_submit dry-run)
    app_prep = auth_client.post(
        "/api/v1/applications/prepare",
        json={"job_opening_id": ai_match["job_opening_id"]},
    ).json()
    unknowns = [
        {"field_key": a["field_key"], "value": "May 2027"}
        for a in app_prep["answers"]
        if a["is_required"] and a["needs_user_input"]
    ]
    auth_client.patch(f"/api/v1/applications/{app_prep['id']}/answers", json={"answers": unknowns})
    app_appr = auth_client.post(f"/api/v1/applications/{app_prep['id']}/request-approval").json()
    app_exec = auth_client.post(
        f"/api/v1/approvals/{app_appr['id']}/approve",
        json={"snapshot_hash": app_appr["snapshot_hash"], "confirm": True},
    )
    assert app_exec.status_code == 200
    assert len(MOCK_SUBMITTED_APPLICATIONS) == 1

    # 8. Agent G: Sync recruiter interview invite reply -> lifecycle transitions
    with SessionFactory() as db:
        d = db.get(EmailDraft, draft["id"])
        d.gmail_thread_id = "e2e-thread-1"
        db.commit()
    mock_gmail = MockGmailClient()
    mock_gmail.threads = [
        GmailThreadMessage(
            thread_id="e2e-thread-1",
            subject="Re: AI Research Intern",
            sender="research-careers@sample-ai-lab.example",
            snippet="We would like to schedule a call for an interview!",
            received_at=datetime.now(UTC).isoformat(),
            message_count=2,
        )
    ]
    with SessionFactory() as db:
        user = db.query(User).first()
        sync = ApplicationTrackingAgent().sync_threads(db, user, gmail_client=mock_gmail)
        assert sync.applications_updated == 1

    final_app = auth_client.get(f"/api/v1/applications/{app_prep['id']}").json()
    assert final_app["lifecycle_status"] == "interview_scheduled"

    # 9. Agent H: Record feedback & verify profile remains untouched
    before_ver = auth_client.get("/api/v1/profile").json()["version"]
    auth_client.patch(
        f"/api/v1/matches/{ai_match['id']}/override",
        json={"override_status": "shortlist", "comment": "Top choice"},
    )
    assert auth_client.post("/api/v1/learned-preferences/run").json()["updated_count"] == 1
    assert auth_client.get("/api/v1/profile").json()["version"] == before_ver

    # 10. Analytics & Audit trail reflect the full journey
    kpis = auth_client.get("/api/v1/analytics/overview").json()
    assert kpis["total_jobs_discovered"] == 4
    assert kpis["emails_drafted"] == 1
    assert kpis["recruiter_responses"] == 1
    assert kpis["pending_approvals"] == 0
    assert len(auth_client.get("/api/v1/activity?limit=100").json()) >= 10
