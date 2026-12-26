from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import Asset, Job, Project, Scene, SceneTag, Slide, SlideAsset, Tag, utcnow
from pipelines.search_index import find_similar_assets, index_asset_search
from services.deletion import (
    permanently_delete_asset,
    restore_asset as move_asset_from_trash,
    trash_asset,
)
from workers.runner import enqueue_asset_processing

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


class SceneFocusPatch(BaseModel):
    focusX: float = Field(..., ge=0.0, le=1.0)
    focusY: float = Field(..., ge=0.0, le=1.0)


def _compute_used_counts(asset_ids: list[str]) -> dict[str, int]:
    """Calcula 'Usado en N carruseles' desde slide_assets excluyendo proyectos en papelera."""
    if not asset_ids:
        return {}
    with SessionLocal() as session:
        rows = session.execute(
            select(SlideAsset.asset_id, func.count(func.distinct(Slide.project_id)))
            .join(Slide, Slide.id == SlideAsset.slide_id)
            .join(Project, Project.id == Slide.project_id)
            .where(
                SlideAsset.asset_id.in_(asset_ids),
                Project.trashed_at.is_(None),
            )
            .group_by(SlideAsset.asset_id)
        ).all()
    return {aid: int(cnt) for aid, cnt in rows}


def asset_to_dict(
    asset: Asset,
    include_scenes: bool = False,
    used_count_override: int | None = None,
) -> dict[str, Any]:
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

    quality_scores = [
        float(s.quality_score) for s in asset.scenes if s.quality_score is not None
    ]
    best_quality = max(quality_scores) if quality_scores else None
    orientation = "unknown"
    if asset.width and asset.height:
        ratio = asset.width / asset.height
        orientation = "vertical" if ratio < 0.9 else ("horizontal" if ratio > 1.1 else "square")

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
        "orientation": orientation,
        "size": asset.size,
        "sha256": asset.sha256,
        "thumbUrl": thumb_url,
        "proxyUrl": proxy_url,
        "originalUrl": original_url,
        "usedCount": (
            used_count_override
            if used_count_override is not None
            else _compute_used_counts([asset.id]).get(asset.id, 0)
        ),
        "isFavorite": asset.is_favorite,
        "bestQualityScore": best_quality,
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
                "qualityScore": s.quality_score,
                "bestFrame": s.best_frame,
                "focusX": s.focus_x if s.focus_x is not None else 0.5,
                "focusY": s.focus_y if s.focus_y is not None else 0.5,
            }
            for s in asset.scenes
        ]
    return payload


