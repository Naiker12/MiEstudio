from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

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


def test_variable_slide_count_and_slide_types(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, _db, new_engine = _isolate_env(tmp_path, monkeypatch)
    import pipelines.carousel as carousel_mod
    from templates.slide_template import render_slide_html

    monkeypatch.setattr(
        carousel_mod,
        "render_html_to_png",
        lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"),
    )

    with TestClient(app) as client:
        for count in (4, 8):
            res = client.post(
                "/projects",
                json={
                    "idea": f"Plan creativo de {count} pasos",
                    "brandKitId": "cafe-sol",
                    "format": "4:5",
                    "slideCount": count,
                },
            )
            assert res.status_code == 200
            pid = res.json()["id"]
            carousel_mod.generate_project_carousel(pid)
            detail = client.get(f"/projects/{pid}").json()
            assert detail["status"] == "ready"
            assert len(detail["slides"]) == count
            assert detail["slides"][0]["role"] == "cover"
            assert detail["slides"][-1]["role"] == "cta"

    # Verificar los 4 nuevos tipos + escape HTML seguro
    html_check, _, _ = render_slide_html(
        {"headline": "Lista", "body": "Uno;<script>alert(1)</script>;Tres", "slide_type": "checklist"}
    )
    assert "checklist-box" in html_check
    assert "<script>" not in html_check
    assert "&lt;script&gt;" in html_check

    html_quote, _, _ = render_slide_html(
        {"headline": "Crea cada día", "body": "Café Sol", "slide_type": "quote"}
    )
    assert "quote-box" in html_quote

    html_comp, _, _ = render_slide_html(
        {"headline": "Comparación", "body": "Improvisar | Planificar", "slide_type": "comparison"}
    )
    assert "Opción A" in html_comp and "Opción B" in html_comp

    html_ba, _, _ = render_slide_html(
        {"headline": "Cambio", "body": "Antes caos | Después orden", "slide_type": "before_after"}
    )
    assert "Antes" in html_ba and "Después" in html_ba

    new_engine.dispose()


def test_ffmpeg_reel_mp4_export(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if not shutil.which("ffmpeg"):
        pytest.skip("FFmpeg no está disponible en PATH.")

    data_dir, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    from domain.models import Project, Slide
    from pipelines.media import probe_video

    p1 = data_dir / "s1.png"
    p2 = data_dir / "s2.png"
    for idx, (path, color) in enumerate(((p1, "#f2c1ea"), (p2, "#dfe600")), start=1):
        img = Image.new("RGB", (540, 675), color)
        draw = ImageDraw.Draw(img)
        draw.rectangle([40, 40, 500, 220], fill="#2b2723")
        draw.text((80, 110), f"Slide {idx}", fill="#f7f2ea")
        img.save(path)

    with db.SessionLocal() as session:
        proj = Project(
            title="Reel demo café",
            idea="Reel demo café",
            format="4:5",
            status="ready",
        )
        session.add(proj)
        session.flush()
        session.add_all(
            [
                Slide(project_id=proj.id, position=0, role="cover", label="S1", render_path=str(p1)),
                Slide(project_id=proj.id, position=1, role="cta", label="S2", render_path=str(p2)),
            ]
        )
        session.commit()
        pid = proj.id

    with TestClient(app) as client:
        res = client.get(f"/projects/{pid}/export?format=mp4&seconds_per_slide=1.5")
        assert res.status_code == 200
        assert res.headers["content-type"] == "video/mp4"
        assert len(res.content) > 5_000
        out_file = tmp_path / "exported_reel.mp4"
        out_file.write_bytes(res.content)

    meta = probe_video(out_file)
    assert meta.width == 1080
    assert meta.height == 1920
    assert meta.duration >= 2.0
    new_engine.dispose()


def test_mark_published_toggle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _data_dir, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    from domain.models import Project

    with db.SessionLocal() as session:
        proj = Project(title="Post demo", idea="Post demo", status="ready")
        session.add(proj)
        session.commit()
        pid = proj.id

    with TestClient(app) as client:
        r1 = client.post(f"/projects/{pid}/mark-published", json={"published": True})
        assert r1.status_code == 200
        assert r1.json()["publishedAt"] is not None

        r2 = client.post(f"/projects/{pid}/mark-published", json={"published": False})
        assert r2.status_code == 200
        assert r2.json()["publishedAt"] is None

    new_engine.dispose()


def test_mcp_server_jsonrpc_flow(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _data_dir, _db, new_engine = _isolate_env(tmp_path, monkeypatch)
    import mcp_server

    init_resp = mcp_server.handle_mcp_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
    assert init_resp is not None
    assert init_resp["result"]["serverInfo"]["name"] == "miestudio-mcp"

    tools_resp = mcp_server.handle_mcp_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    assert tools_resp is not None
    tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
    assert {"search_clips", "list_carousels", "create_carousel", "get_library_summary"} <= tool_names

    summary_resp = mcp_server.handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "get_library_summary", "arguments": {}},
        }
    )
    assert summary_resp is not None
    assert summary_resp["result"]["isError"] is False
    parsed = json.loads(summary_resp["result"]["content"][0]["text"])
    assert parsed == {"activeClips": 0, "carousels": 0}

    bad_resp = mcp_server.handle_mcp_request(
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "does_not_exist", "arguments": {}},
        }
    )
    assert bad_resp is not None
    assert bad_resp["result"]["isError"] is True

    new_engine.dispose()
