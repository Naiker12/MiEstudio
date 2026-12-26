from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import Asset, Scene, SceneTag, Tag, utcnow
from pipelines.search_index import find_similar_assets, index_asset_search

router = APIRouter(prefix="/assets", tags=["assets"])


class TagItemInput(BaseModel):
    category: str = Field(default="custom", max_length=32)
    name: str = Field(..., min_length=1, max_length=128)


class AssetPatch(BaseModel):
    title: str | None = Field(default=None, max_length=256)
    description: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = None
    tagItems: list[TagItemInput] | None = None
    isFavorite: bool | None = None


def asset_to_dict(asset: Asset, include_scenes: bool = False) -> dict[str, Any]:
    tags_seen: set[str] = set()
    tags_list: list[dict[str, Any]] = []
    for scene in asset.scenes:
        for st in scene.scene_tags:
            key = f"{st.tag.category}:{st.tag.name.lower()}"
            if key not in tags_seen:
                tags_seen.add(key)
                tags_list.append(
                    {
                        "name": st.tag.name,
                        "category": st.tag.category,
                        "source": st.source,
                        "score": st.score,
                    }
                )

    thumb_url = f"/media/thumbs/{Path(asset.thumb_path).name}" if asset.thumb_path else None
    proxy_url = f"/media/proxies/{Path(asset.proxy_path).name}" if asset.proxy_path else None
    original_url = f"/media/originals/{Path(asset.path).name}" if asset.path else None

    payload: dict[str, Any] = {
        "id": asset.id,
        "jobId": asset.job_id,
        "originalName": asset.original_name,
        "title": asset.title or Path(asset.original_name).stem,
        "description": asset.description,
        "status": asset.status,
        "currentStep": asset.current_step,
        "progress": asset.progress,
        "duration": asset.duration,
        "width": asset.width,
        "height": asset.height,
        "size": asset.size,
        "sha256": asset.sha256,
        "thumbUrl": thumb_url,
        "proxyUrl": proxy_url,
        "originalUrl": original_url,
        "usedCount": asset.used_count,
        "isFavorite": asset.is_favorite,
        "errorMessage": asset.error_message,
        "tags": tags_list,
        "scenesCount": len(asset.scenes),
        "createdAt": asset.created_at.isoformat() if asset.created_at else None,
    }
    if include_scenes:
        payload["scenes"] = [
            {
                "id": s.id,
                "sceneIndex": s.scene_index,
                "startS": s.start_s,
                "endS": s.end_s,
                "thumbUrl": f"/media/thumbs/{Path(s.thumb_path).name}" if s.thumb_path else None,
                "frames": [f"/media/thumbs/{name}" for name in json.loads(s.frame_paths or "[]")],
                "phash": s.phash,
                "transcript": s.transcript,
            }
            for s in asset.scenes
        ]
    return payload


@router.get("")
def list_assets(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=24, ge=1, le=100),
    tag: str | None = Query(default=None),
) -> dict[str, Any]:
    with SessionLocal() as session:
        stmt = (
            select(Asset)
            .where(Asset.trashed_at.is_(None))
            .options(
                selectinload(Asset.scenes)
                .selectinload(Scene.scene_tags)
                .selectinload(SceneTag.tag)
            )
            .order_by(Asset.created_at.desc(), Asset.id.desc())
        )
        all_assets = session.execute(stmt).scalars().all()

        available_tags: list[str] = []
        seen_tag_names: set[str] = set()
        for asset in all_assets:
            for scene in asset.scenes:
                for st in scene.scene_tags:
                    if st.tag.name not in seen_tag_names:
                        seen_tag_names.add(st.tag.name)
                        available_tags.append(st.tag.name)

        filtered = all_assets
        if tag and tag.lower() != "todo":
            target = tag.lower()
            filtered = [
                a
                for a in all_assets
                if any(
                    st.tag.name.lower() == target
                    for s in a.scenes
                    for st in s.scene_tags
                )
            ]

        start_idx = 0
        if cursor:
            for idx, item in enumerate(filtered):
                if item.id == cursor:
                    start_idx = idx + 1
                    break

        page = filtered[start_idx : start_idx + limit]
        next_cursor = page[-1].id if (start_idx + limit) < len(filtered) and page else None

        return {
            "items": [asset_to_dict(a) for a in page],
            "nextCursor": next_cursor,
            "total": len(filtered),
            "availableTags": available_tags[:16],
        }


