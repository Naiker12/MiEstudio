from __future__ import annotations

import json
import socket
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def _isolate_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text(
        "profile: hybrid\ncapabilities: {}\nprivacy:\n  allow_cloud_for_video_frames: false\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("MIESTUDIO_DISABLE_WATCHER", "1")

    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)
    return data_dir, db, new_engine


def _minimal_pdf_with_text(text: str) -> bytes:
    """Construye un PDF 1.4 válido y mínimo con texto extraíble por pypdf."""
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 14 Tf 50 720 Td ({escaped}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        b"4 0 obj << /Length " + str(len(stream)).encode("ascii") + b" >> stream\n" + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("ascii"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("ascii"))
    out.extend(
        f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return bytes(out)


def test_ssrf_blocks_private_and_local_urls(monkeypatch: pytest.MonkeyPatch) -> None:
    from pipelines.sources import SourceError, validate_public_url

    for bad_url in (
        "file:///etc/passwd",
        "ftp://example.com/data",
        "http://user:pass@example.com/",
        "http://localhost:8000/settings",
        "http://127.0.0.1:8000/settings",
        "http://169.254.169.254/latest/meta-data/",
        "http://192.168.1.10/",
        "http://[::1]:8000/",
        "http://mi-servidor.local/",
    ):
        with pytest.raises(SourceError):
            validate_public_url(bad_url)

    def fake_private_dns(*_args, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("10.0.0.5", 80))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_private_dns)
    with pytest.raises(SourceError):
        validate_public_url("https://rebind.example.com/page")


def test_url_html_extraction_and_redirect_ssrf_block(monkeypatch: pytest.MonkeyPatch) -> None:
    from pipelines import sources as src_mod

    def fake_public_dns(*_args, **_kwargs):
        return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]

    monkeypatch.setattr(socket, "getaddrinfo", fake_public_dns)
    monkeypatch.setattr(
        src_mod,
        "_http_fetch_url_bytes",
        lambda _url: (
            b"<html><head><title>Guia Cafe</title><style>body{color:red}</style></head>"
            b"<body><nav>Menu</nav><script>alert(1)</script>"
            b"<article><p>El espresso requiere molienda fina y agua limpia para destacar aromas.</p></article>"
            b"</body></html>",
            "text/html; charset=utf-8",
            "https://example.com/cafe",
        ),
    )
    parsed = src_mod.extract_text_from_url("https://example.com/cafe")
    assert parsed["title"] == "Guia Cafe"
    assert "molienda fina" in parsed["text"]
    assert "alert(1)" not in parsed["text"]
    assert "Menu" not in parsed["text"]

    handler = src_mod._SafeRedirectHandler(3)
    req = urllib.request.Request("https://example.com/start")
    with pytest.raises(src_mod.SourceError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1:8000/settings")


def test_text_and_pdf_source_into_carousel_with_attribution(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    import pipelines.carousel as carousel_mod

    monkeypatch.setattr(
        carousel_mod,
        "render_html_to_png",
        lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"),
    )

    pdf_bytes = _minimal_pdf_with_text("Cafe artesanal de especialidad en tres pasos sencillos.")

    with TestClient(app) as client:
        pdf_res = client.post(
            "/sources/pdf",
            files=[("file", ("guia_cafe.pdf", pdf_bytes, "application/pdf"))],
        )
        assert pdf_res.status_code == 200
        assert "especialidad" in pdf_res.json()["text"]

        txt_res = client.post(
            "/sources/text",
            json={
                "title": "Notas barista",
                "text": (
                    "Primero pesa exactamente 18 gramos de cafe recien molido. "
                    "Segundo usa agua a 93 grados para evitar amargor. "
                    "Tercero realiza una preinfusion suave durante treinta segundos. "
                    "Cuarto sirve en taza precalentada para conservar el aroma."
                ),
            },
        )
        assert txt_res.status_code == 200
        source_id = txt_res.json()["id"]

        created = client.post(
            "/projects",
            json={
                "idea": "Receta barista",
                "brandKitId": "cafe-sol",
                "format": "4:5",
                "styleName": "Collage de recortes",
                "sourceId": source_id,
            },
        )
        assert created.status_code == 200
        project_id = created.json()["id"]

    # Ejecutar sincrono en el test
    carousel_mod.generate_project_carousel(project_id)

    with TestClient(app) as client:
        detail = client.get(f"/projects/{project_id}").json()
        assert detail["status"] == "ready"
        assert detail["sourceId"] == source_id
        content_slides = [s for s in detail["slides"] if s["role"] == "content"]
        assert any(s["content"].get("source_label", "").startswith("Texto:") for s in content_slides)
        assert any("18 gramos" in (s["content"].get("source_excerpt") or "") for s in content_slides)

    new_engine.dispose()


def test_voice_transcribe_errors_and_success(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, _db, new_engine = _isolate_env(tmp_path, monkeypatch)
    import api.sources as sources_api

    with TestClient(app) as client:
        bad_ext = client.post(
            "/sources/transcribe",
            files=[("file", ("nota.txt", b"hola", "text/plain"))],
        )
        assert bad_ext.status_code == 400

        no_provider = client.post(
            "/sources/transcribe",
            files=[("file", ("nota.webm", b"fake-audio-bytes", "audio/webm"))],
        )
        assert no_provider.status_code == 400
        assert "transcripción" in no_provider.json()["detail"].lower()

        monkeypatch.setattr(
            sources_api,
            "transcribe_audio_bytes",
            lambda _b, _f, mime_type="audio/webm": ("Tres consejos para grabar mejor luz natural", "openai/whisper-1"),
        )
        ok = client.post(
            "/sources/transcribe",
            files=[("file", ("nota.webm", b"fake-audio-bytes", "audio/webm"))],
        )
        assert ok.status_code == 200
        assert ok.json()["kind"] == "voice"
        assert "luz natural" in ok.json()["text"]
        assert ok.json()["engine"] == "openai/whisper-1"

    new_engine.dispose()


def test_brand_learning_suggests_approves_and_applies_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    from domain.models import BrandKit, Project, Slide, SlideVersion
    from services.studio.planner import plan_slides

    with db.SessionLocal() as session:
        session.add(BrandKit(id="cafe-sol", name="Café Sol", handle="@cafesol"))
        session.flush()
        proj = Project(
            brand_kit_id="cafe-sol",
            title="Oferta semanal",
            idea="¡OFERTA SEMANAL!",
            status="ready",
        )
        session.add(proj)
        session.flush()
        slide = Slide(
            project_id=proj.id,
            position=0,
            role="cover",
            label="Portada",
            content_json=json.dumps(
                {"headline": "Oferta semanal", "body": "Pasa hoy", "show_stickers": False}
            ),
            version_num=2,
        )
        session.add(slide)
        session.flush()
        session.add_all(
            [
                SlideVersion(
                    slide_id=slide.id,
                    version_num=1,
                    content_json=json.dumps(
                        {
                            "headline": "¡GRAN OFERTA SEMANAL!",
                            "body": "¡Ven hoy a probarlo!",
                            "show_stickers": True,
                        }
                    ),
                ),
                SlideVersion(
                    slide_id=slide.id,
                    version_num=2,
                    content_json=json.dumps(
                        {
                            "headline": "Oferta semanal",
                            "body": "Ven hoy a probarlo",
                            "show_stickers": False,
                        }
                    ),
                ),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        res = client.post("/brand-kits/cafe-sol/rules/analyze")
        assert res.status_code == 200
        rules = res.json()["items"]
        keys = {r["ruleKey"] for r in rules}
        assert {"no_exclamation", "sentence_case_cover", "no_stickers"} <= keys
        assert all(r["status"] == "suggested" for r in rules)

        # Mientras estén 'suggested', NO deben aplicarse todavía
        before_specs, _cap, _err = plan_slides(
            idea="¡CAFÉ NUEVO!",
            style_name="Collage de recortes",
            palette=["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
            brand_name="Café Sol",
            brand_kit_id="cafe-sol",
        )
        assert before_specs[0]["show_stickers"] is True
        assert "!" in before_specs[0]["headline"]

        # Aprobar todas las reglas
        for r in rules:
            upd = client.patch(
                f"/brand-kits/cafe-sol/rules/{r['id']}",
                json={"status": "approved"},
            )
            assert upd.status_code == 200

    # Ahora sí se aplican automáticamente
    after_specs, _cap, _err = plan_slides(
        idea="¡CAFÉ NUEVO!",
        style_name="Collage de recortes",
        palette=["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
        brand_name="Café Sol",
        brand_kit_id="cafe-sol",
    )
    assert after_specs[0]["show_stickers"] is False
    assert "!" not in after_specs[0]["headline"]
    assert not after_specs[0]["headline"].isupper()

    new_engine.dispose()
