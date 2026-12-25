from __future__ import annotations

from app.core.config import get_settings

settings = get_settings()

# Lazy import so local dev/tests run cleanly even without installing the optional [celery] extra.
try:
    from celery import Celery
    from celery.schedules import crontab

    celery_app = Celery(
        "atom",
        broker=settings.celery_broker_url,
        backend=settings.celery_result_backend,
        include=["app.workers.tasks.discovery_tasks"],
    )
    celery_app.conf.update(
        task_serializer="json",
        result_serializer="json",
        accept_content=["json"],
        timezone="UTC",
        enable_utc=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        task_routes={
            "atom.discovery.*": {"queue": "discovery"},
            "atom.llm.*": {"queue": "llm"},
            "atom.email.*": {"queue": "email"},
            "atom.browser.*": {"queue": "browser"},
        },
        beat_schedule={
            "periodic-discovery-both": {
                "task": "atom.discovery.run_scheduled",
                "schedule": crontab(minute=0, hour="*/6"),
                "args": ("both",),
            },
            "periodic-liveness-check": {
                "task": "atom.discovery.verify_active_jobs",
                "schedule": crontab(minute=30, hour="*/12"),
            },
        },
    )
except ImportError:
    celery_app = None  # type: ignore[assignment]
