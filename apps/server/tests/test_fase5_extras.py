from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Asset, Project, Scene
from main import app


def _make_sample_video(dest: Path, duration: int = 3) -> Path:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=0xdfe600:s=320x240:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r=44100:cl=mono",
        "-t",
        str(duration),
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        str(dest),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    return dest


def test_integrations_status_and_canva_pkce_guards(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.delenv("CANVA_CLIENT_ID", raising=False)
    monkeypatch.delenv("CANVA_CLIENT_SECRET", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)

    with TestClient(app) as client:
        status = client.get("/integrations/status")
        assert status.status_code == 200
        body = status.json()
        assert body["canva"]["configured"] is False
        assert body["gdrive"]["scopes"] == ["https://www.googleapis.com/auth/drive.file"]
        assert body["mobileLan"]["enabled"] is False

        # Sin credenciales responde 503 amigable
        start = client.post("/integrations/canva/auth/start")
        assert start.status_code == 503
        assert "CANVA_CLIENT_ID" in start.json()["detail"]

        # Rechaza literal localhost en redirección de Canva
        monkeypatch.setenv("CANVA_CLIENT_ID", "demo-id")
        monkeypatch.setenv("CANVA_CLIENT_SECRET", "demo-secret")
        monkeypatch.setenv("CANVA_REDIRECT_URI", "http://localhost:8000/integrations/canva/callback")
        bad_redir = client.post("/integrations/canva/auth/start")
        assert bad_redir.status_code == 400
        assert "127.0.0.1" in bad_redir.json()["detail"]

        # Con 127.0.0.1 genera authorizeUrl con PKCE S256
        monkeypatch.setenv("CANVA_REDIRECT_URI", "http://127.0.0.1:8000/integrations/canva/callback")
        ok_start = client.post("/integrations/canva/auth/start")
        assert ok_start.status_code == 200
        url = ok_start.json()["authorizeUrl"]
        assert "code_challenge_method=S256" in url
        assert "scope=design%3Acontent%3Awrite" in url

        # Google Drive auth start con scope drive.file
        monkeypatch.setenv("GOOGLE_CLIENT_ID", "g-id")
        monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "g-secret")
        g_start = client.post("/integrations/gdrive/auth/start")
        assert g_start.status_code == 200
        assert "drive.file" in g_start.json()["authorizeUrl"]


def test_canva_import_pptx_metadata_and_polling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(tmp_path / "data"))
    tokens_dir = tmp_path / "data" / "integrations"
    tokens_dir.mkdir(parents=True, exist_ok=True)
    (tokens_dir / "tokens.json").write_text(
        json.dumps({"canva": {"access_token": "tok-dummy"}}),
        encoding="utf-8",
    )

    seen_meta: dict[str, Any] = {}

    def fake_json(url: str, *, method: str = "GET", data: bytes | None = None, headers: dict[str, str] | None = None, timeout: float = 30.0, retries: int = 2) -> dict[str, Any]:
        if url.endswith("/rest/v1/imports") and method == "POST":
            meta = json.loads((headers or {})["Import-Metadata"])
            seen_meta.update(meta)
            assert data == b"fake-pptx-bytes"
            return {"job": {"id": "job-42", "status": "in_progress"}}
        if url.endswith("/rest/v1/imports/job-42"):
            return {
                "job": {
                    "id": "job-42",
                    "status": "success",
                    "result": {"designs": [{"urls": {"edit_url": "https://canva.com/design/abc"}}]},
                }
            }
        raise AssertionError(f"Unexpected call: {method} {url}")

    monkeypatch.setattr("api.integrations._http_request_json", fake_json)
    with TestClient(app) as client:
        res = client.post(
            "/integrations/canva/import",
            data={"title": "Mi carrusel largo " * 6},
            files={"file": ("demo.pptx", b"fake-pptx-bytes", "application/vnd.openxmlformats-officedocument.presentationml.presentation")},
        )
        assert res.status_code == 200, res.text
        decoded_title = base64.b64decode(seen_meta["title_base64"]).decode("utf-8")
        assert len(decoded_title) <= 50
        assert res.json()["editUrl"] == "https://canva.com/design/abc"


