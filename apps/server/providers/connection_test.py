from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from providers.classify import classify_model, sort_classified
from providers.registry import CAPABILITY_LABELS, PROVIDER_BY_ID


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 7.0) -> Any:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def _friendly_http_error(exc: urllib.error.HTTPError, provider_name: str) -> str:
    if exc.code in (401, 403):
        return f"API key rechazada por {provider_name} (HTTP {exc.code}). Revisa tu clave."
    if exc.code == 404:
        return f"Endpoint no encontrado en {provider_name} (HTTP 404). Revisa la URL de la API."
    if exc.code == 429:
        return f"Límite de peticiones alcanzado en {provider_name} (HTTP 429)."
    return f"{provider_name} respondió HTTP {exc.code}."


def test_provider_connection(
    provider_id: str,
    capability: str,
    *,
    api_key: str | None = None,
    base_url: str | None = None,
) -> dict[str, Any]:
    """Prueba la conexión REAL sin guardar nada y devuelve los modelos clasificados."""
    spec = PROVIDER_BY_ID.get(provider_id)
    if not spec:
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": 0,
            "message": f"Proveedor desconocido: {provider_id}",
            "models": [],
        }

    saved_url = (
        (os.getenv(spec.base_url_env) if spec.base_url_env else None)
        or spec.default_base_url
    ).rstrip("/")
    raw_base_url = base_url.strip() if base_url else ""
    resolved_url = (raw_base_url or saved_url).rstrip("/")
    clean_api_key = api_key.strip() if api_key else ""
    if clean_api_key:
        resolved_key = clean_api_key
    elif not raw_base_url or resolved_url == saved_url:
        resolved_key = os.getenv(spec.env_key) if spec.env_key else None
    else:
        resolved_key = None

    changed_url_without_key = not clean_api_key and bool(raw_base_url) and resolved_url != saved_url
    if spec.requires_api_key and not resolved_key:
        msg = (
            f"Cambiaste la URL de {spec.name}. Por seguridad, vuelve a ingresar la API key antes de probar."
            if changed_url_without_key and spec.env_key and os.getenv(spec.env_key)
            else f"Ingresa la API key de {spec.name} para probar la conexión."
        )
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": 0,
            "message": msg,
            "models": [],
        }

    started = time.perf_counter()
    raw_models: list[tuple[str, dict[str, Any] | None]] = []

    try:
        if provider_id == "ollama":
            data = _http_get_json(f"{resolved_url}/api/tags", timeout=5.0)
            for item in data.get("models") or []:
                name = str(item.get("name") or item.get("model") or "").strip()
                if name:
                    raw_models.append((name, item))

        elif provider_id == "comfyui":
            _http_get_json(f"{resolved_url}/system_stats", timeout=5.0)
            try:
                info = _http_get_json(f"{resolved_url}/object_info/CheckpointLoaderSimple", timeout=5.0)
                ckpts = (
                    info.get("CheckpointLoaderSimple", {})
                    .get("input", {})
                    .get("required", {})
                    .get("ckpt_name", [[]])[0]
                )
                for ck in ckpts or []:
                    raw_models.append((str(ck), None))
            except Exception:
                pass
            if not raw_models:
                for sm in spec.suggested_models.get("image", []):
                    raw_models.append((sm, None))

        elif provider_id == "local":
            import importlib.util

            has_whisper = importlib.util.find_spec("faster_whisper") is not None
            has_torch = importlib.util.find_spec("torch") is not None
            has_transformers = importlib.util.find_spec("transformers") is not None
            if capability == "transcribe":
                if not has_whisper:
                    return {
                        "ok": False,
                        "providerId": "local",
                        "latencyMs": round((time.perf_counter() - started) * 1000),
                        "message": "Paquete `faster-whisper` no está instalado aún en apps/server.",
                        "models": [
                            classify_model("local", m, capability)
                            for m in spec.suggested_models.get("transcribe", [])
                        ],
                    }
                for m in spec.suggested_models.get("transcribe", []):
                    raw_models.append((m, None))
            else:
                if not (has_torch and has_transformers):
                    return {
                        "ok": False,
                        "providerId": "local",
                        "latencyMs": round((time.perf_counter() - started) * 1000),
                        "message": "SigLIP 2 requiere `torch` y `transformers` instalados en apps/server.",
                        "models": [
                            classify_model("local", m, capability)
                            for m in spec.suggested_models.get("embed", [])
                        ],
                    }
                for m in spec.suggested_models.get("embed", []):
                    raw_models.append((m, None))

        elif provider_id in ("openai", "openrouter", "groq"):
            data = _http_get_json(
                f"{resolved_url}/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            for item in data.get("data") or []:
                mid = str(item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

        elif provider_id == "anthropic":
            data = _http_get_json(
                f"{resolved_url}/models",
                headers={
                    "x-api-key": str(resolved_key),
                    "anthropic-version": "2023-06-01",
                },
            )
            for item in data.get("data") or []:
                mid = str(item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

        elif provider_id == "gemini":
            qs = urllib.parse.urlencode({"key": str(resolved_key), "pageSize": "100"})
            data = _http_get_json(f"{resolved_url}/models?{qs}")
            for item in data.get("models") or []:
                name = str(item.get("name") or "").removeprefix("models/").strip()
                if name:
                    raw_models.append((name, item))

        elif provider_id == "cohere":
            data = _http_get_json(
                f"{resolved_url}/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            for item in data.get("models") or []:
                mid = str(item.get("name") or item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

        elif provider_id == "deepgram":
            _http_get_json(
                f"{resolved_url}/projects",
                headers={"Authorization": f"Token {resolved_key}"},
            )
            for m in spec.suggested_models.get("transcribe", []):
                raw_models.append((m, None))

        elif provider_id == "fal":
            data = _http_get_json(
                f"{resolved_url}/models?limit=40",
                headers={"Authorization": f"Key {resolved_key}"},
            )
            for item in data.get("models") or data.get("data") or []:
                mid = str(item.get("endpoint_id") or item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))
            if not raw_models:
                for m in spec.suggested_models.get("image", []):
                    raw_models.append((m, None))

        elif provider_id == "custom":
            headers = {"Authorization": f"Bearer {resolved_key}"} if resolved_key else {}
            data = _http_get_json(f"{resolved_url}/models", headers=headers)
            for item in data.get("data") or []:
                mid = str(item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

    except urllib.error.HTTPError as exc:
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": round((time.perf_counter() - started) * 1000),
            "message": _friendly_http_error(exc, spec.name),
            "models": [],
        }
    except Exception as exc:  # noqa: BLE001
        hint = (
            f"Verifica que {spec.name} esté ejecutándose en {resolved_url}."
            if spec.kind == "local"
            else f"No se pudo conectar con {resolved_url}."
        )
        err_text = str(exc)
        if resolved_key:
            err_text = err_text.replace(resolved_key, "***")
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": round((time.perf_counter() - started) * 1000),
            "message": f"{hint} ({err_text[:100]})",
            "models": [],
        }

    latency_ms = round((time.perf_counter() - started) * 1000)
    classified = sort_classified(
        [classify_model(provider_id, mid, capability, meta) for mid, meta in raw_models]
    )
    compatible_count = sum(1 for m in classified if m["compatible"])
    incompatible_count = len(classified) - compatible_count

    if provider_id == "ollama" and not classified:
        msg = f"Ollama conectado ({latency_ms} ms), pero no tienes modelos descargados todavía."
    elif compatible_count == 0 and classified:
        msg = (
            f"Conectado a {spec.name} ({latency_ms} ms). "
            f"Se encontraron {len(classified)} modelos, pero ninguno parece apto para {CAPABILITY_LABELS.get(capability, capability)}."
        )
    else:
        msg = (
            f"Conectado a {spec.name} ({latency_ms} ms): "
            f"{compatible_count} compatibles, {incompatible_count} no recomendados para {CAPABILITY_LABELS.get(capability, capability)}."
        )

    return {
        "ok": True,
        "providerId": provider_id,
        "latencyMs": latency_ms,
        "message": msg,
        "compatibleCount": compatible_count,
        "incompatibleCount": incompatible_count,
        "models": classified,
    }
