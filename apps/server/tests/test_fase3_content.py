from __future__ import annotations

import json
from pathlib import Path

import pytest
import sqlite_vec
from fastapi.testclient import TestClient
from sqlalchemy import text

from main import app


def _isolate_db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)
    return data_dir, db, new_engine


def test_brand_kits_crud_and_logo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _data_dir, _db, new_engine = _isolate_db(tmp_path, monkeypatch)

    with TestClient(app) as client:
        created = client.post(
            "/brand-kits",
            json={
                "name": "Estudio Verde",
                "handle": "@estudioverde",
                "primaryColor": "#00cc88",
                "secondaryColor": "#f2c1ea",
                "accentColor": "#ad99d5",
                "darkColor": "#2b2723",
                "tone": "directo y práctico",
                "forbiddenPhrases": "hazte rico, garantizado",
            },
        )
        assert created.status_code == 200
        bid = created.json()["id"]
        assert created.json()["forbiddenPhrases"] == "hazte rico, garantizado"

        upd = client.patch(
            f"/brand-kits/{bid}",
            json={"name": "Estudio Lima", "handle": "@estudiolima"},
        )
        assert upd.status_code == 200
        assert upd.json()["name"] == "Estudio Lima"

        logo = client.post(
            f"/brand-kits/{bid}/logo",
            files={"file": ("logo.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
        )
        assert logo.status_code == 200
        assert logo.json()["logoUrl"].startswith("/media/brands/")

        deleted = client.delete(f"/brand-kits/{bid}")
        assert deleted.status_code == 200
        names = {b["name"] for b in client.get("/brand-kits").json()["items"]}
        assert "Estudio Lima" not in names

    new_engine.dispose()


def test_collections_rename_and_delete(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _data_dir, _db, new_engine = _isolate_db(tmp_path, monkeypatch)

    with TestClient(app) as client:
        col = client.post("/collections", json={"name": "Inicial"})
        assert col.status_code == 200
        cid = col.json()["id"]

        ren = client.patch(f"/collections/{cid}", json={"name": "Renombrada"})
        assert ren.status_code == 200
        assert ren.json()["name"] == "Renombrada"

        bad = client.patch("/collections/smart:Cafe", json={"name": "No"})
        assert bad.status_code == 400

        dl = client.delete(f"/collections/{cid}")
        assert dl.status_code == 200
        assert all(c["id"] != cid for c in client.get("/collections").json()["manual"])

    new_engine.dispose()


def test_attachments_distributed_in_carousel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg = tmp_path / "providers.yaml"
    cfg.write_text("profile: hybrid\ncapabilities: {}\n", encoding="utf-8")
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg))

    import pipelines.carousel as carousel_mod
    from domain.models import Job, Project

    monkeypatch.setattr(carousel_mod, "render_html_to_png", lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"))

    with TestClient(app) as client:
        up = client.post(
            "/attachments",
            files=[
                ("files", ("foto1.png", b"\x89PNG\r\n\x1a\nphoto1", "image/png")),
                ("files", ("foto2.png", b"\x89PNG\r\n\x1a\nphoto2", "image/png")),
            ],
        )
        assert up.status_code == 200
        att_ids = [it["id"] for it in up.json()["items"]]
        assert len(att_ids) == 2

        with db.SessionLocal() as session:
            job = Job(type="carousel", status="running", total_items=4)
            session.add(job)
            session.flush()
            proj = Project(
                job_id=job.id,
                title="Fotos propias",
                idea="fotos propias",
                style_name="Collage de recortes",
                style_json=json.dumps({"requestedSlideCount": 4}),
                status="generating",
            )
            session.add(proj)
            session.flush()
            from domain.models import Attachment

            for aid in att_ids:
                row = session.get(Attachment, aid)
                assert row is not None
                row.project_id = proj.id
            session.commit()
            proj_id = proj.id

        carousel_mod.generate_project_carousel(proj_id)

        detail = client.get(f"/projects/{proj_id}")
        assert detail.status_code == 200
        slides = detail.json()["slides"]
        assert len(slides) == 4
        assert slides[0]["content"]["attachment_id"] == att_ids[0]
        assert slides[1]["content"]["attachment_id"] == att_ids[1]
        assert slides[0]["mediaThumbUrl"].startswith("/media/attachments/")

        # Endpoint directo por proyecto también funciona
        up2 = client.post(
            f"/projects/{proj_id}/attachments",
            files=[("files", ("extra.jpg", b"\xff\xd8\xff\xe0extra", "image/jpeg"))],
        )
        assert up2.status_code == 200
        assert len(up2.json()["items"]) == 1

    new_engine.dispose()


def test_usado_en(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg = tmp_path / "providers.yaml"
    cfg.write_text("profile: hybrid\ncapabilities: {}\n", encoding="utf-8")
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg))

    import pipelines.carousel as carousel_mod
    from domain.models import Asset, Job, Project

    monkeypatch.setattr(carousel_mod, "render_html_to_png", lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"))

    thumb = data_dir / "t.jpg"
    thumb.write_bytes(b"img")

    with db.SessionLocal() as session:
        asset = Asset(
            original_name="cafe.mp4",
            path=str(data_dir / "cafe.mp4"),
            thumb_path=str(thumb),
            sha256="1" * 64,
            status="done",
            title="Café",
        )
        job = Job(type="carousel", status="running", total_items=4)
        session.add_all([asset, job])
        session.flush()
        proj = Project(
            job_id=job.id,
            title="Carrusel café",
            idea="café",
            style_name="Collage de recortes",
            style_json=json.dumps({"requestedSlideCount": 4}),
            status="generating",
            source_asset_id=asset.id,
        )
        session.add(proj)
        session.commit()
        asset_id, proj_id = asset.id, proj.id

    with TestClient(app) as client:
        assert client.get(f"/assets/{asset_id}").json()["usedCount"] == 0

        carousel_mod.generate_project_carousel(proj_id)
        assert client.get(f"/assets/{asset_id}").json()["usedCount"] == 1

        # Al mover el carrusel a la papelera, el contador baja a 0
        assert client.delete(f"/projects/{proj_id}").status_code == 200
        assert client.get(f"/assets/{asset_id}").json()["usedCount"] == 0

        # Al restaurar, vuelve a 1
        assert client.post(f"/projects/{proj_id}/restore").status_code == 200
        assert client.get(f"/assets/{asset_id}").json()["usedCount"] == 1

        # Al borrar definitivamente vía papelera, queda en 0
        client.delete(f"/projects/{proj_id}")
        trash = client.delete("/trash")
        assert trash.status_code == 200
        assert trash.json()["deletedProjects"] == 1
        assert client.get(f"/assets/{asset_id}").json()["usedCount"] == 0

    new_engine.dispose()


def test_borrado_definitivo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    orig_dir = data_dir / "originals"
    orig_dir.mkdir(parents=True, exist_ok=True)
    shared_file = orig_dir / "shared.mp4"
    shared_file.write_bytes(b"shared-video")
    unique_file = orig_dir / "unique.mp4"
    unique_file.write_bytes(b"unique-video")

    from domain.models import Asset, Scene

    with db.SessionLocal() as session:
        a_unique = Asset(
            original_name="unique.mp4",
            path=str(unique_file),
            sha256="u" * 64,
            status="done",
            title="Único",
        )
        a_shared_1 = Asset(
            original_name="shared1.mp4",
            path=str(shared_file),
            sha256="s" * 64,
            status="done",
            title="Compartido 1",
        )
        a_shared_2 = Asset(
            original_name="shared2.mp4",
            path=str(shared_file),
            sha256="s" * 64,
            status="done",
            title="Compartido 2",
        )
        session.add_all([a_unique, a_shared_1, a_shared_2])
        session.flush()
        sc_u = Scene(asset_id=a_unique.id, scene_index=0, start_s=0.0, end_s=2.0, frame_paths="[]")
        sc_s1 = Scene(asset_id=a_shared_1.id, scene_index=0, start_s=0.0, end_s=2.0, frame_paths="[]")
        session.add_all([sc_u, sc_s1])
        session.flush()
        session.execute(
            text("INSERT INTO scene_vectors (scene_id, embedding) VALUES (:sid, :emb)"),
            {"sid": sc_u.id, "emb": sqlite_vec.serialize_float32([0.1] * 768)},
        )
        session.execute(
            text("INSERT INTO scene_fts (rowid, title, description, tags, transcript) VALUES (:rid, 'unico', '', '', '')"),
            {"rid": sc_u.id},
        )
        session.commit()
        u_id, s1_id, s2_id = a_unique.id, a_shared_1.id, a_shared_2.id
        sc_u_id = sc_u.id

    with TestClient(app) as client:
        # 1) Borrar único y compartido_1 -> único desaparece (fila, vector, FTS y archivo),
        #    mientras shared.mp4 SE CONSERVA porque compartido_2 sigue activo
        assert client.delete(f"/assets/{u_id}").status_code == 200
        assert client.delete(f"/assets/{s1_id}").status_code == 200
        emptied = client.delete("/trash")
        assert emptied.status_code == 200
        assert emptied.json()["deletedAssets"] == 2

        assert not unique_file.exists()
        assert shared_file.exists()

        with db.SessionLocal() as session:
            vec_left = session.execute(
                text("SELECT COUNT(*) FROM scene_vectors WHERE scene_id = :sid"),
                {"sid": sc_u_id},
            ).scalar_one()
            fts_left = session.execute(
                text("SELECT COUNT(*) FROM scene_fts WHERE rowid = :rid"),
                {"rid": sc_u_id},
            ).scalar_one()
            assert vec_left == 0
            assert fts_left == 0

        # 2) Ahora borrar compartido_2 -> shared.mp4 SÍ se borra
        assert client.delete(f"/assets/{s2_id}").status_code == 200
        assert client.delete("/trash").status_code == 200
        assert not shared_file.exists()

    new_engine.dispose()
