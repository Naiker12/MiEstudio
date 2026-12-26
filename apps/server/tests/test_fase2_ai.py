from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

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


def test_siglip_status_and_capabilities_and_reindex(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    monkeypatch.setenv("MIESTUDIO_ENABLE_SIGLIP", "0")

    from domain.models import Asset, Scene

    thumb = data_dir / "frame.jpg"
    thumb.write_bytes(b"fake")

    with db.SessionLocal() as session:
        active = Asset(
            original_name="cocina.mp4",
            path=str(data_dir / "cocina.mp4"),
            thumb_path=str(thumb),
            sha256="c" * 64,
            status="done",
            title="Video de cocina",
        )
        session.add(active)
        session.flush()
        session.add(
            Scene(
                asset_id=active.id,
                scene_index=0,
                start_s=0.0,
                end_s=5.0,
                thumb_path=str(thumb),
                frame_paths="[]",
                transcript="receta de café frío casero",
            )
        )
        trashed = Asset(
            original_name="viejo.mp4",
            path=str(data_dir / "viejo.mp4"),
            sha256="d" * 64,
            status="done",
            title="En papelera",
            trashed_at=datetime.now(timezone.utc),
        )
        session.add(trashed)
        session.commit()

    with TestClient(app) as client:
        caps = client.get("/system/capabilities")
        assert caps.status_code == 200
        assert caps.json()["semanticSearch"]["active"] is False
        assert caps.json()["semanticSearch"]["assetsCount"] == 1

        # Reindexar solo texto
        r1 = client.post("/library/reindex")
        assert r1.status_code == 200
        assert r1.json()["assetsIndexed"] == 1
        assert r1.json()["semanticActive"] is False

        # Búsqueda encuentra el término que solo está en la transcripción
        sr = client.post("/search", json={"query": "frio"})
        assert sr.status_code == 200
        assert len(sr.json()["results"]) == 1
        assert sr.json()["results"][0]["title"] == "Video de cocina"

        # Simular SigLIP activo generando vector float[768]
        import api.system as system_api
        import pipelines.search_index as search_index_mod

        monkeypatch.setattr(
            system_api,
            "siglip_status",
            lambda: {
                "installed": True,
                "enabled": True,
                "active": True,
                "label": "Activa",
                "hint": "Lista",
            },
        )
        monkeypatch.setattr(
            search_index_mod,
            "embed_image",
            lambda _p: [0.01] * 768,
        )

        r2 = client.post("/library/reindex")
        assert r2.status_code == 200
        assert r2.json()["semanticActive"] is True
        assert r2.json()["vectorsCount"] == 1

    new_engine.dispose()


def test_transcribe_respects_privacy_and_assigns_scenes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text(
        """profile: hybrid
capabilities:
  transcribe:
    primary: openai/whisper-1
privacy:
  allow_cloud_for_video_frames: false
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-never-send-audio")

    from domain.models import Asset, Job, Scene
    from pipelines.events import read_events_since
    from pipelines.ingest import transcribe_step
    from pipelines.media import VideoMetadata

    with db.SessionLocal() as session:
        job = Job(type="import", status="running", total_items=1)
        session.add(job)
        session.flush()
        asset = Asset(
            job_id=job.id,
            original_name="charla.mp4",
            path=str(data_dir / "charla.mp4"),
            sha256="e" * 64,
            status="processing",
        )
        session.add(asset)
        session.flush()
        s0 = Scene(asset_id=asset.id, scene_index=0, start_s=0.0, end_s=5.0, frame_paths="[]")
        s1 = Scene(asset_id=asset.id, scene_index=1, start_s=5.0, end_s=10.0, frame_paths="[]")
        session.add_all([s0, s1])
        session.commit()
        asset_id, job_id, s0_id, s1_id = asset.id, job.id, s0.id, s1.id

    prepared = [
        {"scene_index": 0, "start_s": 0.0, "end_s": 5.0},
        {"scene_index": 1, "start_s": 5.0, "end_s": 10.0},
    ]
    meta = VideoMetadata(
        duration=10.0, width=1080, height=1920, has_audio=True, codec="h264", format_name="mp4"
    )

    # 1) Privacidad bloquea audio hacia la nube
    uploaded = False

    def fail_if_called(*_a, **_kw):
        nonlocal uploaded
        uploaded = True
        return "no debería llamarse", "openai/whisper-1"

    monkeypatch.setattr(transcribe_step, "transcribe_audio_bytes", fail_if_called)
    count = transcribe_step.run_transcription(
        asset_id=asset_id,
        job_id=job_id,
        video_path=data_dir / "charla.mp4",
        sha256="e" * 64,
        meta=meta,
        prepared_scenes=prepared,
        created_scene_ids=[s0_id, s1_id],
        force=True,
    )
    assert count == 0
    assert uploaded is False
    evts = read_events_since(job_id, 0)
    assert any(e["type"] == "ai.fallback" and e.get("capability") == "transcribe" for e in evts)

    # 2) Transcripción local por segmentos asigna cada frase a su escena
    cfg_path.write_text(
        """profile: hybrid
capabilities:
  transcribe:
    primary: local/faster-whisper-small
privacy:
  allow_cloud_for_video_frames: false
""",
        encoding="utf-8",
    )
    monkeypatch.setattr(
        transcribe_step,
        "_extract_wav_16k",
        lambda _vp, wp: (wp.write_bytes(b"RIFF" + b"\x00" * 100), True)[1],
    )
    monkeypatch.setattr(
        transcribe_step,
        "_transcribe_local_whisper",
        lambda _wp, _m: [
            {"start": 0.5, "end": 3.0, "text": "Hola bienvenidos"},
            {"start": 6.0, "end": 9.0, "text": "Hoy preparamos espresso"},
        ],
    )

    count2 = transcribe_step.run_transcription(
        asset_id=asset_id,
        job_id=job_id,
        video_path=data_dir / "charla.mp4",
        sha256="e" * 64,
        meta=meta,
        prepared_scenes=prepared,
        created_scene_ids=[s0_id, s1_id],
        force=True,
    )
    assert count2 == 2
    with db.SessionLocal() as session:
        assert session.get(Scene, s0_id).transcript == "Hola bienvenidos"
        assert session.get(Scene, s1_id).transcript == "Hoy preparamos espresso"

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    new_engine.dispose()


def test_analyze_all_scenes_tags_each_scene_and_fast_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    thumbs_dir = data_dir / "thumbs"
    thumbs_dir.mkdir(parents=True, exist_ok=True)
    f0 = thumbs_dir / "s0.jpg"
    f1 = thumbs_dir / "s1.jpg"
    f0.write_bytes(b"0")
    f1.write_bytes(b"1")

    from domain.models import Asset, Job, Scene, SceneTag
    from pipelines.events import read_events_since
    from pipelines.ingest import analyze_step
    from pipelines.media import VideoMetadata
    from providers.base import ClipDescription
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    with db.SessionLocal() as session:
        job = Job(type="import", status="running", total_items=1)
        session.add(job)
        session.flush()
        asset = Asset(
            job_id=job.id,
            original_name="doble.mp4",
            path=str(data_dir / "doble.mp4"),
            thumb_path=str(f0),
            sha256="f" * 64,
            status="processing",
        )
        session.add(asset)
        session.flush()
        s0 = Scene(asset_id=asset.id, scene_index=0, start_s=0.0, end_s=4.0, thumb_path=str(f0), frame_paths=json.dumps(["s0.jpg"]))
        s1 = Scene(asset_id=asset.id, scene_index=1, start_s=4.0, end_s=8.0, thumb_path=str(f1), frame_paths=json.dumps(["s1.jpg"]))
        session.add_all([s0, s1])
        session.commit()
        asset_id, job_id, s0_id, s1_id = asset.id, job.id, s0.id, s1.id

    prepared = [
        {"scene_index": 0, "best_frame": "s0.jpg", "frame_paths": json.dumps(["s0.jpg"]), "quality_score": 50.0},
        {"scene_index": 1, "best_frame": "s1.jpg", "frame_paths": json.dumps(["s1.jpg"]), "quality_score": 80.0},
    ]
    meta = VideoMetadata(
        duration=8.0, width=1080, height=1920, has_audio=False, codec="h264", format_name="mp4"
    )

    calls = 0

    def fake_vision(_cap, *, system, user, schema, frames=None, timeout=15.0):
        nonlocal calls
        calls += 1
        if "Escena 1" in user:
            return (
                ClipDescription(
                    title="Escena escritorio",
                    description="Persona escribiendo",
                    activity=["Escribiendo"],
                    subject=["Persona"],
                    place=["Escritorio"],
                    look=["Cálido"],
                    shot_type=["Plano medio"],
                ),
                "ollama/test",
                None,
            )
        return (
            ClipDescription(
                title="Escena café",
                description="Sirviendo café en taza",
                activity=["Sirviendo café"],
                subject=["Taza"],
                place=["Cocina"],
                look=["Natural"],
                shot_type=["Detalle"],
            ),
            "ollama/test",
            None,
        )

    monkeypatch.setattr(analyze_step, "call_structured_json_with_meta", fake_vision)
    analyze_step.run_tagging_and_analysis(
        asset_id=asset_id,
        job_id=job_id,
        original_name="doble.mp4",
        meta=meta,
        prepared_scenes=prepared,
        created_scene_ids=[s0_id, s1_id],
        thumbs_dir=thumbs_dir,
        thumb_path=f0,
    )

    assert calls == 2
    with db.SessionLocal() as session:
        a = session.get(Asset, asset_id)
        assert a is not None and a.title == "Escena café"  # escena 1 tiene quality_score 80
        tags0 = {
            st.tag.name
            for st in session.execute(
                select(SceneTag).where(SceneTag.scene_id == s0_id).options(selectinload(SceneTag.tag))
            ).scalars()
        }
        tags1 = {
            st.tag.name
            for st in session.execute(
                select(SceneTag).where(SceneTag.scene_id == s1_id).options(selectinload(SceneTag.tag))
            ).scalars()
        }
    assert "Escribiendo" in tags0 and "Sirviendo café" not in tags0
    assert "Sirviendo café" in tags1

    # Ahora probar fallo en escena 1: solo 1 llamada y 1 evento ai.fallback
    fail_calls = 0

    def fake_fail(*_a, **_kw):
        nonlocal fail_calls
        fail_calls += 1
        return None, None, "Ollama no responde."

    monkeypatch.setattr(analyze_step, "call_structured_json_with_meta", fake_fail)
    analyze_step.run_tagging_and_analysis(
        asset_id=asset_id,
        job_id=job_id,
        original_name="doble.mp4",
        meta=meta,
        prepared_scenes=prepared,
        created_scene_ids=[s0_id, s1_id],
        thumbs_dir=thumbs_dir,
        thumb_path=f0,
    )
    assert fail_calls == 1
    fallbacks = [e for e in read_events_since(job_id, 0) if e["type"] == "ai.fallback"]
    assert len(fallbacks) == 1
    new_engine.dispose()


def test_reanalyze_endpoint_queues_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    from domain.models import Asset
    import api.assets as assets_api

    queued: list[str] = []
    monkeypatch.setattr(assets_api, "enqueue_asset_processing", lambda aid: queued.append(aid))

    with db.SessionLocal() as session:
        a = Asset(
            original_name="clip.mp4",
            path=str(data_dir / "clip.mp4"),
            sha256="9" * 64,
            status="done",
            title="Clip listo",
        )
        t = Asset(
            original_name="trash.mp4",
            path=str(data_dir / "trash.mp4"),
            sha256="8" * 64,
            status="done",
            trashed_at=datetime.now(timezone.utc),
        )
        session.add_all([a, t])
        session.commit()
        aid, tid = a.id, t.id

    with TestClient(app) as client:
        res = client.post(f"/assets/{aid}/reanalyze")
        assert res.status_code == 200
        assert res.json()["status"] == "queued"
        assert queued == [aid]

        bad = client.post(f"/assets/{tid}/reanalyze")
        assert bad.status_code == 404

    new_engine.dispose()
