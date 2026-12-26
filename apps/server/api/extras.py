from __future__ import annotations

import secrets
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Asset, Project, utcnow
from providers.text import strip_accents
from services.extras import (
    build_subtitles,
    match_broll_script,
    render_broll_mp4,
    trim_short_clip,
)

router = APIRouter(tags=["extras"])


class ClipRequest(BaseModel):
    startS: float = Field(..., ge=0.0)
    endS: float = Field(..., gt=0.0)
    title: str = Field(default="", max_length=120)


class BrollMatchRequest(BaseModel):
    script: str = Field(..., min_length=3, max_length=8000)


class BrollSegment(BaseModel):
    assetId: str
    startS: float = Field(default=0.0, ge=0.0)
    endS: float = Field(default=3.0, gt=0.0)


class BrollRenderRequest(BaseModel):
    segments: list[BrollSegment] = Field(..., min_length=1, max_length=24)


class ScheduleProjectRequest(BaseModel):
    scheduledAt: str | None = None


@router.get("/assets/{asset_id}/subtitles", response_class=PlainTextResponse)
def get_asset_subtitles(
    asset_id: str,
    fmt: str = Query(default="srt", alias="format", pattern="^(srt|vtt)$"),
) -> PlainTextResponse:
    with SessionLocal() as session:
        asset = session.execute(
            select(Asset)
            .where(Asset.id == asset_id, Asset.trashed_at.is_(None))
            .options(selectinload(Asset.scenes))
        ).scalar_one_or_none()
        if not asset:
            raise HTTPException(status_code=404, detail="Clip no encontrado.")
        content = build_subtitles(asset.scenes, fmt=fmt)
        if not content.strip() or (fmt == "vtt" and content.strip() == "WEBVTT"):
            raise HTTPException(
                status_code=404,
                detail="Este clip aún no tiene transcripción. Reanalízalo con transcripción activa.",
            )
        ascii_title = strip_accents((asset.title or "clip").lower())
        slug = "".join(ch if ch.isalnum() else "_" for ch in ascii_title)[:32].strip("_") or "clip"

    media_type = "text/vtt; charset=utf-8" if fmt == "vtt" else "application/x-subrip; charset=utf-8"
    return PlainTextResponse(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{slug}.{fmt}"'},
    )


@router.post("/assets/{asset_id}/clip")
def create_short_clip(asset_id: str, body: ClipRequest) -> dict[str, Any]:
    with SessionLocal() as session:
        asset = session.execute(
            select(Asset).where(Asset.id == asset_id, Asset.trashed_at.is_(None))
        ).scalar_one_or_none()
        if not asset:
            raise HTTPException(status_code=404, detail="Clip no encontrado.")
        src_path = Path(asset.path) if asset.path and Path(asset.path).is_file() else Path(asset.proxy_path or "")
        duration = float(asset.duration or 0.0)
        title = body.title.strip() or asset.title or "clip"

    if not src_path.is_file():
        raise HTTPException(status_code=404, detail="El archivo de video original no está disponible.")
    if body.endS <= body.startS:
        raise HTTPException(status_code=400, detail="El tiempo final debe ser mayor que el inicial.")
    if body.endS - body.startS > 180.0:
        raise HTTPException(status_code=400, detail="El recorte máximo es de 180 segundos.")
    end_clamped = min(body.endS, duration) if duration > 0 else body.endS
    if end_clamped <= body.startS:
        raise HTTPException(status_code=400, detail="El rango de tiempo está fuera de la duración del video.")

    clips_dir = get_settings().data_dir / "clips"
    out_name = f"clip_{asset_id[:8]}_{secrets.token_hex(4)}.mp4"
    out_path = clips_dir / out_name
    try:
        trim_short_clip(src_path, body.startS, end_clamped, out_path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {
        "clipUrl": f"/media/clips/{out_name}",
        "title": title,
        "startS": round(body.startS, 2),
        "endS": round(end_clamped, 2),
        "durationS": round(end_clamped - body.startS, 2),
        "message": "Clip corto listo para descargar.",
    }


@router.post("/studio/broll/match")
def broll_match(body: BrollMatchRequest) -> dict[str, Any]:
    matches = match_broll_script(body.script)
    return {
        "items": matches,
        "message": f"Se encontraron sugerencias para {len(matches)} {'línea' if len(matches) == 1 else 'líneas'}.",
    }


@router.post("/studio/broll/render")
def broll_render(body: BrollRenderRequest) -> dict[str, Any]:
    resolved: list[dict[str, Any]] = []
    with SessionLocal() as session:
        for seg in body.segments:
            asset = session.execute(
                select(Asset).where(Asset.id == seg.assetId, Asset.trashed_at.is_(None))
            ).scalar_one_or_none()
            if not asset:
                continue
            src = Path(asset.proxy_path) if asset.proxy_path and Path(asset.proxy_path).is_file() else Path(asset.path)
            if src.is_file():
                resolved.append({"sourcePath": src, "startS": seg.startS, "endS": seg.endS})

    if not resolved:
        raise HTTPException(status_code=400, detail="No hay clips disponibles para armar el video B-roll.")

    out_name = f"broll_{secrets.token_hex(5)}.mp4"
    out_path = get_settings().data_dir / "clips" / out_name
    try:
        render_broll_mp4(resolved, out_path)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "videoUrl": f"/media/clips/{out_name}",
        "segmentsCount": len(resolved),
        "message": "Video B-roll armado y listo para descargar.",
    }


