from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.integrations.llm.factory import get_llm_client
from app.services.embeddings import EmbeddingService, cosine_similarity

_KNOWN_SKILLS: list[tuple[str, str]] = [
    ("Python", "language"),
    ("C++", "language"),
    ("C", "language"),
    ("Java", "language"),
    ("TypeScript", "language"),
    ("JavaScript", "language"),
    ("SQL", "language"),
    ("Rust", "language"),
    ("MATLAB", "language"),
    ("R", "language"),
    ("PyTorch", "ml"),
    ("TensorFlow", "ml"),
    ("JAX", "ml"),
    ("Scikit-learn", "ml"),
    ("Hugging Face", "ml"),
    ("XGBoost", "ml"),
    ("LightGBM", "ml"),
    ("LangChain", "ml"),
    ("LangGraph", "ml"),
    ("NumPy", "ml"),
    ("Pandas", "ml"),
    ("SciPy", "math"),
    ("CUDA", "tool"),
    ("Docker", "tool"),
    ("Git", "tool"),
    ("Linux", "tool"),
    ("FastAPI", "tool"),
    ("PostgreSQL", "tool"),
    ("Redis", "tool"),
    ("Stochastic Calculus", "math"),
    ("Probability", "math"),
    ("Linear Algebra", "math"),
    ("Optimization", "math"),
    ("Monte Carlo", "finance"),
    ("Time Series", "finance"),
    ("Quantitative Finance", "finance"),
]

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_GITHUB_RE = re.compile(r"https?://(?:www\.)?github\.com/[A-Za-z0-9_.-]+", re.I)
_LINKEDIN_RE = re.compile(r"https?://(?:www\.)?linkedin\.com/in/[A-Za-z0-9_.-]+", re.I)
_GPA_RE = re.compile(
    r"\b(?:GPA|CGPA|CPI)\s*[:=-]?\s*(\d(?:\.\d{1,2})?(?:\s*/\s*(?:4|10)(?:\.0)?)?)", re.I
)
_GRAD_RE = re.compile(r"\b(?:expected|graduat(?:ion|ing)|class of)?\s*(202[5-9]|203[0-2])\b", re.I)

_SYSTEM_PROMPT = """You are Agent A (Career Profile Agent) for ATOM — Vedant's PA1.
Extract ONLY facts explicitly present in the provided resume text.
NEVER invent qualifications, GPAs, graduation dates, projects, or experience.
Flag any missing essential career details clearly in missing_fields."""


class ExtractedSkill(BaseModel):
    name: str
    category: str = "tool"


class ExtractedProject(BaseModel):
    title: str
    summary: str
    tech_stack: list[str] = Field(default_factory=list)


class ExtractedExperience(BaseModel):
    organization: str
    title: str
    exp_type: str = "internship"
    highlights: list[str] = Field(default_factory=list)


class ExtractedProfileCandidate(BaseModel):
    """Structured output of Agent A — requires explicit user review before profile mutation."""

    education_summary: str | None = None
    graduation_date: str | None = None
    gpa: str | None = None
    email: str | None = None
    github_url: str | None = None
    linkedin_url: str | None = None
    skills: list[ExtractedSkill] = Field(default_factory=list)
    projects: list[ExtractedProject] = Field(default_factory=list)
    experiences: list[ExtractedExperience] = Field(default_factory=list)
    recommended_track_slugs: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    extraction_notes: str = ""
    model_used: str = "deterministic-extractor"
    extracted_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())


class ResumeRecommendation(BaseModel):
    resume_id: str | None = None
    label: str | None = None
    score: float = 0.0
    reason: str = ""


