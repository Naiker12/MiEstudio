from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def test_collections_duplicates_and_safe_trash_undo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))

    import db
    from domain.models import Asset, Scene

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    with db.SessionLocal() as session:
        # 2 duplicados exactos por SHA-256 (a1 mayor resolución => recomendado)
        a1 = Asset(
            id="dup_1",
            original_name="escritorio_hq.mp4",
            path=str(data_dir / "originals" / "dup1.mp4"),
            sha256="d" * 64,
            duration=24.0,
            width=1080,
            height=1920,
            size=50_000_000,
            status="done",
            current_step="done",
            progress=1.0,
            title="Escribiendo en el escritorio",
        )
        a2 = Asset(
            id="dup_2",
            original_name="escritorio_copia.mp4",
            path=str(data_dir / "originals" / "dup2.mp4"),
            sha256="d" * 64,
            duration=24.0,
            width=720,
            height=1280,
            size=20_000_000,
            status="done",
            current_step="done",
            progress=1.0,
            title="Escribiendo en el escritorio (copia)",
        )
        session.add_all([a1, a2])
        session.flush()
        session.add_all(
            [
                Scene(asset_id="dup_1", scene_index=0, start_s=0, end_s=24, phash="aaaa0000aaaa0000"),
                Scene(asset_id="dup_2", scene_index=0, start_s=0, end_s=24, phash="aaaa0000aaaa0000"),
            ]
        )
        session.commit()

    with TestClient(app) as client:
        # 1) Colecciones por defecto + crear nueva + añadir clip
        cols = client.get("/collections")
        assert cols.status_code == 200
        assert len(cols.json()["manual"]) >= 4

        created = client.post("/collections", json={"name": "Favoritos 2026"})
        assert created.status_code == 200
        col_id = created.json()["id"]

        add_res = client.post(
            f"/collections/{col_id}/items",
            json={"assetIds": ["dup_1"]},
        )
        assert add_res.status_code == 200
        assert add_res.json()["added"] == 1

        detail = client.get(f"/collections/{col_id}")
        assert detail.status_code == 200
        assert detail.json()["itemsCount"] == 1

        # 2) Detectar duplicados
        dups = client.get("/duplicates")
        assert dups.status_code == 200
        groups = dups.json()["groups"]
        assert len(groups) == 1
        g = groups[0]
        assert g["reclaimableSize"] == 20_000_000
        rec = next(it for it in g["items"] if it["isRecommended"])
        assert rec["assetId"] == "dup_1"

        # 3) Resolver moviendo dup_2 a la papelera segura
        res = client.post(
            f"/duplicates/{g['id']}/resolve",
            json={"keepAssetIds": ["dup_1"], "discardAssetIds": ["dup_2"]},
        )
        assert res.status_code == 200
        assert res.json()["freedBytes"] == 20_000_000

        # Biblioteca solo muestra dup_1 (dup_2 está en papelera)
        lib_ids = {a["id"] for a in client.get("/assets").json()["items"]}
        assert "dup_1" in lib_ids
        assert "dup_2" not in lib_ids

        # 4) Deshacer: restaura dup_2 inmediatamente
        undo = client.post(f"/duplicates/{g['id']}/undo")
        assert undo.status_code == 200
        assert undo.json()["restored"] == 1
        lib_ids_after = {a["id"] for a in client.get("/assets").json()["items"]}
        assert "dup_2" in lib_ids_after

    new_engine.dispose()
