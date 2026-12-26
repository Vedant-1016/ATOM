from __future__ import annotations

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.core.exceptions import ForbiddenError
from app.integrations.browser.mock_runner import MOCK_SUBMITTED_APPLICATIONS, MockBrowserRunner
from app.models.company import Company
from app.models.job import JobOpening
from app.models.user import User
from app.security.approval_guard import AuthorizedExecutionToken
from app.services.execution_service import ExecutionService


def _resolve_required_unknowns(auth_client: TestClient, app_row: dict) -> dict:
    payload_answers = []
    for ans in app_row["answers"]:
        if ans["is_required"] and ans["needs_user_input"]:
            payload_answers.append({"field_key": ans["field_key"], "value": "Confirmed Value"})
    if payload_answers:
        resp = auth_client.patch(
            f"/api/v1/applications/{app_row['id']}/answers",
            json={"answers": payload_answers},
        )
        assert resp.status_code == 200, resp.text
        return resp.json()
    return app_row


def test_prepare_duplicate_lock_unknown_fields_and_approval_invalidation(auth_client: TestClient):
    MOCK_SUBMITTED_APPLICATIONS.clear()
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    active_jobs = auth_client.get("/api/v1/jobs?status=active").json()
    job = active_jobs[0]

    # Expired job refused
    expired_jobs = auth_client.get("/api/v1/jobs?status=expired").json()
    if expired_jobs:
        exp_resp = auth_client.post(
            "/api/v1/applications/prepare", json={"job_opening_id": expired_jobs[0]["id"]}
        )
        assert exp_resp.status_code == 422

    prep = auth_client.post("/api/v1/applications/prepare", json={"job_opening_id": job["id"]})
    assert prep.status_code == 201, prep.text
    app_row = prep.json()
    assert app_row["unresolved_required_count"] >= 1

    # Duplicate application prevented
    dup = auth_client.post("/api/v1/applications/prepare", json={"job_opening_id": job["id"]})
    assert dup.status_code == 409

    # Requesting approval while unknown required questions remain MUST fail!
    blocked = auth_client.post(f"/api/v1/applications/{app_row['id']}/request-approval")
    assert blocked.status_code == 422

    # Resolve unknowns -> approval request succeeds
    resolved = _resolve_required_unknowns(auth_client, app_row)
    assert resolved["unresolved_required_count"] == 0
    appr = auth_client.post(f"/api/v1/applications/{app_row['id']}/request-approval").json()

    # Editing an answer after approval request INVALIDATES approval!
    auth_client.patch(
        f"/api/v1/applications/{app_row['id']}/answers",
        json={"answers": [{"field_key": "start_availability", "value": "June 2027"}]},
    )
    assert auth_client.get(f"/api/v1/approvals/{appr['id']}").json()["status"] == "invalidated"

    # Fresh approval -> approve -> dry-run submission executes once
    appr2 = auth_client.post(f"/api/v1/applications/{app_row['id']}/request-approval").json()
    ok = auth_client.post(
        f"/api/v1/approvals/{appr2['id']}/approve",
        json={"snapshot_hash": appr2["snapshot_hash"], "confirm": True},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["status"] == "executed"
    assert len(MOCK_SUBMITTED_APPLICATIONS) == 1
    assert (
        auth_client.get(f"/api/v1/applications/{app_row['id']}").json()["lifecycle_status"]
        == "application_submitted"
    )


def test_captcha_handoff_blocks_submission(auth_client: TestClient, test_env):
    _, SessionFactory, _ = test_env
    with SessionFactory() as db:
        comp = Company(name="Protected Corp", canonical_domain="protected.example")
        db.add(comp)
        db.flush()
        job = JobOpening(
            company_id=comp.id,
            canonical_hash="cap-hash-001",
            title="AI Engineer Intern",
            apply_url="https://protected.example/apply?captcha=true",
            source_url="https://protected.example/jobs",
            source_type="career_page",
            status="active",
        )
        db.add(job)
        db.commit()
        jid = job.id

    prep = auth_client.post("/api/v1/applications/prepare", json={"job_opening_id": jid}).json()
    assert prep["handoff_required"] is True
    blocked = auth_client.post(f"/api/v1/applications/{prep['id']}/request-approval")
    assert blocked.status_code == 403


def test_batch_approval_per_item_rows_and_browser_failure(auth_client: TestClient):
    MOCK_SUBMITTED_APPLICATIONS.clear()
    auth_client.post("/api/v1/discovery/run", json={"mode": "role_first"})
    jobs = auth_client.get("/api/v1/jobs?status=active").json()[:2]
    apps = []
    for j in jobs:
        row = auth_client.post(
            "/api/v1/applications/prepare", json={"job_opening_id": j["id"]}
        ).json()
        apps.append(_resolve_required_unknowns(auth_client, row))

    batch = auth_client.post(
        "/api/v1/approvals/batches",
        json={"title": "Summer 2027 Batch", "application_ids": [a["id"] for a in apps]},
    )
    assert batch.status_code == 201, batch.text
    b = batch.json()
    assert len(b["approvals"]) == 2
    assert b["approvals"][0]["id"] != b["approvals"][1]["id"]

    # Approve ONLY the first item and deliberately tamper the second hash!
    res = auth_client.post(
        f"/api/v1/approvals/batches/{b['id']}/approve",
        json={
            "confirm": True,
            "items": [
                {
                    "approval_id": b["approvals"][0]["id"],
                    "snapshot_hash": b["approvals"][0]["snapshot_hash"],
                },
                {"approval_id": b["approvals"][1]["id"], "snapshot_hash": "f" * 64},
            ],
        },
    )
    assert res.status_code == 200
    assert res.json()["status"] == "partially_approved"
    assert len(MOCK_SUBMITTED_APPLICATIONS) == 1

    # Browser automation failure captured cleanly
    appr_fail = auth_client.post(f"/api/v1/applications/{apps[1]['id']}/request-approval").json()
    with patch(
        "app.services.execution_service.get_browser_runner",
        return_value=MockBrowserRunner(fail_submit=True),
    ):
        err = auth_client.post(
            f"/api/v1/approvals/{appr_fail['id']}/approve",
            json={"snapshot_hash": appr_fail["snapshot_hash"], "confirm": True},
        )
        assert err.status_code == 502
    assert auth_client.get(f"/api/v1/approvals/{appr_fail['id']}").json()["status"] == "failed"


def test_unauthorized_application_submit_without_guard_token(test_env):
    _, SessionFactory, _ = test_env
    forged = AuthorizedExecutionToken(
        approval_id="fake",
        user_id="fake",
        action_type="application_submit",
        permission_scope="application_submit",
        entity_type="application",
        entity_id="fake",
        snapshot_hash="0" * 64,
        idempotency_key="fake",
        _mint_marker=object(),
    )
    with SessionFactory() as db:
        user = db.query(User).first()
        with pytest.raises(ForbiddenError):
            ExecutionService.execute_application_submit(db, user, forged)
