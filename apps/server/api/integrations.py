from __future__ import annotations

import base64
import hashlib
import json
import logging
import os
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Asset, Job
from workers.runner import enqueue_asset_processing

router = APIRouter(prefix="/integrations", tags=["integrations"])
logger = logging.getLogger("miestudio.integrations")

CANVA_AUTHORIZE_URL = "https://www.canva.com/api/oauth/authorize"
CANVA_TOKEN_URL = "https://api.canva.com/rest/v1/oauth/token"
CANVA_IMPORTS_URL = "https://api.canva.com/rest/v1/imports"
CANVA_SCOPES = "design:content:write"

GDRIVE_AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GDRIVE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GDRIVE_FILES_URL = "https://www.googleapis.com/drive/v3/files"
GDRIVE_SCOPES = "https://www.googleapis.com/auth/drive.file"

ALLOWED_VIDEO_MIMES = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/webm": ".webm",
    "video/x-matroska": ".mkv",
}
MAX_DRIVE_FILE_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB

# Estado PKCE efímero en memoria (solo servidor local)
_pkce_states: dict[str, dict[str, Any]] = {}


def _token_store_path() -> Path:
    d = get_settings().data_dir / "integrations"
    d.mkdir(parents=True, exist_ok=True)
    return d / "tokens.json"


def _load_tokens() -> dict[str, Any]:
    path = _token_store_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_tokens(data: dict[str, Any]) -> None:
    path = _token_store_path()
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _new_pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _canva_config() -> dict[str, str]:
    return {
        "client_id": os.getenv("CANVA_CLIENT_ID", "").strip(),
        "client_secret": os.getenv("CANVA_CLIENT_SECRET", "").strip(),
        "redirect_uri": os.getenv(
            "CANVA_REDIRECT_URI", "http://127.0.0.1:8000/integrations/canva/callback"
        ).strip(),
    }


def _gdrive_config() -> dict[str, str]:
    return {
        "client_id": os.getenv("GOOGLE_CLIENT_ID", "").strip(),
        "client_secret": os.getenv("GOOGLE_CLIENT_SECRET", "").strip(),
        "picker_app_id": os.getenv("GOOGLE_PICKER_APP_ID", "").strip(),
        "redirect_uri": os.getenv(
            "GOOGLE_REDIRECT_URI", "http://localhost:8000/integrations/gdrive/callback"
        ).strip(),
    }


def _http_request_json(
    url: str,
    *,
    method: str = "GET",
    data: bytes | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 30.0,
    retries: int = 2,
) -> dict[str, Any]:
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=dict(headers or {}), method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            last_exc = exc
            if exc.code in (429, 503) and attempt < retries:
                time.sleep(0.8 * (2**attempt))
                continue
            raise
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            raise
    assert last_exc is not None
    raise last_exc


def _encode_canva_title_base64(title: str) -> str:
    clean = " ".join((title or "MiEstudio").split()).strip()
    if not clean:
        clean = "MiEstudio"
    # Límite oficial de Canva: máximo 50 caracteres sin codificar
    clipped = clean[:50]
    return base64.b64encode(clipped.encode("utf-8")).decode("ascii")


def _cleanup_expired_states() -> None:
    now = time.monotonic()
    expired = [k for k, v in _pkce_states.items() if now - float(v.get("ts", 0)) > 600]
    for k in expired:
        _pkce_states.pop(k, None)


class DriveImportSelectedRequest(BaseModel):
    fileIds: list[str] = Field(..., min_length=1, max_length=25)


@router.get("/status")
def integrations_status() -> dict[str, Any]:
    canva = _canva_config()
    gdrive = _gdrive_config()
    tokens = _load_tokens()
    return {
        "canva": {
            "configured": bool(canva["client_id"] and canva["client_secret"]),
            "connected": bool(tokens.get("canva", {}).get("access_token")),
            "redirectUri": canva["redirect_uri"],
            "scopes": [CANVA_SCOPES],
            "rateLimitHint": "20 importaciones/min por usuario en Canva Connect.",
        },
        "gdrive": {
            "configured": bool(gdrive["client_id"] and gdrive["client_secret"]),
            "pickerConfigured": bool(gdrive["picker_app_id"]),
            "connected": bool(tokens.get("gdrive", {}).get("access_token")),
            "redirectUri": gdrive["redirect_uri"],
            "scopes": [GDRIVE_SCOPES],
            "note": "Scope no sensible drive.file (solo archivos que tú eliges con el selector).",
        },
        "dropbox": {
            "configured": False,
            "available": False,
            "note": "Desactivado por ahora hasta habilitar su integración dedicada.",
        },
        "mobileLan": {
            "enabled": False,
            "note": "Acceso desde el celular desactivado mientras no exista contraseña o token de un solo uso.",
        },
    }


