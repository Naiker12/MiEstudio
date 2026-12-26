from __future__ import annotations

import base64
import json
import logging
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, TypeVar

from pydantic import BaseModel

from config import load_providers_config
from providers.catalog import PROVIDER_BY_ID
from providers.rate_limit import (
    format_rate_limit_message,
    get_active_cooldown,
    record_rate_limit,
)

logger = logging.getLogger("miestudio.ai")

T = TypeVar("T", bound=BaseModel)


PROVIDER_ALIASES: dict[str, str] = {
    "google": "gemini",
    "claude": "anthropic",
}


def parse_provider_ref(ref: str | None) -> tuple[str | None, str | None]:
    if not ref or "/" not in ref:
        return None, None
    idx = ref.index("/")
    raw_id = ref[:idx].strip().lower()
    return PROVIDER_ALIASES.get(raw_id, raw_id), ref[idx + 1 :].strip()


def _extract_json_block(raw: str) -> str:
    text = raw.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        return fence.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        return text[start : end + 1]
    return text


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: float = 25.0) -> dict[str, Any]:
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _provider_credentials(provider_id: str) -> tuple[str | None, str | None]:
    spec = PROVIDER_BY_ID.get(provider_id)
    if not spec:
        return None, None
    base_url = (
        (os.getenv(spec.base_url_env) if spec.base_url_env else None)
        or spec.default_base_url
    ).rstrip("/")
    api_key = os.getenv(spec.env_key) if spec.env_key else None
    if spec.requires_api_key and not api_key:
        return None, None
    return base_url, api_key


def _call_single_provider(
    provider_id: str,
    model_id: str,
    system: str,
    user: str,
    frames: list[Path] | None = None,
    timeout: float = 25.0,
) -> str:
    base_url, api_key = _provider_credentials(provider_id)
    if not base_url:
        raise RuntimeError(f"Proveedor {provider_id} no configurado.")

    img_paths = [p for p in (frames or []) if p.is_file()][:3]

    if provider_id in ("openai", "openrouter", "groq", "custom"):
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        if img_paths:
            user_content: Any = [{"type": "text", "text": user}]
            for p in img_paths:
                b64 = base64.b64encode(p.read_bytes()).decode("ascii")
                user_content.append(
                    {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{b64}"}}
                )
        else:
            user_content = user
        body: dict[str, Any] = {
            "model": model_id,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.3,
        }
        if provider_id in ("openai", "groq"):
            body["response_format"] = {"type": "json_object"}
        resp = _post_json(f"{base_url}/chat/completions", body, headers, timeout=timeout)
        return str(resp["choices"][0]["message"]["content"])

    if provider_id == "anthropic":
        headers = {
            "x-api-key": str(api_key),
            "anthropic-version": "2023-06-01",
        }
        content_blocks: list[dict[str, Any]] = []
        for p in img_paths:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            content_blocks.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": "image/jpeg", "data": b64},
                }
            )
        content_blocks.append({"type": "text", "text": user})
        resp = _post_json(
            f"{base_url}/messages",
            {
                "model": model_id,
                "max_tokens": 1200,
                "system": system,
                "messages": [{"role": "user", "content": content_blocks}],
            },
            headers,
            timeout=timeout,
        )
        return str(resp["content"][0]["text"])

    if provider_id == "gemini":
        parts: list[dict[str, Any]] = [{"text": f"{system}\n\n{user}"}]
        for p in img_paths:
            b64 = base64.b64encode(p.read_bytes()).decode("ascii")
            parts.append({"inline_data": {"mime_type": "image/jpeg", "data": b64}})
        resp = _post_json(
            f"{base_url}/models/{model_id}:generateContent?key={api_key}",
            {
                "contents": [{"parts": parts}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.3},
            },
            {},
            timeout=timeout,
        )
        return str(resp["candidates"][0]["content"]["parts"][0]["text"])

    if provider_id == "ollama":
        msg: dict[str, Any] = {"role": "user", "content": user}
        if img_paths:
            msg["images"] = [
                base64.b64encode(p.read_bytes()).decode("ascii") for p in img_paths
            ]
        resp = _post_json(
            f"{base_url}/api/chat",
            {
                "model": model_id,
                "stream": False,
                "format": "json",
                "messages": [{"role": "system", "content": system}, msg],
            },
            {},
            timeout=timeout,
        )
        return str(resp["message"]["content"])

    raise RuntimeError(f"Proveedor no soportado para chat/visión: {provider_id}")


def candidate_providers_for(capability: str, *, allow_frames: bool = False) -> list[tuple[str, str]]:
    """Devuelve [(provider_id, model_id)] respetando profile y privacidad de fotogramas."""
    cfg = load_providers_config()
    profile = str(cfg.get("profile") or "hybrid")
    allow_cloud_frames = bool(cfg.get("privacy", {}).get("allow_cloud_for_video_frames", False))
    cap_cfg = cfg.get("capabilities", {}).get(capability, {}) or {}

    out: list[tuple[str, str]] = []
    for slot in ("primary", "fallback"):
        pid, mid = parse_provider_ref(cap_cfg.get(slot))
        if not pid or not mid:
            continue
        spec = PROVIDER_BY_ID.get(pid)
        if not spec:
            continue
        if profile == "local" and spec.kind == "cloud":
            continue
        if profile == "cloud" and spec.kind == "local":
            continue
        if allow_frames and spec.kind == "cloud" and not allow_cloud_frames:
            continue
        out.append((pid, mid))
    return out


