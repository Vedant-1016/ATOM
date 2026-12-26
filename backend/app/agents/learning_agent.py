from __future__ import annotations

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.intelligence import Feedback, LearnedPreference
from app.models.user import User
from app.services.audit_service import log_activity


class FeedbackLearningAgent:
    """Agent H: Converts user feedback into reviewable preference suggestions.

    HARD GUARANTEE: NEVER modifies verified user_profiles, skills, projects, or experiences.
    """

    def process_feedback(self, db: Session, user: User) -> list[LearnedPreference]:
        pending = db.scalars(
            select(Feedback).where(
                Feedback.user_id == user.id,
                Feedback.processed_by_agent.is_(False),
            )
        ).all()
        if not pending:
            return []

        signal_counts = Counter(f.signal for f in pending)
        created_or_updated: list[LearnedPreference] = []

        for signal, count in signal_counts.items():
            pref_type = (
                "role_affinity"
                if signal == "override_shortlist"
                else "rejection_pattern"
                if signal in {"override_skip", "reject"}
                else "general_preference"
            )
            key = f"signal:{signal}"
            supporting = [f.id for f in pending if f.signal == signal]
            existing = db.scalar(
                select(LearnedPreference).where(
                    LearnedPreference.user_id == user.id,
                    LearnedPreference.key == key,
                )
            )
            if existing:
                existing.evidence_count += count
                existing.confidence = round(min(0.95, 0.4 + 0.1 * existing.evidence_count), 3)
                existing.supporting_feedback_ids = list(
                    dict.fromkeys([*(existing.supporting_feedback_ids or []), *supporting])
                )
                created_or_updated.append(existing)
            else:
                lp = LearnedPreference(
                    user_id=user.id,
                    preference_type=pref_type,
                    key=key,
                    value={
                        "signal": signal,
                        "note": (
                            f"Observed '{signal}' {count} time(s). "
                            "Review before activating; never alters verified profile facts."
                        ),
                    },
                    confidence=round(min(0.95, 0.4 + 0.1 * count), 3),
                    evidence_count=count,
                    supporting_feedback_ids=supporting,
                    status="suggested",
                )
                db.add(lp)
                db.flush()
                created_or_updated.append(lp)

        for fb in pending:
            fb.processed_by_agent = True

        log_activity(
            db,
            user_id=user.id,
            actor_type="agent",
            actor_name="Agent H (Feedback & Learning)",
            event_type="learned_preferences_updated",
            summary=(
                f"Processed {len(pending)} feedback event(s) into "
                f"{len(created_or_updated)} reviewable suggestion(s)."
            ),
        )
        db.commit()
        return created_or_updated
