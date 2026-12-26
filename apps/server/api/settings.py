from __future__ import annotations

import ctypes
import os
import platform
import shutil
import sys
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import text

from config import REPO_ROOT, get_settings, load_providers_config
from db import db_write_lock, engine
from providers.catalog import (
    CAPABILITY_LABELS,
    PROVIDER_BY_ID,
    serialize_provider_catalog,
    test_provider_connection,
    upsert_env_var,
)
from workers.watcher import configure_watcher, get_watcher_status, scan_watch_dir_once

router = APIRouter(prefix="/settings", tags=["settings"])

VALID_PROFILES = {"local", "cloud", "hybrid"}


class CapabilityConfig(BaseModel):
    primary: str | None = None
    fallback: str | None = None


class ProviderSecretUpdate(BaseModel):
    providerId: str
    apiKey: str | None = None
    baseUrl: str | None = None


class SettingsUpdateRequest(BaseModel):
    profile: str | None = Field(default=None)
    allowCloudForVideoFrames: bool | None = None
    watchDir: str | None = None
    capabilities: dict[str, CapabilityConfig] | None = None
    providerConfig: ProviderSecretUpdate | None = None


class ProviderTestRequest(BaseModel):
    providerId: str
    capability: str = Field(default="text")
    apiKey: str | None = None
    baseUrl: str | None = None


def _env_file_path() -> str:
    custom = os.getenv("MIESTUDIO_ENV_FILE")
    return custom if custom else str(REPO_ROOT / ".env")


def _configured_keys() -> dict[str, bool]:
    """Solo informa si existen claves en el servidor; nunca devuelve valores secretos."""
    return {
        "openai": bool(os.getenv("OPENAI_API_KEY")),
        "anthropic": bool(os.getenv("ANTHROPIC_API_KEY")),
        "gemini": bool(os.getenv("GEMINI_API_KEY")),
        "openrouter": bool(os.getenv("OPENROUTER_API_KEY")),
        "groq": bool(os.getenv("GROQ_API_KEY")),
        "deepgram": bool(os.getenv("DEEPGRAM_API_KEY")),
        "cohere": bool(os.getenv("COHERE_API_KEY")),
        "fal": bool(os.getenv("FAL_KEY")),
    }


def _list_backups() -> list[dict[str, Any]]:
    backup_dir = get_settings().data_dir / "backups"
    if not backup_dir.exists():
        return []
    files = sorted(backup_dir.glob("*.db"), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "filename": p.name,
            "size": p.stat().st_size,
            "createdAt": datetime.fromtimestamp(p.stat().st_mtime).isoformat(),
        }
        for p in files[:10]
    ]


@router.get("")
def get_settings_view() -> dict[str, Any]:
    cfg = load_providers_config()
    return {
        "profile": cfg.get("profile", "hybrid"),
        "capabilities": cfg.get("capabilities", {}),
        "capabilityLabels": CAPABILITY_LABELS,
        "privacy": {
            "allowCloudForVideoFrames": bool(
                cfg.get("privacy", {}).get("allow_cloud_for_video_frames", False)
            )
        },
        "watchDir": str(cfg.get("watch_dir") or ""),
        "watcher": get_watcher_status(),
        "providers": serialize_provider_catalog(),
        "envKeysConfigured": _configured_keys(),
        "backups": _list_backups(),
    }


def _detect_ram_gb() -> float | None:
    try:
        if sys.platform == "win32":
            class _MEMSTATUS(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MEMSTATUS()
            stat.dwLength = ctypes.sizeof(_MEMSTATUS)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat))
            return round(stat.ullTotalPhys / (1024**3), 1)
        pages = os.sysconf("SC_PHYS_PAGES")
        page_size = os.sysconf("SC_PAGE_SIZE")
        return round((pages * page_size) / (1024**3), 1)
    except Exception:
        return None


def _check_ollama() -> tuple[bool, str | None]:
    base = (os.getenv("OLLAMA_BASE_URL") or "http://127.0.0.1:11434").rstrip("/")
    try:
        req = urllib.request.Request(f"{base}/api/tags", method="GET")
        with urllib.request.urlopen(req, timeout=1.2) as resp:
            return resp.status == 200, base
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False, base


def _check_chromium() -> tuple[bool, str | None]:
    from pipelines.renderer import _find_cached_chromium

    cached = _find_cached_chromium()
    if cached:
        return True, cached
    local_bin = shutil.which("chromium") or shutil.which("google-chrome")
    if local_bin:
        return True, local_bin
    try:
        linux_cache = Path.home() / ".cache" / "ms-playwright"
        if linux_cache.exists():
            matches = sorted(linux_cache.glob("chromium-*/chrome-linux*/chrome"), reverse=True)
            if matches:
                return True, str(matches[0])
    except OSError:
        pass
    return False, None


