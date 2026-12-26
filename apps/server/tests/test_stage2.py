from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def test_search_fts_diacritics_chips_and_similar(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text("profile: hybrid\ncapabilities: {}\n", encoding="utf-8")
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))

    import db
    from domain.models import Asset, Scene

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    with db.SessionLocal() as session:
        a1 = Asset(
            id="clip_cafe",
            original_name="cafe_manana.mp4",
            path=str(data_dir / "originals" / "cafe.mp4"),
            sha256="a" * 64,
            duration=18.0,
            width=1080,
            height=1920,
            size=1000,
            status="done",
            current_step="done",
            progress=1.0,
            title="Preparando café en la barra",
            description="Toma vertical al amanecer en cafetería",
        )
        a2 = Asset(
            id="clip_balcon",
            original_name="balcon_atardecer.mp4",
            path=str(data_dir / "originals" / "balcon.mp4"),
            sha256="b" * 64,
            duration=42.0,
            width=1080,
            height=1920,
            size=2000,
            status="done",
            current_step="done",
            progress=1.0,
            title="Trabajo en el balcón al atardecer",
            description="Escribiendo en mi portátil durante la hora dorada",
        )
        session.add_all([a1, a2])
        session.flush()
        session.add_all(
            [
                Scene(asset_id="clip_cafe", scene_index=0, start_s=0, end_s=18, phash="ff00ff00ff00ff00"),
                Scene(asset_id="clip_balcon", scene_index=0, start_s=0, end_s=42, phash="fe00ff00ff00ff00"),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        # Categorizar etiquetas del clip de balcón
        patch_res = client.patch(
            "/assets/clip_balcon",
            json={
                "tagItems": [
                    {"category": "activity", "name": "Escribiendo"},
                    {"category": "place", "name": "Balcón"},
                    {"category": "look", "name": "Atardecer"},
                    {"category": "custom", "name": "Portátil"},
                ]
            },
        )
        assert patch_res.status_code == 200
        assert len(patch_res.json()["tags"]) == 4

        # "cafe" sin tilde debe encontrar "café"
        search_cafe = client.post("/search", json={"query": "cafe"})
        assert search_cafe.status_code == 200
        ids = [r["id"] for r in search_cafe.json()["results"]]
        assert "clip_cafe" in ids

        # Chips en español
        chips_res = client.post(
            "/search/chips",
            json={"query": "escribiendo en mi portátil al atardecer"},
        )
        assert chips_res.status_code == 200
        chips = chips_res.json()["chips"]
        assert "Escribiendo" in chips
        assert "Portátil" in chips
        assert "Atardecer" in chips

        # Búsqueda por descripción y etiquetas
        search_balcon = client.post(
            "/search",
            json={"query": "escribiendo en mi portátil al atardecer", "chips": chips},
        )
        assert search_balcon.status_code == 200
        results = search_balcon.json()["results"]
        assert len(results) >= 1
        assert results[0]["id"] == "clip_balcon"

        # Similares
        sim = client.get("/assets/clip_balcon/similar")
        assert sim.status_code == 200
        sim_ids = [item["id"] for item in sim.json()["items"]]
        assert "clip_cafe" in sim_ids

    new_engine.dispose()
