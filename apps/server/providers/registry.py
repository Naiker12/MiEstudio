from __future__ import annotations

import os
import re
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
            "text": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3-flash-preview"],
            "vision": ["gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3-flash-preview"],
            "embed": ["gemini-embedding-001", "text-embedding-004"],
            "image": [
                "gemini-2.5-flash-image",
                "gemini-3.1-flash-image-preview",
                "gemini-3-pro-image-preview",
            ],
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