@router.post("/canva/auth/start")
def canva_auth_start() -> dict[str, Any]:
    cfg = _canva_config()
    if not (cfg["client_id"] and cfg["client_secret"]):
        raise HTTPException(
            status_code=503,
            detail="Canva Connect no está configurado. Agrega CANVA_CLIENT_ID y CANVA_CLIENT_SECRET en .env o usa «Descargar para Canva».",
        )
    if "localhost" in cfg["redirect_uri"].lower():
        raise HTTPException(
            status_code=400,
            detail="Canva no acepta 'localhost' literal como redirección. Usa http://127.0.0.1:8000/integrations/canva/callback.",
        )
    _cleanup_expired_states()
    verifier, challenge = _new_pkce_pair()
    state = secrets.token_urlsafe(24)
    _pkce_states[state] = {"provider": "canva", "verifier": verifier, "ts": time.monotonic()}
    params = urllib.parse.urlencode(
        {
            "client_id": cfg["client_id"],
            "redirect_uri": cfg["redirect_uri"],
            "response_type": "code",
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "scope": CANVA_SCOPES,
            "state": state,
        }
    )
    return {"authorizeUrl": f"{CANVA_AUTHORIZE_URL}?{params}", "state": state}


@router.get("/canva/callback")
def canva_auth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    if error:
        return HTMLResponse(f"<h2>Conexión con Canva cancelada ({error})</h2>", status_code=400)
    entry = _pkce_states.pop(state or "", None)
    if not code or not entry or entry.get("provider") != "canva":
        return HTMLResponse("<h2>Enlace de autorización inválido o expirado.</h2>", status_code=400)
    cfg = _canva_config()
    basic = base64.b64encode(f"{cfg['client_id']}:{cfg['client_secret']}".encode("utf-8")).decode("ascii")
    form = urllib.parse.urlencode(
        {
            "grant_type": "authorization_code",
            "code_verifier": entry["verifier"],
            "code": code,
            "redirect_uri": cfg["redirect_uri"],
        }
    ).encode("utf-8")
    try:
        tok = _http_request_json(
            CANVA_TOKEN_URL,
            method="POST",
            data=form,
            headers={
                "Authorization": f"Basic {basic}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo token Canva: %s", type(exc).__name__)
        return HTMLResponse("<h2>No se pudo completar la conexión con Canva.</h2>", status_code=502)

    tokens = _load_tokens()
    tokens["canva"] = {
        "access_token": tok.get("access_token"),
        "refresh_token": tok.get("refresh_token"),
        "expires_in": tok.get("expires_in"),
    }
    _save_tokens(tokens)
    return HTMLResponse("<h2>Canva conectado correctamente. Ya puedes cerrar esta pestaña.</h2>")


@router.post("/canva/disconnect")
def canva_disconnect() -> dict[str, Any]:
    tokens = _load_tokens()
    tokens.pop("canva", None)
    _save_tokens(tokens)
    return {"disconnected": True, "message": "Canva desconectado."}


@router.post("/canva/import")
async def canva_import_pptx(
    file: UploadFile = File(...),
    title: str = Form(default="MiEstudio carrusel"),
) -> dict[str, Any]:
    tokens = _load_tokens()
    access_token = (tokens.get("canva") or {}).get("access_token")
    if not access_token:
        await file.close()
        raise HTTPException(
            status_code=503,
            detail="Canva Connect no está conectado todavía. Configura tus claves en Ajustes o usa «Descargar para Canva».",
        )

    raw_bytes = await file.read(100 * 1024 * 1024 + 1)
    await file.close()
    if not raw_bytes or len(raw_bytes) > 100 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="El archivo PPTX debe pesar menos de 100 MB.")

    metadata = json.dumps(
        {
            "title_base64": _encode_canva_title_base64(title),
            "mime_type": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        }
    )
    try:
        started = _http_request_json(
            CANVA_IMPORTS_URL,
            method="POST",
            data=raw_bytes,
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/octet-stream",
                "Import-Metadata": metadata,
            },
            timeout=60.0,
        )
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise HTTPException(
                status_code=429,
                detail="Canva alcanzó el límite de 20 importaciones por minuto. Espera un momento e inténtalo de nuevo.",
            ) from exc
        if exc.code in (401, 403):
            raise HTTPException(
                status_code=401,
                detail="La sesión de Canva venció. Reconecta tu cuenta en Ajustes → Conexiones.",
            ) from exc
        raise HTTPException(status_code=502, detail="Canva no pudo iniciar la importación del PPTX.") from exc

    job = started.get("job") or {}
    job_id = job.get("id")
    if not job_id:
        raise HTTPException(status_code=502, detail="Canva no devolvió un identificador de importación.")

    # Polling breve hasta 10 intentos
    final_job = job
    for _ in range(10):
        status = final_job.get("status")
        if status in ("success", "failed"):
            break
        time.sleep(1.0)
        polled = _http_request_json(
            f"{CANVA_IMPORTS_URL}/{urllib.parse.quote(str(job_id))}",
            headers={"Authorization": f"Bearer {access_token}"},
        )
        final_job = polled.get("job") or final_job

    if final_job.get("status") == "failed":
        raise HTTPException(status_code=502, detail="Canva reportó un error al convertir el diseño.")

    designs = (final_job.get("result") or {}).get("designs") or []
    edit_url = (designs[0].get("urls") or {}).get("edit_url") if designs else None
    return {
        "jobId": job_id,
        "status": final_job.get("status"),
        "editUrl": edit_url,
        "message": "Carrusel enviado a Canva correctamente." if edit_url else "Importación iniciada en Canva.",
    }


