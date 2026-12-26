from __future__ import annotations

import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import Asset, BrandKit, Job, Project, Slide, SlideVersion, utcnow
from pipelines.carousel import (
    STYLE_PRESETS,
    apply_slide_instruction,
    generate_project_carousel,
    rerender_single_slide,
    run_carousel_checks,
)
from providers.text import strip_accents

router = APIRouter(tags=["studio"])

# Cola acotada para renderizados Playwright (evita saturar RAM/CPU)
_render_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="miestudio-render")


class CreateProjectRequest(BaseModel):
    idea: str = Field(..., min_length=2, max_length=500)
    brandKitId: str | None = "cafe-sol"
    format: str = Field(default="4:5", pattern="^(4:5|1:1)$")
    styleName: str = Field(default="Collage de recortes")
    sourceAssetId: str | None = None


class ProjectPatchRequest(BaseModel):
    title: str | None = None
    caption: str | None = None
    format: str | None = Field(default=None, pattern="^(4:5|1:1)$")
    styleName: str | None = None


class ReorderRequest(BaseModel):
    slideIds: list[str]


class SlideEditInstructionRequest(BaseModel):
    instruction: str = Field(..., min_length=1, max_length=400)


class SlidePatchRequest(BaseModel):
    headline: str | None = None
    body: str | None = None
    bgColor: str | None = None
    accentColor: str | None = None
    textColor: str | None = None
    layout: str | None = None


def _serialize_slide(slide: Slide, thumb_map: dict[str, str] | None = None) -> dict[str, Any]:
    render_url = f"/media/renders/{Path(slide.render_path).name}" if slide.render_path else None
    content = json.loads(slide.content_json or "{}")
    # No exponer rutas absolutas internas al cliente
    safe_content = {k: v for k, v in content.items() if k != "media_thumb_path"}
    media_asset_id = safe_content.get("media_asset_id")
    media_thumb_url = None
    if content.get("media_thumb_path"):
        media_thumb_url = f"/media/thumbs/{Path(str(content['media_thumb_path'])).name}"
    elif media_asset_id and thumb_map and str(media_asset_id) in thumb_map:
        media_thumb_url = thumb_map[str(media_asset_id)]
    return {
        "id": slide.id,
        "projectId": slide.project_id,
        "position": slide.position,
        "role": slide.role,
        "label": slide.label,
        "content": safe_content,
        "renderUrl": render_url,
        "mediaThumbUrl": media_thumb_url,
        "versionNum": slide.version_num,
        "updatedAt": slide.updated_at.isoformat() if slide.updated_at else None,
    }


def _serialize_project(project: Project, include_slides: bool = True) -> dict[str, Any]:
    style = json.loads(project.style_json or "{}")
    palette = style.get("palette") or STYLE_PRESETS["Collage de recortes"]["palette"]
    checks = run_carousel_checks(project.slides, palette) if project.slides else []
    payload: dict[str, Any] = {
        "id": project.id,
        "jobId": project.job_id,
        "title": project.title,
        "idea": project.idea,
        "format": project.format,
        "styleName": project.style_name,
        "style": style,
        "caption": project.caption,
        "status": project.status,
        "brandKit": {
            "id": project.brand_kit.id,
            "name": project.brand_kit.name,
            "handle": project.brand_kit.handle,
            "iconName": project.brand_kit.icon_name,
            "primaryColor": project.brand_kit.primary_color,
            "secondaryColor": project.brand_kit.secondary_color,
            "accentColor": project.brand_kit.accent_color,
            "darkColor": project.brand_kit.dark_color,
        }
        if project.brand_kit
        else None,
        "slidesCount": len(project.slides),
        "checks": checks,
        "createdAt": project.created_at.isoformat() if project.created_at else None,
        "updatedAt": project.updated_at.isoformat() if project.updated_at else None,
    }
    if include_slides:
        payload["slides"] = [_serialize_slide(s) for s in sorted(project.slides, key=lambda x: x.position)]
    else:
        payload["previewUrls"] = [
            f"/media/renders/{Path(s.render_path).name}"
            for s in sorted(project.slides, key=lambda x: x.position)[:3]
            if s.render_path
        ]
    return payload


