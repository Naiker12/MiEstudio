from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile
from sqlalchemy import select

from config import get_settings
from db import SessionLocal
from domain.models import Asset, Job
from pipelines.events import emit_event
from workers.runner import enqueue_asset_processing

router = APIRouter(prefix="/imports", tags=["imports"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB por archivo
CHUNK_SIZE = 1024 * 1024  # 1 MB


def _safe_filename(raw_name: str | None) -> str:
    name = Path(raw_name or "video.mp4").name.strip()
    return name or "video.mp4"


def _serialize_asset_summary(asset: Asset) -> dict[str, Any]:
    thumb_url = f"/media/thumbs/{Path(asset.thumb_path).name}" if asset.thumb_path else None
    proxy_url = f"/media/proxies/{Path(asset.proxy_path).name}" if asset.proxy_path else None
    return {
        "id": asset.id,
        "jobId": asset.job_id,
        "originalName": asset.original_name,
        "title": asset.title,
        "description": asset.description,
        "status": asset.status,
        "currentStep": asset.current_step,
        "progress": asset.progress,
        "duration": asset.duration,
        "width": asset.width,
        "height": asset.height,
        "size": asset.size,
        "thumbUrl": thumb_url,
        "proxyUrl": proxy_url,
        "errorMessage": asset.error_message,
        "usedCount": asset.used_count,
        "isFavorite": asset.is_favorite,
        "createdAt": asset.created_at.isoformat() if asset.created_at else None,
    }


@router.post("")
async def create_import(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Debes adjuntar al menos un archivo de video.")

    settings = get_settings()
    originals_dir = settings.data_dir / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as session:
        job = Job(
            type="import",
            status="running",
            progress=0.0,
            total_items=len(files),
            done_items=0,
            failed_items=0,
            payload=json.dumps({"count": len(files)}),
        )
        session.add(job)
        session.commit()
        job_id = job.id

    created_assets: list[dict[str, Any]] = []
    asset_ids_to_process: list[str] = []

    for upload in files:
        original_name = _safe_filename(upload.filename)
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Formato no soportado ({original_name}). Usa MP4, MOV, WEBM, MKV, M4V o AVI.",
            )

        temp_name = f"tmp_{uuid4().hex}{ext}"
        temp_path = originals_dir / temp_name
        hasher = hashlib.sha256()
        total_bytes = 0

        try:
            with temp_path.open("wb") as out:
                while True:
                    chunk = await upload.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    total_bytes += len(chunk)
                    if total_bytes > MAX_FILE_BYTES:
                        raise HTTPException(
                            status_code=413,
                            detail=f"'{original_name}' supera el límite de 2 GB.",
                        )
                    hasher.update(chunk)
                    out.write(chunk)
        except Exception:
            if temp_path.exists():
                temp_path.unlink(missing_ok=True)
            raise
        finally:
            await upload.close()

        sha256 = hasher.hexdigest()
        final_path = originals_dir / f"{sha256}{ext}"
        if final_path.exists():
            temp_path.unlink(missing_ok=True)
        else:
            temp_path.replace(final_path)

        with SessionLocal() as session:
            asset = Asset(
                job_id=job_id,
                original_name=original_name,
                mime_type=upload.content_type or "video/mp4",
                path=str(final_path),
                sha256=sha256,
                size=total_bytes,
                status="queued",
                current_step="saving",
                progress=0.05,
                title="",
                description="",
            )
            session.add(asset)
            session.commit()
            summary = _serialize_asset_summary(asset)
            asset_id = asset.id

        created_assets.append(summary)
        asset_ids_to_process.append(asset_id)
        emit_event(
            job_id,
            "asset.queued",
            {
                "assetId": asset_id,
                "originalName": original_name,
                "size": total_bytes,
                "sha256": sha256,
                "step": "saving",
                "value": 0.05,
            },
        )

    # Encolar después de crear todos los registros para mantener consistencia en total_items
    for aid in asset_ids_to_process:
        enqueue_asset_processing(aid)

    total = len(created_assets)
    return {
        "jobId": job_id,
        "status": "running",
        "total": total,
        "assets": created_assets,
        "message": (
            "1 video subido. Iniciando análisis…"
            if total == 1
            else f"{total} videos subidos. Iniciando análisis…"
        ),
    }


@router.get("")
def list_imports() -> dict[str, Any]:
    with SessionLocal() as session:
        jobs = (
            session.execute(select(Job).where(Job.type == "import").order_by(Job.created_at.desc()).limit(20))
            .scalars()
            .all()
        )
        return {
            "items": [
                {
                    "jobId": j.id,
                    "status": j.status,
                    "progress": j.progress,
                    "total": j.total_items,
                    "done": j.done_items,
                    "failed": j.failed_items,
                    "sequence": j.sequence,
                    "createdAt": j.created_at.isoformat() if j.created_at else None,
                }
                for j in jobs
            ]
        }


@router.get("/{job_id}")
def get_import(job_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=404, detail="Importación no encontrada.")
        assets = (
            session.execute(
                select(Asset).where(Asset.job_id == job_id).order_by(Asset.created_at.asc())
            )
            .scalars()
            .all()
        )
        return {
            "jobId": job.id,
            "status": job.status,
            "progress": job.progress,
            "total": job.total_items,
            "done": job.done_items,
            "failed": job.failed_items,
            "sequence": job.sequence,
            "assets": [_serialize_asset_summary(a) for a in assets],
        }
