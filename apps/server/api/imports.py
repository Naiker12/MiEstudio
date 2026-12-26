from __future__ import annotations

import hashlib
import json
import mimetypes
import os
import subprocess
import sys
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from config import get_settings
from db import SessionLocal
from domain.models import Asset, Job
from pipelines.events import emit_event
from workers.runner import enqueue_asset_processing

router = APIRouter(prefix="/imports", tags=["imports"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"}
MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB por archivo
MAX_FOLDER_SCAN_VIDEOS = 500
CHUNK_SIZE = 1024 * 1024  # 1 MB


class FolderScanRequest(BaseModel):
    folderPath: str = Field(..., min_length=1, max_length=1024)
    recursive: bool = True


class FolderImportRequest(BaseModel):
    folderPath: str = Field(..., min_length=1, max_length=1024)
    relativePaths: list[str] = Field(..., min_length=1, max_length=MAX_FOLDER_SCAN_VIDEOS)


def _resolve_folder_dir(raw_path: str) -> Path:
    cleaned = raw_path.strip().strip('"').strip("'")
    if not cleaned:
        raise HTTPException(status_code=400, detail="Indica una ruta de carpeta válida.")
    target = Path(cleaned).expanduser()
    try:
        resolved = target.resolve(strict=True)
    except (FileNotFoundError, OSError):
        raise HTTPException(status_code=404, detail="La carpeta indicada no existe.")
    if not resolved.is_dir():
        raise HTTPException(status_code=400, detail="La ruta indicada no es una carpeta.")
    return resolved


def _open_native_folder_dialog() -> str | None:
    script = (
        "import tkinter as tk\n"
        "from tkinter import filedialog\n"
        "root = tk.Tk()\n"
        "root.withdraw()\n"
        "root.attributes('-topmost', True)\n"
        "selected = filedialog.askdirectory(title='Selecciona la carpeta con tus videos')\n"
        "root.destroy()\n"
        "print(selected or '', end='')\n"
    )
    try:
        proc = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=120,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=408, detail="Tiempo de espera agotado al seleccionar carpeta.")
    except OSError as exc:
        raise HTTPException(
            status_code=501,
            detail=f"No se pudo abrir el selector nativo de carpetas ({exc}). Pega la ruta manualmente.",
        )
    if proc.returncode != 0:
        raise HTTPException(
            status_code=501,
            detail="No se pudo abrir el selector nativo de carpetas. Pega la ruta manualmente.",
        )
    selected = proc.stdout.strip()
    return selected or None


def _safe_filename(raw_name: str | None) -> str:
    name = Path(raw_name or "video.mp4").name.strip()
    return name or "video.mp4"


def _serialize_asset_summary(asset: Asset) -> dict[str, Any]:
    thumb_url = f"/media/thumbs/{Path(asset.thumb_path).name}" if asset.thumb_path else None
    proxy_url = f"/media/proxies/{Path(asset.proxy_path).name}" if asset.proxy_path else None
    return {
        "id": asset.id,
        "jobId": asset.job_id,
        "originalName": asset.original_name,
        "title": asset.title,
        "description": asset.description,
        "status": asset.status,
        "currentStep": asset.current_step,
        "progress": asset.progress,
        "duration": asset.duration,
        "width": asset.width,
        "height": asset.height,
        "size": asset.size,
        "thumbUrl": thumb_url,
        "proxyUrl": proxy_url,
        "errorMessage": asset.error_message,
        "usedCount": asset.used_count,
        "isFavorite": asset.is_favorite,
        "createdAt": asset.created_at.isoformat() if asset.created_at else None,
    }


@router.post("")
async def create_import(files: list[UploadFile] = File(...)) -> dict[str, Any]:
    if not files:
        raise HTTPException(status_code=400, detail="Debes adjuntar al menos un archivo de video.")

    # Validar TODO el lote antes de crear el trabajo o escribir archivos/registros
    validated_files: list[tuple[UploadFile, str, str]] = []
    invalid_names: list[str] = []
    for upload in files:
        original_name = _safe_filename(upload.filename)
        ext = Path(original_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            invalid_names.append(original_name)
        else:
            validated_files.append((upload, original_name, ext))

    if invalid_names:
        for upload in files:
            await upload.close()
        joined = ", ".join(invalid_names[:5])
        extra = f" y {len(invalid_names) - 5} más" if len(invalid_names) > 5 else ""
        raise HTTPException(
            status_code=400,
            detail=(
                f"Formato no soportado ({joined}{extra}). "
                "Usa MP4, MOV, WEBM, MKV, M4V o AVI. No se importó ningún archivo."
            ),
        )

    settings = get_settings()
    originals_dir = settings.data_dir / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as session:
        job = Job(
            type="import",
            status="running",
            progress=0.0,
            total_items=len(validated_files),
            done_items=0,
            failed_items=0,
            payload=json.dumps({"count": len(validated_files)}),
        )
        session.add(job)
        session.commit()
        job_id = job.id

    created_assets: list[dict[str, Any]] = []
    asset_ids_to_process: list[str] = []
    newly_written_paths: list[Path] = []

    try:
        for upload, original_name, ext in validated_files:
            temp_name = f"tmp_{uuid4().hex}{ext}"
            temp_path = originals_dir / temp_name
            hasher = hashlib.sha256()
            total_bytes = 0

            try:
                with temp_path.open("wb") as out:
                    while True:
                        chunk = await upload.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > MAX_FILE_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail=f"'{original_name}' supera el límite de 2 GB.",
                            )
                        hasher.update(chunk)
                        out.write(chunk)
            except Exception:
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                raise
            finally:
                await upload.close()

            sha256 = hasher.hexdigest()
            final_path = originals_dir / f"{sha256}{ext}"
            if final_path.exists():
                temp_path.unlink(missing_ok=True)
            else:
                temp_path.replace(final_path)
                newly_written_paths.append(final_path)

            with SessionLocal() as session:
                asset = Asset(
                    job_id=job_id,
                    original_name=original_name,
                    mime_type=upload.content_type or "video/mp4",
                    path=str(final_path),
                    sha256=sha256,
                    size=total_bytes,
                    status="queued",
                    current_step="saving",
                    progress=0.05,
                    title="",
                    description="",
                )
                session.add(asset)
                session.commit()
                summary = _serialize_asset_summary(asset)
                asset_id = asset.id

            created_assets.append(summary)
            asset_ids_to_process.append(asset_id)
    except Exception:
        for upload, _, _ in validated_files:
            try:
                await upload.close()
            except Exception:
                pass
        with SessionLocal() as session:
            for aid in asset_ids_to_process:
                orphan = session.execute(select(Asset).where(Asset.id == aid)).scalar_one_or_none()
                if orphan:
                    session.delete(orphan)
            orphan_job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
            if orphan_job:
                session.delete(orphan_job)
            session.commit()
        for written in newly_written_paths:
            written.unlink(missing_ok=True)
        raise

    for summary in created_assets:
        emit_event(
            job_id,
            "asset.queued",
            {
                "assetId": summary["id"],
                "originalName": summary["originalName"],
                "size": summary["size"],
                "step": "saving",
                "value": 0.05,
            },
        )

    # Encolar después de crear todos los registros para mantener consistencia en total_items
    for aid in asset_ids_to_process:
        enqueue_asset_processing(aid)

    total = len(created_assets)
    return {
        "jobId": job_id,
        "status": "running",
        "total": total,
        "assets": created_assets,
        "message": (
            "1 video subido. Iniciando análisis…"
            if total == 1
            else f"{total} videos subidos. Iniciando análisis…"
        ),
    }


IGNORED_DIR_NAMES = {
    "$recycle.bin",
    "system volume information",
    "recovery",
    "$winreagent",
    "perflogs",
    "windowsapps",
    "node_modules",
    "__pycache__",
    ".git",
}


def _list_roots_and_shortcuts() -> dict[str, Any]:
    home = Path.home()
    shortcut_defs = [
        ("Videos", home / "Videos"),
        ("Descargas", home / "Downloads"),
        ("Escritorio", home / "Desktop"),
        ("Documentos", home / "Documents"),
        ("Imágenes", home / "Pictures"),
    ]
    shortcuts = [
        {"name": label, "path": str(path)}
        for label, path in shortcut_defs
        if path.exists() and path.is_dir()
    ]
    drives: list[dict[str, str]] = []
    if os.name == "nt":
        for code in range(ord("A"), ord("Z") + 1):
            drive_path = f"{chr(code)}:\\"
            if os.path.exists(drive_path):
                drives.append({"name": f"Disco ({chr(code)}:)", "path": drive_path})
    else:
        drives.append({"name": "Raíz (/)", "path": "/"})
        if home.exists():
            drives.append({"name": "Inicio", "path": str(home)})

    return {
        "currentPath": "",
        "parentPath": None,
        "shortcuts": shortcuts,
        "drives": drives,
        "folders": [],
        "videoCountHere": 0,
        "ignoredCountHere": 0,
    }


@router.get("/folder/browse")
def browse_local_folder(path: str = Query(default="")) -> dict[str, Any]:
    cleaned = path.strip().strip('"').strip("'")
    if not cleaned:
        return _list_roots_and_shortcuts()

    root = _resolve_folder_dir(cleaned)
    parent = str(root.parent) if root.parent != root else ""

    folders: list[dict[str, Any]] = []
    video_count_here = 0
    ignored_count_here = 0

    try:
        entries = list(root.iterdir())
    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="No hay permisos para abrir esta carpeta.",
        )

    for entry in entries:
        try:
            if entry.is_dir():
                if entry.name.lower() in IGNORED_DIR_NAMES or entry.name.startswith("."):
                    continue
                folders.append({"name": entry.name, "path": str(entry)})
            elif entry.is_file():
                if entry.suffix.lower() in ALLOWED_EXTENSIONS:
                    video_count_here += 1
                else:
                    ignored_count_here += 1
        except OSError:
            continue

    folders.sort(key=lambda f: f["name"].lower())
    roots_info = _list_roots_and_shortcuts()
    return {
        "currentPath": str(root),
        "parentPath": parent,
        "shortcuts": roots_info["shortcuts"],
        "drives": roots_info["drives"],
        "folders": folders[:200],
        "videoCountHere": video_count_here,
        "ignoredCountHere": ignored_count_here,
    }


