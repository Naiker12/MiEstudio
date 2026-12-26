"""Orquestación de generación y render de carruseles.

Las reglas de negocio viven en apps/server/services/studio/:
- styles.py   (marcas y presets de estilo)
- selector.py (selección de clips activos)
- planner.py  (guion y variantes de portada)
- checks.py   (revisión de márgenes, contraste y redacción)
- editor.py   (parches JSON por instrucción)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Attachment, Job, Project, Scene, Slide, SlideAsset, SlideVersion, utcnow
from pipelines.events import emit_event
from pipelines.renderer import render_html_to_png
from services.studio.checks import analyze_carousel_warnings, run_carousel_checks
from services.studio.editor import (
    SlidePatchSchema,
    apply_slide_instruction,
    apply_slide_instruction_with_meta,
)
from services.studio.planner import plan_slides as _plan_slides
from services.studio.styles import (
    DEFAULT_BRAND_KITS,
    STYLE_PRESETS,
    seed_default_brand_kits,
)
from templates.slide_template import render_slide_html


def _render_slide_png(
    slide_id: str,
    version_num: int,
    content: dict[str, Any],
    *,
    fmt: str,
    position: int,
    total: int,
    style_name: str,
    brand_name: str,
    brand_handle: str,
) -> Path:
    settings = get_settings()
    renders_dir = settings.data_dir / "renders"
    renders_dir.mkdir(parents=True, exist_ok=True)
    out_path = renders_dir / f"{slide_id}_v{version_num}.png"

    media_path: Path | None = None
    raw_media = content.get("media_thumb_path")
    if raw_media:
        candidate = Path(str(raw_media))
        if candidate.is_file():
            media_path = candidate

    html_doc, width, height = render_slide_html(
        content,
        fmt=fmt,
        position=position,
        total=total,
        style_name=style_name,
        brand_name=brand_name,
        brand_handle=brand_handle,
        media_file=media_path,
    )
    render_html_to_png(html_doc, width, height, out_path)
    return out_path


def generate_project_carousel(project_id: str) -> None:
    """Pipeline completo Sección 7.3: idea → estilo → guion → fotogramas → HTML → PNG."""
    with SessionLocal() as session:
        project = session.execute(
            select(Project)
            .where(Project.id == project_id)
            .options(selectinload(Project.brand_kit))
        ).scalar_one_or_none()
        if not project or not project.job_id:
            return
        job_id = project.job_id
        idea = project.idea
        fmt = project.format
        style_name = project.style_name or "Collage de recortes"
        brand_name = project.brand_kit.name if project.brand_kit else "MiEstudio"
        brand_handle = project.brand_kit.handle if project.brand_kit else "@miestudio"
        brand_tone = project.brand_kit.tone if project.brand_kit else ""
        forbidden_phrases = (project.brand_kit.forbidden_phrases or "") if project.brand_kit else ""
        source_asset_id = project.source_asset_id
        source_id = project.source_id
        brand_kit_id = project.brand_kit_id
        try:
            initial_meta = json.loads(project.style_json or "{}")
        except json.JSONDecodeError:
            initial_meta = {}
        requested_slide_count = max(3, min(10, int(initial_meta.get("requestedSlideCount") or 6)))

    base_preset = dict(STYLE_PRESETS.get(style_name, STYLE_PRESETS["Collage de recortes"]))
    palette = (
        list(initial_meta["palette"])
        if isinstance(initial_meta.get("palette"), list) and len(initial_meta["palette"]) >= 2
        else list(base_preset["palette"])
    )
    traits = (
        list(initial_meta["traits"])
        if isinstance(initial_meta.get("traits"), list) and initial_meta["traits"]
        else list(base_preset["traits"])
    )
    preset = {
        **initial_meta,
        "name": str(initial_meta.get("name") or base_preset["name"]),
        "palette": palette,
        "traits": traits,
        "requestedSlideCount": requested_slide_count,
    }
    template_slide_types = (
        list(initial_meta["slide_types"])
        if isinstance(initial_meta.get("slide_types"), list)
        else []
    )
    template_show_stickers = initial_meta.get("show_stickers")
    template_show_tape = initial_meta.get("show_tape")

    try:
        # 1) Estilo
        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(select(Project).where(Project.id == project_id)).scalar_one()
                proj.status = "generating"
                proj.style_name = preset["name"]
                proj.style_json = json.dumps(preset, ensure_ascii=False)
                proj.updated_at = utcnow()
                session.commit()

        emit_event(
            job_id,
            "carousel.style",
            {"name": preset["name"], "traits": traits, "palette": palette},
        )

        # 2) Guion + selección de fotogramas reales
        planned_specs, caption, fallback_reason = _plan_slides(
            idea=idea,
            style_name=preset["name"],
            palette=palette,
            brand_name=brand_name,
            source_asset_id=source_asset_id,
            source_id=source_id,
            brand_kit_id=brand_kit_id,
            brand_tone=brand_tone,
            forbidden_phrases=forbidden_phrases,
            slide_count=requested_slide_count,
        )

        # Aplicar preferencias de la plantilla / estilo personalizado
        content_idx = 0
        for spec in planned_specs:
            if isinstance(template_show_stickers, bool):
                spec["show_stickers"] = template_show_stickers
            if isinstance(template_show_tape, bool):
                spec["show_tape"] = template_show_tape
            if spec.get("role") == "content" and template_slide_types:
                preferred = str(template_slide_types[content_idx % len(template_slide_types)] or "").strip()
                if preferred in ("standard", "checklist", "quote", "comparison", "before_after"):
                    spec["slide_type"] = preferred
                content_idx += 1

        # Si el usuario subió fotos adjuntas para esta idea, repartirlas entre las diapositivas
        with SessionLocal() as session:
            project_attachments = (
                session.execute(
                    select(Attachment)
                    .where(Attachment.project_id == project_id)
                    .order_by(Attachment.created_at.asc())
                )
                .scalars()
                .all()
            )
        valid_attachments = [a for a in project_attachments if a.path and Path(a.path).is_file()]
        if valid_attachments:
            for idx, spec in enumerate(planned_specs):
                att = valid_attachments[idx % len(valid_attachments)]
                spec["media_thumb_path"] = att.path
                spec["media_asset_id"] = None
                spec["media_scene_id"] = None
                spec["media_quality_score"] = None
                spec["attachment_id"] = att.id

        fallback_message: str | None = None
        if fallback_reason:
            fallback_message = (
                f"No se pudo usar la IA ({fallback_reason.rstrip('.')}). Este guion es de ejemplo."
            )
            emit_event(
                job_id,
                "ai.fallback",
                {
                    "capability": "text",
                    "reason": fallback_reason,
                    "message": fallback_message,
                },
            )

        created_slides: list[tuple[str, int, str, dict[str, Any]]] = []
        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(select(Project).where(Project.id == project_id)).scalar_one()
                proj.caption = caption
                if fallback_message:
                    meta = dict(preset)
                    meta["aiFallbackMessage"] = fallback_message
                    proj.style_json = json.dumps(meta, ensure_ascii=False)
                for old in (
                    session.execute(select(Slide).where(Slide.project_id == project_id))
                    .scalars()
                    .all()
                ):
                    session.delete(old)
                session.flush()

                for idx, spec in enumerate(planned_specs):
                    variants = spec.pop("cover_variants", []) if isinstance(spec, dict) else []
                    slide = Slide(
                        project_id=project_id,
                        position=idx,
                        role=spec["role"],
                        label=spec["label"],
                        content_json=json.dumps(spec, ensure_ascii=False),
                        variants_json=json.dumps(variants, ensure_ascii=False),
                        version_num=1,
                    )
                    session.add(slide)
                    session.flush()
                    media_aid = spec.get("media_asset_id")
                    if media_aid:
                        start_s = 0.0
                        sc_id = spec.get("media_scene_id")
                        if sc_id is not None:
                            sc_row = session.execute(
                                select(Scene.start_s).where(Scene.id == int(sc_id))
                            ).scalar_one_or_none()
                            if sc_row is not None:
                                start_s = float(sc_row)
                        session.add(
                            SlideAsset(
                                slide_id=slide.id,
                                asset_id=str(media_aid),
                                start_s=start_s,
                            )
                        )
                    created_slides.append((slide.id, idx, spec["label"], spec))

                job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
                job.total_items = len(created_slides)
                job.done_items = 0
                job.status = "running"
                session.commit()

        total = len(created_slides)
        for slide_id, idx, label, spec in created_slides:
            emit_event(
                job_id,
                "carousel.slide.planned",
                {
                    "slideId": slide_id,
                    "position": idx,
                    "label": label,
                    "role": spec["role"],
                    "total": total,
                },
            )

        # 3) Componer HTML y renderizar cada PNG
        for slide_id, idx, label, spec in created_slides:
            emit_event(
                job_id,
                "carousel.slide.progress",
                {
                    "slideId": slide_id,
                    "position": idx,
                    "label": label,
                    "value": round((idx + 0.35) / total, 3),
                },
            )
            out_path = _render_slide_png(
                slide_id,
                1,
                spec,
                fmt=fmt,
                position=idx,
                total=total,
                style_name=preset["name"],
                brand_name=brand_name,
                brand_handle=brand_handle,
            )
            url = f"/media/renders/{out_path.name}"

            with db_write_lock:
                with SessionLocal() as session:
                    slide = session.execute(select(Slide).where(Slide.id == slide_id)).scalar_one()
                    slide.render_path = str(out_path)
                    slide.updated_at = utcnow()
                    session.add(
                        SlideVersion(
                            slide_id=slide_id,
                            version_num=1,
                            content_json=json.dumps(spec, ensure_ascii=False),
                            instruction="Versión inicial",
                            render_path=str(out_path),
                        )
                    )
                    job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
                    job.done_items = idx + 1
                    job.progress = round((idx + 1) / total, 4)
                    session.commit()

            emit_event(
                job_id,
                "carousel.slide.ready",
                {
                    "slideId": slide_id,
                    "position": idx,
                    "label": label,
                    "url": url,
                    "done": idx + 1,
                    "total": total,
                    "overallProgress": round((idx + 1) / total, 4),
                },
            )

        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(select(Project).where(Project.id == project_id)).scalar_one()
                proj.status = "ready"
                proj.updated_at = utcnow()
                job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
                job.status = "done"
                job.progress = 1.0
                session.commit()

        emit_event(job_id, "job.done", {"status": "done", "total": total, "done": total})

    except Exception as exc:  # noqa: BLE001
        message = str(exc)[:300]
        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(select(Project).where(Project.id == project_id)).scalar_one_or_none()
                if proj:
                    proj.status = "error"
                    try:
                        meta = json.loads(proj.style_json or "{}")
                    except json.JSONDecodeError:
                        meta = {}
                    meta["errorMessage"] = message
                    proj.style_json = json.dumps(meta, ensure_ascii=False)
                job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
                if job:
                    job.status = "error"
                session.commit()
        emit_event(job_id, "carousel.error", {"error": message})
        emit_event(job_id, "job.done", {"status": "error", "error": message})


def rerender_single_slide(
    slide_id: str,
    new_content: dict[str, Any],
    instruction: str,
    *,
    new_label: str | None = None,
) -> tuple[Slide, str]:
    with SessionLocal() as session:
        slide = session.execute(
            select(Slide)
            .where(Slide.id == slide_id)
            .options(
                selectinload(Slide.project).selectinload(Project.brand_kit),
                selectinload(Slide.project).selectinload(Project.slides),
            )
        ).scalar_one()
        project = slide.project
        next_version = slide.version_num + 1
        total = len(project.slides)
        position = slide.position
        fmt = project.format
        style_name = project.style_name
        brand_name = project.brand_kit.name if project.brand_kit else "MiEstudio"
        brand_handle = project.brand_kit.handle if project.brand_kit else "@miestudio"

    out_path = _render_slide_png(
        slide_id,
        next_version,
        new_content,
        fmt=fmt,
        position=position,
        total=total,
        style_name=style_name,
        brand_name=brand_name,
        brand_handle=brand_handle,
    )

    with db_write_lock:
        with SessionLocal() as session:
            s = session.execute(select(Slide).where(Slide.id == slide_id)).scalar_one()
            s.content_json = json.dumps(new_content, ensure_ascii=False)
            if new_label is not None:
                s.label = new_label
            s.render_path = str(out_path)
            s.version_num = next_version
            s.updated_at = utcnow()
            session.add(
                SlideVersion(
                    slide_id=slide_id,
                    version_num=next_version,
                    content_json=json.dumps(new_content, ensure_ascii=False),
                    instruction=instruction,
                    render_path=str(out_path),
                )
            )
            session.commit()
            session.refresh(s)
            return s, f"/media/renders/{out_path.name}"


__all__ = [
    "DEFAULT_BRAND_KITS",
    "STYLE_PRESETS",
    "SlidePatchSchema",
    "_plan_slides",
    "_render_slide_png",
    "analyze_carousel_warnings",
    "apply_slide_instruction",
    "apply_slide_instruction_with_meta",
    "generate_project_carousel",
    "render_html_to_png",
    "rerender_single_slide",
    "run_carousel_checks",
    "seed_default_brand_kits",
]
