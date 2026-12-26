from __future__ import annotations

import hashlib
import io
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import (
    Asset,
    Attachment,
    BrandKit,
    BrandRule,
    DesignTemplate,
    Job,
    Project,
    Scene,
    Slide,
    SlideVersion,
    Source,
    utcnow,
)
from services.deletion import restore_project as restore_trashed_project, trash_project
from pipelines.brand_learning import (
    analyze_brand_corrections,
    list_brand_rules,
    serialize_brand_rule,
    update_brand_rule_status,
)
from pipelines.carousel import (
    STYLE_PRESETS,
    analyze_carousel_warnings,
    apply_slide_instruction_with_meta,
    generate_project_carousel,
    rerender_single_slide,
    run_carousel_checks,
)
from pipelines.reel import ReelRenderError, render_carousel_reel_mp4
from config import get_settings
from providers.image import generate_image_with_meta, get_image_capabilities
from providers.text import strip_accents

router = APIRouter(tags=["studio"])

# Cola acotada para renderizados Playwright (evita saturar RAM/CPU)
_render_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="miestudio-render")


class CreateProjectRequest(BaseModel):
    idea: str = Field(..., min_length=2, max_length=500)
    brandKitId: str | None = "cafe-sol"
    format: str = Field(default="4:5", pattern="^(4:5|1:1|9:16)$")
    styleName: str = Field(default="Collage de recortes")
    templateId: str | None = None
    slideCount: int = Field(default=6, ge=3, le=10)
    sourceAssetId: str | None = None
    sourceId: str | None = None
    attachmentIds: list[str] | None = None


class MarkPublishedRequest(BaseModel):
    published: bool = True


class BrandRuleStatusRequest(BaseModel):
    status: str = Field(..., pattern="^(suggested|approved|rejected)$")


class ProjectPatchRequest(BaseModel):
    title: str | None = None
    caption: str | None = None
    format: str | None = Field(default=None, pattern="^(4:5|1:1|9:16)$")
    styleName: str | None = None


class GenerateSlideImageRequest(BaseModel):
    prompt: str = Field(default="", max_length=600)
    providerId: str | None = None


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
    slideType: str | None = Field(
        default=None,
        pattern="^(standard|checklist|quote|comparison|before_after)$",
    )
    focusX: float | None = Field(default=None, ge=0.0, le=1.0)
    focusY: float | None = Field(default=None, ge=0.0, le=1.0)
    syncToScene: bool = False


class SelectVariantRequest(BaseModel):
    index: int = Field(..., ge=0, le=10)


def _serialize_slide(slide: Slide, thumb_map: dict[str, str] | None = None) -> dict[str, Any]:
    render_url = f"/media/renders/{Path(slide.render_path).name}" if slide.render_path else None
    content = json.loads(slide.content_json or "{}")
    # No exponer rutas absolutas internas al cliente
    safe_content = {k: v for k, v in content.items() if k != "media_thumb_path"}
    media_asset_id = safe_content.get("media_asset_id")
    media_thumb_url = None
    if content.get("generated_image_path"):
        media_thumb_url = f"/media/generated/{Path(str(content['generated_image_path'])).name}"
    elif content.get("attachment_id") and content.get("media_thumb_path"):
        media_thumb_url = f"/media/attachments/{Path(str(content['media_thumb_path'])).name}"
    elif content.get("media_thumb_path"):
        media_thumb_url = f"/media/thumbs/{Path(str(content['media_thumb_path'])).name}"
    elif media_asset_id and thumb_map and str(media_asset_id) in thumb_map:
        media_thumb_url = thumb_map[str(media_asset_id)]
    try:
        variants = json.loads(slide.variants_json or "[]")
        if not isinstance(variants, list):
            variants = []
    except json.JSONDecodeError:
        variants = []
    return {
        "id": slide.id,
        "projectId": slide.project_id,
        "position": slide.position,
        "role": slide.role,
        "label": slide.label,
        "content": safe_content,
        "variants": variants,
        "renderUrl": render_url,
        "mediaThumbUrl": media_thumb_url,
        "versionNum": slide.version_num,
        "updatedAt": slide.updated_at.isoformat() if slide.updated_at else None,
    }


