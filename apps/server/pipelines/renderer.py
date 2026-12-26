from __future__ import annotations

import os
import threading
from pathlib import Path

from PIL import Image, ImageDraw

_render_lock = threading.Lock()


def _find_cached_chromium() -> str | None:
    local_app_data = os.getenv("LOCALAPPDATA")
    if not local_app_data:
        return None
    cache_root = Path(local_app_data) / "ms-playwright"
    if not cache_root.exists():
        return None
    candidates = sorted(
        cache_root.glob("chromium-*/chrome-win*/chrome.exe"),
        reverse=True,
    )
    return str(candidates[0]) if candidates else None


def render_html_to_png(html_doc: str, width: int, height: int, output_path: Path) -> str:
    """Convierte HTML a PNG usando Playwright Chromium. Devuelve el motor usado."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with _render_lock:
        try:
            from playwright.sync_api import sync_playwright

            with sync_playwright() as p:
                launch_kwargs: dict = {"headless": True}
                executable = _find_cached_chromium()
                try:
                    browser = p.chromium.launch(**launch_kwargs)
                except Exception:
                    if not executable:
                        raise
                    browser = p.chromium.launch(headless=True, executable_path=executable)
                try:
                    page = browser.new_page(viewport={"width": width, "height": height})
                    page.set_content(html_doc, wait_until="load")
                    page.screenshot(path=str(output_path), full_page=False)
                finally:
                    browser.close()
            return "playwright"
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError(
                f"Playwright no pudo renderizar el PNG ({exc}). "
                "Ejecuta: uv run playwright install chromium"
            ) from exc


def render_fallback_notice_png(output_path: Path, width: int, height: int, title: str) -> None:
    """Solo se usa si se solicita explícitamente un placeholder de depuración."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (width, height), "#f2c1ea")
    draw = ImageDraw.Draw(img)
    draw.text((64, 64), title[:80], fill="#2b2723")
    img.save(output_path)
