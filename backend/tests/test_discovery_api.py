from __future__ import annotations

from fastapi.testclient import TestClient

from app.workers.tasks.discovery_tasks import execute_liveness_sweep, execute_scheduled_discovery


def test_watchlist_and_preferences_crud_and_ssrf_block(auth_client: TestClient):
    # SSRF URL rejected when adding company
    bad = auth_client.post(
        "/api/v1/companies",
        json={"name": "Evil Co", "careers_url": "http://169.254.169.254/latest/meta-data/"},
    )
    assert bad.status_code == 403

    # Add company to watchlist directly
    wl = auth_client.post(
        "/api/v1/watchlist",
        json={
            "company": {
                "name": "Sample AI Lab",
                "website_url": "https://sample-ai-lab.example",
                "ats_provider": "greenhouse",
                "ats_board_token": "sample-ai-lab",
            },
            "priority": "high",
        },
    )
    assert wl.status_code == 201, wl.text
    wl_id = wl.json()["id"]

    # Duplicate watchlist rejected
    dup = auth_client.post(
        "/api/v1/watchlist",
        json={"company_id": wl.json()["company_id"]},
    )
    assert dup.status_code == 409

    # Preference validation: scoring weights must sum to 1.0
    bad_pref = auth_client.post(
        "/api/v1/preferences",
        json={
            "name": "Bad Weights",
            "scoring_weights": {"technical_skill": 0.9, "career_alignment": 0.9},
        },
    )
    assert bad_pref.status_code == 422

    # Valid role-first preference
    pref = auth_client.post(
        "/api/v1/preferences",
        json={
            "name": "AI & Quant Internships",
            "desired_roles": ["AI Research", "Quantitative Research", "ML Systems"],
        },
    )
    assert pref.status_code == 201

    assert auth_client.delete(f"/api/v1/watchlist/{wl_id}").status_code == 204


def test_discovery_modes_dedup_expired_and_injection_flagging(auth_client: TestClient):
    # Watchlist one fixture company for Mode 1
    wl = auth_client.post(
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
    assert wl.status_code == 201

    # Run BOTH modes simultaneously
    run1 = auth_client.post("/api/v1/discovery/run", json={"mode": "both"})
    assert run1.status_code == 200, run1.text
    s1 = run1.json()
    assert s1["created_count"] == 4  # 5 fixtures minus 1 cross-source duplicate
    assert s1["duplicate_skipped_count"] >= 1
    assert s1["expired_count"] >= 1
    assert s1["injection_flagged_count"] == 1

    # Re-running must NOT create duplicate job openings
    run2 = auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    assert run2.status_code == 200
    assert run2.json()["created_count"] == 0

    # Check filtering & prompt injection flag surfaced on job card
    jobs = auth_client.get("/api/v1/jobs").json()
    assert len(jobs) == 4
    flagged = [j for j in jobs if j["raw_injection_flag"]]
    assert len(flagged) == 1
    assert "VectorForge" in flagged[0]["company_name"]

    expired = auth_client.get("/api/v1/jobs?status=expired").json()
    assert len(expired) == 1

    # Security audit event logged
    events = [e["event_type"] for e in auth_client.get("/api/v1/activity?limit=50").json()]
    assert "prompt_injection_flagged" in events
    assert "discovery_run_completed" in events

    # Explicit verify-active endpoint works
    check = auth_client.post(f"/api/v1/jobs/{expired[0]['id']}/verify-active")
    assert check.status_code == 200
    assert check.json()["status"] == "expired"


def test_discovery_respects_automation_pause_and_worker_helper(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env

    # Pause automation -> API discovery blocked with 403
    auth_client.post("/api/v1/settings/automation/pause", json={"reason": "Testing kill switch"})
    blocked = auth_client.post("/api/v1/discovery/run", json={"mode": "both"})
    assert blocked.status_code == 403

    # Scheduled worker helper also skips paused user gracefully
    with SessionFactory() as db:
        res = execute_scheduled_discovery(db, mode="both")
        assert res["results"][0]["skipped"] is True
        assert res["results"][0]["reason"] == "automation_paused"

    # Resume -> worker runs cleanly and liveness sweep executes
    auth_client.post("/api/v1/settings/automation/resume")
    with SessionFactory() as db:
        res2 = execute_scheduled_discovery(db, mode="role_first")
        assert res2["results"][0]["skipped"] is False
        sweep = execute_liveness_sweep(db)
        assert sweep["checked"] >= 1