@router.post("/folder/pick")
def pick_local_folder() -> dict[str, Any]:
    selected = _open_native_folder_dialog()
    if not selected:
        return {"cancelled": True, "folderPath": None}
    resolved = _resolve_folder_dir(selected)
    return {"cancelled": False, "folderPath": str(resolved)}


@router.post("/folder/scan")
def scan_local_folder(body: FolderScanRequest) -> dict[str, Any]:
    root = _resolve_folder_dir(body.folderPath)
    iterator = root.rglob("*") if body.recursive else root.iterdir()

    videos: list[dict[str, Any]] = []
    ignored_count = 0
    total_bytes = 0
    truncated = False

    try:
        for entry in iterator:
            if not entry.is_file():
                continue
            ext = entry.suffix.lower()
            if ext not in ALLOWED_EXTENSIONS:
                ignored_count += 1
                continue
            if len(videos) >= MAX_FOLDER_SCAN_VIDEOS:
                truncated = True
                break
            try:
                size = entry.stat().st_size
            except OSError:
                ignored_count += 1
                continue
            rel = entry.relative_to(root).as_posix()
            too_large = size > MAX_FILE_BYTES
            videos.append(
                {
                    "relativePath": rel,
                    "name": entry.name,
                    "size": size,
                    "ext": ext,
                    "tooLarge": too_large,
                }
            )
            if not too_large:
                total_bytes += size
    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="No hay permisos para leer uno o más elementos de esa carpeta.",
        )

    videos.sort(key=lambda v: v["relativePath"].lower())
    return {
        "folderPath": str(root),
        "folderName": root.name or str(root),
        "recursive": body.recursive,
        "videos": videos,
        "videoCount": len(videos),
        "ignoredCount": ignored_count,
        "totalBytes": total_bytes,
        "truncated": truncated,
    }


