from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import ActivityLog, CareerTrack, Skill, User, UserProfile
from app.security.auth import hash_password

INITIAL_TRACKS = [
    {
        "name": "AI / ML Engineering",
        "slug": "ai-ml-engineering",
        "description": (
            "Production ML systems, deep learning engineering, LLM/agentic applications."
        ),
        "target_roles": ["ML Engineer Intern", "AI Engineer Intern", "Applied Scientist Intern"],
        "priority": 1,
    },
    {
        "name": "AI Research",
        "slug": "ai-research",
        "description": (
            "Research labs, computational science, deep learning theory & experimentation."
        ),
        "target_roles": ["AI Research Intern", "Research Assistant", "Machine Learning Researcher"],
        "priority": 2,
    },
    {
        "name": "Quantitative Research",
        "slug": "quant-research",
        "description": "Statistical modeling, alpha research, stochastic & computational methods.",
        "target_roles": ["Quantitative Research Intern", "Quant Researcher"],
        "priority": 3,
    },
    {
        "name": "Quantitative Finance",
        "slug": "quant-finance",
        "description": "Quantitative development, derivatives, systematic trading & risk modeling.",
        "target_roles": ["Quant Developer Intern", "Systematic Trading Intern"],
        "priority": 4,
    },
]

# Starting skills explicitly supplied by Vedant in the specification (editable anytime).
INITIAL_SKILLS = [
    ("Python", "language"),
    ("C++", "language"),
    ("PyTorch", "ml"),
    ("TensorFlow", "ml"),
    ("Scikit-learn", "ml"),
    ("Hugging Face", "ml"),
]


def seed_initial_owner(db: Session) -> User | None:
    """Idempotently seed Vedant's editable starting profile — never invents experience/projects."""
    settings = get_settings()
    if not settings.seed_default_owner:
        return None

    existing = db.scalar(select(User).where(User.email == settings.owner_email.lower()))
    if existing:
        return existing

    user = User(
        email=settings.owner_email.lower(),
        password_hash=hash_password(settings.owner_password),
        role="owner",
        is_active=True,
        onboarding_completed=False,
        automation_paused=False,
    )
    db.add(user)
    db.flush()

    profile = UserProfile(
        user_id=user.id,
        full_name="Vedant Shah",
        degree="B.Tech in Information and Communication Technology",
        university="Dhirubhai Ambani University",
        academic_interests=[
            "Computational Science",
            "Artificial Intelligence",
            "Machine Learning",
        ],
        technical_interests=[
            "AI/ML Engineering",
            "AI Research",
            "Quantitative Research",
            "Quantitative Finance",
        ],
        links={
            "github": "",
            "linkedin": "",
            "website": "",
        },
        extra_facts={
            "note": (
                "Initial starting context seeded from user prompt. "
                "Update graduation date, GPA, projects, and experiences during onboarding."
            )
        },
    )
    db.add(profile)

    for track_data in INITIAL_TRACKS:
        db.add(CareerTrack(user_id=user.id, **track_data))

    for skill_name, category in INITIAL_SKILLS:
        db.add(
            Skill(
                user_id=user.id,
                name=skill_name,
                normalized_name=skill_name.lower(),
                category=category,
                proficiency="intermediate",
                source="user",
                verified=True,
                evidence_note="Initial profile context (editable).",
            )
        )

    db.add(
        ActivityLog(
            user_id=user.id,
            actor_type="system",
            actor_name="ATOM Bootstrap",
            event_type="profile_seeded",
            entity_type="user_profile",
            entity_id=profile.id,
            severity="info",
            summary=(
                "Initialized editable starting career profile for Vedant Shah with 4 career tracks "
                "and 6 core skills (no projects or experiences invented)."
            ),
        )
    )

    db.commit()
    db.refresh(user)
    return user
