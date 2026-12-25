from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from app.models.company import Company
from app.models.intelligence import Feedback
from app.models.job import JobOpening
from tests.conftest import make_minimal_pdf


def test_matching_shortlists_relevant_role_and_recommends_resume(auth_client: TestClient):
    tracks = {t["slug"]: t["id"] for t in auth_client.get("/api/v1/career-tracks").json()}
    ai_pdf = make_minimal_pdf(
        "Vedant Shah\nEducation\nB.Tech ICT\nSkills\nPython PyTorch Hugging Face LLM Research"
    )
    upload = auth_client.post(
        "/api/v1/resumes/upload",
        data={
            "label": "AI Research CV",
            "role_keywords": "AI Research, LLM, PyTorch",
            "target_track_ids": tracks["ai-research"],
            "is_default": "true",
        },
        files={"file": ("ai_research.pdf", ai_pdf, "application/pdf")},
    )
    assert upload.status_code == 201
    resume_id = upload.json()["id"]

    # Discover fixture jobs (includes AI Research Intern, Quant Intern, Injection JD, Expired)
    assert auth_client.post("/api/v1/discovery/run", json={"mode": "both"}).status_code == 200

    matches = auth_client.post("/api/v1/matching/evaluate-all")
    assert matches.status_code == 200, matches.text
    rows = matches.json()
    assert len(rows) == 3  # Only active openings evaluated in batch

    ai_match = next(m for m in rows if "AI Research Intern" in m["job_title"])
    assert ai_match["eligibility_passed"] is True
    assert ai_match["overall_score"] >= 60.0
    assert ai_match["recommended_resume_id"] == resume_id
    assert ai_match["scoring_weights_snapshot"]["technical_skill"] == 0.30
    assert "Linear Algebra" in ai_match["missing_skills"]
    assert "Python" not in ai_match["missing_skills"]
    assert "PyTorch" not in ai_match["missing_skills"]

    # Injection JD MUST be flagged for manual_review, never silently shortlisted!
    inj_match = next(m for m in rows if "VectorForge" in m["company_name"])
    assert inj_match["recommended_action"] == "manual_review"
    assert "prompt-injection" in (inj_match["uncertainty_notes"] or "").lower()


def test_keyword_trap_fails_eligibility_and_is_not_shortlisted(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    with SessionFactory() as db:
        comp = Company(name="Enterprise Corp", canonical_domain="enterprise.example")
        db.add(comp)
        db.flush()
        trap_job = JobOpening(
            company_id=comp.id,
            canonical_hash="trap-hash-001",
            title="AI / ML Engineer",
            description_clean=(
                "Despite the title, this role requires 8+ years of enterprise ERP consulting, "
                "PhD required, and active security clearance."
            ),
            required_skills=["SAP", "COBOL", "Python"],
            location_raw="Virginia, USA",
            work_mode="onsite",
            job_type="full_time",
            apply_url="https://enterprise.example/jobs/trap",
            source_url="https://enterprise.example/jobs",
            source_type="career_page",
            status="active",
        )
        db.add(trap_job)
        db.commit()
        trap_id = trap_job.id

    res = auth_client.post(f"/api/v1/jobs/{trap_id}/re-evaluate")
    assert res.status_code == 200
    match = res.json()
    assert match["eligibility_passed"] is False
    assert match["overall_score"] <= 48.0
    assert match["recommended_action"] == "skip"
    assert len(match["eligibility_concerns"]) >= 2
    assert "SAP" in match["missing_skills"]


def test_expired_job_skipped_and_missing_resume_flagged(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    with SessionFactory() as db:
        comp = Company(name="Old Co", canonical_domain="old.example")
        db.add(comp)
        db.flush()
        expired = JobOpening(
            company_id=comp.id,
            canonical_hash="expired-hash-001",
            title="ML Intern",
            description_clean="Python and PyTorch internship.",
            required_skills=["Python", "PyTorch"],
            deadline_at=datetime.now(UTC) - timedelta(days=3),
            apply_url="https://old.example/jobs/1",
            source_url="https://old.example/jobs",
            source_type="career_page",
            status="expired",
        )
        db.add(expired)
        db.commit()
        expired_id = expired.id

    res = auth_client.post(f"/api/v1/jobs/{expired_id}/re-evaluate")
    assert res.status_code == 200
    match = res.json()
    assert match["eligibility_passed"] is False
    assert match["recommended_action"] == "skip"
    assert "No resume uploaded yet" in (match["uncertainty_notes"] or "")


def test_configurable_weights_and_user_override_records_feedback(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    auth_client.post(
        "/api/v1/preferences",
        json={
            "name": "Custom Weights",
            "scoring_weights": {
                "technical_skill": 0.10,
                "career_alignment": 0.10,
                "eligibility": 0.10,
                "location": 0.50,
                "company_preference": 0.10,
                "compensation": 0.10,
            },
        },
    )
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    matches = auth_client.post("/api/v1/matching/evaluate-all").json()
    assert matches[0]["scoring_weights_snapshot"]["location"] == 0.5

    target_id = matches[0]["id"]
    ov = auth_client.patch(
        f"/api/v1/matches/{target_id}/override",
        json={"override_status": "shortlist", "comment": "Strong lab reputation"},
    )
    assert ov.status_code == 200
    assert ov.json()["user_override_status"] == "shortlist"

    with SessionFactory() as db:
        fb = db.query(Feedback).filter(Feedback.target_id == target_id).first()
        assert fb is not None
        assert fb.signal == "override_shortlist"
