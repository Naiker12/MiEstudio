from __future__ import annotations

import json
import logging
import os

from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import Asset, Job, Project, utcnow
from pipelines.events import emit_event
from workers.runner import enqueue_asset_processing

logger = logging.getLogger("miestudio.recovery")

INTERRUPTED_MESSAGE = (
    "La generación se interrumpió al reiniciar. Pulsa Reintentar para volver a crearla."
)


def requeue_pending() -> dict[str, int]:
    """Recupera importaciones pendientes y marca carruseles interrumpidos tras un reinicio.

    Cuando MIESTUDIO_USE_CELERY=1 no reencola tareas para evitar duplicar trabajos en Redis.
    """
    if os.getenv("MIESTUDIO_USE_CELERY", "0") == "1":
        logger.info("Recuperación omitida porque MIESTUDIO_USE_CELERY=1.")
        return {"assetsRequeued": 0, "projectsFailed": 0}

    with SessionLocal() as session:
        asset_ids = (
            session.execute(
                select(Asset.id).where(
                    Asset.status.not_in(["done", "error"]),
                    Asset.trashed_at.is_(None),
                )
            )
            .scalars()
            .all()
        )
        stuck_projects = session.execute(
            select(Project.id, Project.job_id).where(Project.status == "generating")
        ).all()

    for asset_id in asset_ids:
        enqueue_asset_processing(asset_id)

    stuck_job_ids: list[str] = []
    if stuck_projects:
        with db_write_lock:
            with SessionLocal() as session:
                for project_id, job_id in stuck_projects:
                    proj = session.execute(
                        select(Project).where(Project.id == project_id)
                    ).scalar_one_or_none()
                    if proj and proj.status == "generating":
                        proj.status = "error"
                        try:
                            meta = json.loads(proj.style_json or "{}")
                        except json.JSONDecodeError:
                            meta = {}
                        meta["errorMessage"] = INTERRUPTED_MESSAGE
                        proj.style_json = json.dumps(meta, ensure_ascii=False)
                        proj.updated_at = utcnow()
                    if job_id:
                        job = session.execute(
                            select(Job).where(Job.id == job_id)
                        ).scalar_one_or_none()
                        if job and job.status in ("pending", "running"):
                            job.status = "error"
                            job.updated_at = utcnow()
                            stuck_job_ids.append(job_id)
                session.commit()

    for job_id in stuck_job_ids:
        emit_event(job_id, "carousel.error", {"error": INTERRUPTED_MESSAGE})
        emit_event(job_id, "job.done", {"status": "error", "error": INTERRUPTED_MESSAGE})

    if asset_ids or stuck_projects:
        logger.info(
            "Recuperación al arrancar: %d videos reencolados, %d carruseles marcados con error.",
            len(asset_ids),
            len(stuck_projects),
        )

    return {
        "assetsRequeued": len(asset_ids),
        "projectsFailed": len(stuck_projects),
    }
