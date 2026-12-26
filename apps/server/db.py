from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any

import sqlite_vec
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from config import get_settings

# Serializa escrituras SQLite dentro del proceso (evita carreras en seq/tags).
db_write_lock = threading.Lock()


class Base(DeclarativeBase):
    pass


def create_sqlite_engine(db_path: Path | None = None) -> Engine:
    resolved_path = db_path or get_settings().db_path
    resolved_path.parent.mkdir(parents=True, exist_ok=True)

    sqlite_engine = create_engine(
        f"sqlite:///{resolved_path.as_posix()}",
        future=True,
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(sqlite_engine, "connect")
    def setup(conn: Any, _record: Any) -> None:
        conn.enable_load_extension(True)
        sqlite_vec.load(conn)
        conn.enable_load_extension(False)
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=5000")
        conn.execute("PRAGMA foreign_keys=ON")

    return sqlite_engine


engine = create_sqlite_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

VIRTUAL_TABLES_SQL = (
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS scene_vectors USING vec0(
      scene_id INTEGER PRIMARY KEY,
      embedding float[768] distance_metric=cosine
    )
    """,
    """
    CREATE VIRTUAL TABLE IF NOT EXISTS scene_fts USING fts5(
      title, description, tags, transcript,
      tokenize = "unicode61 remove_diacritics 2"
    )
    """,
)


def init_virtual_tables(target_engine: Engine | None = None) -> None:
    db_engine = target_engine or engine
    with db_engine.begin() as conn:
        for ddl in VIRTUAL_TABLES_SQL:
            conn.execute(text(ddl))


def init_database(target_engine: Engine | None = None) -> None:
    import domain.models  # noqa: F401 - registra metadatos en Base

    db_engine = target_engine or engine
    Base.metadata.create_all(bind=db_engine)
    # Migración ligera compatible con SQLite para columnas nuevas en bases existentes
    with db_engine.begin() as conn:
        asset_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(assets)")).fetchall()
        }
        if "trashed_at" not in asset_cols:
            conn.execute(text("ALTER TABLE assets ADD COLUMN trashed_at DATETIME"))

        scene_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(scenes)")).fetchall()
        }
        if "quality_score" not in scene_cols:
            conn.execute(text("ALTER TABLE scenes ADD COLUMN quality_score REAL"))
        if "best_frame" not in scene_cols:
            conn.execute(text("ALTER TABLE scenes ADD COLUMN best_frame TEXT"))
        if "focus_x" not in scene_cols:
            conn.execute(text("ALTER TABLE scenes ADD COLUMN focus_x REAL DEFAULT 0.5"))
        if "focus_y" not in scene_cols:
            conn.execute(text("ALTER TABLE scenes ADD COLUMN focus_y REAL DEFAULT 0.5"))

        slide_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(slides)")).fetchall()
        }
        if "variants_json" not in slide_cols:
            conn.execute(text("ALTER TABLE slides ADD COLUMN variants_json TEXT DEFAULT '[]'"))

        project_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(projects)")).fetchall()
        }
        if "source_id" not in project_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN source_id VARCHAR(64)"))
        if "published_at" not in project_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN published_at DATETIME"))
        if "trashed_at" not in project_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN trashed_at DATETIME"))
        if "template_id" not in project_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN template_id VARCHAR(64)"))
        if "scheduled_at" not in project_cols:
            conn.execute(text("ALTER TABLE projects ADD COLUMN scheduled_at DATETIME"))

        brand_cols = {
            row[1]
            for row in conn.execute(text("PRAGMA table_info(brand_kits)")).fetchall()
        }
        if "forbidden_phrases" not in brand_cols:
            conn.execute(text("ALTER TABLE brand_kits ADD COLUMN forbidden_phrases TEXT DEFAULT ''"))
    init_virtual_tables(db_engine)


def check_database_status(target_engine: Engine | None = None) -> dict[str, Any]:
    db_engine = target_engine or engine
    with db_engine.connect() as conn:
        vec_version = conn.execute(text("SELECT vec_version()")).scalar_one()
        journal_mode = conn.execute(text("PRAGMA journal_mode")).scalar_one()
        foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
        tables = [
            row[0]
            for row in conn.execute(
                text("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
            ).fetchall()
        ]
    return {
        "ok": True,
        "sqlite_version": sqlite3.sqlite_version,
        "sqlite_vec_version": vec_version,
        "journal_mode": journal_mode,
        "foreign_keys": bool(foreign_keys),
        "db_path": str(get_settings().db_path),
        "virtual_tables_ready": "scene_vectors" in tables and "scene_fts" in tables,
        "tables": tables,
    }
