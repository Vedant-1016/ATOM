from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.discovery_agent import DiscoveryRunSummary, JobDiscoveryAgent
from app.api.deps import get_current_user
from app.core.exceptions import ConflictError, NotFoundError, ValidationError
from app.db.session import get_db
from app.models.company import Company, CompanyWatchlist
from app.models.user import User
from app.schemas.discovery import (
    CompanyCreate,
    CompanyOut,
    CompanyUpdate,
    WatchlistCreate,
    WatchlistOut,
    WatchlistUpdate,
)
from app.security.url_policy import extract_canonical_domain, validate_external_url
from app.services.audit_service import log_activity

router = APIRouter(tags=["companies"])


def _validate_optional_urls(website_url: str | None, careers_url: str | None) -> None:
    if website_url:
        validate_external_url(website_url, resolve_dns=False)
    if careers_url:
        validate_external_url(careers_url, resolve_dns=False)


def _watchlist_out(wl: CompanyWatchlist, company: Company) -> WatchlistOut:
    return WatchlistOut(
        id=wl.id,
        company_id=company.id,
        company_name=company.name,
        ats_provider=company.ats_provider,
        ats_board_token=company.ats_board_token,
        careers_url=company.careers_url,
        career_track_id=wl.career_track_id,
        priority=wl.priority,
        is_active=wl.is_active,
        check_interval_minutes=wl.check_interval_minutes,
        preference_boost=wl.preference_boost,
        notes=wl.notes,
        last_checked_at=wl.last_checked_at,
        last_status=wl.last_status,
    )


@router.get("/companies", response_model=list[CompanyOut])
def list_companies(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(Company).order_by(Company.name.asc())).all()
    return [CompanyOut.model_validate(c) for c in rows]


@router.post("/companies", response_model=CompanyOut, status_code=201)
def create_company(
    payload: CompanyCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    _validate_optional_urls(payload.website_url, payload.careers_url)
    domain = extract_canonical_domain(payload.website_url or payload.careers_url)
    if domain:
        dup = db.scalar(select(Company).where(Company.canonical_domain == domain))
        if dup:
            raise ConflictError(f"Company with domain '{domain}' already exists.")

    company = Company(
        **payload.model_dump(),
        canonical_domain=domain,
    )
    db.add(company)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="company_created",
        entity_type="company",
        entity_id=company.id,
        summary=f"Added company '{company.name}'.",
    )
    db.commit()
    db.refresh(company)
    return CompanyOut.model_validate(company)


@router.get("/companies/{company_id}", response_model=CompanyOut)
def get_company(
    company_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    company = db.get(Company, company_id)
    if not company:
        raise NotFoundError("Company not found.")
    return CompanyOut.model_validate(company)


@router.patch("/companies/{company_id}", response_model=CompanyOut)
def update_company(
    company_id: str,
    payload: CompanyUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if not company:
        raise NotFoundError("Company not found.")
    data = payload.model_dump(exclude_unset=True)
    _validate_optional_urls(data.get("website_url"), data.get("careers_url"))
    for k, v in data.items():
        setattr(company, k, v)
    db.commit()
    db.refresh(company)
    return CompanyOut.model_validate(company)


@router.get("/watchlist", response_model=list[WatchlistOut])
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(CompanyWatchlist).where(CompanyWatchlist.user_id == user.id)).all()
    out: list[WatchlistOut] = []
    for wl in rows:
        company = db.get(Company, wl.company_id)
        if company:
            out.append(_watchlist_out(wl, company))
    return out


@router.post("/watchlist", response_model=WatchlistOut, status_code=201)
def add_to_watchlist(
    payload: WatchlistCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company: Company | None = None
    if payload.company_id:
        company = db.get(Company, payload.company_id)
        if not company:
            raise NotFoundError("Company not found.")
    elif payload.company:
        _validate_optional_urls(payload.company.website_url, payload.company.careers_url)
        domain = extract_canonical_domain(
            payload.company.website_url or payload.company.careers_url
        )
        if domain:
            company = db.scalar(select(Company).where(Company.canonical_domain == domain))
        if not company:
            company = db.scalar(select(Company).where(Company.name == payload.company.name))
        if not company:
            company = Company(**payload.company.model_dump(), canonical_domain=domain)
            db.add(company)
            db.flush()
    else:
        raise ValidationError("Provide either company_id or company details.")

    existing = db.scalar(
        select(CompanyWatchlist).where(
            CompanyWatchlist.user_id == user.id,
            CompanyWatchlist.company_id == company.id,
        )
    )
    if existing:
        raise ConflictError(f"'{company.name}' is already in your watchlist.")

    wl = CompanyWatchlist(
        user_id=user.id,
        company_id=company.id,
        career_track_id=payload.career_track_id,
        priority=payload.priority,
        check_interval_minutes=payload.check_interval_minutes,
        preference_boost=payload.preference_boost,
        notes=payload.notes,
    )
    db.add(wl)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="watchlist_added",
        entity_type="company",
        entity_id=company.id,
        summary=f"Added '{company.name}' to Company Watchlist (priority: {wl.priority}).",
    )
    db.commit()
    db.refresh(wl)
    return _watchlist_out(wl, company)


@router.patch("/watchlist/{watchlist_id}", response_model=WatchlistOut)
def update_watchlist(
    watchlist_id: str,
    payload: WatchlistUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CompanyWatchlist).where(
            CompanyWatchlist.id == watchlist_id, CompanyWatchlist.user_id == user.id
        )
    )
    if not wl:
        raise NotFoundError("Watchlist entry not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(wl, k, v)
    db.commit()
    db.refresh(wl)
    company = db.get(Company, wl.company_id)
    assert company is not None
    return _watchlist_out(wl, company)


@router.delete("/watchlist/{watchlist_id}", status_code=204)
def delete_watchlist(
    watchlist_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CompanyWatchlist).where(
            CompanyWatchlist.id == watchlist_id, CompanyWatchlist.user_id == user.id
        )
    )
    if not wl:
        raise NotFoundError("Watchlist entry not found.")
    db.delete(wl)
    db.commit()
    return Response(status_code=204)


@router.post("/watchlist/{watchlist_id}/check-now", response_model=DiscoveryRunSummary)
def check_watchlist_now(
    watchlist_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CompanyWatchlist).where(
            CompanyWatchlist.id == watchlist_id, CompanyWatchlist.user_id == user.id
        )
    )
    if not wl:
        raise NotFoundError("Watchlist entry not found.")
    return JobDiscoveryAgent().run(db, user, mode="company_first", watchlist_id=watchlist_id)
