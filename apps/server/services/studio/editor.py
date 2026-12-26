from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel

from prompts.loader import load_prompt
from providers.llm import call_structured_json_with_meta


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


def apply_slide_instruction_with_meta(
    content: dict[str, Any], instruction: str
) -> tuple[dict[str, Any], str | None]:
    """Devuelve SOLO un parche JSON y aviso opcional si la IA falló. Nunca regenera imágenes."""
    patch = dict(content)

    safe_current = {
        k: v
        for k, v in content.items()
        if k in (
            "headline",
            "body",
            "bg_color",
            "accent_color",
            "highlight_color",
            "text_color",
            "layout",
            "show_stickers",
            "show_tape",
        )
    }
    ai_patch, _ai_src, ai_error = call_structured_json_with_meta(
        "text",
        system=load_prompt("edit_slide.v1.md"),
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
            return patch, None

    warning = (
        f"No se pudo usar la IA ({ai_error.rstrip('.')}). Se aplicó un ajuste básico."
        if ai_error
        else None
    )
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

    title_match = re.search(
        r"(?:t[ií]tulo|titular)\s*(?:a|:)\s*(.+)$", instruction, flags=re.IGNORECASE
    )
    if title_match:
        patch["headline"] = title_match.group(1).strip().strip('"“”')

    return patch, warning


def apply_slide_instruction(content: dict[str, Any], instruction: str) -> dict[str, Any]:
    """Devuelve SOLO un parche JSON para la diapositiva. Nunca regenera imágenes."""
    patch, _warning = apply_slide_instruction_with_meta(content, instruction)
    return patch