def _serialize_project(project: Project, include_slides: bool = True) -> dict[str, Any]:
    style = json.loads(project.style_json or "{}")
    palette = style.get("palette") or STYLE_PRESETS["Collage de recortes"]["palette"]
    checks = run_carousel_checks(project.slides, palette, fmt=project.format) if project.slides else []
    warnings = analyze_carousel_warnings(project.slides, palette, fmt=project.format) if project.slides else []
    payload: dict[str, Any] = {
        "id": project.id,
        "jobId": project.job_id,
        "title": project.title,
        "idea": project.idea,
        "format": project.format,
        "templateId": project.template_id,
        "styleName": project.style_name,
        "style": style,
        "caption": project.caption,
        "status": project.status,
        "publishedAt": project.published_at.isoformat() if project.published_at else None,
        "sourceId": project.source_id,
        "aiFallbackMessage": style.get("aiFallbackMessage"),
        "errorMessage": style.get("errorMessage"),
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
        "warnings": warnings,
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


ALLOWED_ATTACHMENT_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif"}
MAX_ATTACHMENT_BYTES = 15 * 1024 * 1024


async def _save_attachments(
    files: list[UploadFile], project_id: str | None = None
) -> list[dict[str, Any]]:
    if not files:
        raise HTTPException(status_code=400, detail="Adjunta al menos una imagen.")
    for upload in files:
        ext = Path(upload.filename or "").suffix.lower()
        if ext not in ALLOWED_ATTACHMENT_EXTS:
            for f in files:
                await f.close()
            raise HTTPException(
                status_code=400,
                detail=f"Formato no permitido ({upload.filename}). Usa PNG, JPG, WEBP o GIF.",
            )

    att_dir = get_settings().data_dir / "attachments"
    att_dir.mkdir(parents=True, exist_ok=True)
    saved: list[dict[str, Any]] = []

    with db_write_lock:
        with SessionLocal() as session:
            for upload in files:
                raw_name = Path(upload.filename or "foto.jpg").name
                ext = Path(raw_name).suffix.lower()
                data = await upload.read(MAX_ATTACHMENT_BYTES + 1)
                await upload.close()
                if not data or len(data) > MAX_ATTACHMENT_BYTES:
                    raise HTTPException(
                        status_code=400,
                        detail=f"La imagen '{raw_name}' debe pesar menos de 15 MB.",
                    )
                sha = hashlib.sha256(data).hexdigest()
                dest = att_dir / f"{sha[:20]}{ext}"
                if not dest.exists():
                    dest.write_bytes(data)
                row = Attachment(
                    project_id=project_id,
                    original_name=raw_name,
                    mime_type=upload.content_type or "image/jpeg",
                    path=str(dest),
                    sha256=sha,
                    size=len(data),
                )
                session.add(row)
                session.flush()
                saved.append(
                    {
                        "id": row.id,
                        "originalName": row.original_name,
                        "size": row.size,
                        "url": f"/media/attachments/{dest.name}",
                    }
                )
            session.commit()
    return saved


@router.post("/attachments")
async def upload_standalone_attachments(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    items = await _save_attachments(files, project_id=None)
    return {
        "items": items,
        "message": (
            "1 foto lista para tu carrusel."
            if len(items) == 1
            else f"{len(items)} fotos listas para tu carrusel."
        ),
    }


@router.post("/projects/{project_id}/attachments")
async def upload_project_attachments(
    project_id: str, files: list[UploadFile] = File(...)
) -> dict[str, Any]:
    with SessionLocal() as session:
        proj = session.execute(
            select(Project).where(Project.id == project_id, Project.trashed_at.is_(None))
        ).scalar_one_or_none()
        if not proj:
            raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
    items = await _save_attachments(files, project_id=project_id)
    return {
        "projectId": project_id,
        "items": items,
        "message": f"{len(items)} {'foto adjuntada' if len(items) == 1 else 'fotos adjuntadas'}.",
    }


@router.get("/brand-kits/{brand_kit_id}/rules")
def get_brand_rules(brand_kit_id: str) -> dict[str, Any]:
    rules = list_brand_rules(brand_kit_id)
    return {"items": [serialize_brand_rule(r) for r in rules]}


@router.post("/brand-kits/{brand_kit_id}/rules/analyze")
def trigger_brand_rule_analysis(brand_kit_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        kit = session.execute(select(BrandKit).where(BrandKit.id == brand_kit_id)).scalar_one_or_none()
        if not kit:
            raise HTTPException(status_code=404, detail="Marca no encontrada.")
    created = analyze_brand_corrections(brand_kit_id)
    all_rules = list_brand_rules(brand_kit_id)
    return {
        "createdCount": len(created),
        "items": [serialize_brand_rule(r) for r in all_rules],
        "message": (
            f"Se detectaron {len(created)} sugerencias nuevas para revisar."
            if created
            else "No encontramos patrones nuevos todavía. Edita algunas diapositivas y vuelve a analizar."
        ),
    }


@router.patch("/brand-kits/{brand_kit_id}/rules/{rule_id}")
def patch_brand_rule(
    brand_kit_id: str, rule_id: str, body: BrandRuleStatusRequest
) -> dict[str, Any]:
    updated = update_brand_rule_status(brand_kit_id, rule_id, body.status)
    if not updated:
        raise HTTPException(status_code=404, detail="Regla no encontrada.")
    label = (
        "Regla aprobada. Se aplicará en los próximos carruseles."
        if body.status == "approved"
        else ("Regla descartada." if body.status == "rejected" else "Regla marcada como sugerida.")
    )
    return {"item": serialize_brand_rule(updated), "message": label}


@router.delete("/brand-kits/{brand_kit_id}/rules/{rule_id}")
def delete_brand_rule(brand_kit_id: str, rule_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            rule = session.execute(
                select(BrandRule).where(
                    BrandRule.id == rule_id, BrandRule.brand_kit_id == brand_kit_id
                )
            ).scalar_one_or_none()
            if not rule:
                raise HTTPException(status_code=404, detail="Regla no encontrada.")
            session.delete(rule)
            session.commit()
    return {"deleted": True, "id": rule_id}


@router.get("/projects")
def list_projects() -> dict[str, Any]:
    with SessionLocal() as session:
        projects = (
            session.execute(
                select(Project)
                .where(Project.trashed_at.is_(None))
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
            style_meta = dict(STYLE_PRESETS[style_name])
            chosen_template_id: str | None = None
            chosen_format = body.format
            if body.templateId:
                tpl = session.execute(
                    select(DesignTemplate).where(DesignTemplate.id == body.templateId)
                ).scalar_one_or_none()
                if not tpl:
                    raise HTTPException(status_code=404, detail="Plantilla no encontrada.")
                chosen_template_id = tpl.id
                if tpl.style_name in STYLE_PRESETS:
                    style_name = tpl.style_name
                try:
                    tpl_def = json.loads(tpl.definition_json or "{}")
                    if isinstance(tpl_def, dict):
                        style_meta = {**STYLE_PRESETS[style_name], **tpl_def}
                        style_meta.setdefault("name", tpl.name if tpl.category == "estilo" else style_name)
                except json.JSONDecodeError:
                    style_meta = dict(STYLE_PRESETS[style_name])
                if tpl.format in ("4:5", "1:1", "9:16") and body.format == "4:5":
                    chosen_format = tpl.format
            style_meta["requestedSlideCount"] = body.slideCount
            job = Job(
                type="carousel",
                status="running",
                total_items=body.slideCount,
                done_items=0,
                progress=0.0,
            )
            session.add(job)
            session.flush()

            valid_source_id: str | None = None
            if body.sourceId:
                src_row = session.execute(
                    select(Source.id).where(Source.id == body.sourceId)
                ).scalar_one_or_none()
                if not src_row:
                    raise HTTPException(status_code=404, detail="Fuente no encontrada.")
                valid_source_id = src_row

            project = Project(
                job_id=job.id,
                brand_kit_id=brand_kit.id if brand_kit else None,
                title=idea[:80],
                idea=idea,
                format=chosen_format,
                template_id=chosen_template_id,
                style_name=style_name,
                style_json=json.dumps(style_meta, ensure_ascii=False),
                status="generating",
                source_asset_id=body.sourceAssetId,
                source_id=valid_source_id,
            )
            session.add(project)
            session.flush()
            if body.attachmentIds:
                atts = (
                    session.execute(
                        select(Attachment).where(
                            Attachment.id.in_(body.attachmentIds),
                            Attachment.project_id.is_(None),
                        )
                    )
                    .scalars()
                    .all()
                )
                for att in atts:
                    att.project_id = project.id
            session.commit()
            project_id = project.id
            job_id = job.id

    _render_executor.submit(generate_project_carousel, project_id)
    return {"id": project_id, "jobId": job_id, "status": "generating"}


@router.delete("/projects/{project_id}")
def delete_project_to_trash(project_id: str) -> dict[str, Any]:
    moved = trash_project(project_id)
    if not moved:
        raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
    return {"id": project_id, "trashed": True, "message": "Carrusel movido a la papelera."}


@router.post("/projects/{project_id}/restore")
def restore_project_endpoint(project_id: str) -> dict[str, Any]:
    restored = restore_trashed_project(project_id)
    if not restored:
        raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
    return {"id": project_id, "trashed": False, "message": "Carrusel restaurado."}


@router.post("/projects/{project_id}/retry")
def retry_project(project_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project).where(Project.id == project_id)
            ).scalar_one_or_none()
            if not project:
                raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
            if project.status == "generating":
                raise HTTPException(
                    status_code=409,
                    detail="Este carrusel ya se está generando.",
                )
            job = Job(type="carousel", status="running", total_items=6, done_items=0, progress=0.0)
            session.add(job)
            session.flush()

            style_name = project.style_name if project.style_name in STYLE_PRESETS else "Collage de recortes"
            try:
                prev_meta = json.loads(project.style_json or "{}")
                if not isinstance(prev_meta, dict):
                    prev_meta = {}
            except json.JSONDecodeError:
                prev_meta = {}
            prev_meta.pop("errorMessage", None)
            prev_meta.pop("aiFallbackMessage", None)
            merged_meta = {**STYLE_PRESETS[style_name], **prev_meta}
            project.job_id = job.id
            project.status = "generating"
            project.style_json = json.dumps(merged_meta, ensure_ascii=False)
            project.updated_at = utcnow()
            session.commit()
            job_id = job.id

    _render_executor.submit(generate_project_carousel, project_id)
    return {
        "id": project_id,
        "jobId": job_id,
        "status": "generating",
        "message": "Reintentando la generación del carrusel…",
    }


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

    patched_content, ai_warning = apply_slide_instruction_with_meta(
        current_content, body.instruction
    )
    updated_slide, _url = rerender_single_slide(slide_id, patched_content, body.instruction)
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": "Diapositiva actualizada.",
        "warning": ai_warning,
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
    if body.slideType is not None:
        content["slide_type"] = body.slideType
    if body.focusX is not None:
        content["focus_x"] = round(max(0.0, min(1.0, float(body.focusX))), 4)
    if body.focusY is not None:
        content["focus_y"] = round(max(0.0, min(1.0, float(body.focusY))), 4)

    if body.syncToScene and (body.focusX is not None or body.focusY is not None) and content.get("media_scene_id"):
        with db_write_lock:
            with SessionLocal() as session:
                sc = session.execute(
                    select(Scene).where(Scene.id == int(content["media_scene_id"]))
                ).scalar_one_or_none()
                if sc:
                    sc.focus_x = float(content.get("focus_x", 0.5))
                    sc.focus_y = float(content.get("focus_y", 0.5))
                    session.commit()

    updated_slide, _url = rerender_single_slide(slide_id, content, "Edición manual")
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": "Cambios aplicados a la diapositiva.",
    }


@router.get("/studio/image-capabilities")
def studio_image_capabilities() -> dict[str, Any]:
    return get_image_capabilities()


@router.post("/slides/{slide_id}/generate-image")
def generate_slide_image(
    slide_id: str, body: GenerateSlideImageRequest
) -> dict[str, Any]:
    with SessionLocal() as session:
        slide = session.execute(
            select(Slide)
            .where(Slide.id == slide_id)
            .options(selectinload(Slide.project))
        ).scalar_one_or_none()
        if not slide:
            raise HTTPException(status_code=404, detail="Diapositiva no encontrada.")
        content = json.loads(slide.content_json or "{}")
        fmt = slide.project.format if slide.project else "4:5"

    width, height = (1080, 1080) if fmt == "1:1" else ((1080, 1920) if fmt == "9:16" else (1080, 1350))
    prompt = body.prompt.strip() or str(
        content.get("visual_query") or content.get("headline") or "escena estética minimalista"
    )
    img_path, source_ref, err = generate_image_with_meta(
        prompt,
        width=width,
        height=height,
        provider_override=body.providerId,
    )
    if not img_path:
        raise HTTPException(
            status_code=503,
            detail=err or "No se pudo generar la imagen. Revisa tus proveedores en Ajustes.",
        )

    content["media_thumb_path"] = str(img_path)
    content["generated_image_path"] = str(img_path)
    content["generated_image_prompt"] = prompt
    content["generated_image_provider"] = source_ref
    content["media_asset_id"] = None
    content["media_scene_id"] = None
    content["media_quality_score"] = None
    content.pop("attachment_id", None)

    updated_slide, _url = rerender_single_slide(
        slide_id, content, f"Imagen generada ({source_ref or 'IA'})"
    )
    return {
        "updated": True,
        "provider": source_ref,
        "imageUrl": f"/media/generated/{img_path.name}",
        "slide": _serialize_slide(updated_slide),
        "message": "Imagen generada y aplicada a la diapositiva.",
    }


@router.post("/slides/{slide_id}/select-variant")
def select_cover_variant(slide_id: str, body: SelectVariantRequest) -> dict[str, Any]:
    with SessionLocal() as session:
        slide = session.execute(select(Slide).where(Slide.id == slide_id)).scalar_one_or_none()
        if not slide:
            raise HTTPException(status_code=404, detail="Diapositiva no encontrada.")
        try:
            variants = json.loads(slide.variants_json or "[]")
        except json.JSONDecodeError:
            variants = []
        if not isinstance(variants, list) or body.index >= len(variants):
            raise HTTPException(status_code=400, detail="Opción de portada no disponible.")
        chosen = variants[body.index]
        content = json.loads(slide.content_json or "{}")

    headline = str(chosen.get("headline") or "").strip()
    body_text = str(chosen.get("body") or "").strip()
    angle = str(chosen.get("angle") or f"Opción {body.index + 1}").strip()
    if headline:
        content["headline"] = headline
    if body_text:
        content["body"] = body_text

    updated_slide, _url = rerender_single_slide(
        slide_id,
        content,
        f"Portada elegida: {angle}",
        new_label=headline[:28].strip() or None,
    )
    return {
        "updated": True,
        "slide": _serialize_slide(updated_slide),
        "message": f"Portada cambiada a «{angle}».",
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


@router.post("/projects/{project_id}/mark-published")
def mark_project_published(project_id: str, body: MarkPublishedRequest) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project).where(Project.id == project_id)
            ).scalar_one_or_none()
            if not project:
                raise HTTPException(status_code=404, detail="Carrusel no encontrado.")
            project.published_at = utcnow() if body.published else None
            project.updated_at = utcnow()
            session.commit()
    detail = get_project(project_id)
    detail["message"] = (
        "Carrusel marcado como publicado."
        if body.published
        else "Se quitó la marca de publicado."
    )
    return detail


@router.get("/projects/{project_id}/export", response_model=None)
def export_project(
    project_id: str,
    fmt: str = Query(default="png", alias="format"),
    slide_ids: str | None = Query(default=None),
    seconds_per_slide: float = Query(default=2.5, ge=1.5, le=6.0),
) -> StreamingResponse | FileResponse:
    if fmt not in ("png", "pdf", "mp4"):
        raise HTTPException(
            status_code=400,
            detail="Formato no soportado en el servidor. Usa png, pdf o mp4 (o PPTX desde la interfaz).",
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

        if fmt == "mp4":
            out_path = get_settings().data_dir / "renders" / f"{project_id}_reel.mp4"
            try:
                render_carousel_reel_mp4(
                    [Path(s.render_path) for s in slides if s.render_path],
                    out_path,
                    seconds_per_slide=seconds_per_slide,
                )
            except ReelRenderError as exc:
                raise HTTPException(status_code=500, detail=str(exc)) from exc
            return FileResponse(
                path=out_path,
                media_type="video/mp4",
                filename=f"miestudio_{safe_slug}_reel.mp4",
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
