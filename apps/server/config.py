from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv

SERVER_DIR = Path(__file__).resolve().parent
REPO_ROOT = SERVER_DIR.parents[1]

load_dotenv(REPO_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    api_host: str
    api_port: int
    data_dir: Path
    db_path: Path
    providers_config_path: Path
    redis_url: str


def _resolve_path(raw: str | None, default: Path) -> Path:
    if not raw:
        return default
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate
    return (REPO_ROOT / candidate).resolve()


def get_settings() -> Settings:
    data_dir = _resolve_path(os.getenv("MIESTUDIO_DATA_DIR"), REPO_ROOT / "data")
    data_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("originals", "proxies", "thumbs", "renders"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)

    providers_config_path = _resolve_path(
        os.getenv("MIESTUDIO_PROVIDERS_CONFIG"),
        REPO_ROOT / "config" / "providers.yaml",
    )
    return Settings(
        api_host=os.getenv("MIESTUDIO_API_HOST", "127.0.0.1"),
        api_port=int(os.getenv("MIESTUDIO_API_PORT", "8000")),
        data_dir=data_dir,
        db_path=data_dir / "miestudio.db",
        providers_config_path=providers_config_path,
        redis_url=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"),
    )


def load_providers_config(path: Path | None = None) -> dict[str, Any]:
    target = path or get_settings().providers_config_path
    if not target.exists():
        return {"profile": "hybrid", "capabilities": {}, "privacy": {"allow_cloud_for_video_frames": False}}
    with target.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    return data
