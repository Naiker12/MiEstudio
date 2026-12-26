from __future__ import annotations

import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

CAPABILITY_LABELS: dict[str, str] = {
    "text": "Texto & Guiones",
    "vision": "Visión & Reconocimiento",
    "embed": "Búsqueda semántica",
    "transcribe": "Transcripción de audio",
    "image": "Generación de imágenes",
}


@dataclass(frozen=True)
class ProviderSpec:
    id: str
    name: str
    kind: str  # local | cloud
    requires_api_key: bool
    env_key: str | None
    base_url_env: str | None
    default_base_url: str
    capabilities: tuple[str, ...]
    description: str
    docs_url: str
    suggested_models: dict[str, list[str]]


PROVIDERS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="ollama",
        name="Ollama (Local)",
        kind="local",
        requires_api_key=False,
        env_key=None,
        base_url_env="OLLAMA_BASE_URL",
        default_base_url="http://127.0.0.1:11434",
        capabilities=("text", "vision", "embed"),
        description="Modelos locales en tu computador. Sin enviar datos a la nube.",
        docs_url="https://ollama.com/library",
        suggested_models={
            "text": ["qwen3:8b", "llama3.2:3b", "gemma3:4b"],
            "vision": ["qwen3-vl:8b", "gemma3:4b", "llava:7b"],
            "embed": ["nomic-embed-text", "mxbai-embed-large", "bge-m3"],
        },
    ),
    ProviderSpec(
        id="comfyui",
        name="ComfyUI (Local)",
        kind="local",
        requires_api_key=False,
        env_key=None,
        base_url_env="COMFYUI_BASE_URL",
        default_base_url="http://127.0.0.1:8188",
        capabilities=("image",),
        description="Generación de imágenes local mediante workflows de ComfyUI.",
        docs_url="https://github.com/comfyanonymous/ComfyUI",
        suggested_models={
            "image": ["z-image-turbo", "flux2-klein-4b", "sdxl-base-1.0"],
        },
    ),
    ProviderSpec(
        id="local",
        name="Motor local integrado",
        kind="local",
        requires_api_key=False,
        env_key=None,
        base_url_env=None,
        default_base_url="local://in-process",
        capabilities=("embed", "transcribe"),
        description="SigLIP 2 y faster-whisper ejecutados directamente en Python.",
        docs_url="https://huggingface.co/google/siglip2-base-patch16-256",
        suggested_models={
            "embed": ["google/siglip2-base-patch16-256"],
            "transcribe": ["faster-whisper-small", "faster-whisper-base", "faster-whisper-large-v3"],
        },
    ),
    ProviderSpec(
        id="openai",
        name="OpenAI",
        kind="cloud",
        requires_api_key=True,
        env_key="OPENAI_API_KEY",
        base_url_env="OPENAI_BASE_URL",
        default_base_url="https://api.openai.com/v1",
        capabilities=("text", "vision", "embed", "transcribe", "image"),
        description="GPT, embeddings, Whisper y generación de imágenes.",
        docs_url="https://platform.openai.com/api-keys",
        suggested_models={
            "text": ["gpt-4o-mini", "gpt-4.1-mini", "gpt-4o"],
            "vision": ["gpt-4o-mini", "gpt-4o", "gpt-4.1"],
            "embed": ["text-embedding-3-small", "text-embedding-3-large"],
            "transcribe": ["whisper-1", "gpt-4o-mini-transcribe"],
            "image": ["gpt-image-2", "gpt-image-1"],
        },
    ),
    ProviderSpec(
        id="anthropic",
        name="Anthropic (Claude)",
        kind="cloud",
        requires_api_key=True,
        env_key="ANTHROPIC_API_KEY",
        base_url_env="ANTHROPIC_BASE_URL",
        default_base_url="https://api.anthropic.com/v1",
        capabilities=("text", "vision"),
        description="Modelos Claude para guiones, parches JSON y análisis visual.",
        docs_url="https://console.anthropic.com/settings/keys",
        suggested_models={
            "text": ["claude-sonnet-4-20250514", "claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
            "vision": ["claude-sonnet-4-20250514", "claude-3-5-sonnet-latest"],
        },
    ),
    ProviderSpec(
        id="gemini",
        name="Google Gemini",
        kind="cloud",
        requires_api_key=True,
        env_key="GEMINI_API_KEY",
        base_url_env="GEMINI_BASE_URL",
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        capabilities=("text", "vision", "embed", "image"),
        description="Modelos Gemini Flash/Pro multimodales, embeddings e Imagen.",
        docs_url="https://aistudio.google.com/apikey",
        suggested_models={
            "text": ["gemini-2.5-flash", "gemini-2.5-pro"],
            "vision": ["gemini-2.5-flash", "gemini-2.5-pro"],
            "embed": ["text-embedding-004", "gemini-embedding-001"],
            "image": ["imagen-3.0-generate-002"],
        },
    ),
    ProviderSpec(
        id="openrouter",
        name="OpenRouter",
        kind="cloud",
        requires_api_key=True,
        env_key="OPENROUTER_API_KEY",
        base_url_env="OPENROUTER_BASE_URL",
        default_base_url="https://openrouter.ai/api/v1",
        capabilities=("text", "vision", "image"),
        description="Unifica cientos de modelos con una sola clave API.",
        docs_url="https://openrouter.ai/keys",
        suggested_models={
            "text": ["openai/gpt-4o-mini", "anthropic/claude-3.5-sonnet", "google/gemini-2.5-flash"],
            "vision": ["google/gemini-2.5-flash", "openai/gpt-4o-mini", "qwen/qwen2.5-vl-72b-instruct"],
            "image": ["black-forest-labs/flux.1-schnell"],
        },
    ),
    ProviderSpec(
        id="groq",
        name="Groq",
        kind="cloud",
        requires_api_key=True,
        env_key="GROQ_API_KEY",
        base_url_env="GROQ_BASE_URL",
        default_base_url="https://api.groq.com/openai/v1",
        capabilities=("text", "vision", "transcribe"),
        description="Inferencia ultrarrápida para texto, visión y Whisper.",
        docs_url="https://console.groq.com/keys",
        suggested_models={
            "text": ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"],
            "vision": ["meta-llama/llama-4-scout-17b-16e-instruct"],
            "transcribe": ["whisper-large-v3-turbo", "whisper-large-v3"],
        },
    ),
    ProviderSpec(
        id="deepgram",
        name="Deepgram",
        kind="cloud",
        requires_api_key=True,
        env_key="DEEPGRAM_API_KEY",
        base_url_env="DEEPGRAM_BASE_URL",
        default_base_url="https://api.deepgram.com/v1",
        capabilities=("transcribe",),
        description="Transcripción de audio rápida con excelente soporte en español.",
        docs_url="https://console.deepgram.com/",
        suggested_models={
            "transcribe": ["nova-3", "nova-2", "whisper-large"],
        },
    ),
    ProviderSpec(
        id="cohere",
        name="Cohere",
        kind="cloud",
        requires_api_key=True,
        env_key="COHERE_API_KEY",
        base_url_env="COHERE_BASE_URL",
        default_base_url="https://api.cohere.com/v2",
        capabilities=("text", "embed"),
        description="Modelos multilingües Command y embeddings semánticos.",
        docs_url="https://dashboard.cohere.com/api-keys",
        suggested_models={
            "text": ["command-r-plus-08-2024", "command-r-08-2024"],
            "embed": ["embed-multilingual-v3.0", "embed-multilingual-light-v3.0"],
        },
    ),
    ProviderSpec(
        id="fal",
        name="Fal.ai",
        kind="cloud",
        requires_api_key=True,
        env_key="FAL_KEY",
        base_url_env="FAL_BASE_URL",
        default_base_url="https://api.fal.ai/v1",
        capabilities=("image",),
        description="Generación rápida de imágenes con FLUX y SDXL.",
        docs_url="https://fal.ai/dashboard/keys",
        suggested_models={
            "image": ["fal-ai/flux/schnell", "fal-ai/flux/dev", "fal-ai/fast-sdxl"],
        },
    ),
    ProviderSpec(
        id="custom",
        name="Compatible OpenAI (Personalizado)",
        kind="cloud",
        requires_api_key=False,
        env_key="CUSTOM_OPENAI_API_KEY",
        base_url_env="CUSTOM_OPENAI_BASE_URL",
        default_base_url="http://127.0.0.1:1234/v1",
        capabilities=("text", "vision", "embed", "transcribe", "image"),
        description="LM Studio, vLLM, DeepSeek u otro servidor compatible con OpenAI.",
        docs_url="https://platform.openai.com/docs/api-reference/models",
        suggested_models={
            "text": [],
            "vision": [],
            "embed": [],
            "transcribe": [],
            "image": [],
        },
    ),
)

