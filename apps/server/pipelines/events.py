from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select, update

from db import SessionLocal, db_write_lock
from domain.models import Job, JobEvent, utcnow


def emit_event(job_id: str, event_type: str, data: dict[str, Any]) -> dict[str, Any]:
    """Persiste un evento en SQLite con secuencia monotónica por job (transacción corta)."""
    with db_write_lock:
        with SessionLocal() as session:
            next_seq = session.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(sequence=Job.sequence + 1, updated_at=utcnow())
                .returning(Job.sequence)
            ).scalar_one()

            payload = {"seq": int(next_seq), "type": event_type, **data}
            event = JobEvent(
                job_id=job_id,
                seq=int(next_seq),
                event_type=event_type,
                payload=json.dumps(payload, ensure_ascii=False),
            )
            session.add(event)
            session.commit()
            return payload


def read_events_since(job_id: str, last_seq: int = 0) -> list[dict[str, Any]]:
    with SessionLocal() as session:
        rows = (
            session.execute(
                select(JobEvent)
                .where(JobEvent.job_id == job_id, JobEvent.seq > last_seq)
                .order_by(JobEvent.seq.asc())
            )
            .scalars()
            .all()
        )
        return [json.loads(r.payload) for r in rows]


def get_job_status(job_id: str) -> str | None:
    with SessionLocal() as session:
        return session.execute(select(Job.status).where(Job.id == job_id)).scalar_one_or_none()
