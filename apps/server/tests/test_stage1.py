from __future__ import annotations

import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def _make_sample_video(output: Path, color: str, duration: float = 2.0) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    assert ffmpeg, "FFmpeg debe estar instalado para la prueba real de Etapa 1"
    cmd = [
        ffmpeg,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c={color}:s=360x640:d={duration}",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:duration={duration}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    assert proc.returncode == 0, proc.stderr
    return output


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg no disponible")
def test_import_eight_videos_with_real_progress_and_sse(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # Aislar datos de prueba en tmp_path para no ensuciar data/ del usuario
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MIESTUDIO_USE_CELERY", "0")

    import config
    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    # Generar 8 videos reales distintos (colores distintos => SHA-256 distintos)
    colors = ["red", "blue", "green", "yellow", "purple", "orange", "cyan", "pink"]
    video_paths = [
        _make_sample_video(tmp_path / f"clip_{i + 1:02d}_{c}.mp4", c, duration=1.6)
        for i, c in enumerate(colors)
    ]

    with TestClient(app) as client:
        files_payload = [
            ("files", (p.name, p.read_bytes(), "video/mp4"))
            for p in video_paths
        ]
        res = client.post("/imports", files=files_payload)
        assert res.status_code == 200, res.text
        body = res.json()
        job_id = body["jobId"]
        assert body["total"] == 8
        assert len(body["assets"]) == 8

        # Esperar finalización real (8 clips cortos con FFmpeg tardan pocos segundos)
        deadline = time.time() + 90
        final_job = None
        while time.time() < deadline:
            poll = client.get(f"/imports/{job_id}")
            assert poll.status_code == 200
            final_job = poll.json()
            if final_job["status"] in ("done", "partial", "error"):
                break
            time.sleep(0.5)

        assert final_job is not None
        assert final_job["status"] == "done", final_job
        assert final_job["done"] == 8
        assert final_job["failed"] == 0

        # Verificar miniaturas, copias 480p y títulos reales
        for asset in final_job["assets"]:
            assert asset["status"] == "done"
            assert asset["thumbUrl"] is not None
            assert asset["proxyUrl"] is not None
            assert asset["title"] != ""
            thumb_res = client.get(asset["thumbUrl"])
            assert thumb_res.status_code == 200
            assert len(thumb_res.content) > 500

        # Verificar reproducción SSE con Last-Event-ID=0
        with client.stream("GET", f"/events?job={job_id}&last_event_id=0") as sse:
            assert sse.status_code == 200
            raw = b"".join(sse.iter_bytes()).decode("utf-8")
        assert '"type": "asset.done"' in raw
        assert '"type": "asset.title"' in raw
        assert '"type": "asset.tag"' in raw
        assert '"type": "job.done"' in raw

        # Verificar paginación por cursor y edición PATCH /assets/{id}
        page1 = client.get("/assets?limit=5")
        assert page1.status_code == 200
        p1 = page1.json()
        assert len(p1["items"]) == 5
        assert p1["nextCursor"] is not None

        page2 = client.get(f"/assets?limit=5&cursor={p1['nextCursor']}")
        assert page2.status_code == 200
        p2 = page2.json()
        assert len(p2["items"]) == 3

        target_id = p1["items"][0]["id"]
        patch = client.patch(
            f"/assets/{target_id}",
            json={"title": "Título editado manualmente", "tags": ["Demo", "Vertical 9:16"]},
        )
        assert patch.status_code == 200
        patched = patch.json()
        assert patched["title"] == "Título editado manualmente"
        tag_names = {t["name"] for t in patched["tags"]}
        assert "Demo" in tag_names

    new_engine.dispose()
