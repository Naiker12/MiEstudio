from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def test_export_pdf_and_caption_update(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))

    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    with TestClient(app) as client:
        create_res = client.post(
            "/projects",
            json={
                "idea": "rutina creativa con café",
                "brandKitId": "cafe-sol",
                "format": "1:1",
                "styleName": "Editorial limpio",
            },
        )
        assert create_res.status_code == 200
        project_id = create_res.json()["id"]

        deadline = time.time() + 120
        project = None
        while time.time() < deadline:
            r = client.get(f"/projects/{project_id}")
            assert r.status_code == 200
            project = r.json()
            if project["status"] in ("ready", "error"):
                break
            time.sleep(0.5)

        assert project is not None and project["status"] == "ready"
        check_keys = {c["key"] for c in project["checks"]}
        assert {"margins", "contrast", "spelling", "consistency", "brand"} <= check_keys
        assert all(c["ok"] for c in project["checks"])
        assert project["warnings"] == []

        # Editar texto de publicación
        patch = client.patch(
            f"/projects/{project_id}",
            json={"caption": "Nuevo texto de publicación para LinkedIn #MiEstudio"},
        )
        assert patch.status_code == 200
        assert "LinkedIn" in patch.json()["caption"]

        # Exportar PDF multipágina
        pdf_res = client.get(f"/projects/{project_id}/export?format=pdf")
        assert pdf_res.status_code == 200
        assert pdf_res.headers["content-type"] == "application/pdf"
        assert pdf_res.content[:4] == b"%PDF"
        assert len(pdf_res.content) > 10_000

        # Exportar subconjunto (2 diapositivas)
        subset_ids = ",".join(s["id"] for s in project["slides"][:2])
        sub_pdf = client.get(f"/projects/{project_id}/export?format=pdf&slide_ids={subset_ids}")
        assert sub_pdf.status_code == 200
        assert sub_pdf.content[:4] == b"%PDF"

    new_engine.dispose()