@router.get("")
def list_assets(
    cursor: str | None = Query(default=None),
    limit: int = Query(default=24, ge=1, le=100),
    tag: str | None = Query(default=None),
    orientation: str | None = Query(default=None),
    unused: bool = Query(default=False),
    min_quality: float | None = Query(default=None, ge=0.0, le=100.0),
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
                for a in filtered
                if any(
                    st.tag.name.lower() == target
                    for s in a.scenes
                    for st in s.scene_tags
                )
            ]
        if orientation in ("vertical", "horizontal", "square"):
            def _matches_orientation(a: Asset) -> bool:
                if not a.width or not a.height:
                    return False
                r = a.width / a.height
                if orientation == "vertical":
                    return r < 0.9
                if orientation == "horizontal":
                    return r > 1.1
                return 0.9 <= r <= 1.1

            filtered = [a for a in filtered if _matches_orientation(a)]
        if unused:
            filtered = [a for a in filtered if (a.used_count or 0) == 0]
        if min_quality is not None:
            filtered = [
                a
                for a in filtered
                if any(
                    (s.quality_score or 0.0) >= min_quality
                    for s in a.scenes
                    if s.quality_score is not None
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

        used_map = _compute_used_counts([a.id for a in page])
        return {
            "items": [asset_to_dict(a, used_count_override=used_map.get(a.id, 0)) for a in page],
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


class BatchAssetsRequest(BaseModel):
    assetIds: list[str] = Field(..., min_length=1, max_length=200)


@router.post("/trash")
def batch_trash_assets(body: BatchAssetsRequest) -> dict[str, Any]:
    trashed_ids: list[str] = []
    freed_bytes = 0
    for raw_id in dict.fromkeys(body.assetIds):
        moved = trash_asset(raw_id)
        if moved:
            trashed_ids.append(moved.id)
            freed_bytes += int(moved.size or 0)
    if not trashed_ids:
        raise HTTPException(status_code=404, detail="No se encontró ningún clip para mover a la papelera.")
    count = len(trashed_ids)
    return {
        "trashedIds": trashed_ids,
        "count": count,
        "freedBytes": freed_bytes,
        "message": (
            "Clip movido a la papelera."
            if count == 1
            else f"{count} clips movidos a la papelera."
        ),
    }


@router.post("/restore")
def batch_restore_assets(body: BatchAssetsRequest) -> dict[str, Any]:
    restored_ids: list[str] = []
    for raw_id in dict.fromkeys(body.assetIds):
        restored = move_asset_from_trash(raw_id)
        if restored:
            restored_ids.append(restored.id)
    if not restored_ids:
        raise HTTPException(status_code=404, detail="No se encontró ningún clip para restaurar.")
    count = len(restored_ids)
    return {
        "restoredIds": restored_ids,
        "count": count,
        "message": (
            "Clip restaurado en tu biblioteca."
            if count == 1
            else f"{count} clips restaurados en tu biblioteca."
        ),
    }


@router.post("/purge")
def batch_purge_assets(body: BatchAssetsRequest) -> dict[str, Any]:
    deleted_ids: list[str] = []
    files_removed = 0
    kept_shared = False
    for raw_id in dict.fromkeys(body.assetIds):
        res = permanently_delete_asset(raw_id)
        if res.get("deleted"):
            deleted_ids.append(raw_id)
            files_removed += int(res.get("filesRemoved", 0))
            if res.get("keptSharedFiles"):
                kept_shared = True
    if not deleted_ids:
        raise HTTPException(status_code=404, detail="No se encontró ningún clip para eliminar.")
    count = len(deleted_ids)
    return {
        "deletedIds": deleted_ids,
        "count": count,
        "filesRemoved": files_removed,
        "keptSharedFiles": kept_shared,
        "message": (
            "Clip eliminado definitivamente."
            if count == 1
            else f"{count} clips eliminados definitivamente."
        ),
    }


@router.delete("/{asset_id}")
def delete_asset_to_trash(
    asset_id: str,
    permanent: bool = Query(default=False),
) -> dict[str, Any]:
    if permanent:
        res = permanently_delete_asset(asset_id)
        if not res.get("deleted"):
            raise HTTPException(status_code=404, detail="Clip no encontrado.")
        return {
            "id": asset_id,
            "trashed": False,
            "deleted": True,
            "filesRemoved": res.get("filesRemoved", 0),
            "keptSharedFiles": res.get("keptSharedFiles", False),
            "message": "Clip eliminado definitivamente.",
        }
    moved = trash_asset(asset_id)
    if not moved:
        raise HTTPException(status_code=404, detail="Clip no encontrado.")
    return {"id": asset_id, "trashed": True, "message": "Clip movido a la papelera."}


@router.post("/{asset_id}/restore")
def restore_trashed_asset_endpoint(asset_id: str) -> dict[str, Any]:
    restored = move_asset_from_trash(asset_id)
    if not restored:
        raise HTTPException(status_code=404, detail="Clip no encontrado.")
    return {"id": asset_id, "trashed": False, "message": "Clip restaurado en tu biblioteca."}


@router.post("/{asset_id}/reanalyze")
def reanalyze_asset(asset_id: str) -> dict[str, Any]:
    """Vuelve a analizar escenas, transcripción, etiquetas e índices de un clip activo."""
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one_or_none()
            if not asset or asset.trashed_at is not None:
                raise HTTPException(status_code=404, detail="Clip no encontrado.")
            job = Job(type="reanalyze", status="running", total_items=1, done_items=0, progress=0.05)
            session.add(job)
            session.flush()
            asset.job_id = job.id
            asset.status = "queued"
            asset.current_step = "saving"
            asset.progress = 0.05
            asset.error_message = None
            asset.updated_at = utcnow()
            session.commit()
            job_id = job.id

    enqueue_asset_processing(asset_id)
    return {
        "assetId": asset_id,
        "jobId": job_id,
        "status": "queued",
        "message": "Reanalizando el clip en segundo plano…",
    }


@router.patch("/{asset_id}/scenes/{scene_id}/focus")
def patch_scene_focus(
    asset_id: str, scene_id: int, body: SceneFocusPatch
) -> dict[str, Any]:
    fx = round(max(0.0, min(1.0, float(body.focusX))), 4)
    fy = round(max(0.0, min(1.0, float(body.focusY))), 4)
    with db_write_lock:
        with SessionLocal() as session:
            scene = session.execute(
                select(Scene).where(Scene.id == scene_id, Scene.asset_id == asset_id)
            ).scalar_one_or_none()
            if not scene:
                raise HTTPException(status_code=404, detail="Escena no encontrada.")
            scene.focus_x = fx
            scene.focus_y = fy
            session.commit()
    return {
        "ok": True,
        "sceneId": scene_id,
        "focusX": fx,
        "focusY": fy,
        "message": "Punto de enfoque guardado.",
    }
