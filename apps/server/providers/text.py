from __future__ import annotations

import json
import os
import re
import unicodedata
import urllib.request

from config import load_providers_config

SPANISH_STOPWORDS = {
    "a", "al", "algo", "algunas", "algunos", "ante", "antes", "como", "con",
    "contra", "cual", "cuando", "de", "del", "desde", "donde", "durante", "e",
    "el", "ella", "ellas", "ellos", "en", "entre", "era", "es", "esa", "esas",
    "ese", "eso", "esos", "esta", "estaba", "estas", "este", "esto", "estos",
    "fue", "ha", "hace", "hacer", "hacia", "hasta", "hay", "la", "las", "le",
    "les", "lo", "los", "mas", "más", "me", "mi", "mis", "mucho", "muy", "ni",
    "no", "nos", "o", "os", "otra", "otro", "para", "pero", "por", "porque",
    "que", "qué", "quien", "se", "sea", "sin", "sobre", "solo", "su", "sus",
    "te", "ti", "tiene", "todo", "todos", "tu", "tus", "un", "una", "unas",
    "uno", "unos", "video", "videos", "clip", "clips", "toma", "tomas", "escena",
    "escenas", "busco", "buscar", "quiero", "ver", "mostrar", "dame",
}


def strip_accents(value: str) -> str:
    return "".join(
        ch for ch in unicodedata.normalize("NFD", value) if unicodedata.category(ch) != "Mn"
    )


def _deterministic_chips(query: str, max_chips: int = 5) -> list[str]:
    tokens = re.findall(r"[a-zA-ZáéíóúÁÉÍÓÚñÑüÜ0-9:]+", query)
    chips: list[str] = []
    seen: set[str] = set()
    for token in tokens:
        norm = strip_accents(token).lower()
        if len(norm) < 2 or norm in SPANISH_STOPWORDS or norm in seen:
            continue
        seen.add(norm)
        label = token[:1].upper() + token[1:]
        chips.append(label)
        if len(chips) >= max_chips:
            break
    return chips


from pydantic import BaseModel

from providers.llm import call_structured_json


class _ChipsResult(BaseModel):
    chips: list[str]


def extract_search_chips(query: str, max_chips: int = 5) -> list[str]:
    """Extrae fichas visibles en español. Usa el proveedor de texto configurado si responde; si no, fallback rápido."""
    cleaned = query.strip()
    if not cleaned:
        return []

    parsed, _source = call_structured_json(
        "text",
        system=(
            "Extrae hasta 5 filtros cortos (1-2 palabras cada uno) en español "
            "a partir de esta búsqueda de clips de video."
        ),
        user=cleaned,
        schema=_ChipsResult,
        timeout=3.0,
    )
    if parsed and parsed.chips:
        chips = [str(c).strip() for c in parsed.chips if str(c).strip()][:max_chips]
        if chips:
            return chips

    return _deterministic_chips(cleaned, max_chips=max_chips)
