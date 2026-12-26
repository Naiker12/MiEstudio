from __future__ import annotations

import json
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
    return data_dir, cfg_path, db, new_engine


def test_best_frame_quality_scoring(tmp_path: Path) -> None:
    from pipelines.media import pick_best_frame, score_frame_quality

    dark_blur = tmp_path / "dark.jpg"
    Image.new("RGB", (320, 240), (12, 12, 12)).save(dark_blur, quality=85)

    sharp = tmp_path / "sharp.jpg"
    img = Image.new("RGB", (320, 240), (140, 140, 140))
    draw = ImageDraw.Draw(img)
    for x in range(0, 320, 20):
        draw.rectangle([x, 0, x + 8, 240], fill=(30, 30, 30))
    for y in range(0, 240, 20):
        draw.line([0, y, 320, y], fill=(240, 240, 240), width=3)
    img.save(sharp, quality=92)

    s_dark = score_frame_quality(dark_blur)
    s_sharp = score_frame_quality(sharp)
    assert s_sharp > s_dark + 30.0

    best, best_score, score_map = pick_best_frame([dark_blur, sharp])
    assert best == sharp
    assert best_score == s_sharp
    assert set(score_map.keys()) == {"dark.jpg", "sharp.jpg"}


def test_scene_focus_and_template_object_position(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, _cfg, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    from domain.models import Asset, Scene
    from templates.slide_template import render_slide_html

    thumb = data_dir / "t.jpg"
    Image.new("RGB", (200, 200), (200, 180, 160)).save(thumb)

    with db.SessionLocal() as session:
        asset = Asset(
            original_name="clip.mp4",
            path=str(data_dir / "clip.mp4"),
            thumb_path=str(thumb),
            sha256="c" * 64,
            status="done",
            title="Clip prueba",
        )
        session.add(asset)
        session.flush()
        scene = Scene(
            asset_id=asset.id,
            scene_index=0,
            start_s=0.0,
            end_s=2.0,
            thumb_path=str(thumb),
            quality_score=82.5,
            best_frame="t.jpg",
        )
        session.add(scene)
        session.commit()
        asset_id = asset.id
        scene_id = scene.id

    with TestClient(app) as client:
        bad = client.patch(
            f"/assets/{asset_id}/scenes/{scene_id}/focus",
            json={"focusX": 1.5, "focusY": 0.2},
        )
        assert bad.status_code == 422

        ok = client.patch(
            f"/assets/{asset_id}/scenes/{scene_id}/focus",
            json={"focusX": 0.25, "focusY": 0.75},
        )
        assert ok.status_code == 200
        assert ok.json()["focusX"] == 0.25
        assert ok.json()["focusY"] == 0.75

        detail = client.get(f"/assets/{asset_id}")
        assert detail.status_code == 200
        s0 = detail.json()["scenes"][0]
        assert s0["focusX"] == 0.25
        assert s0["focusY"] == 0.75
        assert s0["qualityScore"] == 82.5

    html_doc, _w, _h = render_slide_html(
        {"headline": "Test", "body": "Body", "focus_x": 0.25, "focus_y": 0.75},
        media_file=thumb,
    )
    assert "object-position: 25.0% 75.0%;" in html_doc
    new_engine.dispose()


def test_three_cover_variants_and_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, _cfg, db, new_engine = _isolate_env(tmp_path, monkeypatch)
    import pipelines.carousel as carousel_mod
    from domain.models import Job, Project

    monkeypatch.setattr(
        carousel_mod,
        "render_html_to_png",
        lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"),
    )

    with db.SessionLocal() as session:
        job = Job(type="carousel", status="running", total_items=6)
        session.add(job)
        session.flush()
        proj = Project(
            job_id=job.id,
            title="Café frío en casa",
            idea="Cómo preparar café frío en casa",
            style_name="Collage de recortes",
            status="generating",
        )
        session.add(proj)
        session.commit()
        proj_id = proj.id

    carousel_mod.generate_project_carousel(proj_id)

    with TestClient(app) as client:
        detail = client.get(f"/projects/{proj_id}").json()
        cover = detail["slides"][0]
        assert len(cover["variants"]) == 3
        original_headline = cover["content"]["headline"]
        chosen_headline = cover["variants"][1]["headline"]

        sw = client.post(f"/slides/{cover['id']}/select-variant", json={"index": 1})
        assert sw.status_code == 200
        assert sw.json()["slide"]["content"]["headline"] == chosen_headline
        assert sw.json()["slide"]["versionNum"] == 2

        undone = client.post(f"/slides/{cover['id']}/undo")
        assert undone.status_code == 200
        assert undone.json()["slide"]["content"]["headline"] == original_headline

    new_engine.dispose()


def test_expanded_carousel_checks_and_warnings() -> None:
    from domain.models import Slide
    from pipelines.carousel import analyze_carousel_warnings, run_carousel_checks

    s1 = Slide(
        id="s1",
        project_id="p1",
        position=0,
        role="cover",
        label="Portada",
        content_json=json.dumps(
            {
                "headline": "A" * 120,
                "body": "Texto con  doble espacio. minuscula y pregunta?",
                "bg_color": "#dfe600",
                "text_color": "#f7f2ea",
                "media_quality_score": 20.0,
            }
        ),
    )
    s2 = Slide(
        id="s2",
        project_id="p1",
        position=1,
        role="content",
        label="Duplicada",
        content_json=json.dumps(
            {
                "headline": "A" * 120,
                "body": "Normal",
                "bg_color": "#f7f2ea",
                "text_color": "#2b2723",
            }
        ),
    )
    warnings = analyze_carousel_warnings([s1, s2], ["#dfe600", "#f2c1ea"], fmt="4:5")
    codes = {w["code"] for w in warnings}
    assert "overflow_headline" in codes
    assert "low_contrast" in codes
    assert "low_quality_frame" in codes
    assert "spelling" in codes
    assert "duplicate_headline" in codes

    checks = {c["key"]: c["ok"] for c in run_carousel_checks([s1, s2], ["#dfe600", "#f2c1ea"])}
    assert checks["margins"] is False
    assert checks["contrast"] is False
    assert checks["spelling"] is False
    assert checks["consistency"] is False
    assert checks["brand"] is True


def test_watch_dir_import_dedupe_and_requirements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _data_dir, _cfg, _db, new_engine = _isolate_env(tmp_path, monkeypatch)
    watch_dir = tmp_path / "entrada"
    watch_dir.mkdir()
    sample_mp4 = watch_dir / "demo_watch.mp4"
    sample_mp4.write_bytes(b"fake-video-bytes-for-watch-test")
    (watch_dir / "incompleto.mp4.part").write_bytes(b"ignore-me")

    import workers.watcher as watcher_mod

    queued: list[str] = []
    monkeypatch.setattr(watcher_mod, "enqueue_asset_processing", lambda aid: queued.append(aid))

    with TestClient(app) as client:
        bad = client.put("/settings", json={"watchDir": str(tmp_path / "no-existe")})
        assert bad.status_code == 400

        saved = client.put("/settings", json={"watchDir": str(watch_dir)})
        assert saved.status_code == 200
        assert saved.json()["watchDir"] == str(watch_dir.resolve())

        first = watcher_mod.scan_watch_dir_once(str(watch_dir), require_stability=True)
        assert first["pending"] == 1
        assert first["imported"] == 0

        second = watcher_mod.scan_watch_dir_once(str(watch_dir), require_stability=True)
        assert second["imported"] == 1
        assert len(queued) == 1
        assert sample_mp4.exists()

        third = watcher_mod.scan_watch_dir_once(str(watch_dir), require_stability=True)
        assert third["imported"] == 0
        assert third["skipped"] == 1

        reqs = client.get("/settings/requirements")
        assert reqs.status_code == 200
        keys = {c["key"] for c in reqs.json()["checks"]}
        assert {"ffmpeg", "chromium", "opencv", "ollama"} <= keys
        assert reqs.json()["recommendedModel"]

    new_engine.dispose()
