from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from main import app


def test_settings_update_and_vacuum_into_backup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text(
        "profile: hybrid\ncapabilities:\n  text:\n    primary: ollama/qwen3:8b\nprivacy:\n  allow_cloud_for_video_frames: false\n",
        encoding="utf-8",
    )
    env_path = tmp_path / ".env"
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("MIESTUDIO_ENV_FILE", str(env_path))

    import api.settings as settings_api
    import db

    new_engine = db.create_sqlite_engine(data_dir / "miestudio.db")
    monkeypatch.setattr(db, "engine", new_engine)
    monkeypatch.setattr(settings_api, "engine", new_engine)
    db.SessionLocal.configure(bind=new_engine)
    db.init_database(new_engine)

    with TestClient(app) as client:
        # 1) Leer ajustes
        s0 = client.get("/settings")
        assert s0.status_code == 200
        assert s0.json()["profile"] == "hybrid"
        assert s0.json()["privacy"]["allowCloudForVideoFrames"] is False

        # 2) Catálogo de proveedores y clasificación de modelos
        from providers.catalog import classify_model

        assert classify_model("openai", "gpt-4o-mini", "vision")["compatible"] is True
        assert classify_model("openai", "text-embedding-3-small", "vision")["compatible"] is False
        assert classify_model("openai", "whisper-1", "transcribe")["compatible"] is True
        assert classify_model("openai", "whisper-1", "text")["compatible"] is False
        assert classify_model("openai", "gpt-image-2", "image")["compatible"] is True
        assert classify_model("openai", "text-embedding-3-large", "embed")["compatible"] is True

        # 3) Probar proveedor sin API key devuelve ok=False sin guardar nada
        bad_test = client.post(
            "/settings/providers/test",
            json={"providerId": "openai", "capability": "text", "apiKey": ""},
        )
        assert bad_test.status_code == 200
        assert bad_test.json()["ok"] is False

        # 3b) URL inválida rechazada con HTTP 400
        bad_url = client.post(
            "/settings/providers/test",
            json={"providerId": "custom", "capability": "text", "baseUrl": "ftp://evil.local"},
        )
        assert bad_url.status_code == 400

        # 4) Actualizar perfil, privacidad, clave en .env y capacidad
        upd = client.put(
            "/settings",
            json={
                "profile": "local",
                "allowCloudForVideoFrames": True,
                "providerConfig": {
                    "providerId": "openai",
                    "apiKey": "sk-test-secret-1234",
                },
                "capabilities": {
                    "text": {"primary": "openai/gpt-4o-mini"},
                },
            },
        )
        assert upd.status_code == 200
        body = upd.json()
        assert body["profile"] == "local"
        assert body["privacy"]["allowCloudForVideoFrames"] is True
        assert body["capabilities"]["text"]["primary"] == "openai/gpt-4o-mini"
        # La clave NUNCA se devuelve en claro
        assert "sk-test-secret-1234" not in str(body)
        openai_entry = next(p for p in body["providers"] if p["id"] == "openai")
        assert openai_entry["hasKey"] is True
        assert openai_entry["maskedKey"] == "••••1234"
        assert env_path.is_file()

        # 5) Crear copia de seguridad real con VACUUM INTO
        bkp = client.post("/settings/backup")
        assert bkp.status_code == 200
        bkp_name = bkp.json()["filename"]
        bkp_file = data_dir / "backups" / bkp_name
        assert bkp_file.is_file()
        assert bkp_file.stat().st_size > 0

        # Verificar que el backup es un archivo SQLite íntegro
        con = sqlite3.connect(str(bkp_file))
        check = con.execute("PRAGMA integrity_check").fetchone()[0]
        con.close()
        assert check == "ok"

        # Limpiar variable de entorno de prueba
        monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    new_engine.dispose()