@router.post("/folder/import")
def import_from_local_folder(body: FolderImportRequest) -> dict[str, Any]:
    root = _resolve_folder_dir(body.folderPath)

    validated_paths: list[tuple[Path, str, str, int]] = []
    seen: set[Path] = set()
    for rel_raw in body.relativePaths:
        rel_clean = rel_raw.strip().lstrip("/\\")
        if not rel_clean:
            continue
        try:
            candidate = (root / rel_clean).resolve(strict=True)
        except (FileNotFoundError, OSError):
            raise HTTPException(status_code=404, detail=f"No se encontró el archivo: {rel_raw}")
        if not candidate.is_relative_to(root):
            raise HTTPException(status_code=400, detail=f"Ruta fuera de la carpeta seleccionada: {rel_raw}")
        if not candidate.is_file():
            continue
        if candidate in seen:
            continue
        ext = candidate.suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Formato no soportado ({candidate.name}).",
            )
        size = candidate.stat().st_size
        if size > MAX_FILE_BYTES:
            raise HTTPException(
                status_code=413,
                detail=f"'{candidate.name}' supera el límite de 2 GB.",
            )
        seen.add(candidate)
        validated_paths.append((candidate, _safe_filename(candidate.name), ext, size))

    if not validated_paths:
        raise HTTPException(status_code=400, detail="No seleccionaste ningún video válido para importar.")

    settings = get_settings()
    originals_dir = settings.data_dir / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)

    with SessionLocal() as session:
        job = Job(
            type="import",
            status="running",
            progress=0.0,
            total_items=len(validated_paths),
            done_items=0,
            failed_items=0,
            payload=json.dumps({"count": len(validated_paths), "source": "folder", "folder": str(root)}),
        )
        session.add(job)
        session.commit()
        job_id = job.id

    created_assets: list[dict[str, Any]] = []
    asset_ids_to_process: list[str] = []
    newly_written_paths: list[Path] = []

    try:
        for src_path, original_name, ext, _expected_size in validated_paths:
            temp_name = f"tmp_{uuid4().hex}{ext}"
            temp_path = originals_dir / temp_name
            hasher = hashlib.sha256()
            total_bytes = 0

            try:
                with src_path.open("rb") as inp, temp_path.open("wb") as out:
                    while True:
                        chunk = inp.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        total_bytes += len(chunk)
                        if total_bytes > MAX_FILE_BYTES:
                            raise HTTPException(
                                status_code=413,
                                detail=f"'{original_name}' supera el límite de 2 GB.",
                            )
                        hasher.update(chunk)
                        out.write(chunk)
            except Exception:
                if temp_path.exists():
                    temp_path.unlink(missing_ok=True)
                raise

            sha256 = hasher.hexdigest()
            final_path = originals_dir / f"{sha256}{ext}"
            if final_path.exists():
                temp_path.unlink(missing_ok=True)
            else:
                temp_path.replace(final_path)
                newly_written_paths.append(final_path)

            guessed_mime, _ = mimetypes.guess_type(original_name)
            with SessionLocal() as session:
                asset = Asset(
                    job_id=job_id,
                    original_name=original_name,
                    mime_type=guessed_mime or "video/mp4",
                    path=str(final_path),
                    sha256=sha256,
                    size=total_bytes,
                    status="queued",
                    current_step="saving",
                    progress=0.05,
                    title="",
                    description="",
                )
                session.add(asset)
                session.commit()
                summary = _serialize_asset_summary(asset)
                asset_id = asset.id

            created_assets.append(summary)
            asset_ids_to_process.append(asset_id)
    except Exception:
        with SessionLocal() as session:
            for aid in asset_ids_to_process:
                orphan = session.execute(select(Asset).where(Asset.id == aid)).scalar_one_or_none()
                if orphan:
                    session.delete(orphan)
            orphan_job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
            if orphan_job:
                session.delete(orphan_job)
            session.commit()
        for written in newly_written_paths:
            written.unlink(missing_ok=True)
        raise

    for summary in created_assets:
        emit_event(
            job_id,
            "asset.queued",
            {
                "assetId": summary["id"],
                "originalName": summary["originalName"],
                "size": summary["size"],
                "step": "saving",
                "value": 0.05,
            },
        )

    for aid in asset_ids_to_process:
        enqueue_asset_processing(aid)

    total = len(created_assets)
    return {
        "jobId": job_id,
        "status": "running",
        "total": total,
        "assets": created_assets,
        "message": (
            "1 video importado desde la carpeta. Iniciando análisis…"
            if total == 1
            else f"{total} videos importados desde la carpeta. Iniciando análisis…"
        ),
    }


