from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from config import get_settings

router = APIRouter(prefix="/media", tags=["media"])

ALLOWED_BUCKETS = {
    "thumbs",
    "proxies",
    "originals",
    "renders",
    "brands",
    "attachments",
    "generated",
    "templates",
    "clips",
}


@router.get("/{bucket}/{filename}")
def serve_media_file(bucket: str, filename: str) -> FileResponse:
    if bucket not in ALLOWED_BUCKETS:
        raise HTTPException(status_code=404, detail="Recurso no encontrado.")
    # Evitar path traversal estrictamente
    safe_name = Path(filename).name
    if safe_name != filename or ".." in filename or "/" in filename or "\\" in filename:
        raise HTTPException(status_code=400, detail="Nombre de archivo inválido.")

    base_dir = (get_settings().data_dir / bucket).resolve()
    target = (base_dir / safe_name).resolve()
    if not str(target).startswith(str(base_dir)) or not target.is_file():
        raise HTTPException(status_code=404, detail="Archivo no encontrado.")

    return FileResponse(target)
