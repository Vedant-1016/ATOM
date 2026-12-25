from __future__ import annotations

from fastapi.testclient import TestClient

from tests.conftest import make_minimal_pdf


def test_resume_upload_rejects_invalid_and_non_pdf(auth_client: TestClient):
    bad = auth_client.post(
        "/api/v1/resumes/upload",
        data={"label": "Fake PDF"},
        files={"file": ("evil.pdf", b"NOT A REAL PDF", "application/pdf")},
    )
    assert bad.status_code == 422

    bad_mime = auth_client.post(
        "/api/v1/resumes/upload",
        data={"label": "Text file"},
        files={"file": ("notes.txt", b"%PDF-1.4 hi", "text/plain")},
    )
    assert bad_mime.status_code == 422

    empty = auth_client.post(
        "/api/v1/resumes/upload",
        data={"label": "Empty"},
        files={"file": ("empty.pdf", b"", "application/pdf")},
    )
    assert empty.status_code == 422


def test_resume_upload_parse_missing_fields_and_no_silent_overwrite(auth_client: TestClient):
    pdf_bytes = make_minimal_pdf(
        "Vedant Shah\n"
        "B.Tech ICT, Dhirubhai Ambani University\n"
        "Expected 2027\n"
        "CGPA: 8.8/10\n"
        "GitHub: https://github.com/Vedant-1016\n"
        "Skills\n"
        "Python, C++, PyTorch, FastAPI, Docker, Stochastic Calculus\n"
        "Projects\n"
        "Deep RL Trading Simulator using PyTorch and C++.\n"
    )
    resp = auth_client.post(
        "/api/v1/resumes/upload",
        data={
            "label": "ML & Quant v1",
            "version_tag": "v1",
            "role_keywords": "ML Engineer, Quant Research, PyTorch",
            "is_default": "true",
        },
        files={"file": ("../../traversal_name.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 201, resp.text
    resume = resp.json()

    # Path traversal stripped from filename.
    assert "/" not in resume["original_filename"]
    assert ".." not in resume["original_filename"]
    assert resume["parse_status"] == "parsed"
    assert resume["embedding_dim"] == 768
    assert resume["parsed_structured"]["graduation_date"] == "2027"
    assert resume["parsed_structured"]["gpa"] == "8.8/10"
    assert "linkedin_url" in resume["missing_fields"]
    assert "experience_section" in resume["missing_fields"]

    # Duplicate upload rejected by SHA-256.
    dup = auth_client.post(
        "/api/v1/resumes/upload",
        data={"label": "Duplicate"},
        files={"file": ("dup.pdf", pdf_bytes, "application/pdf")},
    )
    assert dup.status_code == 409

    # CRITICAL: Verify Agent A did NOT silently overwrite verified profile!
    profile_before = auth_client.get("/api/v1/profile").json()
    assert profile_before["graduation_date"] is None
    assert profile_before["gpa"] is None

    # Attempting to apply without explicit confirmation must fail.
    unconfirmed = auth_client.post(
        f"/api/v1/resumes/{resume['id']}/apply-parsed",
        json={"confirm_apply": False, "apply_gpa": True},
    )
    assert unconfirmed.status_code == 422

    # Applying with explicit confirmation updates ONLY the chosen fields & skills.
    confirmed = auth_client.post(
        f"/api/v1/resumes/{resume['id']}/apply-parsed",
        json={
            "confirm_apply": True,
            "apply_graduation_date": True,
            "apply_gpa": True,
            "apply_github_url": True,
            "apply_skills": ["Docker", "FastAPI"],
        },
    )
    assert confirmed.status_code == 200
    assert set(confirmed.json()["skills_added"]) == {"Docker", "FastAPI"}

    profile_after = auth_client.get("/api/v1/profile").json()
    assert profile_after["graduation_date"] == "2027"
    assert profile_after["gpa"] == "8.8/10"
    assert profile_after["links"]["github"] == "https://github.com/Vedant-1016"

    # Resume download round-trip works.
    dl = auth_client.get(f"/api/v1/resumes/{resume['id']}/download")
    assert dl.status_code == 200
    assert dl.content == pdf_bytes


def test_resume_recommendation_selects_best_track_match(auth_client: TestClient):
    tracks = {t["slug"]: t["id"] for t in auth_client.get("/api/v1/career-tracks").json()}
    ai_pdf = make_minimal_pdf("Vedant\nSkills\nPython PyTorch Hugging Face Transformers LLM")
    quant_pdf = make_minimal_pdf("Vedant\nSkills\nC++ Stochastic Calculus Monte Carlo Time Series")

    r1 = auth_client.post(
        "/api/v1/resumes/upload",
        data={
            "label": "AI Research CV",
            "role_keywords": "AI Research, LLM, Transformers",
            "target_track_ids": tracks["ai-research"],
        },
        files={"file": ("ai.pdf", ai_pdf, "application/pdf")},
    ).json()
    r2 = auth_client.post(
        "/api/v1/resumes/upload",
        data={
            "label": "Quant Research CV",
            "role_keywords": "Quant, Stochastic, C++",
            "target_track_ids": tracks["quant-research"],
        },
        files={"file": ("quant.pdf", quant_pdf, "application/pdf")},
    ).json()

    rec = auth_client.post(
        "/api/v1/resumes/recommend",
        json={
            "job_text": (
                "Seeking a Quantitative Researcher with strong C++, "
                "Monte Carlo, and stochastic modeling."
            ),
            "track_id": tracks["quant-research"],
        },
    )
    assert rec.status_code == 200
    assert rec.json()["resume_id"] == r2["id"]
    assert rec.json()["resume_id"] != r1["id"]