@router.get("/requirements")
def get_system_requirements() -> dict[str, Any]:
    """Asistente inicial: verifica FFmpeg, Chromium, Ollama, OpenCV, disco y RAM."""
    ffmpeg_path = shutil.which("ffmpeg")
    ffprobe_path = shutil.which("ffprobe")
    chromium_ok, chromium_path = _check_chromium()
    ollama_ok, ollama_url = _check_ollama()
    try:
        import cv2  # noqa: F401

        opencv_ok = True
    except Exception:
        opencv_ok = False

    ram_gb = _detect_ram_gb()
    data_dir = get_settings().data_dir
    try:
        disk = shutil.disk_usage(data_dir)
        free_gb = round(disk.free / (1024**3), 1)
    except OSError:
        free_gb = None

    if ram_gb is None:
        rec_model = "Modelo mediano (ej. llama3.2 / qwen2.5:7b) o proveedor en nube"
    elif ram_gb < 10:
        rec_model = "Modelos ligeros (3B–4B) o proveedor en nube para mejor fluidez"
    elif ram_gb < 20:
        rec_model = "Modelos medianos (7B–8B, ej. qwen2.5:7b / llama3.1:8b)"
    else:
        rec_model = "Modelos locales avanzados (14B+) o visión local sin problema"

    from providers.embed import siglip_status
    import importlib.util

    sem = siglip_status()
    whisper_ok = importlib.util.find_spec("faster_whisper") is not None

    checks = [
        {
            "key": "ffmpeg",
            "label": "FFmpeg y ffprobe",
            "ok": bool(ffmpeg_path and ffprobe_path),
            "detail": ffmpeg_path or "No encontrado en PATH",
            "fix": "Instala FFmpeg (Windows: winget install Gyan.FFmpeg · macOS: brew install ffmpeg).",
        },
        {
            "key": "chromium",
            "label": "Chromium (render PNG)",
            "ok": chromium_ok,
            "detail": chromium_path or "No instalado aún",
            "fix": "Ejecuta en apps/server: uv run playwright install chromium",
        },
        {
            "key": "opencv",
            "label": "OpenCV (mejor fotograma)",
            "ok": opencv_ok,
            "detail": "Listo para puntuar nitidez y luz" if opencv_ok else "No disponible (usará modo básico)",
            "fix": "Ejecuta en apps/server: uv sync",
        },
        {
            "key": "ollama",
            "label": "Ollama (IA local opcional)",
            "ok": ollama_ok,
            "detail": f"Conectado en {ollama_url}" if ollama_ok else f"No detectado en {ollama_url} (opcional si usas nube)",
            "fix": "Instala Ollama desde ollama.com o configura un proveedor en la nube arriba.",
        },
        {
            "key": "siglip",
            "label": "Búsqueda inteligente (por significado)",
            "ok": bool(sem["active"]),
            "detail": str(sem["label"]),
            "fix": str(sem["hint"]),
        },
        {
            "key": "faster_whisper",
            "label": "Transcripción local de audio",
            "ok": whisper_ok,
            "detail": "Instalada y lista" if whisper_ok else "No instalada (opcional)",
            "fix": "Para transcribir en tu equipo instala el extra opcional de transcripción o usa un proveedor en la nube.",
        },
    ]
    return {
        "os": platform.system(),
        "python": platform.python_version(),
        "ramGb": ram_gb,
        "diskFreeGb": free_gb,
        "recommendedModel": rec_model,
        "checks": checks,
    }


@router.post("/watch/scan")
def trigger_watch_scan() -> dict[str, Any]:
    return scan_watch_dir_once(require_stability=False)


def _validate_base_url(raw_url: str, *, allow_local_scheme: bool = False) -> str:
    clean = raw_url.strip().rstrip("/")
    if not clean:
        return ""
    if allow_local_scheme and clean.startswith("local://"):
        return clean
    if not (clean.startswith("http://") or clean.startswith("https://")):
        raise HTTPException(
            status_code=400,
            detail="La URL de la API debe comenzar con http:// o https://.",
        )
    return clean


@router.post("/providers/test")
def test_provider(body: ProviderTestRequest) -> dict[str, Any]:
    if body.providerId not in PROVIDER_BY_ID:
        raise HTTPException(status_code=400, detail="Proveedor no reconocido.")
    validated_url = None
    if body.baseUrl and body.baseUrl.strip():
        validated_url = _validate_base_url(
            body.baseUrl,
            allow_local_scheme=(body.providerId == "local"),
        )
    return test_provider_connection(
        body.providerId,
        body.capability,
        api_key=body.apiKey,
        base_url=validated_url,
    )


@router.delete("/providers/{provider_id}/key")
def delete_provider_key(provider_id: str) -> dict[str, Any]:
    spec = PROVIDER_BY_ID.get(provider_id)
    if not spec or not spec.env_key:
        raise HTTPException(status_code=400, detail="Este proveedor no usa clave API.")
    upsert_env_var(_env_file_path(), spec.env_key, "")
    view = get_settings_view()
    view["message"] = f"Clave de {spec.name} eliminada."
    return view


