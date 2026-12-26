from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any

from sqlalchemy import select

from config import get_settings, load_providers_config
from db import SessionLocal, db_write_lock
from domain.models import Asset, Job
from pipelines.events import emit_event
from workers.runner import enqueue_asset_processing

logger = logging.getLogger("miestudio.watcher")

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
IGNORED_SUFFIXES = {".tmp", ".part", ".crdownload"}
CHUNK_SIZE = 1024 * 1024

_state_lock = threading.Lock()
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None
_seen_stable: dict[str, tuple[int, int]] = {}
_imported_count = 0
_last_scan_at: float | None = None
_last_error: str | None = None
_active_dir: str = ""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _configured_watch_dir() -> str:
    cfg = load_providers_config()
    raw = str(cfg.get("watch_dir") or os.getenv("MIESTUDIO_WATCH_DIR") or "").strip()
    return raw


def _is_candidate_video(path: Path, root_resolved: Path) -> bool:
    if path.name.startswith("."):
        return False
    if path.suffix.lower() in IGNORED_SUFFIXES or path.suffix.lower() not in ALLOWED_EXTENSIONS:
        return False
    try:
        resolved = path.resolve()
        if not resolved.is_file():
            return False
        if not resolved.is_relative_to(root_resolved):
            return False
    except OSError:
        return False
    return True


def scan_watch_dir_once(
    watch_dir: str | None = None,
    *,
    require_stability: bool = True,
) -> dict[str, Any]:
    """Escanea la carpeta vigilada una vez e importa videos nuevos sin borrar los originales."""
    global _imported_count, _last_scan_at, _last_error

    target_raw = (watch_dir if watch_dir is not None else _configured_watch_dir()).strip()
    if not target_raw:
        return {"ok": True, "enabled": False, "imported": 0, "skipped": 0, "pending": 0}

    root = Path(target_raw)
    if not root.exists() or not root.is_dir():
        msg = f"La carpeta vigilada no existe: {target_raw}"
        with _state_lock:
            _last_error = msg
            _last_scan_at = time.time()
        return {"ok": False, "enabled": True, "error": msg, "imported": 0, "skipped": 0, "pending": 0}

    root_resolved = root.resolve()
    settings = get_settings()
    originals_dir = settings.data_dir / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)

    imported_ids: list[str] = []
    skipped = 0
    pending = 0
    current_keys: set[str] = set()

    for entry in sorted(root.iterdir()):
        if not _is_candidate_video(entry, root_resolved):
            continue
        try:
            st = entry.stat()
        except OSError:
            continue
        if st.st_size <= 0:
            continue

        key = str(entry.resolve())
        sig = (st.st_size, st.st_mtime_ns)
        current_keys.add(key)

        if require_stability:
            with _state_lock:
                prev_sig = _seen_stable.get(key)
                _seen_stable[key] = sig
            if prev_sig != sig:
                pending += 1
                continue

        try:
            sha256 = _sha256_file(entry)
        except OSError as exc:
            logger.warning("No se pudo leer '%s': %s", entry.name, exc)
            continue

        with SessionLocal() as session:
            existing = session.execute(
                select(Asset.id).where(
                    Asset.sha256 == sha256,
                    Asset.trashed_at.is_(None),
                )
            ).first()
        if existing:
            skipped += 1
            continue

        ext = entry.suffix.lower()
        final_path = originals_dir / f"{sha256}{ext}"
        try:
            if not final_path.exists():
                tmp_path = originals_dir / f"tmp_watch_{sha256[:12]}{ext}"
                shutil.copy2(entry, tmp_path)
                tmp_path.replace(final_path)
        except OSError as exc:
            logger.warning("No se pudo copiar '%s': %s", entry.name, exc)
            continue

        with db_write_lock:
            with SessionLocal() as session:
                job = Job(
                    type="import",
                    status="running",
                    progress=0.0,
                    total_items=1,
                    done_items=0,
                    failed_items=0,
                    payload=json.dumps({"source": "watch_dir", "filename": entry.name}),
                )
                session.add(job)
                session.flush()
                asset = Asset(
                    job_id=job.id,
                    original_name=entry.name,
                    mime_type="video/mp4" if ext == ".mp4" else "video/quicktime",
                    path=str(final_path),
                    sha256=sha256,
                    size=st.st_size,
                    status="queued",
                    current_step="saving",
                    progress=0.05,
                    title="",
                    description="",
                )
                session.add(asset)
                session.commit()
                job_id = job.id
                asset_id = asset.id

        emit_event(
            job_id,
            "asset.queued",
            {
                "assetId": asset_id,
                "originalName": entry.name,
                "size": st.st_size,
                "step": "saving",
                "value": 0.05,
                "source": "watch_dir",
            },
        )
        enqueue_asset_processing(asset_id)
        imported_ids.append(asset_id)

    with _state_lock:
        for stale in list(_seen_stable.keys()):
            if stale not in current_keys:
                _seen_stable.pop(stale, None)
        _imported_count += len(imported_ids)
        _last_scan_at = time.time()
        _last_error = None

    if imported_ids:
        logger.info("Carpeta vigilada: %d videos nuevos encolados.", len(imported_ids))

    return {
        "ok": True,
        "enabled": True,
        "watchDir": str(root_resolved),
        "imported": len(imported_ids),
        "importedAssetIds": imported_ids,
        "skipped": skipped,
        "pending": pending,
    }


def _loop(poll_seconds: float = 4.0) -> None:
    while not _stop_event.is_set():
        watch_dir = _configured_watch_dir()
        if watch_dir:
            with _state_lock:
                global _active_dir
                _active_dir = watch_dir
            try:
                scan_watch_dir_once(watch_dir, require_stability=True)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Error escaneando carpeta vigilada: %s", exc)
                with _state_lock:
                    global _last_error
                    _last_error = str(exc)[:200]
        else:
            with _state_lock:
                _active_dir = ""
        _stop_event.wait(poll_seconds)


def start_watcher(poll_seconds: float = 4.0) -> None:
    global _worker_thread
    if os.getenv("MIESTUDIO_DISABLE_WATCHER", "0") == "1":
        return
    with _state_lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return
        _stop_event.clear()
        _active_dir = _configured_watch_dir()
        _worker_thread = threading.Thread(
            target=_loop,
            args=(poll_seconds,),
            daemon=True,
            name="miestudio-watcher",
        )
        _worker_thread.start()


def stop_watcher() -> None:
    global _worker_thread
    _stop_event.set()
    with _state_lock:
        thread = _worker_thread
        _worker_thread = None
    if thread is not None and thread.is_alive():
        thread.join(timeout=2.0)


def configure_watcher(watch_dir: str | None) -> None:
    global _active_dir, _last_error
    with _state_lock:
        _active_dir = (watch_dir or "").strip()
        _seen_stable.clear()
        _last_error = None
    if _active_dir:
        start_watcher()


def get_watcher_status() -> dict[str, Any]:
    configured = _configured_watch_dir()
    with _state_lock:
        running = _worker_thread is not None and _worker_thread.is_alive()
        return {
            "enabled": bool(configured),
            "running": running and bool(configured),
            "watchDir": configured,
            "importedCount": _imported_count,
            "lastScanAt": _last_scan_at,
            "lastError": _last_error,
        }
