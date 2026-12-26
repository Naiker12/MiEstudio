from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import DesignTemplate, Project, Slide, utcnow
from pipelines.carousel import rerender_single_slide
from services.studio.style_extractor import extract_style_from_image
from services.studio.templates_seed import TEMPLATE_CATEGORIES, serialize_template

router = APIRouter(prefix="/studio", tags=["templates"])

ALLOWED_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_REF_BYTES = 12 * 1024 * 1024


class CreateTemplateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    description: str = Field(default="", max_length=320)
    category: str = Field(default="completa", max_length=48)
    format: str = Field(default="4:5", pattern="^(4:5|1:1|9:16)$")
    styleName: str = Field(default="Collage de recortes", max_length=120)
    definition: dict[str, Any] = Field(default_factory=dict)


@router.get("/templates")
def list_templates(category: str | None = Query(default=None)) -> dict[str, Any]:
    with SessionLocal() as session:
        stmt = select(DesignTemplate).order_by(
            DesignTemplate.is_builtin.desc(), DesignTemplate.created_at.desc()
        )
        if category and category != "todas":
            stmt = stmt.where(DesignTemplate.category == category)
        rows = session.execute(stmt).scalars().all()
    return {
        "categories": list(TEMPLATE_CATEGORIES),
        "items": [serialize_template(r) for r in rows],
    }


@router.post("/templates")
def create_template(body: CreateTemplateRequest) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            row = DesignTemplate(
                name=body.name.strip(),
                description=body.description.strip(),
                category=body.category.strip() or "completa",
                format=body.format,
                style_name=body.styleName.strip() or "Collage de recortes",
                definition_json=json.dumps(body.definition, ensure_ascii=False),
                is_builtin=False,
            )
            session.add(row)
            session.commit()
            session.refresh(row)
            item = serialize_template(row)
    return {"item": item, "message": f"Plantilla «{item['name']}» guardada."}


@router.delete("/templates/{template_id}")
def delete_template(template_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            row = session.execute(
                select(DesignTemplate).where(DesignTemplate.id == template_id)
            ).scalar_one_or_none()
            if not row:
                raise HTTPException(status_code=404, detail="Plantilla no encontrada.")
            if row.is_builtin:
                raise HTTPException(
                    status_code=400,
                    detail="Las plantillas incluidas de fábrica no se pueden borrar.",
                )
            thumb_path = row.thumbnail_path
            session.delete(row)
            session.commit()

    if thumb_path:
        p = Path(thumb_path)
        tpl_dir = (get_settings().data_dir / "templates").resolve()
        if str(p.resolve()).startswith(str(tpl_dir)) and p.is_file():
            # Verificar que ninguna otra plantilla comparta la miniatura
            with SessionLocal() as session:
                shared = session.execute(
                    select(DesignTemplate.id).where(DesignTemplate.thumbnail_path == thumb_path)
                ).first()
            if not shared:
                p.unlink(missing_ok=True)
    return {"deleted": True, "id": template_id, "message": "Plantilla eliminada."}


@router.post("/styles/from-image")
async def create_style_from_image(
    file: UploadFile = File(...),
    name: str | None = Form(default=None),
    projectId: str | None = Form(default=None),
) -> dict[str, Any]:
    raw_name = Path(file.filename or "referencia.png").name
    ext = Path(raw_name).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        await file.close()
        raise HTTPException(
            status_code=400,
            detail="Usa una imagen PNG, JPG o WEBP como referencia.",
        )

    data = await file.read(MAX_REF_BYTES + 1)
    await file.close()
    if not data or len(data) > MAX_REF_BYTES:
        raise HTTPException(
            status_code=400,
            detail="La imagen de referencia debe pesar menos de 12 MB.",
        )

    tpl_dir = get_settings().data_dir / "templates"
    tpl_dir.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(data).hexdigest()
    saved_path = tpl_dir / f"ref_{sha[:16]}{ext}"
    if not saved_path.exists():
        saved_path.write_bytes(data)

    extracted = extract_style_from_image(saved_path, name_hint=name)
    definition = {
        "name": extracted["name"],
        "palette": extracted["palette"],
        "traits": extracted["traits"],
        "layout": extracted["layout"],
        "show_stickers": extracted["show_stickers"],
        "show_tape": extracted["show_tape"],
        "typography_hint": extracted["typography_hint"],
        "source": extracted["source"],
    }

    with db_write_lock:
        with SessionLocal() as session:
            tpl = DesignTemplate(
                name=extracted["name"],
                description=f"Estilo extraído desde imagen ({extracted['typography_hint']}).",
                category="estilo",
                format="4:5",
                style_name=extracted["styleName"],
                definition_json=json.dumps(definition, ensure_ascii=False),
                thumbnail_path=str(saved_path),
                is_builtin=False,
            )
            session.add(tpl)
            session.commit()
            session.refresh(tpl)
            serialized = serialize_template(tpl)

    # Si se indicó projectId, aplicar estilo y paleta al proyecto actual
    if projectId:
        rerender_queue: list[tuple[str, dict[str, Any]]] = []
        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(
                    select(Project).where(Project.id == projectId, Project.trashed_at.is_(None))
                ).scalar_one_or_none()
                if proj:
                    proj.style_name = extracted["styleName"]
                    proj.template_id = serialized["id"]
                    proj.style_json = json.dumps(definition, ensure_ascii=False)
                    proj.updated_at = utcnow()
                    slides = (
                        session.execute(select(Slide).where(Slide.project_id == projectId))
                        .scalars()
                        .all()
                    )
                    pal = extracted["palette"]
                    for idx, sl in enumerate(slides):
                        c = json.loads(sl.content_json or "{}")
                        c["bg_color"] = pal[idx % len(pal)]
                        c["accent_color"] = pal[(idx + 1) % len(pal)]
                        c["highlight_color"] = pal[0]
                        c["show_stickers"] = bool(extracted["show_stickers"])
                        c["show_tape"] = bool(extracted["show_tape"])
                        rerender_queue.append((sl.id, c))
                    session.commit()
        for sid, content in rerender_queue:
            await asyncio.to_thread(
                rerender_single_slide, sid, content, f"Estilo aplicado: {extracted['name']}"
            )

    return {
        "item": serialized,
        "style": definition,
        "warning": extracted["aiFallbackMessage"],
        "message": f"Estilo «{serialized['name']}» guardado desde la imagen.",
    }
