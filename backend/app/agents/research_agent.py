from __future__ import annotations

import re
from datetime import UTC, datetime

import httpx
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.company import Company
from app.models.contact import RecruiterContact
from app.models.governance import AgentRun
from app.models.user import User
from app.security.prompt_guard import detect_prompt_injection
from app.security.url_policy import extract_canonical_domain, validate_external_url
from app.services.audit_service import log_activity

_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_PERSONAL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "protonmail.com",
    "icloud.com",
}
_PROTECTION_SIGS = ("captcha", "verify you are human", "access denied", "cf-chl-")


class ContactVerificationResult(BaseModel):
    verification_status: str  # verified | probable | unverified
    email_domain: str | None = None
    domain_matches_company: bool = False
    confidence: float = 0.0
    notes: str = ""


class ResearchReport(BaseModel):
    company_id: str
    company_name: str
    contacts_added: int = 0
    contacts_updated: int = 0
    sources_checked: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    injection_flagged: bool = False


def classify_contact_verification(
    *,
    email: str | None,
    company_domain: str | None,
    source_url: str | None,
    source_evidence: str | None,
) -> ContactVerificationResult:
    """Deterministically verify recruiter emails against source URL & verbatim evidence.

    NEVER trusts caller claims or guessed email addresses.
    """
    raw_email = (email or "").strip().lower()
    if not raw_email or not _EMAIL_RE.fullmatch(raw_email):
        return ContactVerificationResult(
            verification_status="unverified",
            confidence=0.0,
            notes="Email is missing or syntactically invalid.",
        )

    email_domain = raw_email.split("@", 1)[1]
    clean_company_domain = (company_domain or "").lower().removeprefix("www.").strip(".")
    domain_matches = bool(
        clean_company_domain
        and (
            email_domain == clean_company_domain
            or email_domain.endswith(f".{clean_company_domain}")
        )
    )

    clean_url = (source_url or "").strip()
    clean_evidence = (source_evidence or "").strip()
    if not clean_url or not clean_evidence:
        return ContactVerificationResult(
            verification_status="unverified",
            email_domain=email_domain,
            domain_matches_company=domain_matches,
            confidence=0.1,
            notes="Missing source URL or supporting evidence quote.",
        )

    evidence_contains_email = raw_email in clean_evidence.lower()
    if not evidence_contains_email:
        return ContactVerificationResult(
            verification_status="unverified",
            email_domain=email_domain,
            domain_matches_company=domain_matches,
            confidence=0.15,
            notes="Exact email address does not appear verbatim in provided source evidence.",
        )

    url_domain = extract_canonical_domain(clean_url) or ""
    source_is_official = bool(
        clean_company_domain
        and (url_domain == clean_company_domain or url_domain.endswith(f".{clean_company_domain}"))
    )

    if email_domain in _PERSONAL_DOMAINS:
        return ContactVerificationResult(
            verification_status="probable" if source_is_official else "unverified",
            email_domain=email_domain,
            domain_matches_company=False,
            confidence=0.45 if source_is_official else 0.15,
            notes="Personal/free email domain instead of official company domain.",
        )

    if domain_matches and source_is_official:
        return ContactVerificationResult(
            verification_status="verified",
            email_domain=email_domain,
            domain_matches_company=True,
            confidence=0.95,
            notes="Published explicitly on an official company-domain source page.",
        )

    if domain_matches:
        return ContactVerificationResult(
            verification_status="probable",
            email_domain=email_domain,
            domain_matches_company=True,
            confidence=0.68,
            notes="Email domain matches company, cited from a third-party/non-primary source.",
        )

    return ContactVerificationResult(
        verification_status="probable" if source_is_official else "unverified",
        email_domain=email_domain,
        domain_matches_company=False,
        confidence=0.40 if source_is_official else 0.15,
        notes="Email domain does not match official company domain.",
    )


def _fixture_contacts_for_company(company: Company) -> list[dict[str, str]]:
    """Deterministic fixture contact evidence for DISCOVERY_MODE=fixtures."""
    domain = company.canonical_domain or "example.com"
    lower = company.name.lower()
    if "sample ai lab" in lower:
        return [
            {
                "full_name": "University Recruiting Team",
                "title": "Research & Internship Recruiting",
                "department": "Research",
                "team_name": "Core Reasoning",
                "email": f"research-careers@{domain}",
                "contact_type": "recruiter",
                "source_url": f"https://{domain}/careers/contact",
                "source_evidence": (
                    f"For AI Research Internship enquiries, contact research-careers@{domain}."
                ),
            }
        ]
    if "meridian quant" in lower:
        return [
            {
                "full_name": "Campus Quant Recruiting",
                "title": "Quantitative Research Hiring",
                "department": "Alpha Research",
                "team_name": "Systematic Strategies",
                "email": f"campus-quant@{domain}",
                "contact_type": "hr",
                "source_url": f"https://{domain}/careers",
                "source_evidence": (
                    f"Students may reach campus-quant@{domain} with research portfolios."
                ),
            }
        ]
    if "vectorforge" in lower:
        return [
            {
                "full_name": "Talent Team (Third-Party Mention)",
                "title": "Recruiting",
                "department": "Engineering",
                "team_name": "Inference Systems",
                "email": f"talent@{domain}",
                "contact_type": "recruiter",
                "source_url": "https://directory.example.org/vectorforge",
                "source_evidence": f"Public listing cites talent@{domain} for engineering roles.",
            }
        ]
    return [
        {
            "full_name": "Careers Desk",
            "title": "General Recruiting",
            "department": "People",
            "team_name": "Talent",
            "email": f"careers@{domain}",
            "contact_type": "general",
            "source_url": f"https://{domain}/contact",
            "source_evidence": f"Official careers contact: careers@{domain}.",
        }
    ]


