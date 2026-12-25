from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

from app.services.liveness import check_job_liveness


def _resp(code: int, text: str = "") -> MagicMock:
    r = MagicMock()
    r.status_code = code
    r.text = text
    c = MagicMock()
    c.get.return_value = r
    return c


def test_expired_deadline_detected():
    res = check_job_liveness(
        apply_url="https://example.com/jobs/1",
        deadline_at=datetime.now(UTC) - timedelta(days=2),
        perform_network_check=False,
    )
    assert res.status == "expired"


def test_http_404_and_closure_marker_detected():
    res_404 = check_job_liveness(
        apply_url="https://example.com/jobs/404",
        deadline_at=None,
        http_client=_resp(404),
        perform_network_check=True,
    )
    assert res_404.status == "closed"

    res_text = check_job_liveness(
        apply_url="https://example.com/jobs/closed",
        deadline_at=None,
        http_client=_resp(200, "Sorry, we are no longer accepting applications."),
        perform_network_check=True,
    )
    assert res_text.status == "closed"


def test_captcha_and_403_marked_unreachable_never_bypassed():
    res_403 = check_job_liveness(
        apply_url="https://example.com/jobs/403",
        deadline_at=None,
        http_client=_resp(403),
        perform_network_check=True,
    )
    assert res_403.status == "unreachable"

    res_cap = check_job_liveness(
        apply_url="https://example.com/jobs/cap",
        deadline_at=None,
        http_client=_resp(200, "Please verify you are human - CAPTCHA"),
        perform_network_check=True,
    )
    assert res_cap.status == "unreachable"


def test_active_200_page():
    res = check_job_liveness(
        apply_url="https://example.com/jobs/open",
        deadline_at=datetime.now(UTC) + timedelta(days=10),
        http_client=_resp(200, "Apply now for our ML Engineer Intern role."),
        perform_network_check=True,
    )
    assert res.status == "active"
