from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from db import create_sqlite_engine, init_database


def test_migracion_base_existente(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Comprueba que una base nueva migra con Alembic y una base antigua conserva datos."""
    server_dir = Path(__file__).resolve().parents[1]

    # 1) Base nueva creada vía `alembic upgrade head`
    fresh_data_dir = tmp_path / "fresh"
    fresh_data_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("MIESTUDIO_DATA_DIR", str(fresh_data_dir))

    alembic_cfg = Config(str(server_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(server_dir / "alembic"))
    command.upgrade(alembic_cfg, "head")

    fresh_db = fresh_data_dir / "miestudio.db"
    con = sqlite3.connect(str(fresh_db))
    tables = {
        r[0]
        for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    }
    rev = con.execute("SELECT version_num FROM alembic_version").fetchone()[0]
    con.close()
    assert rev == "0005_fase5_extras"
    assert {
        "assets",
        "scenes",
        "slides",
        "projects",
        "sources",
        "brand_rules",
        "slide_assets",
        "attachments",
        "templates",
        "scene_vectors",
        "scene_fts",
    } <= tables

    # 2) Base antigua sin columnas nuevas ni alembic_version: conserva filas al migrar
    legacy_db = tmp_path / "legacy.db"
    con = sqlite3.connect(str(legacy_db))
    con.execute(
        """
        CREATE TABLE assets (
            id VARCHAR(64) PRIMARY KEY,
            job_id VARCHAR(64),
            original_name VARCHAR(512) NOT NULL,
            mime_type VARCHAR(128) NOT NULL,
            path TEXT NOT NULL,
            thumb_path TEXT,
            proxy_path TEXT,
            sha256 VARCHAR(64) NOT NULL,
            duration FLOAT NOT NULL,
            width INTEGER NOT NULL,
            height INTEGER NOT NULL,
            size INTEGER NOT NULL,
            status VARCHAR(32) NOT NULL,
            current_step VARCHAR(64) NOT NULL,
            progress FLOAT NOT NULL,
            title VARCHAR(256) NOT NULL,
            description TEXT NOT NULL,
            used_count INTEGER NOT NULL,
            is_favorite BOOLEAN NOT NULL,
            error_message TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    con.execute(
        """
        INSERT INTO assets VALUES (
            'old-1', NULL, 'clip.mp4', 'video/mp4', '/tmp/clip.mp4', NULL, NULL,
            'abcd', 5.0, 1080, 1920, 1234, 'done', 'done', 1.0,
            'Mi clip antiguo', 'Desc', 0, 0, NULL, '2026-01-01', '2026-01-01'
        )
        """
    )
    con.execute(
        """
        CREATE TABLE scenes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            asset_id VARCHAR(64) NOT NULL,
            scene_index INTEGER NOT NULL,
            start_s FLOAT NOT NULL,
            end_s FLOAT NOT NULL,
            thumb_path TEXT,
            frame_paths TEXT NOT NULL,
            phash VARCHAR(64),
            transcript TEXT NOT NULL
        )
        """
    )
    con.execute(
        """
        CREATE TABLE slides (
            id VARCHAR(64) PRIMARY KEY,
            project_id VARCHAR(64) NOT NULL,
            position INTEGER NOT NULL,
            role VARCHAR(24) NOT NULL,
            label VARCHAR(64) NOT NULL,
            content_json TEXT NOT NULL,
            render_path TEXT,
            version_num INTEGER NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    con.execute(
        """
        CREATE TABLE projects (
            id VARCHAR(64) PRIMARY KEY,
            job_id VARCHAR(64),
            brand_kit_id VARCHAR(64),
            title VARCHAR(256) NOT NULL,
            idea TEXT NOT NULL,
            format VARCHAR(16) NOT NULL,
            style_name VARCHAR(128) NOT NULL,
            style_json TEXT NOT NULL,
            caption TEXT NOT NULL,
            status VARCHAR(32) NOT NULL,
            source_asset_id VARCHAR(64),
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL
        )
        """
    )
    con.commit()
    con.close()

    legacy_engine = create_sqlite_engine(legacy_db)
    init_database(legacy_engine)
    legacy_engine.dispose()

    con = sqlite3.connect(str(legacy_db))
    row = con.execute("SELECT id, title, trashed_at FROM assets WHERE id='old-1'").fetchone()
    scene_cols = {r[1] for r in con.execute("PRAGMA table_info(scenes)").fetchall()}
    slide_cols = {r[1] for r in con.execute("PRAGMA table_info(slides)").fetchall()}
    project_cols = {r[1] for r in con.execute("PRAGMA table_info(projects)").fetchall()}
    con.close()

    assert row == ("old-1", "Mi clip antiguo", None)
    assert {"quality_score", "best_frame", "focus_x", "focus_y"} <= scene_cols
    assert "variants_json" in slide_cols
    assert {"source_id", "published_at", "trashed_at", "template_id", "scheduled_at"} <= project_cols
