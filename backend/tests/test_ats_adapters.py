from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from app.core.exceptions import AtomError
from app.integrations.ats.ashby import AshbyAdapter
from app.integrations.ats.generic_html import fetch_career_page_jobs
from app.integrations.ats.greenhouse import GreenhouseAdapter
from app.integrations.ats.lever import LeverAdapter


def _mock_client(status_code: int = 200, json_data=None, text: str = "") -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    resp.json.return_value = json_data
    resp.text = text
    resp.raise_for_status = MagicMock()
    client = MagicMock()
    client.get.return_value = resp
    return client


def test_greenhouse_adapter_parses_jobs():
    client = _mock_client(
        json_data={
            "jobs": [
                {
                    "id": 42,
                    "title": "AI Engineer Intern",
                    "location": {"name": "Remote"},
                    "absolute_url": "https://boards.greenhouse.io/acme/jobs/42",
                    "content": "<p>Python and PyTorch</p>",
                    "updated_at": "2026-12-20T10:00:00Z",
                }
            ]
        }
    )
    jobs = GreenhouseAdapter().fetch_jobs("acme", company_name="Acme AI", http_client=client)
    assert len(jobs) == 1
    assert jobs[0].company_name == "Acme AI"
    assert jobs[0].source_type == "greenhouse"
    assert jobs[0].external_id == "42"


def test_lever_adapter_parses_jobs():
    client = _mock_client(
        json_data=[
            {
                "id": "lev-1",
                "text": "Quant Research Intern",
                "applyUrl": "https://jobs.lever.co/qfirm/lev-1/apply",
                "categories": {"location": "London"},
                "workplaceType": "hybrid",
                "descriptionPlain": "C++ and statistics",
                "createdAt": 1730000000000,
            }
        ]
    )
    jobs = LeverAdapter().fetch_jobs("qfirm", company_name="QFirm", http_client=client)
    assert len(jobs) == 1
    assert jobs[0].work_mode == "hybrid"
    assert jobs[0].location_raw == "London"


def test_ashby_adapter_parses_jobs():
    client = _mock_client(
        json_data={
            "jobs": [
                {
                    "id": "ash-1",
                    "title": "ML Systems Intern",
                    "applyUrl": "https://jobs.ashbyhq.com/vf/ash-1",
                    "location": "San Francisco",
                    "isRemote": True,
                    "descriptionPlain": "CUDA and PyTorch",
                }
            ]
        }
    )
    jobs = AshbyAdapter().fetch_jobs("vf", company_name="VF", http_client=client)
    assert len(jobs) == 1
    assert jobs[0].work_mode == "remote"


def test_generic_html_refuses_captcha_and_403():
    blocked = _mock_client(status_code=403, text="Forbidden")
    with pytest.raises(AtomError) as exc_info:
        fetch_career_page_jobs(
            "https://example.com/careers", company_name="Example", http_client=blocked
        )
    assert exc_info.value.code == "access_restricted"

    captcha = _mock_client(status_code=200, text="<html>Please verify you are human captcha</html>")
    with pytest.raises(AtomError) as exc_info2:
        fetch_career_page_jobs(
            "https://example.com/careers", company_name="Example", http_client=captcha
        )
    assert exc_info2.value.code == "captcha_detected"


def test_generic_html_extracts_role_links():
    html_page = """
    <html><body>
      <a href="/jobs/1">ML Research Intern</a>
      <a href="/about">About Us</a>
      <a href="/jobs/2">Quantitative Developer Intern</a>
    </body></html>
    """
    client = _mock_client(status_code=200, text=html_page)
    jobs = fetch_career_page_jobs(
        "https://example.com/careers", company_name="Example", http_client=client
    )
    titles = [j.title for j in jobs]
    assert "ML Research Intern" in titles
    assert "Quantitative Developer Intern" in titles
    assert "About Us" not in titles
