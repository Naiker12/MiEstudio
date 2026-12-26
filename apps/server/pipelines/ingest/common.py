from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable, TypeVar

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from db import SessionLocal, db_write_lock
from domain.models import Asset, Job, ProcessingStepRecord, Tag, utcnow

T = TypeVar("T")
STEP_MODEL_VERSION = "stage1-v1"
MAX_RETRIES = 3


def retry(fn: Callable[[], T], retries: int = MAX_RETRIES) -> T:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(0.6 * (2**attempt))
    assert last_exc is not None
    raise last_exc


def humanize_title(filename: str) -> str:
    stem = Path(filename).stem
    cleaned = re.sub(r"[_\-.]+", " ", stem).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return "Clip sin título"
    return cleaned[:1].upper() + cleaned[1:]


def get_step_cache(sha256: str, step: str) -> dict | None:
    with SessionLocal() as session:
        rec = session.execute(
            select(ProcessingStepRecord).where(
                ProcessingStepRecord.sha256 == sha256,
                ProcessingStepRecord.step == step,
                ProcessingStepRecord.model_version == STEP_MODEL_VERSION,
            )
        ).scalar_one_or_none()
        if not rec:
            return None
        try:
            return json.loads(rec.result_json)
        except json.JSONDecodeError:
            return None


def save_step_cache(sha256: str, step: str, result: dict) -> None:
    encoded = json.dumps(result, ensure_ascii=False)
    with db_write_lock:
        with SessionLocal() as session:
            stmt = (
                sqlite_insert(ProcessingStepRecord)
                .values(
                    sha256=sha256,
                    step=step,
                    model_version=STEP_MODEL_VERSION,
                    result_json=encoded,
                )
                .on_conflict_do_update(
                    index_elements=["sha256", "step", "model_version"],
                    set_={"result_json": encoded},
                )
            )
            session.execute(stmt)
            session.commit()


def upsert_tag(session, category: str, name: str) -> Tag:
    session.execute(
        sqlite_insert(Tag)
        .values(category=category, name=name)
        .on_conflict_do_nothing(index_elements=["category", "name"])
    )
    session.flush()
    return session.execute(
        select(Tag).where(Tag.category == category, Tag.name == name)
    ).scalar_one()


def update_asset(asset_id: str, **fields) -> None:
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one()
            for key, value in fields.items():
                setattr(asset, key, value)
            asset.updated_at = utcnow()
            session.commit()


def recompute_job_progress(job_id: str) -> tuple[int, int, int, str]:
    with db_write_lock:
        with SessionLocal() as session:
            job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
            assets = session.execute(select(Asset).where(Asset.job_id == job_id)).scalars().all()
            total = len(assets)
            done = sum(1 for a in assets if a.status == "done")
            failed = sum(1 for a in assets if a.status == "error")
            avg_progress = sum(a.progress for a in assets) / total if total else 0.0

            job.total_items = total
            job.done_items = done
            job.failed_items = failed
            job.progress = round(avg_progress, 4)

            if total > 0 and (done + failed) >= total:
                job.status = "done" if failed == 0 else ("partial" if done > 0 else "error")
            else:
                job.status = "running"
            job.updated_at = utcnow()
            status = job.status
            session.commit()
            return done, failed, total, status
