from __future__ import annotations

from fastapi.testclient import TestClient


def test_career_tracks_crud_and_duplicate_slug(auth_client: TestClient):
    resp = auth_client.post(
        "/api/v1/career-tracks",
        json={
            "name": "Computational Science",
            "slug": "computational-science",
            "target_roles": ["Computational Science Intern"],
            "priority": 5,
        },
    )
    assert resp.status_code == 201
    track_id = resp.json()["id"]

    dup = auth_client.post(
        "/api/v1/career-tracks",
        json={"name": "Dup", "slug": "computational-science"},
    )
    assert dup.status_code == 409

    patched = auth_client.patch(f"/api/v1/career-tracks/{track_id}", json={"priority": 1})
    assert patched.status_code == 200
    assert patched.json()["priority"] == 1

    assert auth_client.delete(f"/api/v1/career-tracks/{track_id}").status_code == 204


def test_skills_projects_experiences_crud(auth_client: TestClient):
    # Skill add + duplicate guard
    s = auth_client.post(
        "/api/v1/skills",
        json={"name": "CUDA", "category": "tool", "proficiency": "intermediate"},
    )
    assert s.status_code == 201
    assert auth_client.post("/api/v1/skills", json={"name": "cuda"}).status_code == 409

    # Project add + update + delete
    p = auth_client.post(
        "/api/v1/projects",
        json={
            "title": "Stochastic Volatility Solver",
            "summary": "Implemented Monte Carlo option pricing in C++ and Python.",
            "tech_stack": ["C++", "Python"],
        },
    )
    assert p.status_code == 201
    pid = p.json()["id"]
    assert (
        auth_client.patch(
            f"/api/v1/projects/{pid}", json={"impact_metrics": "5x speedup"}
        ).status_code
        == 200
    )
    assert auth_client.delete(f"/api/v1/projects/{pid}").status_code == 204

    # Experience add + delete
    e = auth_client.post(
        "/api/v1/experiences",
        json={
            "exp_type": "research",
            "organization": "DAU Lab",
            "title": "Undergraduate Researcher",
            "highlights": ["Benchmarked transformer pruning strategies."],
        },
    )
    assert e.status_code == 201
    assert auth_client.delete(f"/api/v1/experiences/{e.json()['id']}").status_code == 204
