from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ForbiddenError
from app.integrations.ats.base import RawJobPosting
from app.integrations.ats.factory import get_ats_adapter
from app.integrations.ats.fixtures import get_fixture_jobs
from app.integrations.ats.generic_html import fetch_career_page_jobs
from app.models.company import Company, CompanyWatchlist
from app.models.governance import AgentRun
from app.models.job import JobOpening, JobPreference
from app.models.user import User
from app.security.prompt_guard import detect_prompt_injection
from app.security.url_policy import extract_canonical_domain
from app.services.audit_service import log_activity
from app.services.deduplication import (
    canonicalize_url,
    compute_job_canonical_hash,
    extract_skill_mentions,
    html_to_text,
    infer_job_type,
    infer_work_mode,
)
from app.services.embeddings import EmbeddingService
from app.services.liveness import check_job_liveness

DiscoveryMode = Literal["company_first", "role_first", "both"]


class DiscoveryRunSummary(BaseModel):
    mode: DiscoveryMode
    discovery_source_mode: str
    fetched_count: int = 0
    created_count: int = 0
    updated_count: int = 0
    duplicate_skipped_count: int = 0
    expired_count: int = 0
    injection_flagged_count: int = 0
    errors: list[str] = Field(default_factory=list)


class JobDiscoveryAgent:
    """Agent B: Discovers & deduplicates openings in Company-First and Role-First modes."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.embedding_service = EmbeddingService()

    def _matches_preference(self, posting: RawJobPosting, pref: JobPreference) -> bool:
        haystack = f"{posting.title} {html_to_text(posting.description_raw)}".lower()
        # Excluded keyword check
        if any(ex.lower() in haystack for ex in (pref.excluded_keywords or []) if ex.strip()):
            return False
        # Required keyword check
        req_kw = [k.lower() for k in (pref.required_keywords or []) if k.strip()]
        if req_kw and not all(k in haystack for k in req_kw):
            return False
        # Desired role match (if configured)
        roles = [r.lower() for r in (pref.desired_roles or []) if r.strip()]
        if roles:
            role_hit = any(r in posting.title.lower() or r in haystack for r in roles)
            if not role_hit:
                return False
        return True

    def _get_or_create_company(self, db: Session, posting: RawJobPosting) -> Company:
        domain = posting.company_domain or extract_canonical_domain(posting.company_website)
        if domain:
            found = db.scalar(select(Company).where(Company.canonical_domain == domain))
            if found:
                return found
        found = db.scalar(select(Company).where(Company.name == posting.company_name))
        if found:
            return found

        company = Company(
            name=posting.company_name,
            canonical_domain=domain,
            website_url=posting.company_website,
            industry=posting.company_industry,
            company_type=posting.company_type,
        )
        db.add(company)
        db.flush()
        return company

    def _ingest_posting(
        self,
        db: Session,
        user: User,
        posting: RawJobPosting,
        discovery_mode_tag: str,
        summary: DiscoveryRunSummary,
        company_override: Company | None = None,
    ) -> None:
        company = company_override or self._get_or_create_company(db, posting)
        canonical_hash = compute_job_canonical_hash(
            company.name, posting.title, posting.location_raw
        )
        clean_desc = html_to_text(posting.description_raw)
        clean_apply_url = canonicalize_url(posting.apply_url)
        injection_hits = detect_prompt_injection(clean_desc)
        has_injection = bool(injection_hits)

        liveness = check_job_liveness(
            apply_url=clean_apply_url,
            deadline_at=posting.deadline_at,
            perform_network_check=False,  # Bulk ingest checks deadlines; explicit verify hits HTTP
        )
        if liveness.status == "expired":
            summary.expired_count += 1

        existing = db.scalar(select(JobOpening).where(JobOpening.canonical_hash == canonical_hash))
        now = datetime.now(UTC)
        if existing:
            if existing.source_url != posting.source_url:
                summary.duplicate_skipped_count += 1
            else:
                existing.last_verified_at = now
                existing.status = liveness.status
                summary.updated_count += 1
            return

        detected_skills = list(
            dict.fromkeys([*(posting.required_skills or []), *extract_skill_mentions(clean_desc)])
        )
        work_mode = posting.work_mode or infer_work_mode(posting.location_raw, clean_desc)
        job_type = posting.job_type or infer_job_type(posting.title, clean_desc)
        vec, model_name, _ = self.embedding_service.embed(
            f"{company.name}\n{posting.title}\n{clean_desc}\n{' '.join(detected_skills)}"
        )

        job = JobOpening(
            company_id=company.id,
            external_id=posting.external_id,
            canonical_hash=canonical_hash,
            title=posting.title[:300],
            description_raw=posting.description_raw,
            description_clean=clean_desc,
            required_skills=detected_skills,
            preferred_skills=posting.preferred_skills,
            eligibility_text=posting.eligibility_text,
            location_raw=posting.location_raw,
            locations_normalized=(
                [loc.strip() for loc in posting.location_raw.split(";") if loc.strip()]
                if posting.location_raw
                else []
            ),
            work_mode=work_mode,
            job_type=job_type,
            compensation_raw=posting.compensation_raw,
            posted_at=posting.posted_at,
            deadline_at=posting.deadline_at,
            apply_url=clean_apply_url,
            source_url=posting.source_url,
            source_type=posting.source_type,
            discovery_mode=discovery_mode_tag,
            status=liveness.status,
            last_verified_at=now,
            raw_injection_flag=has_injection,
            embedding=vec,
            embedding_model=model_name,
        )
        db.add(job)
        db.flush()
        summary.created_count += 1

        if has_injection:
            summary.injection_flagged_count += 1
            log_activity(
                db,
                user_id=user.id,
                actor_type="system",
                actor_name="PromptGuard",
                event_type="prompt_injection_flagged",
                entity_type="job_opening",
                entity_id=job.id,
                severity="security",
                summary=(
                    f"Flagged potential prompt injection in JD for '{job.title}' at {company.name}."
                ),
                details={"matched_patterns": injection_hits},
                source_url=job.source_url,
            )

    def run(
        self,
        db: Session,
        user: User,
        *,
        mode: DiscoveryMode = "both",
        watchlist_id: str | None = None,
    ) -> DiscoveryRunSummary:
        if user.automation_paused:
            raise ForbiddenError(
                "Automation is currently paused. "
                "Resume automation in Settings before running discovery.",
                details={"reason": user.automation_paused_reason},
            )

        started = datetime.now(UTC)
        summary = DiscoveryRunSummary(
            mode=mode,
            discovery_source_mode=self.settings.discovery_mode,
        )
        now = datetime.now(UTC)

        # MODE 1: COMPANY-FIRST
        if mode in {"company_first", "both"}:
            wl_stmt = select(CompanyWatchlist).where(
                CompanyWatchlist.user_id == user.id,
                CompanyWatchlist.is_active.is_(True),
            )
            if watchlist_id:
                wl_stmt = wl_stmt.where(CompanyWatchlist.id == watchlist_id)
            watchlist_rows = db.scalars(wl_stmt).all()

            for wl in watchlist_rows:
                company = db.get(Company, wl.company_id)
                if not company:
                    continue
                try:
                    postings: list[RawJobPosting] = []
                    if self.settings.discovery_mode == "fixtures":
                        postings = [
                            p
                            for p in get_fixture_jobs()
                            if p.company_name.lower() == company.name.lower()
                            or (
                                company.canonical_domain
                                and p.company_domain == company.canonical_domain
                            )
                        ]
                    else:
                        adapter = get_ats_adapter(company.ats_provider)
                        if adapter and company.ats_board_token:
                            postings = adapter.fetch_jobs(
                                company.ats_board_token, company_name=company.name
                            )
                        elif company.careers_url:
                            postings = fetch_career_page_jobs(
                                company.careers_url, company_name=company.name
                            )
                    summary.fetched_count += len(postings)
                    for posting in postings:
                        self._ingest_posting(
                            db, user, posting, "company_first", summary, company_override=company
                        )
                    wl.last_checked_at = now
                    wl.last_status = f"ok ({len(postings)} fetched)"
                except Exception as exc:
                    err_msg = f"{company.name}: {exc}"
                    summary.errors.append(err_msg)
                    wl.last_checked_at = now
                    wl.last_status = "error"
                    log_activity(
                        db,
                        user_id=user.id,
                        actor_type="agent",
                        actor_name="Agent B (Job Discovery)",
                        event_type="watchlist_check_failed",
                        entity_type="company",
                        entity_id=company.id,
                        severity="warning",
                        summary=f"Failed checking watchlist company '{company.name}': {exc}",
                    )

        # MODE 2: ROLE-FIRST
        if mode in {"role_first", "both"}:
            prefs = db.scalars(
                select(JobPreference).where(
                    JobPreference.user_id == user.id,
                    JobPreference.is_active.is_(True),
                )
            ).all()

            if self.settings.discovery_mode == "fixtures":
                candidates = get_fixture_jobs()
                for posting in candidates:
                    if not prefs or any(self._matches_preference(posting, p) for p in prefs):
                        summary.fetched_count += 1
                        self._ingest_posting(db, user, posting, "role_first", summary)
            else:
                # In live mode, role-first queries public boards configured on companies table.
                companies = db.scalars(select(Company).where(Company.ats_provider != "none")).all()
                for company in companies:
                    adapter = get_ats_adapter(company.ats_provider)
                    if not adapter or not company.ats_board_token:
                        continue
                    try:
                        for posting in adapter.fetch_jobs(
                            company.ats_board_token, company_name=company.name
                        ):
                            if not prefs or any(
                                self._matches_preference(posting, p) for p in prefs
                            ):
                                summary.fetched_count += 1
                                self._ingest_posting(
                                    db,
                                    user,
                                    posting,
                                    "role_first",
                                    summary,
                                    company_override=company,
                                )
                    except Exception as exc:
                        summary.errors.append(f"{company.name}: {exc}")

        db.add(
            AgentRun(
                user_id=user.id,
                agent_name="Agent B (Job Discovery)",
                trigger_type=mode,
                model_used=f"ats-discovery-{self.settings.discovery_mode}",
                status="completed_with_errors" if summary.errors else "completed",
                error_message="; ".join(summary.errors)[:500] if summary.errors else None,
                started_at=started,
                finished_at=datetime.now(UTC),
            )
        )
        log_activity(
            db,
            user_id=user.id,
            actor_type="agent",
            actor_name="Agent B (Job Discovery)",
            event_type="discovery_run_completed",
            severity="warning" if summary.errors else "info",
            summary=(
                f"Discovery ({mode}) finished: {summary.created_count} new, "
                f"{summary.duplicate_skipped_count} duplicates skipped, "
                f"{summary.expired_count} expired, "
                f"{summary.injection_flagged_count} injection flags."
            ),
            details=summary.model_dump(),
        )
        db.commit()
        return summary