@router.put("")
def update_settings(body: SettingsUpdateRequest) -> dict[str, Any]:
    target = get_settings().providers_config_path
    cfg = load_providers_config(target)

    if body.profile is not None:
        if body.profile not in VALID_PROFILES:
            raise HTTPException(status_code=400, detail="Perfil inválido. Usa local, cloud o hybrid.")
        cfg["profile"] = body.profile

    if body.allowCloudForVideoFrames is not None:
        privacy = dict(cfg.get("privacy") or {})
        privacy["allow_cloud_for_video_frames"] = bool(body.allowCloudForVideoFrames)
        cfg["privacy"] = privacy

    watch_dir_updated = False
    if body.watchDir is not None:
        cleaned_watch = body.watchDir.strip()
        if cleaned_watch:
            watch_path = Path(cleaned_watch)
            if not watch_path.exists() or not watch_path.is_dir():
                raise HTTPException(
                    status_code=400,
                    detail="La carpeta vigilada no existe o no es una carpeta válida.",
                )
            cfg["watch_dir"] = str(watch_path.resolve())
        else:
            cfg["watch_dir"] = ""
        watch_dir_updated = True

    if body.providerConfig is not None:
        spec = PROVIDER_BY_ID.get(body.providerConfig.providerId)
        if not spec:
            raise HTTPException(status_code=400, detail="Proveedor no reconocido.")
        env_path = _env_file_path()
        new_api_key = body.providerConfig.apiKey.strip() if body.providerConfig.apiKey else ""
        clean_url = ""
        if body.providerConfig.baseUrl is not None and spec.base_url_env:
            clean_url = _validate_base_url(
                body.providerConfig.baseUrl,
                allow_local_scheme=(spec.id == "local"),
            )
            saved_url = (os.getenv(spec.base_url_env) or spec.default_base_url).rstrip("/")
            has_saved_key = bool(spec.env_key and os.getenv(spec.env_key))
            if clean_url and clean_url != saved_url and has_saved_key and not new_api_key:
                raise HTTPException(
                    status_code=400,
                    detail=f"Al cambiar la URL de {spec.name}, por seguridad vuelve a ingresar la API key.",
                )
        if new_api_key and spec.env_key:
            upsert_env_var(env_path, spec.env_key, new_api_key)
        if clean_url and spec.base_url_env:
            upsert_env_var(env_path, spec.base_url_env, clean_url)

    if body.capabilities is not None:
        caps = dict(cfg.get("capabilities") or {})
        for key, val in body.capabilities.items():
            entry: dict[str, str] = {}
            if val.primary:
                entry["primary"] = val.primary.strip()
            if val.fallback:
                entry["fallback"] = val.fallback.strip()
            caps[key] = entry
        cfg["capabilities"] = caps

    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(cfg, fh, allow_unicode=True, sort_keys=False)

    if watch_dir_updated:
        configure_watcher(str(cfg.get("watch_dir") or ""))

    view = get_settings_view()
    if watch_dir_updated:
        view["message"] = (
            "Carpeta vigilada activada."
            if cfg.get("watch_dir")
            else "Carpeta vigilada desactivada."
        )
    elif body.providerConfig is not None:
        spec_name = PROVIDER_BY_ID[body.providerConfig.providerId].name
        view["message"] = f"Configuración guardada con {spec_name}."
    elif body.profile is not None:
        labels = {"local": "Local", "cloud": "Nube", "hybrid": "Mixto"}
        view["message"] = f"Modo cambiado a {labels.get(body.profile, body.profile)}."
    elif body.allowCloudForVideoFrames is not None:
        view["message"] = (
            "Envío de fotogramas a la nube activado."
            if body.allowCloudForVideoFrames
            else "Privacidad reforzada: los fotogramas se quedan en tu equipo."
        )
    else:
        view["message"] = "Ajustes guardados correctamente."
    return view


@router.post("/backup")
def create_database_backup() -> dict[str, Any]:
    """Crea una copia de seguridad consistente en caliente usando VACUUM INTO (Sección 6)."""
    backup_dir = get_settings().data_dir / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    dest = (backup_dir / f"miestudio_{timestamp}.db").resolve()
    counter = 1
    while dest.exists():
        dest = (backup_dir / f"miestudio_{timestamp}_{counter}.db").resolve()
        counter += 1

    dest_sql = dest.as_posix().replace("'", "''")
    with db_write_lock:
        with engine.connect() as conn:
            conn.execute(text(f"VACUUM INTO '{dest_sql}'"))

    return {
        "ok": True,
        "filename": dest.name,
        "size": dest.stat().st_size,
        "backups": _list_backups(),
        "message": f"Copia de seguridad creada ({dest.name}).",
    }
