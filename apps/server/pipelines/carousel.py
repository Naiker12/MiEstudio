from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from pydantic import BaseModel

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Asset, BrandKit, Job, Project, Slide, SlideVersion, utcnow
from pipelines.events import emit_event
from pipelines.renderer import render_html_to_png
from pipelines.search_index import hybrid_search
from providers.base import CarouselPlan
from providers.llm import call_structured_json
from templates.slide_template import render_slide_html


class SlidePatchSchema(BaseModel):
    headline: str | None = None
    body: str | None = None
    bg_color: str | None = None
    accent_color: str | None = None
    highlight_color: str | None = None
    text_color: str | None = None
    layout: str | None = None
    show_stickers: bool | None = None
    show_tape: bool | None = None

DEFAULT_BRAND_KITS = [
    {
        "id": "cafe-sol",
        "name": "Café Sol",
        "handle": "@cafesol",
        "icon_name": "sun",
        "primary_color": "#dfe600",
        "secondary_color": "#f2c1ea",
        "accent_color": "#ad99d5",
        "dark_color": "#2b2723",
        "font_heading": "Space Mono",
        "font_body": "Outfit",
        "tone": "cálido, cercano y creativo",
    },
    {
        "id": "taller-nube",
        "name": "Taller Nube",
        "handle": "@tallernube",
        "icon_name": "cloud",
        "primary_color": "#dfe600",
        "secondary_color": "#e793cc",
        "accent_color": "#9db4ee",
        "dark_color": "#2b2723",
        "font_heading": "Space Mono",
        "font_body": "Outfit",
        "tone": "práctico, claro y directo",
    },
]

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Collage de recortes": {
        "name": "Collage de recortes",
        "traits": ["Textura papel", "Recortes foto", "Stickers", "Bordes rasgados"],
        "palette": ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
    },
    "Editorial limpio": {
        "name": "Editorial limpio",
        "traits": ["Tipografía amplia", "Mucho aire", "Marco crema", "Alto contraste"],
        "palette": ["#f7f2ea", "#2b2723", "#dfe600", "#ad99d5", "#ebe6e6"],
    },
    "Bloques pop": {
        "name": "Bloques pop",
        "traits": ["Color intenso", "Tarjetas sólidas", "Lima y rosa", "Ritmo ágil"],
        "palette": ["#dfe600", "#e793cc", "#ad99d5", "#f7f2ea", "#2b2723"],
    },
}


def seed_default_brand_kits() -> None:
    with db_write_lock:
        with SessionLocal() as session:
            for kit in DEFAULT_BRAND_KITS:
                exists = session.execute(
                    select(BrandKit).where(BrandKit.id == kit["id"])
                ).scalar_one_or_none()
                if not exists:
                    session.add(BrandKit(**kit))
            session.commit()


def _clean_topic(idea: str) -> str:
    topic = re.sub(r"\s+", " ", idea).strip()
    return topic if topic else "Mi nuevo proyecto creativo"


