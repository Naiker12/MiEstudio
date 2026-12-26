from __future__ import annotations

import importlib.util
import shutil
from typing import Any

from fastapi import APIRouter
from sqlalchemy import select, text

from config import load_providers_config
from db import SessionLocal
from domain.models import Asset
from pipelines.search_index import index_asset_search
from providers.embed import siglip_status
from providers.llm import candidate_providers_for

router = APIRouter(tags=["system"])


@router.get("/system/capabilities")
def get_system_capabilities() -> dict[str, Any]:
    """Resume qué capacidades de IA y herramientas locales están instaladas y activas."""
    cfg = load_providers_config()
    allow_cloud_frames = bool(cfg.get("privacy", {}).get("allow_cloud_for_video_frames", False))
    sem = siglip_status()

    with SessionLocal() as session:
        vectors_count = int(session.execute(text("SELECT COUNT(*) FROM scene_vectors")).scalar_one() or 0)
        assets_count = len(
            session.execute(select(Asset.id).where(Asset.trashed_at.is_(None))).scalars().all()
        )

    whisper_installed = importlib.util.find_spec("faster_whisper") is not None
    transcribe_candidates = candidate_providers_for("transcribe", allow_frames=True)
    vision_candidates = candidate_providers_for("vision", allow_frames=True)
    text_candidates = candidate_providers_for("text", allow_frames=False)

    return {
        "semanticSearch": {
            **sem,
            "vectorsCount": vectors_count,
            "assetsCount": assets_count,
        },
        "transcription": {
            "localInstalled": whisper_installed,
            "allowCloudForAudio": allow_cloud_frames,
            "active": whisper_installed or len(transcribe_candidates) > 0,
            "candidates": [f"{p}/{m}" for p, m in transcribe_candidates],
            "label": (
                "Activa (local)"
                if whisper_installed
                else ("Activa (nube)" if transcribe_candidates else "No instalada")
            ),
        },
        "vision": {
            "allowCloudForVideoFrames": allow_cloud_frames,
            "active": len(vision_candidates) > 0,
            "candidates": [f"{p}/{m}" for p, m in vision_candidates],
        },
        "text": {
            "active": len(text_candidates) > 0,
            "candidates": [f"{p}/{m}" for p, m in text_candidates],
        },
        "ffmpeg": {"available": shutil.which("ffmpeg") is not None},
    }


@router.post("/library/reindex")
def reindex_library() -> dict[str, Any]:
    """Reindexa texto de todos los clips activos (y vectores si la búsqueda inteligente está activa)."""
    sem = siglip_status()
    compute_vectors = bool(sem["active"])

    with SessionLocal() as session:
        asset_ids = (
            session.execute(
                select(Asset.id).where(Asset.trashed_at.is_(None)).order_by(Asset.created_at.desc())
            )
            .scalars()
            .all()
        )

    for aid in asset_ids:
        index_asset_search(aid, compute_embeddings=compute_vectors)

    with SessionLocal() as session:
        vectors_count = int(session.execute(text("SELECT COUNT(*) FROM scene_vectors")).scalar_one() or 0)

    count = len(asset_ids)
    if compute_vectors:
        msg = f"Se reindexaron {count} clips (texto y significado). Vectores totales: {vectors_count}."
    else:
        msg = (
            f"Se reindexó el texto de {count} clips. "
            "La búsqueda por significado aún no está activa en este equipo."
        )

    return {
        "ok": True,
        "assetsIndexed": count,
        "vectorsCount": vectors_count,
        "semanticActive": compute_vectors,
        "message": msg,
    }