@router.post("/gdrive/auth/start")
def gdrive_auth_start() -> dict[str, Any]:
    cfg = _gdrive_config()
    if not (cfg["client_id"] and cfg["client_secret"]):
        raise HTTPException(
            status_code=503,
            detail="Google Drive no está configurado. Agrega GOOGLE_CLIENT_ID y GOOGLE_CLIENT_SECRET en .env.",
        )
    _cleanup_expired_states()
    verifier, challenge = _new_pkce_pair()
    state = secrets.token_urlsafe(24)
    _pkce_states[state] = {"provider": "gdrive", "verifier": verifier, "ts": time.monotonic()}
    params = urllib.parse.urlencode(
        {
            "client_id": cfg["client_id"],
            "redirect_uri": cfg["redirect_uri"],
            "response_type": "code",
            "scope": GDRIVE_SCOPES,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "offline",
            "prompt": "consent",
            "state": state,
        }
    )
    return {"authorizeUrl": f"{GDRIVE_AUTHORIZE_URL}?{params}", "state": state}


@router.get("/gdrive/callback")
def gdrive_auth_callback(
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
) -> HTMLResponse:
    if error:
        return HTMLResponse(f"<h2>Conexión con Google Drive cancelada ({error})</h2>", status_code=400)
    entry = _pkce_states.pop(state or "", None)
    if not code or not entry or entry.get("provider") != "gdrive":
        return HTMLResponse("<h2>Enlace de autorización inválido o expirado.</h2>", status_code=400)
    cfg = _gdrive_config()
    form = urllib.parse.urlencode(
        {
            "client_id": cfg["client_id"],
            "client_secret": cfg["client_secret"],
            "code": code,
            "code_verifier": entry["verifier"],
            "grant_type": "authorization_code",
            "redirect_uri": cfg["redirect_uri"],
        }
    ).encode("utf-8")
    try:
        tok = _http_request_json(
            GDRIVE_TOKEN_URL,
            method="POST",
            data=form,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Fallo token Google Drive: %s", type(exc).__name__)
        return HTMLResponse("<h2>No se pudo completar la conexión con Google Drive.</h2>", status_code=502)

    tokens = _load_tokens()
    tokens["gdrive"] = {
        "access_token": tok.get("access_token"),
        "refresh_token": tok.get("refresh_token"),
        "expires_in": tok.get("expires_in"),
    }
    _save_tokens(tokens)
    return HTMLResponse("<h2>Google Drive conectado correctamente. Ya puedes cerrar esta pestaña.</h2>")


@router.post("/gdrive/disconnect")
def gdrive_disconnect() -> dict[str, Any]:
    tokens = _load_tokens()
    tokens.pop("gdrive", None)
    _save_tokens(tokens)
    return {"disconnected": True, "message": "Google Drive desconectado."}


def _download_gdrive_stream(file_id: str, access_token: str, dest: Path) -> tuple[str, int]:
    """Descarga un archivo de Drive en streaming con backoff exponencial."""
    meta = _http_request_json(
        f"{GDRIVE_FILES_URL}/{urllib.parse.quote(file_id)}?fields=name,mimeType,size",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    mime = str(meta.get("mimeType") or "")
    if mime not in ALLOWED_VIDEO_MIMES:
        raise HTTPException(
            status_code=400,
            detail=f"El archivo «{meta.get('name', file_id)}» no es un video soportado.",
        )
    raw_size = int(meta.get("size") or 0)
    if raw_size > MAX_DRIVE_FILE_BYTES:
        raise HTTPException(
            status_code=400,
            detail=f"El archivo «{meta.get('name', file_id)}» supera el límite de 2 GB.",
        )

    ext = ALLOWED_VIDEO_MIMES[mime]
    safe_name = Path(str(meta.get("name") or f"drive_{file_id}{ext}")).name
    if not safe_name.lower().endswith(ext):
        safe_name = f"{Path(safe_name).stem}{ext}"

    url = f"{GDRIVE_FILES_URL}/{urllib.parse.quote(file_id)}?alt=media"
    for attempt in range(3):
        req = urllib.request.Request(url, headers={"Authorization": f"Bearer {access_token}"})
        try:
            total = 0
            hasher = hashlib.sha256()
            tmp = dest.with_suffix(".part")
            with urllib.request.urlopen(req, timeout=120.0) as resp, open(tmp, "wb") as out:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_DRIVE_FILE_BYTES:
                        tmp.unlink(missing_ok=True)
                        raise HTTPException(status_code=400, detail="El video supera el límite de 2 GB.")
                    hasher.update(chunk)
                    out.write(chunk)
            tmp.replace(dest)
            return hasher.hexdigest(), total
        except urllib.error.HTTPError as exc:
            if exc.code in (429, 403) and attempt < 2:
                time.sleep(0.8 * (2**attempt))
                continue
            raise HTTPException(status_code=502, detail="Google Drive rechazó o limitó la descarga.") from exc
    raise HTTPException(status_code=502, detail="No se pudo descargar el archivo desde Google Drive.")


@router.post("/gdrive/import-selected")
def gdrive_import_selected(body: DriveImportSelectedRequest) -> dict[str, Any]:
    tokens = _load_tokens()
    access_token = (tokens.get("gdrive") or {}).get("access_token")
    if not access_token:
        raise HTTPException(
            status_code=503,
            detail="Google Drive no está conectado. Conéctalo en Ajustes → Conexiones.",
        )
    originals_dir = get_settings().data_dir / "originals"
    originals_dir.mkdir(parents=True, exist_ok=True)

    asset_ids: list[str] = []
    with db_write_lock:
        with SessionLocal() as session:
            job = Job(type="import", status="running", total_items=len(body.fileIds), done_items=0)
            session.add(job)
            session.flush()
            job_id = job.id
            for fid in body.fileIds:
                dest = originals_dir / f"gdrive_{secrets.token_hex(8)}.mp4"
                sha, size = _download_gdrive_stream(fid, access_token, dest)
                asset = Asset(
                    job_id=job_id,
                    original_name=dest.name,
                    mime_type="video/mp4",
                    path=str(dest),
                    sha256=sha,
                    size=size,
                    status="queued",
                    current_step="saving",
                    title=f"Clip de Drive {fid[:6]}",
                )
                session.add(asset)
                session.flush()
                asset_ids.append(asset.id)
            session.commit()

    for aid in asset_ids:
        enqueue_asset_processing(aid)
    return {
        "jobId": job_id,
        "assetIds": asset_ids,
        "message": f"{len(asset_ids)} {'video importado' if len(asset_ids) == 1 else 'videos importados'} desde Google Drive.",
    }
