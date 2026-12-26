from __future__ import annotations

import io
import time
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from main import app


def test_carousel_generation_patch_reorder_and_png_zip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text("profile: hybrid\ncapabilities: {}\n", encoding="utf-8")
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))

    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    with TestClient(app) as client:
        # 1) Brand kits precargados
        kits = client.get("/brand-kits")
        assert kits.status_code == 200
        assert len(kits.json()["items"]) >= 2

        # 2) Crear carrusel y esperar render real con Playwright
        create_res = client.post(
            "/projects",
            json={
                "idea": "cómo manejo mi negocio con IA",
                "brandKitId": "cafe-sol",
                "format": "4:5",
                "styleName": "Collage de recortes",
            },
        )
        assert create_res.status_code == 200, create_res.text
        project_id = create_res.json()["id"]
        job_id = create_res.json()["jobId"]

        deadline = time.time() + 120
        project = None
        while time.time() < deadline:
            r = client.get(f"/projects/{project_id}")
            assert r.status_code == 200
            project = r.json()
            if project["status"] in ("ready", "error"):
                break
            time.sleep(0.5)

        assert project is not None
        assert project["status"] == "ready", project
        assert len(project["slides"]) == 6

        # 3) Verificar PNG real 1080x1350
        first_slide = project["slides"][0]
        png_res = client.get(first_slide["renderUrl"])
        assert png_res.status_code == 200
        with Image.open(io.BytesIO(png_res.content)) as img:
            assert img.size == (1080, 1350)

        # 4) Verificar eventos SSE de carrusel
        with client.stream("GET", f"/events?job={job_id}&last_event_id=0") as sse:
            assert sse.status_code == 200
            raw = b"".join(sse.iter_bytes()).decode("utf-8")
        assert "carousel.style" in raw
        assert "carousel.slide.planned" in raw
        assert "carousel.slide.ready" in raw

        # 5) Cambio por texto (solo parche JSON -> versión 2)
        edit_res = client.post(
            f"/slides/{first_slide['id']}/edit",
            json={"instruction": "haz el rosa más suave"},
        )
        assert edit_res.status_code == 200
        edited = edit_res.json()["slide"]
        assert edited["versionNum"] == 2
        assert edited["content"]["bg_color"] == "#fae1f6"

        # 6) Deshacer versión
        undo_res = client.post(f"/slides/{first_slide['id']}/undo")
        assert undo_res.status_code == 200
        assert undo_res.json()["slide"]["versionNum"] == 3

        # 7) Reordenar diapositivas (E7)
        original_ids = [s["id"] for s in project["slides"]]
        swapped_ids = [original_ids[1], original_ids[0], *original_ids[2:]]
        reorder_res = client.post(
            f"/projects/{project_id}/reorder",
            json={"slideIds": swapped_ids},
        )
        assert reorder_res.status_code == 200
        assert [s["id"] for s in reorder_res.json()["slides"]] == swapped_ids

        # 8) Descargar ZIP con los 6 PNGs
        zip_res = client.get(f"/projects/{project_id}/export?format=png")
        assert zip_res.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
            names = zf.namelist()
            assert "diapositiva_01.png" in names
            assert "diapositiva_06.png" in names

    new_engine.dispose()
