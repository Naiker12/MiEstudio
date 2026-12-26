from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import os
import socket
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Protocol

from config import get_settings, load_providers_config
from providers.catalog import PROVIDER_BY_ID
from providers.llm import _friendly_ai_error, _redact_secret, parse_provider_ref
from providers.rate_limit import (
    format_rate_limit_message,
    get_active_cooldown,
    record_rate_limit,
)

logger = logging.getLogger("miestudio.ai")


class ImageAdapter(Protocol):
    provider_id: str

    def generate(self, prompt: str, width: int, height: int, model_id: str, timeout: float = 60.0) -> bytes: ...


def _http_json(
    url: str,
    *,
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 60.0,
) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req_headers = dict(headers or {})
    if data is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(
        url,
        data=data,
        headers=req_headers,
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", errors="replace"))


def _http_bytes(url: str, *, headers: dict[str, str] | None = None, timeout: float = 40.0) -> bytes:
    req = urllib.request.Request(url, headers=dict(headers or {}), method="GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def _normalize_to_png(raw_bytes: bytes) -> bytes:
    from PIL import Image

    with Image.open(io.BytesIO(raw_bytes)) as img:
        buf = io.BytesIO()
        img.convert("RGB").save(buf, format="PNG")
        return buf.getvalue()


def _openai_size(width: int, height: int) -> str:
    if width == height:
        return "1024x1024"
    return "1024x1536" if height > width else "1536x1024"


def _gemini_aspect(width: int, height: int) -> str:
    if width == height:
        return "1:1"
    ratio = height / max(1, width)
    if ratio >= 1.55:
        return "9:16"
    if ratio >= 1.15:
        return "3:4"
    return "4:3"


def _credentials(provider_id: str) -> tuple[str | None, str | None]:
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


class OpenAIImageAdapter:
    provider_id = "openai"

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        model_id: str,
        timeout: float = 60.0,
    ) -> bytes:
        base_url, api_key = _credentials(self.provider_id)
        if not base_url or not api_key:
            raise RuntimeError("OpenAI no configurado.")
        body: dict[str, Any] = {
            "model": model_id or "gpt-image-1",
            "prompt": prompt,
            "size": _openai_size(width, height),
            "n": 1,
        }
        resp = _http_json(
            f"{base_url}/images/generations",
            payload=body,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )
        items = resp.get("data") or []
        if not items:
            raise RuntimeError("OpenAI no devolvió ninguna imagen.")
        first = items[0]
        if first.get("b64_json"):
            return base64.b64decode(str(first["b64_json"]))
        if first.get("url"):
            return _http_bytes(str(first["url"]), timeout=timeout)
        raise RuntimeError("La respuesta de OpenAI no contiene datos de imagen.")


class GeminiImageAdapter:
    provider_id = "gemini"

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        model_id: str,
        timeout: float = 60.0,
    ) -> bytes:
        base_url, api_key = _credentials(self.provider_id)
        if not base_url or not api_key:
            raise RuntimeError("Google Gemini no configurado.")
        model = model_id or "gemini-2.5-flash-image"
        aspect = _gemini_aspect(width, height)

        # Modelos Imagen (:predict) vs Nano Banana / Gemini multimodal (:generateContent)
        if model.lower().startswith("imagen"):
            try:
                resp = _http_json(
                    f"{base_url}/models/{model}:predict?key={urllib.parse.quote(api_key)}",
                    payload={
                        "instances": [{"prompt": prompt}],
                        "parameters": {"sampleCount": 1, "aspectRatio": aspect},
                    },
                    timeout=timeout,
                )
            except urllib.error.HTTPError as exc:
                if exc.code == 404:
                    raise RuntimeError(
                        f"El modelo '{model}' ya no está disponible en Google Gemini (404). "
                        "Usa 'gemini-2.5-flash-image' o 'gemini-3.1-flash-image-preview' en Ajustes."
                    ) from exc
                raise
            preds = resp.get("predictions") or []
            if preds and preds[0].get("bytesBase64Encoded"):
                return base64.b64decode(str(preds[0]["bytesBase64Encoded"]))
            raise RuntimeError("Google Gemini no devolvió ninguna imagen.")

        resp = _http_json(
            f"{base_url}/models/{model}:generateContent?key={urllib.parse.quote(api_key)}",
            payload={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
            },
            timeout=timeout,
        )
        for cand in resp.get("candidates") or []:
            parts = (cand.get("content") or {}).get("parts") or []
            for part in parts:
                inline = part.get("inlineData") or part.get("inline_data")
                if inline and inline.get("data"):
                    return base64.b64decode(str(inline["data"]))
        raise RuntimeError("Google Gemini no devolvió imagen en la respuesta.")


