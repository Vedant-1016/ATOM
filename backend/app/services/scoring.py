from __future__ import annotations

import re
from dataclasses import dataclass, field

DEFAULT_WEIGHTS: dict[str, float] = {
    "technical_skill": 0.30,
    "career_alignment": 0.25,
    "eligibility": 0.15,
    "location": 0.15,
    "company_preference": 0.10,
    "compensation": 0.05,
}

_YEARS_EXP_RE = re.compile(r"\b(\d{1,2})\s*\+\s*years?\b", re.I)
_PHD_ONLY_RE = re.compile(r"\b(?:ph\.?d\.?\s+required|must\s+(?:hold|have)\s+a\s+ph\.?d)\b", re.I)
_CLEARANCE_RE = re.compile(
    r"\b(?:us\s+citizen(?:ship)?\s+required|active\s+security\s+clearance|ts/sci)\b", re.I
)
_PRIORITY_SCORE = {
    "critical": 1.0,
    "high": 0.85,
    "medium": 0.65,
    "low": 0.45,
}


@dataclass
class EligibilityResult:
    passed: bool
    score: float  # 0.0 - 1.0
    concerns: list[str] = field(default_factory=list)


def normalize_weights(weights: dict[str, float] | None) -> dict[str, float]:
    """Return validated scoring weights summing to 1.0 (falls back to 30/25/15/15/10/5)."""
    merged = dict(DEFAULT_WEIGHTS)
    if weights:
        for k in DEFAULT_WEIGHTS:
            if k in weights and weights[k] >= 0:
                merged[k] = float(weights[k])
    total = sum(merged.values())
    if total <= 0:
        return dict(DEFAULT_WEIGHTS)
    return {k: round(v / total, 4) for k, v in merged.items()}


def evaluate_eligibility(
    *,
    job_status: str,
    title: str,
    description: str,
    eligibility_text: str | None,
    min_years_exp: float | None,
    degree: str | None,
    work_authorization: str | None,
) -> EligibilityResult:
    """Deterministic eligibility gate checking expiry, degree, senior experience, and clearance."""
    concerns: list[str] = []
    score = 1.0
    passed = True

    if job_status in {"expired", "closed"}:
        return EligibilityResult(
            passed=False,
            score=0.0,
            concerns=[f"Job opening is {job_status} and cannot be pursued."],
        )

    combined = f"{title}\n{eligibility_text or ''}\n{description}"

    # Check PhD-only requirement against undergraduate/B.Tech profile.
    degree_lower = (degree or "").lower()
    is_undergrad = any(w in degree_lower for w in ("b.tech", "bachelor", "b.s.", "undergrad"))
    if _PHD_ONLY_RE.search(combined) and is_undergrad:
        passed = False
        score -= 0.70
        concerns.append(
            "Posting specifies PhD required, which conflicts with current B.Tech degree."
        )

    # Check years-of-experience requirement.
    years_needed = min_years_exp or 0.0
    if not years_needed:
        matches = [int(m.group(1)) for m in _YEARS_EXP_RE.finditer(combined)]
        if matches:
            years_needed = float(max(matches))
    if years_needed >= 3.0 and is_undergrad:
        passed = False
        score -= 0.55 if years_needed >= 5 else 0.35
        concerns.append(f"Posting asks for {int(years_needed)}+ years of professional experience.")

    # Check strict citizenship/clearance requirements.
    if _CLEARANCE_RE.search(combined):
        auth_lower = (work_authorization or "").lower()
        if "citizen" not in auth_lower and "clearance" not in auth_lower:
            score -= 0.45
            passed = False
            concerns.append(
                "Posting mentions US citizenship or security clearance requirement "
                "(not verified in your profile)."
            )

    if job_status == "unreachable":
        score -= 0.15
        concerns.append(
            "Official posting could not be verified automatically (manual check advised)."
        )

    return EligibilityResult(passed=passed, score=max(0.0, round(score, 3)), concerns=concerns)


def compute_skill_match(
    *,
    job_skills: list[str],
    user_skills: set[str],
    semantic_similarity: float,
) -> tuple[float, list[str], list[str]]:
    """Return (skill_score 0..1, matched_skills, missing_skills)."""
    if not job_skills:
        # Rely moderately on semantic similarity when JD lists no structured skills.
        return round(min(1.0, max(0.25, semantic_similarity * 1.1)), 3), [], []

    matched = [s for s in job_skills if s.lower() in user_skills]
    missing = [s for s in job_skills if s.lower() not in user_skills]
    coverage = len(matched) / len(job_skills)
    # Blend deterministic coverage (70%) with semantic similarity (30%).
    score = 0.70 * coverage + 0.30 * max(0.0, min(1.0, semantic_similarity))
    return round(min(1.0, score), 3), matched, missing


def compute_location_score(
    *,
    job_location: str | None,
    job_work_mode: str | None,
    preferred_locations: list[str],
    preferred_work_modes: list[str],
    user_location: str | None,
) -> float:
    wm = (job_work_mode or "").lower()
    loc = (job_location or "").lower()

    if wm == "remote":
        if not preferred_work_modes or "remote" in [m.lower() for m in preferred_work_modes]:
            return 1.0

    score = 0.5
    if preferred_work_modes and wm in [m.lower() for m in preferred_work_modes]:
        score += 0.3
    elif not preferred_work_modes:
        score += 0.2

    pref_locs = [p.lower() for p in preferred_locations if p.strip()]
    if user_location:
        pref_locs.append(user_location.lower())
    if pref_locs and any(p in loc for p in pref_locs):
        score += 0.3
    elif "india" in loc and any(
        city in " ".join(pref_locs) for city in ("india", "bengaluru", "mumbai", "gandhinagar")
    ):
        score += 0.25
    return round(min(1.0, score), 3)


def compute_company_score(
    *,
    watchlist_priority: str | None,
    preference_boost: float = 0.0,
) -> float:
    base = _PRIORITY_SCORE.get((watchlist_priority or "").lower(), 0.5)
    return round(min(1.0, max(0.0, base + preference_boost)), 3)


def compute_compensation_score(
    *,
    compensation_raw: str | None,
    compensation_min: float | None,
    min_desired: float | None,
) -> float:
    if not compensation_raw and compensation_min is None:
        return 0.5  # Neutral when undisclosed
    if min_desired is not None and compensation_min is not None:
        if compensation_min >= min_desired:
            return 1.0
        return round(max(0.1, compensation_min / max(min_desired, 1.0)), 3)
    return 0.75  # Positive signal when compensation is transparently listed


def compute_weighted_overall(
    components: dict[str, float],
    weights: dict[str, float],
    *,
    eligibility_passed: bool,
) -> float:
    raw = sum(components.get(k, 0.0) * w for k, w in weights.items()) * 100.0
    # Prevent keyword-heavy roles that fail hard eligibility from ranking above valid fits.
    if not eligibility_passed:
        raw = min(raw, 48.0)
    return round(max(0.0, min(100.0, raw)), 2)
