from __future__ import annotations

import pytest

from app.core.exceptions import ForbiddenError, ValidationError
from app.security.url_policy import extract_canonical_domain, validate_external_url


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "javascript:alert(1)",
        "ftp://example.com/jobs",
        "http://localhost:8000/api/v1/health/live",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/internal",
        "http://192.168.1.1/router",
        "http://172.16.0.10/secret",
        "https://service.local/jobs",
    ],
)
def test_ssrf_and_internal_urls_blocked(bad_url: str):
    with pytest.raises(ForbiddenError):
        validate_external_url(bad_url)


def test_empty_or_malformed_url_rejected():
    with pytest.raises(ValidationError):
        validate_external_url("")


def test_valid_public_url_and_domain():
    url = "https://www.example.com/careers/ml-intern"
    assert validate_external_url(url) == url
    assert extract_canonical_domain(url) == "example.com"
