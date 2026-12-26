from __future__ import annotations

from celery import Celery

from config import get_settings

settings = get_settings()

celery_app = Celery(
    "miestudio",
    broker=settings.redis_url,
    backend=settings.redis_url,
)

celery_app.conf.update(
    task_default_queue="io",
    task_routes={
        "ingest.save.*": {"queue": "io"},
        "ingest.media.*": {"queue": "media"},
        "ingest.ai.*": {"queue": "gpu"},
        "ingest.duplicates.*": {"queue": "cpu"},
        "studio.render.*": {"queue": "render"},
    },
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
)
