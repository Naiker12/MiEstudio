from __future__ import annotations

from typing import Any


def _is_embed_model(low: str) -> bool:
    return any(k in low for k in ("embed", "bge", "e5-", "nomic", "siglip", "clip"))


def _is_transcribe_model(low: str) -> bool:
    return any(k in low for k in ("whisper", "transcribe", "nova-", "aura-", "asr", "stt"))


def _is_image_model(low: str) -> bool:
    return any(
        k in low
        for k in (
            "gpt-image",
            "dall-e",
            "imagen",
            "flash-image",
            "pro-image",
            "image-preview",
            "image-generation",
            "nano-banana",
            "flux",
            "sdxl",
            "stable-diffusion",
            "z-image",
            "ideogram",
            "recraft",
            "midjourney",
        )
    )


def _is_tts_or_moderation(low: str) -> bool:
    return any(
        k in low for k in ("tts", "moderation", "rerank", "babbage", "davinci", "realtime", "sora")
    )


def _is_vision_model(provider_id: str, low: str, meta: dict[str, Any] | None = None) -> bool:
    if meta:
        arch = meta.get("architecture") or {}
        input_mods = arch.get("input_modalities") or []
        if isinstance(input_mods, list) and "image" in input_mods:
            return True
    if any(
        k in low
        for k in (
            "vl",
            "vision",
            "llava",
            "pixtral",
            "qvq",
            "gpt-4o",
            "gpt-4.1",
            "gpt-5",
            "claude-3",
            "claude-4",
            "claude-sonnet",
            "claude-opus",
            "claude-haiku",
            "gemini-",
            "gemma3",
            "gemma-3",
            "gemma-4",
            "llama-4",
            "qwen3-vl",
            "qwen2.5-vl",
            "o3",
            "o4",
        )
    ):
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
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Apto para búsqueda por vectores",
            }
        if provider_id == "gemini" and meta and "embedContent" in (
            meta.get("supportedGenerationMethods") or []
        ):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Soporta embedContent",
            }
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "No es un modelo de embeddings",
        }

    if capability == "transcribe":
        if _is_transcribe_model(low):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Apto para transcripción de audio",
            }
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "No transcribe audio a texto",
        }

    if capability == "image":
        if provider_id == "comfyui":
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Checkpoint local de ComfyUI",
            }
        if meta:
            output_mods = (meta.get("architecture") or {}).get("output_modalities") or []
            if isinstance(output_mods, list) and "image" in output_mods:
                return {
                    "id": model_id,
                    "label": display_name,
                    "compatible": True,
                    "reason": "Genera imágenes",
                }
        if _is_image_model(low):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Apto para generación de imágenes",
            }
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "No genera imágenes",
        }

    if capability == "vision":
        if _is_vision_model(provider_id, low, meta):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": True,
                "reason": "Admite fotogramas / imágenes",
            }
        if _is_embed_model(low):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": False,
                "reason": "Solo embeddings",
            }
        if _is_transcribe_model(low):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": False,
                "reason": "Solo transcripción de audio",
            }
        if _is_image_model(low):
            return {
                "id": model_id,
                "label": display_name,
                "compatible": False,
                "reason": "Genera imágenes, no analiza fotogramas",
            }
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "No confirma soporte de visión",
        }

    if _is_embed_model(low):
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "Solo embeddings (no genera texto)",
        }
    if _is_transcribe_model(low):
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "Solo transcripción de audio",
        }
    if _is_image_model(low):
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "Generador de imagen, no texto",
        }
    if _is_tts_or_moderation(low):
        return {
            "id": model_id,
            "label": display_name,
            "compatible": False,
            "reason": "Modelo auxiliar (audio/moderación/realtime)",
        }
    if provider_id == "gemini" and meta:
        methods = meta.get("supportedGenerationMethods") or []
        if methods and "generateContent" not in methods:
            return {
                "id": model_id,
                "label": display_name,
                "compatible": False,
                "reason": "No soporta generateContent",
            }
    return {
        "id": model_id,
        "label": display_name,
        "compatible": True,
        "reason": "Apto para guiones, etiquetas y parches JSON",
    }


def sort_classified(models: list[dict[str, Any]]) -> list[dict[str, Any]]:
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