@router.get("/brand-kits")
def list_brand_kits() -> dict[str, Any]:
    with SessionLocal() as session:
        kits = session.execute(select(BrandKit).order_by(BrandKit.created_at.asc())).scalars().all()
        return {
            "items": [
                {
                    "id": k.id,
                    "name": k.name,
                    "handle": k.handle,
                    "iconName": k.icon_name,
                    "primaryColor": k.primary_color,
                    "secondaryColor": k.secondary_color,
                    "accentColor": k.accent_color,
                    "darkColor": k.dark_color,
                    "tone": k.tone,
                }
                for k in kits
            ],
            "styles": list(STYLE_PRESETS.values()),
        }


@router.get("/projects")
def list_projects() -> dict[str, Any]:
    with SessionLocal() as session:
        projects = (
            session.execute(
                select(Project)
                .options(selectinload(Project.brand_kit), selectinload(Project.slides))
                .order_by(Project.created_at.desc())
                .limit(30)
            )
            .scalars()
            .all()
        )
        return {"items": [_serialize_project(p, include_slides=False) for p in projects]}


@router.post("/projects")
def create_project(body: CreateProjectRequest) -> dict[str, Any]:
    idea = body.idea.strip()
    style_name = body.styleName if body.styleName in STYLE_PRESETS else "Collage de recortes"

    with db_write_lock:
        with SessionLocal() as session:
            brand_kit = None
            if body.brandKitId:
                brand_kit = session.execute(
                    select(BrandKit).where(BrandKit.id == body.brandKitId)
                ).scalar_one_or_none()
            job = Job(type="carousel", status="running", total_items=6, done_items=0, progress=0.0)
            session.add(job)
            session.flush()

            project = Project(
                job_id=job.id,
                brand_kit_id=brand_kit.id if brand_kit else None,
                title=idea[:80],
                idea=idea,
                format=body.format,
                style_name=style_name,
                style_json=json.dumps(STYLE_PRESETS[style_name], ensure_ascii=False),
                status="generating",
                source_asset_id=body.sourceAssetId,
            )
            session.add(project)
            session.commit()
            project_id = project.id
            job_id = job.id

    _render_executor.submit(generate_project_carousel, project_id)
    return {"id": project_id, "jobId": job_id, "status": "generating"}


@router.get("/projects/{project_id}")
def get_project(project_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        project = session.execute(
            select(Project)
            .where(Project.id == project_id)
            .options(selectinload(Project.brand_kit), selectinload(Project.slides))
        ).scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
        return _serialize_project(project, include_slides=True)


@router.patch("/projects/{project_id}")
def patch_project(project_id: str, body: ProjectPatchRequest) -> dict[str, Any]:
    rerender_ids: list[tuple[str, dict[str, Any], str]] = []
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project)
                .where(Project.id == project_id)
                .options(selectinload(Project.brand_kit), selectinload(Project.slides))
            ).scalar_one_or_none()
            if not project:
                raise HTTPException(status_code=404, detail="Carrusel no encontrado.")

            needs_rerender = False
            if body.title is not None:
                project.title = body.title.strip()
            if body.caption is not None:
                project.caption = body.caption
            if body.format is not None and body.format != project.format:
                project.format = body.format
                needs_rerender = True
            if body.styleName is not None and body.styleName in STYLE_PRESETS and body.styleName != project.style_name:
                project.style_name = body.styleName
                project.style_json = json.dumps(STYLE_PRESETS[body.styleName], ensure_ascii=False)
                needs_rerender = True

            project.updated_at = utcnow()
            if needs_rerender:
                for slide in project.slides:
                    rerender_ids.append(
                        (slide.id, json.loads(slide.content_json or "{}"), f"Cambio proyecto ({body.format or body.styleName})")
                    )
            session.commit()

    for slide_id, content, note in rerender_ids:
        rerender_single_slide(slide_id, content, note)

    return get_project(project_id)


@router.post("/projects/{project_id}/reorder")
def reorder_slides(project_id: str, body: ReorderRequest) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            slides = (
                session.execute(select(Slide).where(Slide.project_id == project_id))
                .scalars()
                .all()
            )
            by_id = {s.id: s for s in slides}
            if set(body.slideIds) != set(by_id.keys()):
                raise HTTPException(status_code=400, detail="Lista de diapositivas inválida.")
            for idx, sid in enumerate(body.slideIds):
                by_id[sid].position = idx
                by_id[sid].updated_at = utcnow()
            session.commit()
    return get_project(project_id)


