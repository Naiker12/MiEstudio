from __future__ import annotations

import os
from datetime import datetime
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
        "providers": serialize_provider_catalog(),
        "envKeysConfigured": _configured_keys(),
        "backups": _list_backups(),
    }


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

    if body.providerConfig is not None:
        spec = PROVIDER_BY_ID.get(body.providerConfig.providerId)
        if not spec:
            raise HTTPException(status_code=400, detail="Proveedor no reconocido.")
        env_path = _env_file_path()
        if body.providerConfig.apiKey is not None and body.providerConfig.apiKey.strip() and spec.env_key:
            upsert_env_var(env_path, spec.env_key, body.providerConfig.apiKey.strip())
        if body.providerConfig.baseUrl is not None and spec.base_url_env:
            clean_url = _validate_base_url(body.providerConfig.baseUrl)
            if clean_url:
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

    view = get_settings_view()
    if body.providerConfig is not None:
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
