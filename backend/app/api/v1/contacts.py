from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.research_agent import (
    CompanyResearchAgent,
    ResearchReport,
    classify_contact_verification,
)
from app.api.deps import get_current_user
from app.core.exceptions import NotFoundError
from app.db.session import get_db
from app.models.company import Company
from app.models.contact import RecruiterContact
from app.models.user import User
from app.schemas.outreach import ContactCreate, ContactOut, ContactUpdate
from app.services.audit_service import log_activity

router = APIRouter(tags=["contacts"])


@router.post("/companies/{company_id}/research", response_model=ResearchReport)
def research_company(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, company_id)
    if not company:
        raise NotFoundError("Company not found.")
    return CompanyResearchAgent().research_company(db, user, company)


@router.get("/contacts", response_model=list[ContactOut])
def list_contacts(
    company_id: str | None = None,
    verification_status: str | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stmt = select(RecruiterContact)
    if company_id:
        stmt = stmt.where(RecruiterContact.company_id == company_id)
    if verification_status:
        stmt = stmt.where(RecruiterContact.verification_status == verification_status)
    rows = db.scalars(stmt.order_by(RecruiterContact.confidence.desc())).all()
    return [ContactOut.model_validate(r) for r in rows]


@router.get("/companies/{company_id}/contacts", response_model=list[ContactOut])
def list_company_contacts(
    company_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(RecruiterContact)
        .where(RecruiterContact.company_id == company_id)
        .order_by(RecruiterContact.confidence.desc())
    ).all()
    return [ContactOut.model_validate(r) for r in rows]


@router.post("/contacts", response_model=ContactOut, status_code=201)
def create_contact(
    payload: ContactCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    company = db.get(Company, payload.company_id)
    if not company:
        raise NotFoundError("Company not found.")

    # Verification is computed deterministically; never trust caller claims blindly.
    ver = classify_contact_verification(
        email=payload.email,
        company_domain=company.canonical_domain,
        source_url=payload.source_url,
        source_evidence=payload.source_evidence,
    )
    contact = RecruiterContact(
        company_id=company.id,
        full_name=payload.full_name,
        title=payload.title,
        department=payload.department,
        team_name=payload.team_name,
        email=payload.email.strip().lower(),
        email_domain=ver.email_domain,
        linkedin_url=payload.linkedin_url,
        contact_type=payload.contact_type,
        verification_status=ver.verification_status,
        source_url=payload.source_url,
        source_evidence=payload.source_evidence,
        domain_matches_company=ver.domain_matches_company,
        confidence=ver.confidence,
        verified_at=datetime.now(UTC),
    )
    db.add(contact)
    db.flush()
    log_activity(
        db,
        user_id=user.id,
        actor_type="user",
        actor_name=user.email,
        event_type="contact_added",
        entity_type="recruiter_contact",
        entity_id=contact.id,
        summary=f"Added contact {contact.email} (classified: {ver.verification_status}).",
    )
    db.commit()
    db.refresh(contact)
    return ContactOut.model_validate(contact)


@router.patch("/contacts/{contact_id}", response_model=ContactOut)
def update_contact(
    contact_id: str,
    payload: ContactUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    contact = db.get(RecruiterContact, contact_id)
    if not contact:
        raise NotFoundError("Contact not found.")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(contact, k, v)
    db.commit()
    db.refresh(contact)
    return ContactOut.model_validate(contact)