def _redact_secret(text: str, provider_id: str) -> str:
    spec = PROVIDER_BY_ID.get(provider_id)
    if spec and spec.env_key:
        secret = os.getenv(spec.env_key)
        if secret:
            text = text.replace(secret, "***")
    return text


def _friendly_ai_error(exc: Exception, provider_id: str, capability: str = "") -> str:
    spec = PROVIDER_BY_ID.get(provider_id)
    label = spec.name if spec else provider_id
    if isinstance(exc, urllib.error.HTTPError):
        if exc.code in (401, 403):
            return f"{label} rechazó la clave API."
        if exc.code == 404:
            return f"No se encontró el modelo o dirección de {label}."
        if exc.code == 429:
            return f"{label} alcanzó el límite de peticiones."
        return f"{label} respondió con error ({exc.code})."
    if isinstance(exc, (TimeoutError, urllib.error.URLError)):
        return f"No se pudo conectar con {label}."
    msg = str(exc)
    if "no configurado" in msg.lower():
        return f"{label} no tiene clave configurada."
    return f"La respuesta de {label} no tuvo el formato esperado."


def call_structured_json_with_meta(
    capability: str,
    system: str,
    user: str,
    schema: type[T],
    *,
    frames: list[Path] | None = None,
    timeout: float = 20.0,
) -> tuple[T | None, str | None, str | None]:
    """Intenta primary -> fallback devolviendo (objeto, 'provider/model', motivo_error)."""
    has_frames = bool(frames)
    candidates = candidate_providers_for(capability, allow_frames=has_frames)
    if not candidates:
        raw_candidates = candidate_providers_for(capability, allow_frames=False)
        if has_frames and raw_candidates:
            return None, None, "El envío de fotogramas a la nube está desactivado por privacidad."
        return None, None, None

    schema_hint = json.dumps(schema.model_json_schema(), ensure_ascii=False)
    full_system = (
        f"{system}\n"
        "Responde ÚNICAMENTE con un objeto JSON válido que cumpla este esquema:\n"
        f"{schema_hint}"
    )

    reasons: list[str] = []
    for pid, mid in candidates:
        spec = PROVIDER_BY_ID.get(pid)
        label = spec.name if spec else pid
        active_cd = get_active_cooldown(pid, mid)
        if active_cd is not None:
            entry, remaining = active_cd
            msg = format_rate_limit_message(label, capability, entry.info, remaining_s=remaining)
            reasons.append(msg.rstrip("."))
            continue

        try:
            raw = _call_single_provider(pid, mid, full_system, user, frames=frames, timeout=timeout)
            cleaned = _extract_json_block(raw)
            parsed = schema.model_validate_json(cleaned)
            return parsed, f"{pid}/{mid}", None
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                rl_info = record_rate_limit(pid, mid, exc, capability)
                logger.warning(
                    "Límite 429 en IA (%s %s/%s): scope=%s retry=%.1fs quotaId=%s",
                    capability,
                    pid,
                    mid,
                    rl_info.scope,
                    rl_info.retry_after_s,
                    rl_info.quota_id or "-",
                )
                reasons.append(format_rate_limit_message(label, capability, rl_info).rstrip("."))
                continue
            safe_detail = _redact_secret(str(exc), pid)[:200]
            logger.warning(
                "Fallo al llamar IA (%s %s/%s): %s",
                capability,
                pid,
                mid,
                safe_detail,
            )
            reasons.append(_friendly_ai_error(exc, pid, capability).rstrip("."))
        except Exception as exc:  # noqa: BLE001
            safe_detail = _redact_secret(str(exc), pid)[:200]
            logger.warning(
                "Fallo al llamar IA (%s %s/%s): %s",
                capability,
                pid,
                mid,
                safe_detail,
            )
            reasons.append(_friendly_ai_error(exc, pid, capability).rstrip("."))

    combined = " · ".join(dict.fromkeys(reasons)) if reasons else "No se obtuvo respuesta de la IA"
    return None, None, combined


def call_structured_json(
    capability: str,
    system: str,
    user: str,
    schema: type[T],
    *,
    frames: list[Path] | None = None,
    timeout: float = 20.0,
) -> tuple[T | None, str | None]:
    """Intenta primary -> fallback devolviendo (objeto Pydantic, 'provider/model') o (None, None)."""
    parsed, source, _err = call_structured_json_with_meta(
        capability,
        system,
        user,
        schema,
        frames=frames,
        timeout=timeout,
    )
    return parsed, source