@router.patch("/projects/{project_id}/schedule")
def schedule_project(project_id: str, body: ScheduleProjectRequest) -> dict[str, Any]:
    parsed: datetime | None = None
    if body.scheduledAt:
        raw = body.scheduledAt.strip()
        try:
            iso = raw.replace("Z", "+00:00")
            parsed = datetime.fromisoformat(iso)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Fecha inválida. Usa formato YYYY-MM-DD.") from exc

    with db_write_lock:
        with SessionLocal() as session:
            proj = session.execute(
                select(Project).where(Project.id == project_id, Project.trashed_at.is_(None))
            ).scalar_one_or_none()
            if not proj:
                raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
            proj.scheduled_at = parsed
            proj.updated_at = utcnow()
            session.commit()
    return {
        "id": project_id,
        "scheduledAt": parsed.isoformat() if parsed else None,
        "message": (
            f"Carrusel programado para el {parsed.strftime('%Y-%m-%d')}."
            if parsed
            else "Se quitó la fecha programada."
        ),
    }


@router.get("/studio/calendar")
def get_studio_calendar(month: str | None = Query(default=None, pattern=r"^\d{4}-\d{2}$")) -> dict[str, Any]:
    with SessionLocal() as session:
        projects = (
            session.execute(
                select(Project)
                .where(Project.trashed_at.is_(None))
                .options(selectinload(Project.brand_kit))
                .order_by(Project.created_at.desc())
            )
            .scalars()
            .all()
        )

    scheduled: list[dict[str, Any]] = []
    unscheduled: list[dict[str, Any]] = []
    for p in projects:
        anchor = p.published_at or p.scheduled_at
        entry = {
            "id": p.id,
            "title": p.title,
            "format": p.format,
            "status": "published" if p.published_at else ("scheduled" if p.scheduled_at else "draft"),
            "brandName": p.brand_kit.name if p.brand_kit else "MiEstudio",
            "scheduledAt": p.scheduled_at.isoformat() if p.scheduled_at else None,
            "publishedAt": p.published_at.isoformat() if p.published_at else None,
            "dateKey": anchor.strftime("%Y-%m-%d") if anchor else None,
        }
        if anchor:
            if month is None or anchor.strftime("%Y-%m") == month:
                scheduled.append(entry)
        else:
            unscheduled.append(entry)
    return {
        "month": month or datetime.now(timezone.utc).strftime("%Y-%m"),
        "scheduled": scheduled,
        "unscheduled": unscheduled[:20],
    }