class CompanyResearchAgent:
    """Agent D: Researches official company pages & verifies published recruiter emails."""

    def __init__(self) -> None:
        self.settings = get_settings()

    def _extract_public_emails_from_html(
        self, url: str, http_client: httpx.Client | None = None
    ) -> tuple[list[tuple[str, str]], bool]:
        safe_url = validate_external_url(url, resolve_dns=True)
        owns = http_client is None
        client = http_client or httpx.Client(timeout=12.0, follow_redirects=True, max_redirects=3)
        try:
            resp = client.get(safe_url, headers={"User-Agent": self.settings.user_agent})
            if resp.status_code in {401, 403, 429}:
                raise RuntimeError(
                    f"HTTP {resp.status_code} access denied; ATOM never bypasses access controls."
                )
            resp.raise_for_status()
            body = resp.text[:40000]
        finally:
            if owns:
                client.close()

        lower = body.lower()
        if any(sig in lower for sig in _PROTECTION_SIGS):
            raise RuntimeError("CAPTCHA/anti-bot page detected; skipped without bypassing.")

        inj_hits = detect_prompt_injection(body)
        found: list[tuple[str, str]] = []
        seen: set[str] = set()
        for match in _EMAIL_RE.finditer(body):
            email = match.group(1).lower()
            if email in seen or email.endswith((".png", ".jpg", ".svg", ".webp")):
                continue
            seen.add(email)
            start = max(0, match.start() - 80)
            end = min(len(body), match.end() + 80)
            snippet = " ".join(re.sub(r"<[^>]+>", " ", body[start:end]).split())
            found.append((email, snippet[:240]))
        return found, bool(inj_hits)

    def research_company(
        self,
        db: Session,
        user: User,
        company: Company,
        *,
        http_client: httpx.Client | None = None,
    ) -> ResearchReport:
        started = datetime.now(UTC)
        now = datetime.now(UTC)
        report = ResearchReport(company_id=company.id, company_name=company.name)
        candidates: list[dict[str, str]] = []

        if self.settings.discovery_mode == "fixtures":
            candidates = _fixture_contacts_for_company(company)
            report.sources_checked = list({c["source_url"] for c in candidates})
        else:
            urls = [u for u in (company.careers_url, company.website_url) if u]
            for url in urls:
                report.sources_checked.append(url)
                try:
                    found, inj = self._extract_public_emails_from_html(url, http_client=http_client)
                    if inj:
                        report.injection_flagged = True
                        log_activity(
                            db,
                            user_id=user.id,
                            actor_type="system",
                            actor_name="PromptGuard",
                            event_type="prompt_injection_flagged",
                            entity_type="company",
                            entity_id=company.id,
                            severity="security",
                            summary=(
                                f"Flagged prompt injection on official page for '{company.name}'."
                            ),
                            source_url=url,
                        )
                    for email, snippet in found:
                        candidates.append(
                            {
                                "full_name": "Published Official Contact",
                                "title": "Recruiting / Contact",
                                "department": "",
                                "team_name": "",
                                "email": email,
                                "contact_type": "general",
                                "source_url": url,
                                "source_evidence": snippet,
                            }
                        )
                except Exception as exc:
                    report.errors.append(f"{url}: {exc}")

        for cand in candidates:
            ver = classify_contact_verification(
                email=cand.get("email"),
                company_domain=company.canonical_domain,
                source_url=cand.get("source_url"),
                source_evidence=cand.get("source_evidence"),
            )
            email_val = (cand.get("email") or "").strip().lower()
            existing = db.scalar(
                select(RecruiterContact).where(
                    RecruiterContact.company_id == company.id,
                    RecruiterContact.email == email_val,
                )
            )
            if existing:
                existing.verification_status = ver.verification_status
                existing.confidence = ver.confidence
                existing.domain_matches_company = ver.domain_matches_company
                existing.verified_at = now
                existing.source_url = cand.get("source_url") or existing.source_url
                existing.source_evidence = cand.get("source_evidence") or existing.source_evidence
                report.contacts_updated += 1
            else:
                db.add(
                    RecruiterContact(
                        company_id=company.id,
                        full_name=cand.get("full_name"),
                        title=cand.get("title"),
                        department=cand.get("department") or None,
                        team_name=cand.get("team_name") or None,
                        email=email_val,
                        email_domain=ver.email_domain,
                        contact_type=cand.get("contact_type", "recruiter"),
                        verification_status=ver.verification_status,
                        source_url=cand.get("source_url") or "",
                        source_evidence=cand.get("source_evidence") or "",
                        domain_matches_company=ver.domain_matches_company,
                        confidence=ver.confidence,
                        verified_at=now,
                    )
                )
                report.contacts_added += 1

        company.last_researched_at = now
        db.add(
            AgentRun(
                user_id=user.id,
                agent_name="Agent D (Company Research)",
                trigger_type="research_company",
                model_used=f"research-{self.settings.discovery_mode}",
                status="completed_with_errors" if report.errors else "completed",
                error_message="; ".join(report.errors)[:400] if report.errors else None,
                started_at=started,
                finished_at=now,
            )
        )
        log_activity(
            db,
            user_id=user.id,
            actor_type="agent",
            actor_name="Agent D (Company Research)",
            event_type="company_researched",
            entity_type="company",
            entity_id=company.id,
            summary=(
                f"Researched '{company.name}': {report.contacts_added} new, "
                f"{report.contacts_updated} updated contacts."
            ),
            details=report.model_dump(),
        )
        db.commit()
        return report
