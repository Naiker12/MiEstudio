from __future__ import annotations

from functools import lru_cache
from pathlib import Path

PROMPTS_DIR = Path(__file__).resolve().parent


@lru_cache(maxsize=32)
def load_prompt(name: str) -> str:
    """Carga un prompt versionado desde apps/server/prompts/<name>."""
    target = (PROMPTS_DIR / name).resolve()
    if not target.is_relative_to(PROMPTS_DIR) or not target.is_file():
        raise FileNotFoundError(f"Prompt no encontrado: {name}")
    return target.read_text(encoding="utf-8").strip()
