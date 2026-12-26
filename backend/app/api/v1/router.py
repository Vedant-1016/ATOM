from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    activity,
    applications,
    approvals,
    auth,
    career_tracks,
    companies,
    contacts,
    discovery,
    emails,
    health,
    intelligence,
    jobs,
    matching,
    profile,
    resumes,
    settings,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(profile.router)
api_router.include_router(career_tracks.router)
api_router.include_router(resumes.router)
api_router.include_router(companies.router)
api_router.include_router(contacts.router)
api_router.include_router(discovery.router)
api_router.include_router(jobs.router)
api_router.include_router(matching.router)
api_router.include_router(emails.router)
api_router.include_router(applications.router)
api_router.include_router(approvals.router)
api_router.include_router(intelligence.router)
api_router.include_router(activity.router)
api_router.include_router(settings.router)
