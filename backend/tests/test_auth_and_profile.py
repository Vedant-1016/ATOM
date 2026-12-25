from __future__ import annotations

from fastapi.testclient import TestClient


def test_health_endpoints(client: TestClient):
    assert client.get("/api/v1/health/live").json() == {"status": "ok"}
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    body = ready.json()
    assert body["status"] == "ready"
    assert body["gmail_mode"] == "mock"
    assert body["browser_submit_mode"] == "dry_run"


def test_unauthenticated_access_blocked(client: TestClient):
    assert client.get("/api/v1/profile").status_code == 401
    assert client.get("/api/v1/resumes").status_code == 401
    assert client.get("/api/v1/activity").status_code == 401


def test_seeded_profile_contains_no_fabricated_experience(auth_client: TestClient):
    profile = auth_client.get("/api/v1/profile").json()
    assert profile["degree"] == "B.Tech in Information and Communication Technology"
    assert profile["university"] == "Dhirubhai Ambani University"
    assert profile["gpa"] is None
    assert profile["graduation_date"] is None

    # No projects or experiences invented by seed.
    assert auth_client.get("/api/v1/projects").json() == []
    assert auth_client.get("/api/v1/experiences").json() == []

    # 4 initial career tracks and 6 starting skills.
    tracks = auth_client.get("/api/v1/career-tracks").json()
    assert len(tracks) == 4
    skills = {s["name"] for s in auth_client.get("/api/v1/skills").json()}
    assert {"Python", "C++", "PyTorch", "TensorFlow", "Scikit-learn", "Hugging Face"} <= skills


def test_editable_profile_and_onboarding_status(auth_client: TestClient):
    before = auth_client.get("/api/v1/onboarding/status").json()
    assert before["onboarding_completed"] is False
    assert "graduation_date" in before["missing_fields"]
    assert "gpa" in before["missing_fields"]

    updated = auth_client.patch(
        "/api/v1/profile",
        json={
            "graduation_date": "2027",
            "gpa": "8.9/10",
            "location": "Gandhinagar, India",
            "bio": "ICT undergrad focused on AI/ML and quantitative research.",
            "links": {"github": "https://github.com/Vedant-1016"},
        },
    )
    assert updated.status_code == 200
    assert updated.json()["version"] == 2
    assert updated.json()["links"]["github"] == "https://github.com/Vedant-1016"

    after = auth_client.get("/api/v1/onboarding/status").json()
    assert after["completeness_score"] > before["completeness_score"]
    assert "graduation_date" not in after["missing_fields"]

    done = auth_client.post("/api/v1/onboarding/complete")
    assert done.status_code == 200
    assert done.json()["onboarding_completed"] is True


def test_automation_pause_and_resume(auth_client: TestClient):
    pause = auth_client.post("/api/v1/settings/automation/pause", json={"reason": "Exam week"})
    assert pause.status_code == 200
    assert auth_client.get("/api/v1/settings").json()["automation_paused"] is True

    resume = auth_client.post("/api/v1/settings/automation/resume")
    assert resume.status_code == 200
    assert auth_client.get("/api/v1/settings").json()["automation_paused"] is False

    # Verify audit entries recorded.
    events = [e["event_type"] for e in auth_client.get("/api/v1/activity").json()]
    assert "automation_paused" in events
    assert "automation_resumed" in events
