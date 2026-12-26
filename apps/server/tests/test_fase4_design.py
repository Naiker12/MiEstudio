from __future__ import annotations

import base64
import io
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Project, Slide
from main import app
from providers import image as image_provider
from services.studio.templates_seed import seed_default_templates


def _make_png_bytes(color: tuple[int, int, int] = (223, 230, 0), size: tuple[int, int] = (64, 64)) -> bytes:
    img = Image.new("RGB", size, color=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _create_ready_project_with_slide(fmt: str = "4:5") -> tuple[str, str]:
    with db_write_lock:
        with SessionLocal() as session:
            project = Project(
                title="Prueba Fase 4",
                idea="cómo organizar tus ideas",
                format=fmt,
                style_name="Collage de recortes",
                style_json=json.dumps(
                    {
                        "name": "Collage de recortes",
                        "traits": ["Stickers"],
                        "palette": ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
                    },
                    ensure_ascii=False,
                ),
                status="ready",
            )
            session.add(project)
            session.flush()
            slide = Slide(
                project_id=project.id,
                position=0,
                role="cover",
                label="Portada",
                content_json=json.dumps(
                    {
                        "role": "cover",
                        "headline": "Cómo organizar tus ideas",
                        "body": "Guía breve de ejemplo.",
                        "visual_query": "escritorio creativo",
                        "bg_color": "#f2c1ea",
                        "accent_color": "#ad99d5",
                        "highlight_color": "#dfe600",
                    },
                    ensure_ascii=False,
                ),
                version_num=1,
            )
            session.add(slide)
            session.commit()
            return project.id, slide.id


def test_image_adapters_comfyui_openai_gemini(monkeypatch: pytest.MonkeyPatch) -> None:
    sample_png = _make_png_bytes((242, 193, 234))
    b64_png = base64.b64encode(sample_png).decode("ascii")

    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-dummy")
    monkeypatch.setenv("GEMINI_API_KEY", "gm-test-gemini-dummy")

    def fake_http_json(url: str, *, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: float = 60.0) -> dict[str, Any]:
        if "images/generations" in url:
            assert payload and payload["size"] == "1024x1536"
            return {"data": [{"b64_json": b64_png}]}
        if ":predict" in url:
            assert payload and payload["parameters"]["aspectRatio"] == "9:16"
            return {"predictions": [{"bytesBase64Encoded": b64_png}]}
        if ":generateContent" in url:
            return {"candidates": [{"content": {"parts": [{"inlineData": {"data": b64_png}}]}}]}
        if url.endswith("/prompt"):
            return {"prompt_id": "abc-123"}
        if "/history/abc-123" in url:
            return {"abc-123": {"outputs": {"9": {"images": [{"filename": "out.png", "subfolder": "", "type": "output"}]}}}}
        raise AssertionError(f"Unexpected URL: {url}")

    def fake_http_bytes(url: str, *, headers: dict[str, str] | None = None, timeout: float = 40.0) -> bytes:
        assert "/view?" in url
        return sample_png

    monkeypatch.setattr(image_provider, "_http_json", fake_http_json)
    monkeypatch.setattr(image_provider, "_http_bytes", fake_http_bytes)

    assert len(image_provider.OpenAIImageAdapter().generate("un café", 1080, 1350, "gpt-image-1")) > 0
    assert len(image_provider.GeminiImageAdapter().generate("un café", 1080, 1920, "imagen-3.0-generate-002")) > 0
    assert len(image_provider.GeminiImageAdapter().generate("un café", 1080, 1080, "gemini-2.5-flash-image")) > 0
    assert len(image_provider.ComfyUIImageAdapter().generate("un café", 1080, 1350, "sdxl-base-1.0")) > 0

    _project_id, slide_id = _create_ready_project_with_slide("4:5")
    with TestClient(app) as client:
        caps = client.get("/studio/image-capabilities")
        assert caps.status_code == 200
        assert {p["id"] for p in caps.json()["providers"]} == {"comfyui", "openai", "gemini"}

        res = client.post(
            f"/slides/{slide_id}/generate-image",
            json={"prompt": "taza de café en mesa crema", "providerId": "openai"},
        )
        assert res.status_code == 200, res.text
        data = res.json()
        assert data["updated"] is True
        assert data["imageUrl"].startswith("/media/generated/")
        assert data["slide"]["mediaThumbUrl"] == data["imageUrl"]
        media_res = client.get(data["imageUrl"])
        assert media_res.status_code == 200


def test_image_generation_missing_provider_returns_friendly_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(
        image_provider,
        "image_candidates",
        lambda provider_override=None: [],
    )
    _project_id, slide_id = _create_ready_project_with_slide("4:5")
    with TestClient(app) as client:
        res = client.post(f"/slides/{slide_id}/generate-image", json={"prompt": "café"})
        assert res.status_code == 503
        assert "Ajustes" in res.json()["detail"]


def test_templates_gallery_crud_and_seed() -> None:
    seed_default_templates()
    with TestClient(app) as client:
        listing = client.get("/studio/templates")
        assert listing.status_code == 200
        items = listing.json()["items"]
        ids = {t["id"] for t in items}
        assert {"tpl-portada-collage", "tpl-lista-checklist", "tpl-antes-despues", "tpl-story-vertical"}.issubset(ids)

        # Rechaza borrar plantilla integrada
        bad_del = client.delete("/studio/templates/tpl-portada-collage")
        assert bad_del.status_code == 400

        # Crea y borra plantilla propia
        created = client.post(
            "/studio/templates",
            json={
                "name": "Mi plantilla demo",
                "description": "Prueba personalizada",
                "category": "lista",
                "format": "9:16",
                "styleName": "Bloques pop",
                "definition": {"palette": ["#dfe600", "#f2c1ea", "#2b2723"], "slide_count": 5},
            },
        )
        assert created.status_code == 200, created.text
        tpl_id = created.json()["item"]["id"]

        filtered = client.get("/studio/templates?category=lista")
        assert any(t["id"] == tpl_id for t in filtered.json()["items"])

        deleted = client.delete(f"/studio/templates/{tpl_id}")
        assert deleted.status_code == 200


def test_style_from_reference_image_local_and_apply(monkeypatch: pytest.MonkeyPatch) -> None:
    # Forzar fallback local (Pillow) sin red ni nube
    monkeypatch.setattr(
        "services.studio.style_extractor.call_structured_json_with_meta",
        lambda *args, **kwargs: (None, None, "El envío de fotogramas a la nube está desactivado por privacidad."),
    )
    img = Image.new("RGB", (120, 120), color=(240, 82, 122))
    for x in range(60, 120):
        for y in range(120):
            img.putpixel((x, y), (223, 230, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    ref_bytes = buf.getvalue()

    project_id, _slide_id = _create_ready_project_with_slide("4:5")
    with TestClient(app) as client:
        res = client.post(
            "/studio/styles/from-image",
            data={"name": "Rosa Lima Ref", "projectId": project_id},
            files={"file": ("ref.png", ref_bytes, "image/png")},
        )
        assert res.status_code == 200, res.text
        payload = res.json()
        assert payload["item"]["category"] == "estilo"
        assert payload["item"]["name"] == "Rosa Lima Ref"
        assert len(payload["style"]["palette"]) == 5
        assert payload["warning"] is not None
        assert payload["item"]["thumbnailUrl"].startswith("/media/templates/")

        proj = client.get(f"/projects/{project_id}").json()
        assert proj["templateId"] == payload["item"]["id"]


def test_format_9_16_render_and_checks() -> None:
    project_id, _slide_id = _create_ready_project_with_slide("4:5")
    with TestClient(app) as client:
        updated = client.patch(f"/projects/{project_id}", json={"format": "9:16"})
        assert updated.status_code == 200, updated.text
        data = updated.json()
        assert data["format"] == "9:16"
        render_url = data["slides"][0]["renderUrl"]
        assert render_url
        render_file = get_settings().data_dir / "renders" / Path(render_url).name
        assert render_file.is_file()
        with Image.open(render_file) as img:
            assert img.size == (1080, 1920)
