from __future__ import annotations

import json
import re
from typing import Any

from domain.models import Slide


def _contrast_ratio(fg_hex: str, bg_hex: str) -> float | None:
    def _rel_luma(raw: str) -> float | None:
        h = raw.strip().lstrip("#")
        if len(h) != 6 or not re.match(r"^[0-9a-fA-F]{6}$", h):
            return None
        channels = []
        for i in (0, 2, 4):
            c = int(h[i : i + 2], 16) / 255.0
            channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    l1 = _rel_luma(fg_hex)
    l2 = _rel_luma(bg_hex)
    if l1 is None or l2 is None:
        return None
    lighter, darker = max(l1, l2), min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def _effective_text_color(data: dict[str, Any]) -> str:
    explicit = str(data.get("text_color") or "").strip()
    if re.match(r"^#[0-9a-fA-F]{6}$", explicit):
        return explicit
    bg = str(data.get("bg_color") or "#f2c1ea").strip().lstrip("#")
    if len(bg) == 6 and re.match(r"^[0-9a-fA-F]{6}$", bg):
        r, g, b = int(bg[0:2], 16), int(bg[2:4], 16), int(bg[4:6], 16)
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
        return "#2b2723" if lum > 0.54 else "#f7f2ea"
    return "#2b2723"


def _check_spanish_text(text: str) -> list[str]:
    issues: list[str] = []
    if "  " in text:
        issues.append("Tiene doble espacio")
    if re.search(r"!{2,}|\?{2,}", text):
        issues.append("Signos repetidos (!! o ??)")
    if "?" in text and "¿" not in text:
        issues.append("Falta signo de apertura «¿»")
    if "!" in text and "¡" not in text:
        issues.append("Falta signo de apertura «¡»")
    if any(len(w) > 28 for w in text.split()):
        issues.append("Contiene una palabra demasiado larga")
    if re.search(r"\.\s+[a-záéíóúñ]", text):
        issues.append("Minúscula después de punto")
    return issues


def analyze_carousel_warnings(
    slides: list[Slide], palette: list[str], fmt: str = "4:5"
) -> list[dict[str, Any]]:
    """Revisor ampliado antes de exportar: desbordamiento, contraste, calidad y ortografía básica."""
    warnings: list[dict[str, Any]] = []
    max_headline = 90 if fmt == "1:1" else (120 if fmt == "9:16" else 110)
    max_body = 210 if fmt == "1:1" else (300 if fmt == "9:16" else 260)
    seen_headlines: dict[str, int] = {}

    for s in sorted(slides, key=lambda x: x.position):
        data = json.loads(s.content_json or "{}")
        headline = str(data.get("headline") or "").strip()
        body = str(data.get("body") or "").strip()
        bg = str(data.get("bg_color") or "")
        fg = _effective_text_color(data)
        pos_num = s.position + 1

        if not headline:
            warnings.append(
                {
                    "slideId": s.id,
                    "position": s.position,
                    "code": "empty_headline",
                    "severity": "error",
                    "message": f"Diapositiva {pos_num}: falta el titular.",
                }
            )
        else:
            norm = headline.lower()
            if norm in seen_headlines:
                warnings.append(
                    {
                        "slideId": s.id,
                        "position": s.position,
                        "code": "duplicate_headline",
                        "severity": "warn",
                        "message": f"Diapositiva {pos_num}: repite el titular de la {seen_headlines[norm]}.",
                    }
                )
            else:
                seen_headlines[norm] = pos_num

        if len(headline) > max_headline:
            warnings.append(
                {
                    "slideId": s.id,
                    "position": s.position,
                    "code": "overflow_headline",
                    "severity": "warn",
                    "message": f"Diapositiva {pos_num}: titular largo ({len(headline)}/{max_headline} caracteres), puede salirse del margen.",
                }
            )
        if len(body) > max_body:
            warnings.append(
                {
                    "slideId": s.id,
                    "position": s.position,
                    "code": "overflow_body",
                    "severity": "warn",
                    "message": f"Diapositiva {pos_num}: texto largo ({len(body)}/{max_body} caracteres), considera resumirlo.",
                }
            )

        if not bg:
            warnings.append(
                {
                    "slideId": s.id,
                    "position": s.position,
                    "code": "missing_bg",
                    "severity": "warn",
                    "message": f"Diapositiva {pos_num}: no tiene color de fondo definido.",
                }
            )
        else:
            ratio = _contrast_ratio(fg, bg)
            if ratio is not None and ratio < 4.5:
                warnings.append(
                    {
                        "slideId": s.id,
                        "position": s.position,
                        "code": "low_contrast",
                        "severity": "error" if ratio < 3.0 else "warn",
                        "message": f"Diapositiva {pos_num}: poco contraste entre texto y fondo ({ratio}:1; ideal ≥ 4.5:1).",
                    }
                )

        q_score = data.get("media_quality_score")
        if q_score is not None:
            try:
                if float(q_score) < 35.0:
                    warnings.append(
                        {
                            "slideId": s.id,
                            "position": s.position,
                            "code": "low_quality_frame",
                            "severity": "warn",
                            "message": f"Diapositiva {pos_num}: el fotograma elegido parece borroso u oscuro (puntaje {float(q_score):.0f}/100).",
                        }
                    )
            except (TypeError, ValueError):
                pass

        for issue in dict.fromkeys(_check_spanish_text(f"{headline}. {body}" if body else headline)):
            warnings.append(
                {
                    "slideId": s.id,
                    "position": s.position,
                    "code": "spelling",
                    "severity": "warn",
                    "message": f"Diapositiva {pos_num}: {issue}.",
                }
            )

    if len(palette) < 2:
        warnings.append(
            {
                "slideId": None,
                "position": None,
                "code": "brand_palette",
                "severity": "warn",
                "message": "La paleta de marca tiene menos de 2 colores definidos.",
            }
        )
    return warnings


def run_carousel_checks(
    slides: list[Slide], palette: list[str], fmt: str = "4:5"
) -> list[dict[str, Any]]:
    """Revisión rápida de diseño + contraste + ortografía básica."""
    warnings = analyze_carousel_warnings(slides, palette, fmt=fmt)
    codes = {w["code"] for w in warnings}
    margins_ok = not ({"overflow_headline", "overflow_body", "empty_headline"} & codes)
    consistent_ok = not ({"missing_bg", "duplicate_headline"} & codes)
    palette_ok = len(palette) >= 2
    contrast_ok = "low_contrast" not in codes
    spelling_ok = "spelling" not in codes
    return [
        {"key": "margins", "label": "Texto dentro del margen", "ok": margins_ok},
        {"key": "contrast", "label": "Buen contraste de lectura", "ok": contrast_ok},
        {"key": "spelling", "label": "Redacción y signos limpios", "ok": spelling_ok},
        {"key": "consistency", "label": "Mismo diseño en todas", "ok": consistent_ok},
        {"key": "brand", "label": "Coincide con tu marca", "ok": palette_ok},
    ]