def _plan_slides(
    idea: str,
    style_name: str,
    palette: list[str],
    brand_name: str,
    source_asset_id: str | None = None,
) -> tuple[list[dict[str, Any]], str]:
    topic = _clean_topic(idea)
    short_topic = topic[:52].rstrip(".,;:")
    bg_pink = palette[1] if len(palette) > 1 else "#f2c1ea"
    bg_lime = palette[0] if palette else "#dfe600"
    bg_lavender = palette[3] if len(palette) > 3 else "#ad99d5"
    bg_cream = "#f7f2ea"
    accent_pink = palette[2] if len(palette) > 2 else "#e793cc"

    # Seleccionar fotogramas reales de la biblioteca del usuario
    matched_assets: list[Asset] = []
    search_res = hybrid_search(query=topic, limit=8)
    matched_assets = [a for a in search_res["assets"] if a.thumb_path]
    if not matched_assets:
        with SessionLocal() as session:
            fallback_assets = (
                session.execute(
                    select(Asset)
                    .where(Asset.thumb_path.is_not(None))
                    .order_by(Asset.created_at.desc())
                    .limit(8)
                )
                .scalars()
                .all()
            )
            matched_assets = list(fallback_assets)

    # Priorizar clip seleccionado explícitamente en modo "Reutilizar contenido"
    if source_asset_id:
        pinned = next((a for a in matched_assets if a.id == source_asset_id), None)
        if pinned:
            matched_assets = [pinned] + [a for a in matched_assets if a.id != source_asset_id]

    def _pick_asset(idx: int) -> Asset | None:
        if not matched_assets:
            return None
        return matched_assets[idx % len(matched_assets)]

    ai_plan, _ai_src = call_structured_json(
        "text",
        system=(
            "Eres director creativo de carruseles para redes sociales en español. "
            "Crea un guion de exactamente 6 diapositivas: 1 'cover', 4 'content' y 1 'cta'. "
            "Titulares cortos y potentes, cuerpos claros (máx 2 frases) y visual_query breve para buscar clips."
        ),
        user=f"Idea: {topic}\nMarca: {brand_name}\nEstilo preferido: {style_name}",
        schema=CarouselPlan,
        timeout=18.0,
    )
    caption = (
        f"Así aplico «{short_topic}» en mi día a día con {brand_name}. "
        "Desliza para ver el paso a paso y guarda esta guía para cuando la necesites.\n\n"
        "#Contenido #Creadores #Productividad #MiEstudio"
    )
    if ai_plan and len(ai_plan.slides) >= 4:
        specs = []
        default_bgs = [bg_pink, bg_cream, bg_lavender, bg_cream, bg_lime, bg_pink]
        for idx, s in enumerate(ai_plan.slides[:8]):
            bg_c = default_bgs[idx % len(default_bgs)]
            specs.append(
                {
                    "role": s.role if s.role in ("cover", "content", "cta") else ("cover" if idx == 0 else "content"),
                    "label": s.headline[:28].strip() or f"Diapositiva {idx + 1}",
                    "headline": s.headline.strip(),
                    "body": s.body.strip(),
                    "visual_query": s.visual_query.strip() or topic,
                    "bg_color": bg_c,
                    "accent_color": bg_lavender if bg_c != bg_lavender else accent_pink,
                    "highlight_color": bg_lime if bg_c != bg_lime else "#f7f2ea",
                    "layout": s.layout if s.layout in ("centered", "collage") else ("centered" if idx == 0 else "collage"),
                }
            )
        if ai_plan.caption.strip():
            caption = ai_plan.caption.strip()
    else:
        specs = [
            {
                "role": "cover",
                "label": "Portada",
                "headline": short_topic.upper(),
                "body": f"Guía práctica en 6 pasos con {brand_name}.",
                "visual_query": topic,
                "bg_color": bg_pink,
                "accent_color": bg_lavender,
                "highlight_color": bg_lime,
                "layout": "centered",
            },
            {
                "role": "content",
                "label": "El punto de partida",
                "headline": "Empieza por lo que más tiempo te quita",
                "body": f"Antes de cambiar todo en «{short_topic}», identifica una tarea repetitiva y documéntala en 3 pasos.",
                "visual_query": f"{topic} escritorio",
                "bg_color": bg_cream,
                "accent_color": bg_pink,
                "highlight_color": bg_lime,
                "layout": "collage",
            },
            {
                "role": "content",
                "label": "Sistema simple",
                "headline": "Crea un flujo repetible",
                "body": "Guarda tus mejores clips, plantillas y mensajes en un solo lugar para no partir de cero cada semana.",
                "visual_query": f"{topic} rutina",
                "bg_color": bg_lavender,
                "accent_color": accent_pink,
                "highlight_color": bg_lime,
                "layout": "collage",
            },
            {
                "role": "content",
                "label": "Resultados reales",
                "headline": "Mide qué te funciona mejor",
                "body": "Revisa qué piezas generan más guardados y convierte esos mismos clips en nuevos carruseles.",
                "visual_query": f"{topic} resultados",
                "bg_color": bg_cream,
                "accent_color": bg_lavender,
                "highlight_color": bg_lime,
                "layout": "collage",
            },
            {
                "role": "content",
                "label": "Tu biblioteca viva",
                "headline": "Reutiliza tus mejores tomas",
                "body": "Un solo video bien grabado te da portada, fotogramas de apoyo y contexto real para toda la semana.",
                "visual_query": f"{topic} video",
                "bg_color": bg_lime,
                "accent_color": accent_pink,
                "highlight_color": "#f7f2ea",
                "layout": "collage",
            },
            {
                "role": "cta",
                "label": "Cierre",
                "headline": "Guarda este carrusel y pruébalo hoy",
                "body": f"Cuéntame en comentarios qué parte de «{short_topic}» quieres ver paso a paso.",
                "visual_query": topic,
                "bg_color": bg_pink,
                "accent_color": bg_lavender,
                "highlight_color": bg_lime,
                "layout": "centered",
            },
        ]

    slides_out: list[dict[str, Any]] = []
    for idx, spec in enumerate(specs):
        chosen = _pick_asset(idx)
        slides_out.append(
            {
                **spec,
                "style_name": style_name,
                "show_stickers": True,
                "show_tape": True,
                "media_asset_id": chosen.id if chosen else None,
                "media_thumb_path": chosen.thumb_path if chosen else None,
            }
        )

    return slides_out, caption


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


