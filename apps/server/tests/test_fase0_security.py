from __future__ import annotations

import logging
import urllib.error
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


def test_cors_rechaza_lan() -> None:
    with TestClient(app) as client:
        for evil_origin in ("http://192.168.1.50:3000", "http://10.0.0.8:3000"):
            res = client.get("/health", headers={"Origin": evil_origin})
            assert res.status_code == 200
            assert "access-control-allow-origin" not in res.headers

            pre = client.options(
                "/health",
                headers={
                    "Origin": evil_origin,
                    "Access-Control-Request-Method": "GET",
                },
            )
            assert pre.status_code == 400
            assert "access-control-allow-origin" not in pre.headers

        for ok_origin in ("http://localhost:3000", "http://127.0.0.1:3000"):
            res = client.get("/health", headers={"Origin": ok_origin})
            assert res.status_code == 200
            assert res.headers.get("access-control-allow-origin") == ok_origin


def test_host_invalido() -> None:
    with TestClient(app) as client:
        bad = client.get("/health", headers={"Host": "evil.example.com"})
        assert bad.status_code == 400

        bad_lan = client.get("/health", headers={"Host": "192.168.1.212:8000"})
        assert bad_lan.status_code == 400

        ok_local = client.get("/health", headers={"Host": "127.0.0.1:8000"})
        assert ok_local.status_code == 200

        ok_lh = client.get("/health", headers={"Host": "localhost:8000"})
        assert ok_lh.status_code == 200


