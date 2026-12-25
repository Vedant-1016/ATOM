"""ORM models registry — imported by Alembic and FastAPI startup."""

from app.models.application import Application, ApplicationAnswer
from app.models.approval import Approval, ApprovalBatch, IdempotencyKey
from app.models.career import CareerTrack, Experience, Project, Skill
from app.models.company import Company, CompanyWatchlist
from app.models.contact import RecruiterContact
from app.models.email import EmailDraft, EmailThread
from app.models.governance import ActivityLog, AgentRun, ScheduledTask
from app.models.intelligence import Feedback, LearnedPreference, Notification
from app.models.job import JobMatch, JobOpening, JobPreference
from app.models.resume import Resume, ResumeChunk
from app.models.user import OAuthCredential, User, UserProfile

__all__ = [
    "User",
    "UserProfile",
    "OAuthCredential",
    "CareerTrack",
    "Skill",
    "Project",
    "Experience",
    "Resume",
    "ResumeChunk",
    "Company",
    "CompanyWatchlist",
    "JobPreference",
    "JobOpening",
    "JobMatch",
    "RecruiterContact",
    "EmailDraft",
    "EmailThread",
    "Application",
    "ApplicationAnswer",
    "ApprovalBatch",
    "Approval",
    "IdempotencyKey",
    "ActivityLog",
    "AgentRun",
    "ScheduledTask",
    "Feedback",
    "LearnedPreference",
    "Notification",
]