def test_subtitles_short_clip_and_broll_builder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Usamos un video temporal real y registramos un asset limpio, limpiando al final
    video_path = _make_sample_video(tmp_path / "sample.mp4", duration=3)
    with db_write_lock:
        with SessionLocal() as session:
            asset = Asset(
                original_name="cafe_manana.mp4",
                mime_type="video/mp4",
                path=str(video_path),
                proxy_path=str(video_path),
                sha256=f"fase5_{video_path.stat().st_size}",
                duration=3.0,
                width=320,
                height=240,
                size=video_path.stat().st_size,
                status="done",
                title="Preparando café en la mañana",
                description="Taza de café caliente en el escritorio",
            )
            session.add(asset)
            session.flush()
            session.add(
                Scene(
                    asset_id=asset.id,
                    scene_index=0,
                    start_s=0.0,
                    end_s=2.5,
                    transcript="Buenos días preparando café fresco.",
                )
            )
            session.commit()
            asset_id = asset.id

    created_files: list[Path] = []
    try:
        with TestClient(app) as client:
            srt = client.get(f"/assets/{asset_id}/subtitles?format=srt")
            assert srt.status_code == 200
            assert "00:00:00,000 --> 00:00:02,500" in srt.text
            assert "preparando café" in srt.text

            vtt = client.get(f"/assets/{asset_id}/subtitles?format=vtt")
            assert vtt.status_code == 200
            assert vtt.text.startswith("WEBVTT")

            clip = client.post(f"/assets/{asset_id}/clip", json={"startS": 0.0, "endS": 1.5})
            assert clip.status_code == 200, clip.text
            clip_url = clip.json()["clipUrl"]
            created_files.append(get_settings().data_dir / "clips" / Path(clip_url).name)
            assert client.get(clip_url).status_code == 200

            broll = client.post(
                "/studio/broll/match",
                json={"script": "Empiezo preparando café caliente.\nLuego edito ideas."},
            )
            assert broll.status_code == 200
            items = broll.json()["items"]
            assert len(items) == 2
            assert any(i["match"] and i["match"]["assetId"] == asset_id for i in items)

            render = client.post(
                "/studio/broll/render",
                json={"segments": [{"assetId": asset_id, "startS": 0.0, "endS": 1.2}]},
            )
            assert render.status_code == 200, render.text
            broll_url = render.json()["videoUrl"]
            created_files.append(get_settings().data_dir / "clips" / Path(broll_url).name)
            assert client.get(broll_url).status_code == 200
    finally:
        with db_write_lock:
            with SessionLocal() as session:
                row = session.get(Asset, asset_id)
                if row:
                    session.delete(row)
                    session.commit()
        for f in created_files:
            f.unlink(missing_ok=True)


def test_calendar_schedule_and_unschedule() -> None:
    with db_write_lock:
        with SessionLocal() as session:
            proj = Project(
                title="Prueba Calendario Fase 5",
                idea="idea calendario",
                format="4:5",
                style_name="Collage de recortes",
                style_json="{}",
                status="ready",
            )
            session.add(proj)
            session.commit()
            proj_id = proj.id

    try:
        with TestClient(app) as client:
            sched = client.patch(f"/projects/{proj_id}/schedule", json={"scheduledAt": "2026-12-28"})
            assert sched.status_code == 200, sched.text
            assert "2026-12-28" in sched.json()["scheduledAt"]

            cal = client.get("/studio/calendar?month=2026-12")
            assert cal.status_code == 200
            assert any(p["id"] == proj_id and p["dateKey"] == "2026-12-28" for p in cal.json()["scheduled"])

            unsched = client.patch(f"/projects/{proj_id}/schedule", json={"scheduledAt": None})
            assert unsched.status_code == 200
            assert unsched.json()["scheduledAt"] is None
    finally:
        with db_write_lock:
            with SessionLocal() as session:
                row = session.get(Project, proj_id)
                if row:
                    session.delete(row)
                    session.commit()