class ComfyUIImageAdapter:
    provider_id = "comfyui"

    def _build_workflow(self, prompt: str, width: int, height: int, model_id: str) -> dict[str, Any]:
        ckpt = model_id if model_id.endswith(".safetensors") else f"{model_id}.safetensors"
        w = max(512, min(1280, (width // 64) * 64))
        h = max(512, min(1536, (height // 64) * 64))
        return {
            "3": {
                "class_type": "KSampler",
                "inputs": {
                    "seed": int(time.time()) % 2_147_483_647,
                    "steps": 20,
                    "cfg": 7.0,
                    "sampler_name": "euler",
                    "scheduler": "normal",
                    "denoise": 1.0,
                    "model": ["4", 0],
                    "positive": ["6", 0],
                    "negative": ["7", 0],
                    "latent_image": ["5", 0],
                },
            },
            "4": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": ckpt}},
            "5": {"class_type": "EmptyLatentImage", "inputs": {"width": w, "height": h, "batch_size": 1}},
            "6": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["4", 1]}},
            "7": {"class_type": "CLIPTextEncode", "inputs": {"text": "text, watermark, blurry, distorted", "clip": ["4", 1]}},
            "8": {"class_type": "VAEDecode", "inputs": {"samples": ["3", 0], "vae": ["4", 2]}},
            "9": {"class_type": "SaveImage", "inputs": {"filename_prefix": "miestudio", "images": ["8", 0]}},
        }

    def generate(
        self,
        prompt: str,
        width: int,
        height: int,
        model_id: str,
        timeout: float = 60.0,
    ) -> bytes:
        base_url, _ = _credentials(self.provider_id)
        if not base_url:
            raise RuntimeError("ComfyUI no configurado.")
        workflow = self._build_workflow(prompt, width, height, model_id or "sdxl-base-1.0")
        queued = _http_json(f"{base_url}/prompt", payload={"prompt": workflow}, timeout=min(timeout, 20.0))
        prompt_id = queued.get("prompt_id")
        if not prompt_id:
            raise RuntimeError("ComfyUI no aceptó el flujo de generación.")

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            history = _http_json(f"{base_url}/history/{urllib.parse.quote(str(prompt_id))}", timeout=10.0)
            entry = history.get(str(prompt_id))
            if entry:
                outputs = entry.get("outputs") or {}
                for node_out in outputs.values():
                    images = node_out.get("images") or []
                    if images:
                        info = images[0]
                        qs = urllib.parse.urlencode(
                            {
                                "filename": info.get("filename", ""),
                                "subfolder": info.get("subfolder", ""),
                                "type": info.get("type", "output"),
                            }
                        )
                        return _http_bytes(f"{base_url}/view?{qs}", timeout=20.0)
            time.sleep(0.5)
        raise TimeoutError("ComfyUI tardó demasiado en generar la imagen.")


ADAPTERS: dict[str, ImageAdapter] = {
    "comfyui": ComfyUIImageAdapter(),
    "openai": OpenAIImageAdapter(),
    "gemini": GeminiImageAdapter(),
}


def image_candidates(provider_override: str | None = None) -> list[tuple[str, str]]:
    cfg = load_providers_config()
    profile = str(cfg.get("profile") or "hybrid")
    cap_cfg = cfg.get("capabilities", {}).get("image", {}) or {}

    if provider_override and provider_override in ADAPTERS:
        spec = PROVIDER_BY_ID.get(provider_override)
        if not spec:
            return []
        default_model = (spec.suggested_models.get("image") or ["default"])[0]
        return [(provider_override, default_model)]

    out: list[tuple[str, str]] = []
    for slot in ("primary", "fallback"):
        pid, mid = parse_provider_ref(cap_cfg.get(slot))
        if not pid or not mid or pid not in ADAPTERS:
            continue
        spec = PROVIDER_BY_ID.get(pid)
        if not spec:
            continue
        if profile == "local" and spec.kind == "cloud":
            continue
        if profile == "cloud" and spec.kind == "local":
            continue
        out.append((pid, mid))
    return out


def _is_local_service_reachable(base_url: str, timeout: float = 0.25) -> bool:
    try:
        parsed = urllib.parse.urlparse(base_url)
        host = parsed.hostname
        if not host:
            return False
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def get_image_capabilities() -> dict[str, Any]:
    candidates = image_candidates()
    providers_info: list[dict[str, Any]] = []
    for pid in ("comfyui", "openai", "gemini"):
        spec = PROVIDER_BY_ID[pid]
        base_url, api_key = _credentials(pid)
        if pid == "comfyui":
            ready = bool(base_url and _is_local_service_reachable(base_url))
            cost_hint = (
                "Gratis en tu equipo (ComfyUI activo)."
                if ready
                else "Gratis en tu equipo (ComfyUI no está encendido en 127.0.0.1:8188)."
            )
        else:
            ready = bool(base_url and (api_key if spec.requires_api_key else True))
            cost_hint = (
                "Generación en la nube (usa tu clave y puede generar costo por imagen)."
                if ready
                else f"Falta configurar la clave API de {spec.name} en Ajustes."
            )
        providers_info.append(
            {
                "id": pid,
                "name": spec.name,
                "kind": spec.kind,
                "ready": ready,
                "defaultModel": (spec.suggested_models.get("image") or [""])[0],
                "costHint": cost_hint,
            }
        )
    primary = candidates[0] if candidates else (None, None)
    primary_spec = PROVIDER_BY_ID.get(primary[0]) if primary[0] else None
    return {
        "configured": bool(candidates),
        "primaryProvider": primary[0],
        "primaryModel": primary[1],
        "primaryIsCloud": bool(primary_spec and primary_spec.kind == "cloud"),
        "providers": providers_info,
    }


def generate_image_with_meta(
    prompt: str,
    *,
    width: int = 1080,
    height: int = 1350,
    provider_override: str | None = None,
    timeout: float = 60.0,
) -> tuple[Path | None, str | None, str | None]:
    """Genera una imagen probando primary → fallback (ComfyUI, OpenAI, Gemini)."""
    clean_prompt = prompt.strip()
    if not clean_prompt:
        return None, None, "Escribe una descripción para generar la imagen."

    candidates = image_candidates(provider_override=provider_override)
    if not candidates:
        return (
            None,
            None,
            "No hay un proveedor de imágenes configurado para el modo actual. Revísalo en Ajustes.",
        )

    gen_dir = get_settings().data_dir / "generated"
    gen_dir.mkdir(parents=True, exist_ok=True)
    reasons: list[str] = []

    for pid, mid in candidates:
        adapter = ADAPTERS.get(pid)
        if not adapter:
            continue
        spec = PROVIDER_BY_ID.get(pid)
        label = spec.name if spec else pid
        active_cd = get_active_cooldown(pid, mid)
        if active_cd is not None:
            entry, remaining = active_cd
            reasons.append(
                format_rate_limit_message(label, "image", entry.info, remaining_s=remaining).rstrip(".")
            )
            continue

        try:
            raw = adapter.generate(clean_prompt, width, height, mid, timeout=timeout)
            png_bytes = _normalize_to_png(raw)
            sha = hashlib.sha256(png_bytes).hexdigest()
            out_path = gen_dir / f"{sha[:20]}.png"
            if not out_path.exists():
                out_path.write_bytes(png_bytes)
            return out_path, f"{pid}/{mid}", None
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                rl_info = record_rate_limit(pid, mid, exc, "image")
                logger.warning(
                    "Límite 429 en imagen (%s/%s): scope=%s retry=%.1fs quotaId=%s",
                    pid,
                    mid,
                    rl_info.scope,
                    rl_info.retry_after_s,
                    rl_info.quota_id or "-",
                )
                reasons.append(format_rate_limit_message(label, "image", rl_info).rstrip("."))
                continue
            safe_detail = _redact_secret(str(exc), pid)[:200]
            logger.warning("Fallo al generar imagen (%s/%s): %s", pid, mid, safe_detail)
            reasons.append(_friendly_ai_error(exc, pid, "image").rstrip("."))
        except Exception as exc:  # noqa: BLE001
            safe_detail = _redact_secret(str(exc), pid)[:200]
            logger.warning("Fallo al generar imagen (%s/%s): %s", pid, mid, safe_detail)
            msg = str(exc)
            if "ya no está disponible" in msg:
                reasons.append(msg.rstrip("."))
            else:
                reasons.append(_friendly_ai_error(exc, pid, "image").rstrip("."))

    if reasons:
        unique_reasons = list(dict.fromkeys(reasons))
        return None, None, " · ".join(unique_reasons)
    return None, None, "No se pudo generar la imagen"
