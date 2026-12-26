from __future__ import annotations

import shutil
import subprocess
from typing import Any

from fastapi import APIRouter
from redis import Redis
from redis.exceptions import RedisError

from config import get_settings, load_providers_config
from db import check_database_status

router = APIRouter(tags=["system"])


def _check_ffmpeg() -> dict[str, Any]:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path:
        return {"available": False, "version": None, "path": None}
    try:
        proc = subprocess.run(
            [ffmpeg_path, "-version"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        first_line = (proc.stdout or "").splitlines()[0] if proc.stdout else None
        return {"available": proc.returncode == 0, "version": first_line, "path": ffmpeg_path}
    except Exception as exc:  # noqa: BLE001
        return {"available": False, "version": None, "error": str(exc), "path": ffmpeg_path}


def _check_redis() -> dict[str, Any]:
    redis_url = get_settings().redis_url
    try:
        client = Redis.from_url(redis_url, socket_connect_timeout=1, socket_timeout=1)
        pong = bool(client.ping())
        return {"available": pong, "url": redis_url}
    except RedisError as exc:
        return {"available": False, "url": redis_url, "error": str(exc)}


@router.get("/health")
def health() -> dict[str, Any]:
    providers = load_providers_config()
    db_status = check_database_status()
    return {
        "status": "ok" if db_status["ok"] else "degraded",
        "app": "MiEstudio",
        "stage": 5,
        "database": db_status,
        "ffmpeg": _check_ffmpeg(),
        "redis": _check_redis(),
        "providers": {
            "profile": providers.get("profile", "hybrid"),
            "capabilities": providers.get("capabilities", {}),
            "privacy": providers.get("privacy", {"allow_cloud_for_video_frames": False}),
        },
    }
