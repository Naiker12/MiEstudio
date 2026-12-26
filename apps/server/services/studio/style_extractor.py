from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from prompts.loader import load_prompt
from providers.llm import call_structured_json_with_meta

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


class ExtractedStyleSchema(BaseModel):
    name: str
    traits: list[str]
    palette: list[str]
    layout: str = "collage"
    base_preset: str = "Collage de recortes"
    show_stickers: bool = True
    show_tape: bool = True
    typography_hint: str = "Sans geométrica bold"


def _rgb_to_hex(rgb: tuple[int, int, int]) -> str:
    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"


def _luminance(hex_color: str) -> float:
    raw = hex_color.lstrip("#")
    r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255.0


def extract_dominant_palette(image_path: Path, count: int = 5) -> list[str]:
    """Extrae una paleta dominante de 5 colores con Pillow (100% local)."""
    from PIL import Image

    with Image.open(image_path) as img:
        small = img.convert("RGB")
        small.thumbnail((160, 160))
        quantized = small.quantize(colors=8, method=Image.Quantize.MEDIANCUT)
        palette_raw = quantized.getpalette() or []
        hist = quantized.getcolors() or []

    hist.sort(key=lambda pair: pair[0], reverse=True)
    picked: list[str] = []
    for _freq, idx in hist:
        base = idx * 3
        if base + 2 >= len(palette_raw):
            continue
        rgb = (palette_raw[base], palette_raw[base + 1], palette_raw[base + 2])
        hx = _rgb_to_hex(rgb)
        if hx not in picked:
            picked.append(hx)
        if len(picked) >= count:
            break

    defaults = ["#dfe600", "#f2c1ea", "#ad99d5", "#f7f2ea", "#2b2723"]
    for d in defaults:
        if len(picked) >= count:
            break
        if d not in picked:
            picked.append(d)
    return picked[:count]


def extract_style_from_image(
    image_path: Path,
    *,
    name_hint: str | None = None,
) -> dict[str, Any]:
    """Extrae nombre, rasgos y paleta desde una imagen de referencia.

    Intenta primero el proveedor de visión respetando `allow_cloud_for_video_frames`.
    Si no hay IA disponible o la privacidad la bloquea, extrae la paleta con Pillow.
    """
    local_palette = extract_dominant_palette(image_path, count=5)
    avg_lum = sum(_luminance(c) for c in local_palette[:2]) / max(1, min(2, len(local_palette)))

    system_prompt = load_prompt("style_from_image.v1.md")
    user_prompt = (
        f"Extrae el estilo visual de esta imagen de referencia."
        + (f" Sugerencia de nombre: {name_hint.strip()}." if name_hint and name_hint.strip() else "")
    )
    ai_style, ai_source, ai_error = call_structured_json_with_meta(
        "vision",
        system=system_prompt,
        user=user_prompt,
        schema=ExtractedStyleSchema,
        frames=[image_path],
        timeout=20.0,
    )

    if ai_style:
        valid_palette = [c.lower() for c in ai_style.palette if HEX_RE.match(c.strip())]
        while len(valid_palette) < 5:
            valid_palette.append(local_palette[len(valid_palette) % len(local_palette)])
        valid_preset = ai_style.base_preset if ai_style.base_preset in (
            "Collage de recortes",
            "Editorial limpio",
            "Bloques pop",
        ) else "Collage de recortes"
        return {
            "name": (name_hint.strip() if name_hint and name_hint.strip() else ai_style.name.strip())[:64]
            or "Estilo de referencia",
            "styleName": valid_preset,
            "palette": valid_palette[:5],
            "traits": [t.strip()[:28] for t in ai_style.traits if t.strip()][:5]
            or ["Inspirado en referencia"],
            "layout": "centered" if ai_style.layout == "centered" else "collage",
            "show_stickers": bool(ai_style.show_stickers),
            "show_tape": bool(ai_style.show_tape),
            "typography_hint": ai_style.typography_hint.strip()[:60] or "Sans geométrica",
            "source": ai_source or "vision",
            "aiFallbackMessage": None,
        }

    # Respaldo local determinista (sin enviar fotogramas a la nube)
    tone_trait = "Fondo luminoso" if avg_lum > 0.58 else "Fondo profundo"
    clean_name = (
        name_hint.strip()[:64]
        if name_hint and name_hint.strip()
        else "Estilo de referencia"
    )
    fallback_msg = (
        f"No se pudo usar la visión IA ({ai_error}). Se extrajo la paleta real de la imagen en tu equipo."
        if ai_error
        else "Paleta extraída en tu equipo (sin proveedor de visión configurado)."
    )
    return {
        "name": clean_name,
        "styleName": "Editorial limpio" if avg_lum > 0.65 else "Bloques pop",
        "palette": local_palette,
        "traits": [tone_trait, "Paleta real", "Referencia visual", "Editable"],
        "layout": "centered",
        "show_stickers": False,
        "show_tape": False,
        "typography_hint": "Sans geométrica limpia",
        "source": "local_pillow",
        "aiFallbackMessage": fallback_msg,
    }
