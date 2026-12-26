from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from db import check_database_status, create_sqlite_engine, init_virtual_tables
from main import app


def test_sqlite_vec_and_fts5_bootstrap(tmp_path: Path) -> None:
    test_engine = create_sqlite_engine(tmp_path / "test.db")
    init_virtual_tables(test_engine)
    status = check_database_status(test_engine)
    assert status["ok"] is True
    assert status["journal_mode"] == "wal"
    assert status["foreign_keys"] is True
    assert status["virtual_tables_ready"] is True
    test_engine.dispose()


def test_health_endpoint() -> None:
    with TestClient(app) as client:
        response = client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["app"] == "MiEstudio"
    assert payload["stage"] >= 0
    assert payload["database"]["ok"] is True
    assert payload["database"]["virtual_tables_ready"] is True
    assert payload["providers"]["privacy"]["allow_cloud_for_video_frames"] is False