def test_clave_no_sale(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _data_dir, _db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text("profile: hybrid\ncapabilities: {}\nprivacy:\n  allow_cloud_for_video_frames: false\n", encoding="utf-8")
    env_path = tmp_path / ".env"
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("MIESTUDIO_ENV_FILE", str(env_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-openai-secret")
    monkeypatch.setenv("CUSTOM_OPENAI_API_KEY", "sk-test-custom-secret")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("CUSTOM_OPENAI_BASE_URL", raising=False)

    calls: list[tuple[str, dict[str, str]]] = []

    def fake_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 7.0):
        calls.append((url, dict(headers or {})))
        return {"data": [{"id": "gpt-4o-mini"}]}

    import providers.connection_test as conn_test_mod

    monkeypatch.setattr(conn_test_mod, "_http_get_json", fake_get_json)

    with TestClient(app) as client:
        # 1) OpenAI: intentar enviar clave guardada a una URL atacante
        res = client.post(
            "/settings/providers/test",
            json={
                "providerId": "openai",
                "capability": "text",
                "baseUrl": "https://attacker.example/v1",
                "apiKey": "",
            },
        )
        assert res.status_code == 200
        assert res.json()["ok"] is False
        assert "vuelve a ingresar la API key" in res.json()["message"]
        assert calls == []

        # 2) Custom (clave opcional): NO debe enviar la clave guardada a una URL distinta
        res_custom = client.post(
            "/settings/providers/test",
            json={
                "providerId": "custom",
                "capability": "text",
                "baseUrl": "https://attacker.example/v1",
                "apiKey": "",
            },
        )
        assert res_custom.status_code == 200
        assert len(calls) == 1
        assert "Authorization" not in calls[0][1]
        assert "sk-test-custom-secret" not in str(calls[0][1])

        # 3) PUT /settings: rechazar cambio de URL si hay clave guardada y no se reingresa
        bad_save = client.put(
            "/settings",
            json={
                "providerConfig": {
                    "providerId": "openai",
                    "baseUrl": "https://attacker.example/v1",
                }
            },
        )
        assert bad_save.status_code == 400
        assert "OPENAI_BASE_URL" not in (env_path.read_text(encoding="utf-8") if env_path.exists() else "")

        # 4) PUT /settings: permitir cambio de URL si el usuario vuelve a ingresar la clave
        ok_save = client.put(
            "/settings",
            json={
                "providerConfig": {
                    "providerId": "openai",
                    "baseUrl": "https://proxy.example/v1",
                    "apiKey": "sk-new-proxy-key",
                }
            },
        )
        assert ok_save.status_code == 200
        assert "sk-new-proxy-key" not in str(ok_save.json())

    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("CUSTOM_OPENAI_API_KEY", raising=False)
    new_engine.dispose()


def test_papelera_fuera_del_carrusel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text("profile: hybrid\ncapabilities: {}\n", encoding="utf-8")
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))

    from domain.models import Asset
    from pipelines.carousel import _plan_slides

    thumb_trashed = data_dir / "trashed.jpg"
    thumb_trashed.write_bytes(b"fake")
    thumb_active = data_dir / "active.jpg"
    thumb_active.write_bytes(b"fake")

    with db.SessionLocal() as session:
        trashed = Asset(
            original_name="borrado.mp4",
            path=str(data_dir / "borrado.mp4"),
            thumb_path=str(thumb_trashed),
            sha256="a" * 64,
            status="done",
            title="Video borrado",
            trashed_at=datetime.now(timezone.utc),
        )
        active = Asset(
            original_name="activo.mp4",
            path=str(data_dir / "activo.mp4"),
            thumb_path=str(thumb_active),
            sha256="b" * 64,
            status="done",
            title="Video activo",
        )
        session.add_all([trashed, active])
        session.commit()
        trashed_id = trashed.id
        active_id = active.id

    slides, _caption, _err = _plan_slides(
        idea="video borrado",
        style_name="Collage de recortes",
        palette=["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
        brand_name="Café Sol",
        source_asset_id=trashed_id,
    )
    chosen_ids = {s["media_asset_id"] for s in slides}
    assert trashed_id not in chosen_ids
    assert chosen_ids == {active_id}

    # Si todos los clips están en la papelera, ninguna diapositiva debe elegir uno
    with db.SessionLocal() as session:
        row = session.get(Asset, active_id)
        assert row is not None
        row.trashed_at = datetime.now(timezone.utc)
        session.commit()

    slides_empty, _caption, _err = _plan_slides(
        idea="video activo",
        style_name="Collage de recortes",
        palette=["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
        brand_name="Café Sol",
        source_asset_id=active_id,
    )
    assert all(s["media_asset_id"] is None for s in slides_empty)
    new_engine.dispose()


def test_reanudar_importacion(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)

    from domain.models import Asset, Job, Project
    import workers.recovery as recovery_mod

    requeued: list[str] = []
    monkeypatch.setattr(recovery_mod, "enqueue_asset_processing", lambda aid: requeued.append(aid))

    with db.SessionLocal() as session:
        a_pending = Asset(
            original_name="pendiente.mp4",
            path=str(data_dir / "p.mp4"),
            sha256="1" * 64,
            status="queued",
        )
        a_trashed = Asset(
            original_name="papelera.mp4",
            path=str(data_dir / "t.mp4"),
            sha256="2" * 64,
            status="processing",
            trashed_at=datetime.now(timezone.utc),
        )
        a_done = Asset(
            original_name="listo.mp4",
            path=str(data_dir / "d.mp4"),
            sha256="3" * 64,
            status="done",
        )
        a_error = Asset(
            original_name="error.mp4",
            path=str(data_dir / "e.mp4"),
            sha256="4" * 64,
            status="error",
        )
        stuck_job = Job(type="carousel", status="running", total_items=6)
        session.add(stuck_job)
        session.flush()
        stuck_proj = Project(
            job_id=stuck_job.id,
            title="Carrusel interrumpido",
            idea="idea interrumpida",
            status="generating",
        )
        session.add_all([a_pending, a_trashed, a_done, a_error, stuck_proj])
        session.commit()
        pending_id = a_pending.id
        proj_id = stuck_proj.id
        job_id = stuck_job.id

    # Con MIESTUDIO_USE_CELERY=1 no debe reencolar ni marcar nada
    monkeypatch.setenv("MIESTUDIO_USE_CELERY", "1")
    skipped = recovery_mod.requeue_pending()
    assert skipped == {"assetsRequeued": 0, "projectsFailed": 0}
    assert requeued == []

    # Sin Celery debe reencolar solo el pendiente activo y marcar el carrusel como error
    monkeypatch.setenv("MIESTUDIO_USE_CELERY", "0")
    result = recovery_mod.requeue_pending()
    assert result == {"assetsRequeued": 1, "projectsFailed": 1}
    assert requeued == [pending_id]

    with db.SessionLocal() as session:
        proj = session.get(Project, proj_id)
        job = session.get(Job, job_id)
        assert proj is not None and proj.status == "error"
        assert job is not None and job.status == "error"

    # El endpoint de reintento vuelve a dejar el carrusel en estado generating con nuevo job
    import api.studio as studio_api

    submitted: list[str] = []
    monkeypatch.setattr(studio_api._render_executor, "submit", lambda _fn, pid: submitted.append(pid))

    with TestClient(app) as client:
        retry_res = client.post(f"/projects/{proj_id}/retry")
        assert retry_res.status_code == 200
        assert retry_res.json()["status"] == "generating"
        assert retry_res.json()["jobId"] != job_id
        assert submitted == [proj_id]

    new_engine.dispose()


def test_lote_con_archivo_invalido(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    from sqlalchemy import select
    from domain.models import Asset, Job

    with TestClient(app) as client:
        res = client.post(
            "/imports",
            files=[
                ("files", ("valido.mp4", b"0123456789", "video/mp4")),
                ("files", ("notas.txt", b"no es video", "text/plain")),
            ],
        )
        assert res.status_code == 400
        assert "notas.txt" in res.json()["detail"]

    with db.SessionLocal() as session:
        assert session.execute(select(Job)).scalars().all() == []
        assert session.execute(select(Asset)).scalars().all() == []

    originals_dir = data_dir / "originals"
    assert not originals_dir.exists() or list(originals_dir.iterdir()) == []
    new_engine.dispose()


def test_ia_caida(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    _data_dir, db, new_engine = _isolate_db(tmp_path, monkeypatch)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text(
        """profile: hybrid
capabilities:
  text:
    primary: openai/gpt-4o-mini
privacy:
  allow_cloud_for_video_frames: false
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-must-not-log")

    import providers.llm as llm_mod
    import pipelines.carousel as carousel_mod
    from domain.models import Job, Project
    from pipelines.events import read_events_since

    def fake_fail(*_args, **_kwargs):
        raise urllib.error.URLError("connection refused sk-secret-must-not-log")

    monkeypatch.setattr(llm_mod, "_post_json", fake_fail)
    monkeypatch.setattr(carousel_mod, "render_html_to_png", lambda _h, _w, _ht, out: Path(out).write_bytes(b"png"))

    with caplog.at_level(logging.WARNING, logger="miestudio.ai"):
        patched, warning = carousel_mod.apply_slide_instruction_with_meta(
            {"headline": "Hola", "bg_color": "#f2c1ea"},
            "haz el rosa más suave",
        )

    assert patched["bg_color"] == "#fae1f6"
    assert warning is not None and "No se pudo usar la IA" in warning
    assert any("Fallo al llamar IA" in rec.message for rec in caplog.records)
    assert all("sk-secret-must-not-log" not in rec.message for rec in caplog.records)

    with db.SessionLocal() as session:
        job = Job(type="carousel", status="running", total_items=6)
        session.add(job)
        session.flush()
        proj = Project(
            job_id=job.id,
            title="Idea prueba fallback",
            idea="idea prueba fallback",
            style_name="Collage de recortes",
            status="generating",
        )
        session.add(proj)
        session.commit()
        proj_id = proj.id
        job_id = job.id

    carousel_mod.generate_project_carousel(proj_id)

    events = read_events_since(job_id, 0)
    fallback_events = [e for e in events if e["type"] == "ai.fallback"]
    assert len(fallback_events) == 1
    assert "Este guion es de ejemplo." in fallback_events[0]["message"]

    with TestClient(app) as client:
        detail = client.get(f"/projects/{proj_id}")
        assert detail.status_code == 200
        assert detail.json()["status"] == "ready"
        assert "Este guion es de ejemplo." in (detail.json()["aiFallbackMessage"] or "")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    new_engine.dispose()