PROVIDER_BY_ID: dict[str, ProviderSpec] = {p.id: p for p in PROVIDERS}


def mask_secret(secret: str | None) -> str | None:
    if not secret:
        return None
    if len(secret) <= 8:
        return "••••"
    return f"••••{secret[-4:]}"


def serialize_provider_catalog() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for spec in PROVIDERS:
        env_val = os.getenv(spec.env_key) if spec.env_key else None
        base_url = (
            (os.getenv(spec.base_url_env) if spec.base_url_env else None)
            or spec.default_base_url
        )
        items.append(
            {
                "id": spec.id,
                "name": spec.name,
                "kind": spec.kind,
                "requiresApiKey": spec.requires_api_key,
                "envKey": spec.env_key,
                "hasKey": bool(env_val),
                "maskedKey": mask_secret(env_val),
                "baseUrl": base_url,
                "defaultBaseUrl": spec.default_base_url,
                "capabilities": list(spec.capabilities),
                "description": spec.description,
                "docsUrl": spec.docs_url,
                "suggestedModels": spec.suggested_models,
            }
        )
    return items


def _http_get_json(url: str, headers: dict[str, str] | None = None, timeout: float = 7.0) -> Any:
    req = urllib.request.Request(url, headers=headers or {}, method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8", errors="replace")
        return json.loads(raw)


def _is_embed_model(low: str) -> bool:
    return any(k in low for k in ("embed", "bge", "e5-", "nomic", "siglip", "clip"))


def _is_transcribe_model(low: str) -> bool:
    return any(k in low for k in ("whisper", "transcribe", "nova-", "aura-", "asr", "stt"))


def _is_image_model(low: str) -> bool:
    return any(
        k in low
        for k in ("gpt-image", "dall-e", "imagen", "flux", "sdxl", "stable-diffusion", "z-image", "ideogram", "recraft", "midjourney")
    )


def _is_tts_or_moderation(low: str) -> bool:
    return any(k in low for k in ("tts", "moderation", "rerank", "babbage", "davinci", "realtime", "sora"))


def _is_vision_model(provider_id: str, low: str, meta: dict[str, Any] | None = None) -> bool:
    if meta:
        arch = meta.get("architecture") or {}
        input_mods = arch.get("input_modalities") or []
        if isinstance(input_mods, list) and "image" in input_mods:
            return True
    if any(k in low for k in ("vl", "vision", "llava", "pixtral", "qvq", "gpt-4o", "gpt-4.1", "gpt-5", "claude-3", "claude-4", "claude-sonnet", "claude-opus", "claude-haiku", "gemini-", "gemma3", "gemma-3", "gemma-4", "llama-4", "qwen3-vl", "qwen2.5-vl", "o3", "o4")):
        if not _is_embed_model(low) and not _is_image_model(low) and not _is_transcribe_model(low):
            return True
    if provider_id == "anthropic" and "claude" in low:
        return True
    return False


def classify_model(
    provider_id: str,
    model_id: str,
    capability: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Clasifica si un modelo real del proveedor sirve o no para la capacidad solicitada."""
    low = model_id.lower()
    display_name = (meta or {}).get("display_name") or (meta or {}).get("name") or model_id

    if capability == "embed":
        if _is_embed_model(low):
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Apto para búsqueda por vectores"}
        if provider_id == "gemini" and meta and "embedContent" in (meta.get("supportedGenerationMethods") or []):
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Soporta embedContent"}
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "No es un modelo de embeddings"}

    if capability == "transcribe":
        if _is_transcribe_model(low):
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Apto para transcripción de audio"}
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "No transcribe audio a texto"}

    if capability == "image":
        if provider_id == "comfyui":
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Checkpoint local de ComfyUI"}
        if meta:
            output_mods = (meta.get("architecture") or {}).get("output_modalities") or []
            if isinstance(output_mods, list) and "image" in output_mods:
                return {"id": model_id, "label": display_name, "compatible": True, "reason": "Genera imágenes"}
        if _is_image_model(low):
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Apto para generación de imágenes"}
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "No genera imágenes"}

    if capability == "vision":
        if _is_vision_model(provider_id, low, meta):
            return {"id": model_id, "label": display_name, "compatible": True, "reason": "Admite fotogramas / imágenes"}
        if _is_embed_model(low):
            return {"id": model_id, "label": display_name, "compatible": False, "reason": "Solo embeddings"}
        if _is_transcribe_model(low):
            return {"id": model_id, "label": display_name, "compatible": False, "reason": "Solo transcripción de audio"}
        if _is_image_model(low):
            return {"id": model_id, "label": display_name, "compatible": False, "reason": "Genera imágenes, no analiza fotogramas"}
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "No confirma soporte de visión"}

    # capability == "text"
    if _is_embed_model(low):
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "Solo embeddings (no genera texto)"}
    if _is_transcribe_model(low):
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "Solo transcripción de audio"}
    if _is_image_model(low):
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "Generador de imagen, no texto"}
    if _is_tts_or_moderation(low):
        return {"id": model_id, "label": display_name, "compatible": False, "reason": "Modelo auxiliar (audio/moderación/realtime)"}
    if provider_id == "gemini" and meta:
        methods = meta.get("supportedGenerationMethods") or []
        if methods and "generateContent" not in methods:
            return {"id": model_id, "label": display_name, "compatible": False, "reason": "No soporta generateContent"}
    return {"id": model_id, "label": display_name, "compatible": True, "reason": "Apto para guiones, etiquetas y parches JSON"}


def _sort_classified(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for m in models:
        mid = str(m["id"])
        if mid in seen:
            continue
        seen.add(mid)
        unique.append(m)
    unique.sort(key=lambda m: (0 if m["compatible"] else 1, str(m["id"]).lower()))
    return unique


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

    resolved_url = (base_url or (os.getenv(spec.base_url_env) if spec.base_url_env else None) or spec.default_base_url).rstrip("/")
    resolved_key = (api_key.strip() if api_key else None) or (os.getenv(spec.env_key) if spec.env_key else None)

    if spec.requires_api_key and not resolved_key:
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": 0,
            "message": f"Ingresa la API key de {spec.name} para probar la conexión.",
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

        elif provider_id == "openai":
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

        elif provider_id == "openrouter":
            data = _http_get_json(
                f"{resolved_url}/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            for item in data.get("data") or []:
                mid = str(item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

        elif provider_id == "groq":
            data = _http_get_json(
                f"{resolved_url}/models",
                headers={"Authorization": f"Bearer {resolved_key}"},
            )
            for item in data.get("data") or []:
                mid = str(item.get("id") or "").strip()
                if mid:
                    raw_models.append((mid, item))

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
        return {
            "ok": False,
            "providerId": provider_id,
            "latencyMs": round((time.perf_counter() - started) * 1000),
            "message": f"{hint} ({str(exc)[:100]})",
            "models": [],
        }

    latency_ms = round((time.perf_counter() - started) * 1000)
    classified = _sort_classified(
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


def upsert_env_var(env_path: str, key: str, value: str) -> None:
    """Actualiza o añade una variable en .env sin tocar el resto del archivo."""
    if not re.match(r"^[A-Z0-9_]+$", key):
        raise ValueError("Nombre de variable inválido.")
    safe_value = value.replace("\n", "").replace("\r", "").strip()
    lines: list[str] = []
    if os.path.exists(env_path):
        with open(env_path, "r", encoding="utf-8") as fh:
            lines = fh.read().splitlines()

    prefix = f"{key}="
    replaced = False
    out: list[str] = []
    for line in lines:
        if line.startswith(prefix):
            if safe_value:
                out.append(f"{key}={safe_value}")
            replaced = True
        else:
            out.append(line)
    if not replaced and safe_value:
        out.append(f"{key}={safe_value}")

    with open(env_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + ("\n" if out else ""))

    if safe_value:
        os.environ[key] = safe_value
    else:
        os.environ.pop(key, None)
