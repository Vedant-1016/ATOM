from __future__ import annotations

import hashlib
import html
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

_STRIP_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "gh_src",
    "lever-source",
    "ref",
    "source",
    "fbclid",
    "gclid",
}

_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"<(script|style)[^>]*>.*?</\1>", re.I | re.S)
_SPACE_RE = re.compile(r"\s+")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9]+")

_SKILL_CATALOG = [
    "Python",
    "C++",
    "Rust",
    "SQL",
    "Java",
    "PyTorch",
    "TensorFlow",
    "JAX",
    "Scikit-learn",
    "Hugging Face",
    "Transformers",
    "CUDA",
    "Docker",
    "Kubernetes",
    "FastAPI",
    "PostgreSQL",
    "Redis",
    "NumPy",
    "Pandas",
    "SciPy",
    "XGBoost",
    "Stochastic Calculus",
    "Monte Carlo",
    "Time Series",
    "Linear Algebra",
    "Probability",
    "Optimization",
    "Statistics",
    "Reinforcement Learning",
    "NLP",
    "Computer Vision",
]


def canonicalize_url(url: str) -> str:
    """Normalize URL for reliable deduplication (strips tracking params & fragments)."""
    parsed = urlparse((url or "").strip())
    scheme = parsed.scheme.lower() or "https"
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in _STRIP_PARAMS
    ]
    filtered_query.sort()
    query = urlencode(filtered_query)
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_text_key(value: str | None) -> str:
    if not value:
        return ""
    return _NON_ALNUM_RE.sub(" ", value.lower()).strip()


def compute_job_canonical_hash(
    company_name: str,
    title: str,
    location: str | None = None,
) -> str:
    """Cross-source deduplication hash based on normalized company + title + primary location."""
    norm_company = normalize_text_key(company_name)
    norm_title = normalize_text_key(title)
    primary_loc = normalize_text_key((location or "unspecified").split(";")[0].split("|")[0])
    # Treat common remote variants identically.
    if "remote" in primary_loc:
        primary_loc = "remote"
    payload = f"{norm_company}|{norm_title}|{primary_loc}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    without_scripts = _SCRIPT_STYLE_RE.sub(" ", raw)
    unescaped = html.unescape(without_scripts)
    stripped = _TAG_RE.sub(" ", unescaped)
    return _SPACE_RE.sub(" ", stripped).strip()


def infer_work_mode(location: str | None, description: str | None) -> str:
    combined = f"{location or ''} {(description or '')[:600]}".lower()
    if "hybrid" in combined:
        return "hybrid"
    if "remote" in combined:
        return "remote"
    if any(w in combined for w in ("on-site", "onsite", "in-person", "in office")):
        return "onsite"
    return "unspecified"


def infer_job_type(title: str, description: str | None) -> str:
    t = title.lower()
    d = (description or "")[:600].lower()
    if "intern" in t or "co-op" in t:
        return "internship"
    if "research" in t and ("fellow" in t or "assistant" in t or "student" in d):
        return "research"
    if "intern" in d and any(w in t for w in ("student", "summer", "winter", "undergrad")):
        return "internship"
    return "full_time"


def extract_skill_mentions(text: str | None) -> list[str]:
    if not text:
        return []
    lower = text.lower()
    found: list[str] = []
    for skill in _SKILL_CATALOG:
        s_lower = skill.lower()
        if "+" in s_lower:
            hit = re.search(rf"(?<![a-z0-9]){re.escape(s_lower)}(?![a-z0-9])", lower)
        else:
            hit = re.search(rf"\b{re.escape(s_lower)}\b", lower)
        if hit:
            found.append(skill)
    return found
