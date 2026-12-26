from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.application import Application
from app.models.approval import Approval
from app.models.email import EmailDraft, EmailThread
from app.models.governance import AgentRun
from app.models.job import JobMatch, JobOpening
from app.models.user import User


def get_overview_kpis(db: Session, user: User) -> dict[str, int]:
    total_jobs = db.scalar(select(func.count(JobOpening.id))) or 0
    relevant = (
        db.scalar(
            select(func.count(JobMatch.id)).where(
                JobMatch.user_id == user.id,
                JobMatch.eligibility_passed.is_(True),
                JobMatch.overall_score >= 50.0,
            )
        )
        or 0
    )
    shortlisted = (
        db.scalar(
            select(func.count(JobMatch.id)).where(
                JobMatch.user_id == user.id,
                (JobMatch.recommended_action == "shortlist")
                | (JobMatch.user_override_status == "shortlist"),
            )
        )
        or 0
    )
    emails_drafted = (
        db.scalar(select(func.count(EmailDraft.id)).where(EmailDraft.user_id == user.id)) or 0
    )
    pending_approvals = (
        db.scalar(
            select(func.count(Approval.id)).where(
                Approval.user_id == user.id, Approval.status == "pending"
            )
        )
        or 0
    )
    apps_submitted = (
        db.scalar(
            select(func.count(Application.id)).where(
                Application.user_id == user.id,
                Application.lifecycle_status == "application_submitted",
            )
        )
        or 0
    )
    recruiter_responses = (
        db.scalar(
            select(func.count(EmailThread.id)).where(
                EmailThread.user_id == user.id,
                EmailThread.classification.notin_(("unrelated", "auto_reply")),
            )
        )
        or 0
    )
    upcoming_follow_ups = (
        db.scalar(
            select(func.count(EmailThread.id)).where(
                EmailThread.user_id == user.id,
                EmailThread.needs_follow_up.is_(True),
            )
        )
        or 0
    ) + (
        db.scalar(
            select(func.count(EmailDraft.id)).where(
                EmailDraft.user_id == user.id,
                EmailDraft.email_type == "follow_up",
                EmailDraft.status == "draft_local",
            )
        )
        or 0
    )
    return {
        "total_jobs_discovered": total_jobs,
        "relevant_openings": relevant,
        "shortlisted_opportunities": shortlisted,
        "emails_drafted": emails_drafted,
        "pending_approvals": pending_approvals,
        "applications_submitted": apps_submitted,
        "recruiter_responses": recruiter_responses,
        "upcoming_follow_ups": upcoming_follow_ups,
    }


def get_funnel_metrics(db: Session, user: User) -> dict[str, object]:
    kpis = get_overview_kpis(db, user)
    lifecycle_rows = db.execute(
        select(Application.lifecycle_status, func.count(Application.id))
        .where(Application.user_id == user.id)
        .group_by(Application.lifecycle_status)
    ).all()
    return {
        "funnel": [
            {"stage": "Discovered", "count": kpis["total_jobs_discovered"]},
            {"stage": "Relevant", "count": kpis["relevant_openings"]},
            {"stage": "Shortlisted", "count": kpis["shortlisted_opportunities"]},
            {"stage": "Drafted", "count": kpis["emails_drafted"]},
            {"stage": "Submitted", "count": kpis["applications_submitted"]},
            {"stage": "Responses", "count": kpis["recruiter_responses"]},
        ],
        "lifecycle_breakdown": {status: count for status, count in lifecycle_rows},
    }


def get_token_telemetry(db: Session, user: User) -> dict[str, object]:
    rows = db.execute(
        select(
            AgentRun.agent_name,
            func.count(AgentRun.id),
            func.coalesce(func.sum(AgentRun.input_tokens), 0),
            func.coalesce(func.sum(AgentRun.output_tokens), 0),
        )
        .where(AgentRun.user_id == user.id)
        .group_by(AgentRun.agent_name)
    ).all()
    return {
        "by_agent": [
            {
                "agent_name": name,
                "runs": runs,
                "input_tokens": int(in_tok),
                "output_tokens": int(out_tok),
            }
            for name, runs, in_tok, out_tok in rows
        ],
        "total_input_tokens": sum(int(r[2]) for r in rows),
        "total_output_tokens": sum(int(r[3]) for r in rows),
    }
