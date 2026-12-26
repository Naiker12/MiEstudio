from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import DesignTemplate

TEMPLATE_CATEGORIES: tuple[dict[str, str], ...] = (
    {"key": "todas", "label": "Todas"},
    {"key": "portada", "label": "Portada"},
    {"key": "lista", "label": "Lista"},
    {"key": "antes_despues", "label": "Antes y después"},
    {"key": "pasos", "label": "Paso a paso"},
    {"key": "cita", "label": "Cita"},
    {"key": "comparacion", "label": "Comparación"},
    {"key": "cta", "label": "Llamada a la acción"},
    {"key": "completa", "label": "Historia 9:16"},
    {"key": "estilo", "label": "Estilos guardados"},
)

BUILTIN_TEMPLATES: tuple[dict[str, Any], ...] = (
    {
        "id": "tpl-portada-collage",
        "name": "Portada Collage",
        "description": "Titular grande con stickers, cinta adhesiva y foto principal.",
        "category": "portada",
        "format": "4:5",
        "style_name": "Collage de recortes",
        "definition": {
            "palette": ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
            "traits": ["Textura papel", "Recortes foto", "Stickers", "Bordes rasgados"],
            "slide_count": 6,
            "slide_types": ["standard", "standard", "standard", "standard"],
            "layout": "centered",
            "show_stickers": True,
            "show_tape": True,
        },
    },
    {
        "id": "tpl-lista-checklist",
        "name": "Lista / Checklist",
        "description": "Carrusel claro con tarjetas de verificación fáciles de guardar.",
        "category": "lista",
        "format": "4:5",
        "style_name": "Editorial limpio",
        "definition": {
            "palette": ["#dfe600", "#f7f2ea", "#ad99d5", "#ebe6e6", "#2b2723"],
            "traits": ["Tipografía amplia", "Listas claras", "Marco crema", "Alto contraste"],
            "slide_count": 6,
            "slide_types": ["checklist", "checklist", "standard", "checklist"],
            "layout": "collage",
            "show_stickers": False,
            "show_tape": False,
        },
    },
    {
        "id": "tpl-antes-despues",
        "name": "Antes y después",
        "description": "Contrasta el punto de partida contra el resultado final en tarjetas.",
        "category": "antes_despues",
        "format": "4:5",
        "style_name": "Bloques pop",
        "definition": {
            "palette": ["#dfe600", "#e793cc", "#ad99d5", "#f7f2ea", "#2b2723"],
            "traits": ["Color intenso", "Doble tarjeta", "Alto contraste", "Ritmo ágil"],
            "slide_count": 5,
            "slide_types": ["before_after", "before_after", "standard"],
            "layout": "collage",
            "show_stickers": True,
            "show_tape": False,
        },
    },
    {
        "id": "tpl-paso-a-paso",
        "name": "Paso a paso",
        "description": "Secuencia práctica en 6 diapositivas con ritmo editorial limpio.",
        "category": "pasos",
        "format": "4:5",
        "style_name": "Editorial limpio",
        "definition": {
            "palette": ["#dfe600", "#f7f2ea", "#ad99d5", "#f2c1ea", "#2b2723"],
            "traits": ["Mucho aire", "Numeración clara", "Marco crema", "Fácil lectura"],
            "slide_count": 6,
            "slide_types": ["standard", "standard", "standard", "checklist"],
            "layout": "collage",
            "show_stickers": False,
            "show_tape": False,
        },
    },
    {
        "id": "tpl-testimonio-cita",
        "name": "Testimonio / Cita",
        "description": "Destaca frases clave y testimonios con protagonismo tipográfico.",
        "category": "cita",
        "format": "4:5",
        "style_name": "Editorial limpio",
        "definition": {
            "palette": ["#f7f2ea", "#f2c1ea", "#ad99d5", "#dfe600", "#2b2723"],
            "traits": ["Cita destacada", "Tipografía amplia", "Fondo suave", "Limpio"],
            "slide_count": 5,
            "slide_types": ["quote", "standard", "quote"],
            "layout": "centered",
            "show_stickers": False,
            "show_tape": False,
        },
    },
    {
        "id": "tpl-comparacion",
        "name": "Comparación",
        "description": "Dos columnas claras para enfrentar enfoques o herramientas.",
        "category": "comparacion",
        "format": "4:5",
        "style_name": "Bloques pop",
        "definition": {
            "palette": ["#dfe600", "#ad99d5", "#e793cc", "#f7f2ea", "#2b2723"],
            "traits": ["Opción A vs B", "Tarjetas sólidas", "Lima y lavanda", "Directo"],
            "slide_count": 5,
            "slide_types": ["comparison", "comparison", "checklist"],
            "layout": "collage",
            "show_stickers": True,
            "show_tape": False,
        },
    },
    {
        "id": "tpl-llamada-accion",
        "name": "Llamada a la acción",
        "description": "Enfocado en guardar, comentar y compartir tu guía.",
        "category": "cta",
        "format": "4:5",
        "style_name": "Collage de recortes",
        "definition": {
            "palette": ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
            "traits": ["Cierre fuerte", "Stickers", "Color lima", "Conversación"],
            "slide_count": 4,
            "slide_types": ["standard", "checklist"],
            "layout": "centered",
            "show_stickers": True,
            "show_tape": True,
        },
    },
    {
        "id": "tpl-story-vertical",
        "name": "Historia / Reel 9:16",
        "description": "Formato vertical completo listo para historias, TikTok y Reels.",
        "category": "completa",
        "format": "9:16",
        "style_name": "Bloques pop",
        "definition": {
            "palette": ["#dfe600", "#e793cc", "#ad99d5", "#f7f2ea", "#2b2723"],
            "traits": ["Vertical 9:16", "Impacto visual", "Color intenso", "Lectura rápida"],
            "slide_count": 5,
            "slide_types": ["standard", "checklist", "standard"],
            "layout": "centered",
            "show_stickers": True,
            "show_tape": True,
        },
    },
)


def seed_default_templates() -> None:
    with db_write_lock:
        with SessionLocal() as session:
            for item in BUILTIN_TEMPLATES:
                exists = session.execute(
                    select(DesignTemplate).where(DesignTemplate.id == item["id"])
                ).scalar_one_or_none()
                if not exists:
                    session.add(
                        DesignTemplate(
                            id=item["id"],
                            name=item["name"],
                            description=item["description"],
                            category=item["category"],
                            format=item["format"],
                            style_name=item["style_name"],
                            definition_json=json.dumps(item["definition"], ensure_ascii=False),
                            is_builtin=True,
                        )
                    )
            session.commit()


def serialize_template(row: DesignTemplate) -> dict[str, Any]:
    try:
        definition = json.loads(row.definition_json or "{}")
        if not isinstance(definition, dict):
            definition = {}
    except json.JSONDecodeError:
        definition = {}
    thumb_url = (
        f"/media/templates/{Path(row.thumbnail_path).name}"
        if row.thumbnail_path and Path(row.thumbnail_path).is_file()
        else None
    )
    return {
        "id": row.id,
        "name": row.name,
        "description": row.description,
        "category": row.category,
        "format": row.format,
        "styleName": row.style_name,
        "definition": definition,
        "thumbnailUrl": thumb_url,
        "isBuiltin": bool(row.is_builtin),
        "createdAt": row.created_at.isoformat() if row.created_at else None,
    }