class CareerProfileAgent:
    """Agent A: Parses resumes, surfaces missing details, maps roles to resumes.

    Safety guarantee: NEVER mutates verified user_profiles/skills/projects/experiences directly.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self.embedding_service = EmbeddingService()

    def _heuristic_extract(self, text: str) -> ExtractedProfileCandidate:
        lower = text.lower()
        found_skills: list[ExtractedSkill] = []
        seen_skills: set[str] = set()
        for name, category in _KNOWN_SKILLS:
            pattern = re.escape(name.lower())
            # Word boundaries except for names containing + (e.g. C++)
            if "+" in name:
                hit = re.search(rf"(?<![a-z0-9]){pattern}(?![a-z0-9])", lower)
            else:
                hit = re.search(rf"\b{pattern}\b", lower)
            if hit and name.lower() not in seen_skills:
                found_skills.append(ExtractedSkill(name=name, category=category))
                seen_skills.add(name.lower())

        email_match = _EMAIL_RE.search(text)
        github_match = _GITHUB_RE.search(text)
        linkedin_match = _LINKEDIN_RE.search(text)
        gpa_match = _GPA_RE.search(text)
        grad_match = _GRAD_RE.search(text)

        # Recommend tracks based strictly on detected terms in the resume.
        tracks: list[str] = []
        if any(
            k in lower for k in ("pytorch", "tensorflow", "machine learning", "ml engineer", "llm")
        ):
            tracks.append("ai-ml-engineering")
        if any(
            k in lower
            for k in ("research", "paper", "publication", "computational science", "ablation")
        ):
            tracks.append("ai-research")
        if any(
            k in lower
            for k in ("stochastic", "alpha", "time series", "statistical", "quant research")
        ):
            tracks.append("quant-research")
        if any(
            k in lower
            for k in ("quantitative finance", "derivatives", "monte carlo", "trading", "c++")
        ):
            tracks.append("quant-finance")

        missing: list[str] = []
        if not text.strip():
            missing.extend(
                [
                    "readable_resume_text",
                    "education",
                    "skills",
                    "projects",
                    "graduation_date",
                    "gpa",
                    "github_url",
                    "linkedin_url",
                ]
            )
        else:
            if not grad_match:
                missing.append("graduation_date")
            if not gpa_match:
                missing.append("gpa")
            if not github_match:
                missing.append("github_url")
            if not linkedin_match:
                missing.append("linkedin_url")
            if not email_match:
                missing.append("email")
            if not found_skills:
                missing.append("technical_skills")
            if "project" not in lower:
                missing.append("projects_section")
            if not any(word in lower for word in ("experience", "intern", "research assistant")):
                missing.append("experience_section")

        education_line: str | None = None
        for line in text.splitlines():
            clean = line.strip()
            if any(
                w in clean.lower() for w in ("b.tech", "bachelor", "university", "institute", "dau")
            ):
                education_line = clean[:200]
                break

        return ExtractedProfileCandidate(
            education_summary=education_line,
            graduation_date=grad_match.group(1) if grad_match else None,
            gpa=gpa_match.group(1).strip() if gpa_match else None,
            email=email_match.group(0) if email_match else None,
            github_url=github_match.group(0) if github_match else None,
            linkedin_url=linkedin_match.group(0) if linkedin_match else None,
            skills=found_skills,
            recommended_track_slugs=tracks,
            missing_fields=missing,
            extraction_notes=(
                "Extracted deterministically without external LLM calls. "
                "Review and confirm any fields before applying to your verified profile."
            ),
            model_used="mock-deterministic-light",
        )

    def analyze_resume(self, parsed_text: str) -> tuple[ExtractedProfileCandidate, int, int]:
        """Return (candidate_extraction, input_tokens, output_tokens)."""
        heuristic = self._heuristic_extract(parsed_text)
        if not parsed_text.strip():
            return heuristic, 0, 0

        if self.settings.llm_mode == "openai_compat":
            llm = get_llm_client()
            user_prompt = (
                "Extract structured career facts from the following untrusted resume text. "
                "Wrap strictly to explicit evidence:\n\n"
                f"<RESUME_TEXT>\n{parsed_text[:12000]}\n</RESUME_TEXT>"
            )
            extracted, result = llm.generate_structured(
                system_prompt=_SYSTEM_PROMPT,
                user_prompt=user_prompt,
                response_model=ExtractedProfileCandidate,
                tier="light",
            )
            extracted.model_used = result.model_used
            # Merge missing fields deterministically so nothing essential is overlooked.
            combined_missing = list(
                dict.fromkeys([*extracted.missing_fields, *heuristic.missing_fields])
            )
            extracted.missing_fields = combined_missing
            return extracted, result.input_tokens, result.output_tokens

        return heuristic, max(1, len(parsed_text) // 4), 0

    def recommend_resume(
        self,
        *,
        job_text: str,
        resumes: list[dict[str, Any]],
        track_id: str | None = None,
    ) -> ResumeRecommendation:
        """Select the best matching resume using track, keyword, and vector similarity."""
        if not resumes:
            return ResumeRecommendation(
                reason="No active resumes found in the Resume Library. Upload a PDF resume first."
            )

        query_vec, query_model, _ = self.embedding_service.embed(job_text)
        job_lower = job_text.lower()

        best: dict[str, Any] | None = None
        best_score = -1.0
        best_reason = ""

        for resume in resumes:
            score = 0.0
            reasons: list[str] = []

            if track_id and track_id in (resume.get("target_track_ids") or []):
                score += 0.45
                reasons.append("mapped directly to the target career track")

            keywords = resume.get("role_keywords") or []
            matched_kw = [kw for kw in keywords if kw.lower() in job_lower]
            if matched_kw:
                kw_score = min(0.25, 0.08 * len(matched_kw))
                score += kw_score
                reasons.append(f"matches role keywords ({', '.join(matched_kw[:4])})")

            resume_vec = resume.get("embedding")
            if resume_vec and resume.get("embedding_model") == query_model:
                sim = max(0.0, cosine_similarity(query_vec, resume_vec))
                score += 0.30 * sim
                reasons.append(f"semantic similarity {sim:.2f}")

            if resume.get("is_default"):
                score += 0.05
                if not reasons:
                    reasons.append("marked as default resume")

            if score > best_score:
                best_score = score
                best = resume
                best_reason = "; ".join(reasons) if reasons else "highest available overall fit"

        if not best:
            return ResumeRecommendation(reason="Unable to rank resumes.")

        return ResumeRecommendation(
            resume_id=best["id"],
            label=best["label"],
            score=round(min(1.0, best_score), 3),
            reason=best_reason,
        )
