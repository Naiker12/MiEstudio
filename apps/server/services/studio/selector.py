from __future__ import annotations

from sqlalchemy import select

from db import SessionLocal
from domain.models import Asset, Scene
from pipelines.search_index import hybrid_search


def pick_best_scene_for_asset(asset: Asset) -> Scene | None:
    if not asset.id:
        return None
    with SessionLocal() as session:
        scenes = (
            session.execute(select(Scene).where(Scene.asset_id == asset.id))
            .scalars()
            .all()
        )
    if not scenes:
        return None
    return max(
        scenes,
        key=lambda sc: (sc.quality_score if sc.quality_score is not None else -1.0, -sc.scene_index),
    )


def select_carousel_assets(
    topic: str,
    source_asset_id: str | None = None,
    limit: int = 8,
) -> list[Asset]:
    """Selecciona clips activos (nunca en papelera) relevantes para el carrusel."""
    search_res = hybrid_search(query=topic, limit=limit)
    matched_assets = [
        a for a in search_res["assets"] if a.thumb_path and a.trashed_at is None
    ]
    if not matched_assets:
        with SessionLocal() as session:
            fallback_assets = (
                session.execute(
                    select(Asset)
                    .where(Asset.thumb_path.is_not(None), Asset.trashed_at.is_(None))
                    .order_by(Asset.created_at.desc())
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            matched_assets = list(fallback_assets)

    # Priorizar clip seleccionado explícitamente solo si sigue activo (no en papelera)
    if source_asset_id:
        with SessionLocal() as session:
            pinned = session.execute(
                select(Asset).where(
                    Asset.id == source_asset_id,
                    Asset.thumb_path.is_not(None),
                    Asset.trashed_at.is_(None),
                )
            ).scalar_one_or_none()
        if pinned:
            matched_assets = [pinned] + [a for a in matched_assets if a.id != source_asset_id]

    return matched_assets
