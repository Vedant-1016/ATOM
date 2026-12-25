from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.agents.research_agent import CompanyResearchAgent, classify_contact_verification
from app.models.approval import Approval
from app.models.company import Company
from app.models.user import User


def test_contact_verification_rules_strict():
    # Official domain + verbatim quote -> VERIFIED
    v = classify_contact_verification(
        email="recruiting@acme.ai",
        company_domain="acme.ai",
        source_url="https://acme.ai/careers",
        source_evidence="Send portfolios to recruiting@acme.ai.",
    )
    assert v.verification_status == "verified"
    assert v.domain_matches_company is True

    # Guessed email NOT appearing verbatim in evidence -> UNVERIFIED
    g = classify_contact_verification(
        email="ceo@acme.ai",
        company_domain="acme.ai",
        source_url="https://acme.ai/careers",
        source_evidence="Visit our careers portal to apply.",
    )
    assert g.verification_status == "unverified"

    # Missing evidence -> UNVERIFIED
    m = classify_contact_verification(
        email="hr@acme.ai",
        company_domain="acme.ai",
        source_url="https://acme.ai/careers",
        source_evidence="",
    )
    assert m.verification_status == "unverified"

    # Third-party directory matching company domain -> PROBABLE
    p = classify_contact_verification(
        email="talent@acme.ai",
        company_domain="acme.ai",
        source_url="https://directory.example.org/acme",
        source_evidence="Listed contact: talent@acme.ai",
    )
    assert p.verification_status == "probable"

    # Invalid syntax -> UNVERIFIED
    bad = classify_contact_verification(
        email="not-an-email",
        company_domain="acme.ai",
        source_url="https://acme.ai",
        source_evidence="not-an-email",
    )
    assert bad.verification_status == "unverified"

    # Personal email on external site -> UNVERIFIED
    pers = classify_contact_verification(
        email="john.doe@gmail.com",
        company_domain="acme.ai",
        source_url="https://forum.example.org/post",
        source_evidence="Reach john.doe@gmail.com",
    )
    assert pers.verification_status == "unverified"


def test_agent_d_live_html_extracts_verified_and_refuses_captcha(test_env):
    _, SessionFactory, _ = test_env
    agent = CompanyResearchAgent()
    agent.settings.discovery_mode = "live"
    try:
        mock_client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.text = (
            "<html><body>Contact our team at careers@livecorp.example "
            "for internships.</body></html>"
        )
        mock_resp.raise_for_status = MagicMock()
        mock_client.get.return_value = mock_resp

        with SessionFactory() as db:
            user = db.query(User).first()
            comp = Company(
                name="LiveCorp",
                canonical_domain="livecorp.example",
                careers_url="https://livecorp.example/careers",
            )
            db.add(comp)
            db.commit()
            report = agent.research_company(db, user, comp, http_client=mock_client)
            assert report.contacts_added == 1
            assert report.errors == []

        # CAPTCHA page skipped gracefully without bypassing
        cap_resp = MagicMock()
        cap_resp.status_code = 200
        cap_resp.text = "<html>Please verify you are human captcha</html>"
        cap_resp.raise_for_status = MagicMock()
        mock_client.get.return_value = cap_resp
        with SessionFactory() as db:
            user = db.query(User).first()
            comp = db.query(Company).filter(Company.name == "LiveCorp").first()
            report2 = agent.research_company(db, user, comp, http_client=mock_client)
            assert len(report2.errors) == 1
    finally:
        agent.settings.discovery_mode = "fixtures"


def test_agent_e_blocks_unverified_and_grounds_verified_draft(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env

    # Discover fixture company (Sample AI Lab) & research contacts
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    companies = auth_client.get("/api/v1/companies").json()
    sal = next(c for c in companies if c["name"] == "Sample AI Lab")

    res_report = auth_client.post(f"/api/v1/companies/{sal['id']}/research")
    assert res_report.status_code == 200
    assert res_report.json()["contacts_added"] == 1

    contacts = auth_client.get(f"/api/v1/companies/{sal['id']}/contacts").json()
    verified = contacts[0]
    assert verified["verification_status"] == "verified"

    # Manually add unverified contact -> Agent E MUST refuse drafting!
    unv = auth_client.post(
        "/api/v1/contacts",
        json={
            "company_id": sal["id"],
            "email": "guessed@sample-ai-lab.example",
            "source_url": "https://sample-ai-lab.example/careers",
            "source_evidence": "No email listed here.",
        },
    ).json()
    assert unv["verification_status"] == "unverified"

    blocked = auth_client.post(
        "/api/v1/emails/drafts/generate",
        json={
            "company_id": sal["id"],
            "recipient_contact_id": unv["id"],
            "email_type": "research_internship",
        },
    )
    assert blocked.status_code == 403

    # Add a verified project so Agent E cites it accurately
    auth_client.post(
        "/api/v1/projects",
        json={
            "title": "Sparse Autoencoder Bench",
            "summary": "Evaluated sparse autoencoders on reasoning benchmarks in PyTorch",
            "tech_stack": ["Python", "PyTorch"],
        },
    )

    draft_resp = auth_client.post(
        "/api/v1/emails/drafts/generate",
        json={
            "company_id": sal["id"],
            "recipient_contact_id": verified["id"],
            "email_type": "research_internship",
        },
    )
    assert draft_resp.status_code == 201, draft_resp.text
    draft = draft_resp.json()
    assert draft["status"] == "draft_local"
    assert "Sparse Autoencoder Bench" in draft["body_text"]
    assert draft["source_evidence"]["contact_verification_status"] == "verified"

    # Simulate an attached pending approval -> editing draft MUST invalidate it!
    with SessionFactory() as db:
        user = db.query(User).first()
        appr = Approval(
            user_id=user.id,
            action_type="email_send",
            permission_scope="email_send",
            entity_type="email_draft",
            entity_id=draft["id"],
            title="Send draft",
            rationale="Test",
            expected_outcome="Send email",
            action_snapshot={"subject": draft["subject"]},
            snapshot_hash="0" * 64,
            status="pending",
            idempotency_key="test-idem-key-invalidate",
            expires_at=datetime.now(UTC) + timedelta(hours=24),
        )
        db.add(appr)
        db.commit()
        appr_id = appr.id

    edited = auth_client.patch(
        f"/api/v1/emails/drafts/{draft['id']}",
        json={"subject": "Edited Subject Line"},
    )
    assert edited.status_code == 200
    assert edited.json()["version"] == 2

    with SessionFactory() as db:
        refreshed_appr = db.get(Approval, appr_id)
        assert refreshed_appr.status == "invalidated"

    # Verify NO direct send endpoint exists in Phase 4!
    assert auth_client.post("/api/v1/emails/send").status_code in {404, 405}