@router.get("/{asset_id}/similar")
def get_similar_assets(
    asset_id: str,
    limit: int = Query(default=6, ge=1, le=20),
) -> dict[str, Any]:
    items, mode = find_similar_assets(asset_id, limit=limit)
    return {
        "assetId": asset_id,
        "mode": mode,
        "items": [asset_to_dict(a) for a in items],
    }


@router.get("/{asset_id}")
def get_asset(asset_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        stmt = (
            select(Asset)
            .where(Asset.id == asset_id)
            .options(
                selectinload(Asset.scenes)
                .selectinload(Scene.scene_tags)
                .selectinload(SceneTag.tag)
            )
        )
        asset = session.execute(stmt).scalar_one_or_none()
        if not asset:
            raise HTTPException(status_code=404, detail="Clip no encontrado.")
        return asset_to_dict(asset, include_scenes=True)


@router.patch("/{asset_id}")
def patch_asset(asset_id: str, body: AssetPatch) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            stmt = (
                select(Asset)
                .where(Asset.id == asset_id)
                .options(
                    selectinload(Asset.scenes)
                    .selectinload(Scene.scene_tags)
                    .selectinload(SceneTag.tag)
                )
            )
            asset = session.execute(stmt).scalar_one_or_none()
            if not asset:
                raise HTTPException(status_code=404, detail="Clip no encontrado.")

            if body.title is not None:
                asset.title = body.title.strip()
            if body.description is not None:
                asset.description = body.description.strip()
            if body.isFavorite is not None:
                asset.is_favorite = body.isFavorite

            if body.tagItems is not None or body.tags is not None:
                if not asset.scenes:
                    first_scene = Scene(
                        asset_id=asset.id,
                        scene_index=0,
                        start_s=0.0,
                        end_s=asset.duration or 0.0,
                    )
                    session.add(first_scene)
                    session.flush()
                    scene_ids = [first_scene.id]
                else:
                    first_scene = asset.scenes[0]
                    scene_ids = [s.id for s in asset.scenes]

                # Reemplazar etiquetas vinculadas en la escena principal (y limpiar duplicados en escenas extra si es edición completa)
                for sid in scene_ids:
                    existing_links = (
                        session.execute(select(SceneTag).where(SceneTag.scene_id == sid))
                        .scalars()
                        .all()
                    )
                    for link in existing_links:
                        session.delete(link)
                session.flush()

                desired_pairs: list[tuple[str, str]] = []
                if body.tagItems is not None:
                    for item in body.tagItems:
                        cat = item.category.strip().lower() or "custom"
                        name = item.name.strip()
                        if name:
                            desired_pairs.append((cat, name))
                elif body.tags is not None:
                    for raw_name in body.tags:
                        name = raw_name.strip()
                        if name:
                            desired_pairs.append(("custom", name))

                seen: set[str] = set()
                for category, name in desired_pairs:
                    key = f"{category}:{name.lower()}"
                    if key in seen:
                        continue
                    seen.add(key)
                    session.execute(
                        sqlite_insert(Tag)
                        .values(category=category, name=name)
                        .on_conflict_do_nothing(index_elements=["category", "name"])
                    )
                    session.flush()
                    tag = session.execute(
                        select(Tag).where(Tag.category == category, Tag.name == name)
                    ).scalar_one()
                    session.execute(
                        sqlite_insert(SceneTag)
                        .values(
                            scene_id=first_scene.id,
                            tag_id=tag.id,
                            source="user",
                            score=1.0,
                        )
                        .on_conflict_do_nothing(index_elements=["scene_id", "tag_id"])
                    )

            asset.updated_at = utcnow()
            session.commit()
            session.expire_all()
            refreshed = session.execute(stmt).scalar_one()
            result = asset_to_dict(refreshed, include_scenes=True)

    # Actualizar FTS5 fuera del lock de sesión anterior
    index_asset_search(asset_id, compute_embeddings=False)
    return result
