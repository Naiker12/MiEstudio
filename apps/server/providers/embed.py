from __future__ import annotations

import importlib.util
import os
from pathlib import Path
from typing import Any

from config import load_providers_config

_cached_model: Any = None
_cached_processor: Any = None
_load_attempted = False


def siglip_enabled() -> bool:
    """SigLIP 2 se activa explícitamente (MIESTUDIO_ENABLE_SIGLIP=1) si torch+transformers existen."""
    return os.getenv("MIESTUDIO_ENABLE_SIGLIP", "0") == "1"


def siglip_installed() -> bool:
    return (
        importlib.util.find_spec("torch") is not None
        and importlib.util.find_spec("transformers") is not None
    )


def siglip_status() -> dict[str, Any]:
    installed = siglip_installed()
    enabled = siglip_enabled()
    active = installed and enabled
    if active:
        label = "Activa"
        hint = "Tus clips y búsquedas usan comprensión por significado además de palabras."
    elif installed and not enabled:
        label = "Instalada (desactivada)"
        hint = "Activa MIESTUDIO_ENABLE_SIGLIP=1 en .env y pulsa Reindexar."
    else:
        label = "No instalada"
        hint = "Sigue funcionando la búsqueda por palabras. Para activarla instala el paquete opcional de IA local."
    return {
        "installed": installed,
        "enabled": enabled,
        "active": active,
        "label": label,
        "hint": hint,
    }


def _load_siglip() -> tuple[Any, Any] | tuple[None, None]:
    global _cached_model, _cached_processor, _load_attempted
    if _load_attempted:
        return _cached_model, _cached_processor
    _load_attempted = True
    if not siglip_enabled():
        return None, None
    try:
        import torch  # type: ignore[import-not-found]
        from transformers import AutoModel, AutoProcessor  # type: ignore[import-not-found]

        cfg = load_providers_config()
        primary = (
            cfg.get("capabilities", {}).get("embed", {}).get("primary")
            or "local/google/siglip2-base-patch16-256"
        )
        model_id = primary.removeprefix("local/")
        device = "cuda" if torch.cuda.is_available() else "cpu"
        _cached_processor = AutoProcessor.from_pretrained(model_id)
        _cached_model = AutoModel.from_pretrained(model_id).to(device).eval()
        return _cached_model, _cached_processor
    except Exception:
        return None, None


def embed_text(text: str) -> list[float] | None:
    model, processor = _load_siglip()
    if model is None or processor is None:
        return None
    try:
        import torch  # type: ignore[import-not-found]

        inputs = processor(text=[text], padding="max_length", truncation=True, return_tensors="pt")
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
        with torch.no_grad():
            features = model.get_text_features(**inputs)
            features = features / features.norm(dim=-1, keepdim=True)
        return [float(x) for x in features[0].cpu().tolist()]
    except Exception:
        return None


def embed_image(image_path: Path) -> list[float] | None:
    model, processor = _load_siglip()
    if model is None or processor is None or not image_path.exists():
        return None
    try:
        import torch  # type: ignore[import-not-found]
        from PIL import Image

        with Image.open(image_path) as img:
            rgb = img.convert("RGB")
            inputs = processor(images=rgb, return_tensors="pt")
        inputs = {k: v.to(model.device) for k, v in inputs.items()}
        with torch.no_grad():
            features = model.get_image_features(**inputs)
            features = features / features.norm(dim=-1, keepdim=True)
        return [float(x) for x in features[0].cpu().tolist()]
    except Exception:
        return None