def run_carousel_checks(slides: list[Slide], palette: list[str]) -> list[dict[str, Any]]:
    """Revisión rápida de diseño (usada en Etapa 3 y Etapa 4)."""
    margins_ok = True
    consistent_ok = True
    palette_ok = len(palette) >= 2
    for s in slides:
        data = json.loads(s.content_json or "{}")
        headline = str(data.get("headline") or "")
        body = str(data.get("body") or "")
        if len(headline) > 110 or len(body) > 260:
            margins_ok = False
        if not data.get("bg_color"):
            consistent_ok = False
    return [
        {"key": "margins", "label": "Texto dentro del margen", "ok": margins_ok},
        {"key": "consistency", "label": "Mismo diseño en todas", "ok": consistent_ok},
        {"key": "brand", "label": "Coincide con tu marca", "ok": palette_ok},
    ]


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
        source_asset_id = project.source_asset_id

    preset = STYLE_PRESETS.get(style_name, STYLE_PRESETS["Collage de recortes"])
    palette = list(preset["palette"])
    traits = list(preset["traits"])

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
        planned_specs, caption = _plan_slides(
            idea=idea,
            style_name=preset["name"],
            palette=palette,
            brand_name=brand_name,
            source_asset_id=source_asset_id,
        )

        created_slides: list[tuple[str, int, str, dict[str, Any]]] = []
        with db_write_lock:
            with SessionLocal() as session:
                proj = session.execute(select(Project).where(Project.id == project_id)).scalar_one()
                proj.caption = caption
                for old in (
                    session.execute(select(Slide).where(Slide.project_id == project_id))
                    .scalars()
                    .all()
                ):
                    session.delete(old)
                session.flush()

                for idx, spec in enumerate(planned_specs):
                    slide = Slide(
                        project_id=project_id,
                        position=idx,
                        role=spec["role"],
                        label=spec["label"],
                        content_json=json.dumps(spec, ensure_ascii=False),
                        version_num=1,
                    )
                    session.add(slide)
                    session.flush()
                    created_slides.append((slide.id, idx, spec["label"], spec))

                job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
                job.total_items = len(created_slides)
                job.done_items = 0
                job.status = "running"
                session.commit()

        total = len(created_slides)
        for slide_id, idx, label, _spec in created_slides:
            emit_event(
                job_id,
                "carousel.slide.planned",
                {
                    "slideId": slide_id,
                    "position": idx,
                    "label": label,
                    "role": _spec["role"],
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
                job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
                if job:
                    job.status = "error"
                session.commit()
        emit_event(job_id, "carousel.error", {"error": message})
        emit_event(job_id, "job.done", {"status": "error", "error": message})


def apply_slide_instruction(content: dict[str, Any], instruction: str) -> dict[str, Any]:
    """Devuelve SOLO un parche JSON para la diapositiva. Nunca regenera imágenes."""
    patch = dict(content)

    # Primero intentar el proveedor de texto configurado (si existe y responde)
    safe_current = {
        k: v
        for k, v in content.items()
        if k in ("headline", "body", "bg_color", "accent_color", "highlight_color", "text_color", "layout", "show_stickers", "show_tape")
    }
    ai_patch, _ai_src = call_structured_json(
        "text",
        system=(
            "Aplica la instrucción del usuario a la diapositiva devolviendo SOLO los campos "
            "que cambien (null para los que no cambien). Usa colores hexadecimales #RRGGBB y "
            "layout 'centered' o 'collage'. No inventes rutas ni imágenes."
        ),
        user=f"Estado actual JSON: {json.dumps(safe_current, ensure_ascii=False)}\nInstrucción: {instruction}",
        schema=SlidePatchSchema,
        timeout=10.0,
    )
    if ai_patch is not None:
        changes = ai_patch.model_dump(exclude_none=True)
        for key, val in changes.items():
            if key in ("bg_color", "accent_color", "highlight_color", "text_color"):
                if isinstance(val, str) and re.match(r"^#[0-9a-fA-F]{6}$", val):
                    patch[key] = val.lower()
            elif key == "layout":
                if val in ("centered", "collage"):
                    patch[key] = val
            else:
                patch[key] = val
        if changes:
            return patch

    text_low = instruction.strip().lower()

    if "rosa" in text_low and ("suave" in text_low or "claro" in text_low or "pastel" in text_low):
        patch["bg_color"] = "#fae1f6"
        patch["text_color"] = "#2b2723"
    elif "rosa" in text_low and ("fuerte" in text_low or "intenso" in text_low):
        patch["bg_color"] = "#e793cc"
        patch["text_color"] = "#2b2723"
    elif "rosa" in text_low:
        patch["bg_color"] = "#f2c1ea"
        patch["text_color"] = "#2b2723"
    elif "lima" in text_low:
        patch["bg_color"] = "#eef0a8" if "suave" in text_low else "#dfe600"
        patch["text_color"] = "#2b2723"
    elif "lavanda" in text_low or "morado" in text_low or "lila" in text_low:
        patch["bg_color"] = "#d8cef0" if "suave" in text_low else "#ad99d5"
        patch["text_color"] = "#2b2723"
    elif "crema" in text_low or "blanco" in text_low or "beige" in text_low:
        patch["bg_color"] = "#f7f2ea"
        patch["text_color"] = "#2b2723"
    elif "oscuro" in text_low and "fondo" in text_low:
        patch["bg_color"] = "#2b2723"
        patch["text_color"] = "#f7f2ea"

    if "texto oscuro" in text_low or "letra oscura" in text_low:
        patch["text_color"] = "#2b2723"
    elif "texto claro" in text_low or "texto blanco" in text_low:
        patch["text_color"] = "#f7f2ea"

    if "centrado" in text_low or "centra" in text_low:
        patch["layout"] = "centered"
    elif "izquierda" in text_low:
        patch["layout"] = "collage"

    if "sin sticker" in text_low or "quita sticker" in text_low or "sin pegatina" in text_low:
        patch["show_stickers"] = False
    elif "con sticker" in text_low or "añade sticker" in text_low or "pon sticker" in text_low:
        patch["show_stickers"] = True

    if "sin cinta" in text_low:
        patch["show_tape"] = False
    elif "con cinta" in text_low:
        patch["show_tape"] = True

    title_match = re.search(r"(?:t[ií]tulo|titular)\s*(?:a|:)\s*(.+)$", instruction, flags=re.IGNORECASE)
    if title_match:
        patch["headline"] = title_match.group(1).strip().strip('"“”')

    return patch


def rerender_single_slide(
    slide_id: str,
    new_content: dict[str, Any],
    instruction: str,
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