@router.get("")
def list_imports() -> dict[str, Any]:
    with SessionLocal() as session:
        jobs = (
            session.execute(select(Job).where(Job.type == "import").order_by(Job.created_at.desc()).limit(20))
            .scalars()
            .all()
        )
        return {
            "items": [
                {
                    "jobId": j.id,
                    "status": j.status,
                    "progress": j.progress,
                    "total": j.total_items,
                    "done": j.done_items,
                    "failed": j.failed_items,
                    "sequence": j.sequence,
                    "createdAt": j.created_at.isoformat() if j.created_at else None,
                }
                for j in jobs
            ]
        }


@router.get("/{job_id}")
def get_import(job_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        job = session.execute(select(Job).where(Job.id == job_id)).scalar_one_or_none()
        if not job:
            raise HTTPException(status_code=404, detail="Importación no encontrada.")
        assets = (
            session.execute(
                select(Asset).where(Asset.job_id == job_id).order_by(Asset.created_at.asc())
            )
            .scalars()
            .all()
        )
        return {
            "jobId": job.id,
            "status": job.status,
            "progress": job.progress,
            "total": job.total_items,
            "done": job.done_items,
            "failed": job.failed_items,
            "sequence": job.sequence,
            "assets": [_serialize_asset_summary(a) for a in assets],
        }