@router.post("/slides/{slide_id}/edit")
def edit_slide_by_instruction(
    slide_id: str, body: SlideEditInstructionRequest
) -> dict[str, Any]:
    with SessionLocal() as session:
        slide = session.execute(select(Slide).where(Slide.id == slide_id)).scalar_one_or_none()
        if not slide:
            raise HTTPException(status_code=404, detail="Diapositiva no encontrada.")
        current_content = json.loads(slide.content_json or "{}")

    patched_content = apply_slide_instruction(current_content, body.instruction)
    updated_slide, _url = rerender_single_slide(slide_id, patched_content, body.instruction)
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": "Diapositiva actualizada.",
    }


@router.patch("/slides/{slide_id}")
def patch_slide(slide_id: str, body: SlidePatchRequest) -> dict[str, Any]:
    with SessionLocal() as session:
        slide = session.execute(select(Slide).where(Slide.id == slide_id)).scalar_one_or_none()
        if not slide:
            raise HTTPException(status_code=404, detail="Diapositiva no encontrada.")
        content = json.loads(slide.content_json or "{}")

    if body.headline is not None:
        content["headline"] = body.headline
    if body.body is not None:
        content["body"] = body.body
    if body.bgColor is not None:
        content["bg_color"] = body.bgColor
    if body.accentColor is not None:
        content["accent_color"] = body.accentColor
    if body.textColor is not None:
        content["text_color"] = body.textColor
    if body.layout is not None:
        content["layout"] = body.layout

    updated_slide, _url = rerender_single_slide(slide_id, content, "Edición manual")
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": "Cambios aplicados a la diapositiva.",
    }


@router.post("/slides/{slide_id}/undo")
def undo_slide(slide_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        versions = (
            session.execute(
                select(SlideVersion)
                .where(SlideVersion.slide_id == slide_id)
                .order_by(SlideVersion.version_num.desc())
            )
            .scalars()
            .all()
        )
        if len(versions) < 2:
            raise HTTPException(status_code=400, detail="No hay una versión anterior para restaurar.")
        previous = versions[1]
        prev_content = json.loads(previous.content_json or "{}")

    updated_slide, _url = rerender_single_slide(slide_id, prev_content, f"Deshacer a v{previous.version_num}")
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": f"Restaurada la versión v{previous.version_num}.",
    }


@router.get("/projects/{project_id}/export")
def export_project(
    project_id: str,
    fmt: str = Query(default="png", alias="format"),
    slide_ids: str | None = Query(default=None),
) -> StreamingResponse:
    if fmt not in ("png", "pdf"):
        raise HTTPException(
            status_code=400,
            detail="Formato no soportado en el servidor. Usa png, pdf (o PPTX desde la interfaz).",
        )

    with SessionLocal() as session:
        project = session.execute(
            select(Project)
            .where(Project.id == project_id)
            .options(selectinload(Project.slides))
        ).scalar_one_or_none()
        if not project:
            raise HTTPException(status_code=404, detail="Carrusel no encontrado.")

        allowed_ids = set(slide_ids.split(",")) if slide_ids else None
        slides = [
            s
            for s in sorted(project.slides, key=lambda x: x.position)
            if s.render_path and (allowed_ids is None or s.id in allowed_ids)
        ]
        if not slides:
            raise HTTPException(status_code=400, detail="Aún no hay diapositivas renderizadas.")

        ascii_title = strip_accents(project.title.lower())
        safe_slug = (
            "".join(ch if (ch.isascii() and ch.isalnum()) else "_" for ch in ascii_title)[:36].strip("_")
            or "carrusel"
        )

        if fmt == "pdf":
            from PIL import Image

            pil_images: list[Image.Image] = []
            for slide in slides:
                p = Path(slide.render_path)
                if p.is_file():
                    with Image.open(p) as img:
                        pil_images.append(img.convert("RGB"))
            if not pil_images:
                raise HTTPException(status_code=400, detail="No se encontraron imágenes para el PDF.")

            buf = io.BytesIO()
            first, rest = pil_images[0], pil_images[1:]
            first.save(buf, format="PDF", save_all=True, append_images=rest, resolution=150.0)
            for im in pil_images:
                im.close()
            buf.seek(0)
            return StreamingResponse(
                buf,
                media_type="application/pdf",
                headers={
                    "Content-Disposition": f'attachment; filename="miestudio_{safe_slug}.pdf"'
                },
            )

        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for idx, slide in enumerate(slides, start=1):
                p = Path(slide.render_path)
                if p.is_file():
                    zf.write(p, arcname=f"diapositiva_{idx:02d}.png")
            if project.caption:
                zf.writestr("texto_publicacion.txt", project.caption)
        buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="miestudio_{safe_slug}_png.zip"'
        },
    )
