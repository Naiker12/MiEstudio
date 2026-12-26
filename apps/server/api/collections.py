from __future__ import annotations

import io
import zipfile
from collections import defaultdict
from pathlib import Path
from typing import Any
from urllib.parse import quote, unquote

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import selectinload

from api.assets import asset_to_dict
from db import SessionLocal, db_write_lock
from domain.models import Asset, Collection, CollectionItem, Scene, SceneTag, utcnow
from providers.text import strip_accents

router = APIRouter(prefix="/collections", tags=["collections"])

DEFAULT_COLLECTIONS = [
    "Campañas",
    "Redes Sociales",
    "Inspiración",
    "Clips nuevos",
]


def seed_default_collections() -> None:
    with db_write_lock:
        with SessionLocal() as session:
            existing = session.execute(
                select(Collection).where(Collection.kind == "manual")
            ).scalars().all()
            if existing:
                return
            for idx, name in enumerate(DEFAULT_COLLECTIONS):
                session.add(Collection(name=name, kind="manual", position=idx))
            session.commit()


class CreateCollectionRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


class RenameCollectionRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)


class AddCollectionItemsRequest(BaseModel):
    assetIds: list[str] = Field(..., min_length=1)


def _load_non_trashed_assets(session) -> list[Asset]:
    return (
        session.execute(
            select(Asset)
            .where(Asset.trashed_at.is_(None))
            .options(
                selectinload(Asset.scenes)
                .selectinload(Scene.scene_tags)
                .selectinload(SceneTag.tag)
            )
            .order_by(Asset.created_at.desc())
        )
        .scalars()
        .all()
    )


@router.get("")
def list_collections() -> dict[str, Any]:
    with SessionLocal() as session:
        manual_rows = (
            session.execute(
                select(Collection)
                .where(Collection.kind == "manual")
                .options(selectinload(Collection.items).selectinload(CollectionItem.asset))
                .order_by(Collection.position.asc(), Collection.created_at.asc())
            )
            .scalars()
            .all()
        )
        manual = []
        for col in manual_rows:
            valid_assets = [
                it.asset
                for it in sorted(col.items, key=lambda x: x.position)
                if it.asset and it.asset.trashed_at is None
            ]
            manual.append(
                {
                    "id": col.id,
                    "name": col.name,
                    "kind": "manual",
                    "itemsCount": len(valid_assets),
                    "previewUrls": [
                        f"/media/thumbs/{Path(a.thumb_path).name}"
                        for a in valid_assets[:3]
                        if a.thumb_path
                    ],
                    "updatedAt": col.updated_at.isoformat() if col.updated_at else None,
                }
            )

        # Carpetas automáticas ("Creadas con tus etiquetas")
        all_assets = _load_non_trashed_assets(session)
        by_tag: dict[str, list[Asset]] = defaultdict(list)
        tag_labels: dict[str, str] = {}
        for asset in all_assets:
            seen_for_asset: set[str] = set()
            for scene in asset.scenes:
                for st in scene.scene_tags:
                    key = st.tag.name.lower()
                    if key not in seen_for_asset:
                        seen_for_asset.add(key)
                        by_tag[key].append(asset)
                        tag_labels.setdefault(key, st.tag.name)

        smart_sorted = sorted(by_tag.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:8]
        smart = [
            {
                "id": f"smart:{quote(tag_labels[key])}",
                "name": tag_labels[key],
                "kind": "smart",
                "itemsCount": len(assets_list),
                "previewUrls": [
                    f"/media/thumbs/{Path(a.thumb_path).name}"
                    for a in assets_list[:3]
                    if a.thumb_path
                ],
                "updatedAt": None,
            }
            for key, assets_list in smart_sorted
        ]

        return {"manual": manual, "smart": smart}


@router.post("")
def create_collection(body: CreateCollectionRequest) -> dict[str, Any]:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="El nombre es obligatorio.")
    with db_write_lock:
        with SessionLocal() as session:
            count = len(
                session.execute(select(Collection).where(Collection.kind == "manual")).scalars().all()
            )
            col = Collection(name=name, kind="manual", position=count)
            session.add(col)
            session.commit()
            session.refresh(col)
            return {
                "id": col.id,
                "name": col.name,
                "kind": "manual",
                "itemsCount": 0,
                "previewUrls": [],
                "updatedAt": col.updated_at.isoformat() if col.updated_at else None,
                "message": f"Colección «{col.name}» creada.",
            }


@router.get("/{collection_id}")
def get_collection(collection_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        if collection_id.startswith("smart:"):
            tag_name = unquote(collection_id.removeprefix("smart:"))
            target = tag_name.lower()
            all_assets = _load_non_trashed_assets(session)
            items = [
                a
                for a in all_assets
                if any(st.tag.name.lower() == target for s in a.scenes for st in s.scene_tags)
            ]
            return {
                "id": collection_id,
                "name": tag_name,
                "kind": "smart",
                "itemsCount": len(items),
                "items": [asset_to_dict(a) for a in items],
            }

        col = session.execute(
            select(Collection)
            .where(Collection.id == collection_id)
            .options(
                selectinload(Collection.items)
                .selectinload(CollectionItem.asset)
                .selectinload(Asset.scenes)
                .selectinload(Scene.scene_tags)
                .selectinload(SceneTag.tag)
            )
        ).scalar_one_or_none()
        if not col:
            raise HTTPException(status_code=404, detail="Colección no encontrada.")

        items = [
            it.asset
            for it in sorted(col.items, key=lambda x: x.position)
            if it.asset and it.asset.trashed_at is None
        ]
        return {
            "id": col.id,
            "name": col.name,
            "kind": col.kind,
            "itemsCount": len(items),
            "items": [asset_to_dict(a) for a in items],
        }


@router.patch("/{collection_id}")
def rename_collection(collection_id: str, body: RenameCollectionRequest) -> dict[str, Any]:
    if collection_id.startswith("smart:"):
        raise HTTPException(status_code=400, detail="Las carpetas automáticas no se pueden renombrar.")
    clean = body.name.strip()
    if not clean:
        raise HTTPException(status_code=400, detail="El nombre es obligatorio.")
    with db_write_lock:
        with SessionLocal() as session:
            col = session.execute(
                select(Collection).where(Collection.id == collection_id)
            ).scalar_one_or_none()
            if not col:
                raise HTTPException(status_code=404, detail="Colección no encontrada.")
            col.name = clean
            col.updated_at = utcnow()
            session.commit()
            session.refresh(col)
            return {
                "id": col.id,
                "name": col.name,
                "kind": col.kind,
                "message": f"Colección renombrada a «{col.name}».",
            }


@router.delete("/{collection_id}")
def delete_collection(collection_id: str) -> dict[str, Any]:
    if collection_id.startswith("smart:"):
        raise HTTPException(status_code=400, detail="Las carpetas automáticas no se pueden eliminar.")
    with db_write_lock:
        with SessionLocal() as session:
            col = session.execute(
                select(Collection).where(Collection.id == collection_id)
            ).scalar_one_or_none()
            if not col:
                raise HTTPException(status_code=404, detail="Colección no encontrada.")
            name = col.name
            session.delete(col)
            session.commit()
    return {"deleted": True, "id": collection_id, "message": f"Colección «{name}» eliminada."}


@router.post("/{collection_id}/items")
def add_collection_items(
    collection_id: str, body: AddCollectionItemsRequest
) -> dict[str, Any]:
    if collection_id.startswith("smart:"):
        raise HTTPException(status_code=400, detail="Las carpetas automáticas se llenan por etiquetas.")
    with db_write_lock:
        with SessionLocal() as session:
            col = session.execute(
                select(Collection).where(Collection.id == collection_id)
            ).scalar_one_or_none()
            if not col:
                raise HTTPException(status_code=404, detail="Colección no encontrada.")

            existing_items = (
                session.execute(
                    select(CollectionItem).where(CollectionItem.collection_id == collection_id)
                )
                .scalars()
                .all()
            )
            next_pos = len(existing_items)
            added = 0
            for aid in body.assetIds:
                asset = session.execute(select(Asset).where(Asset.id == aid)).scalar_one_or_none()
                if not asset or asset.trashed_at is not None:
                    continue
                res = session.execute(
                    sqlite_insert(CollectionItem)
                    .values(collection_id=collection_id, asset_id=aid, position=next_pos)
                    .on_conflict_do_nothing(index_elements=["collection_id", "asset_id"])
                )
                if res.rowcount:
                    next_pos += 1
                    added += 1
            col.updated_at = utcnow()
            col_name = col.name
            session.commit()
    msg = (
        f"{added} {'clip añadido' if added == 1 else 'clips añadidos'} a «{col_name}»."
        if added > 0
        else f"Los clips seleccionados ya estaban en «{col_name}»."
    )
    return {"collectionId": collection_id, "added": added, "message": msg}


@router.delete("/{collection_id}/items/{asset_id}")
def remove_collection_item(collection_id: str, asset_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            item = session.execute(
                select(CollectionItem).where(
                    CollectionItem.collection_id == collection_id,
                    CollectionItem.asset_id == asset_id,
                )
            ).scalar_one_or_none()
            if item:
                session.delete(item)
                session.commit()
    return {"removed": True, "message": "Clip quitado de la colección."}


@router.get("/{collection_id}/export")
def export_collection_zip(collection_id: str) -> StreamingResponse:
    detail = get_collection(collection_id)
    with SessionLocal() as session:
        ids = [it["id"] for it in detail["items"]]
        assets = (
            session.execute(select(Asset).where(Asset.id.in_(ids))).scalars().all()
            if ids
            else []
        )
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for idx, asset in enumerate(assets, start=1):
                p = Path(asset.path)
                if p.is_file():
                    zf.write(p, arcname=f"{idx:02d}_{Path(asset.original_name).name}")
        buf.seek(0)
    ascii_name = strip_accents(str(detail["name"]).lower())
    slug = "".join(ch if (ch.isascii() and ch.isalnum()) else "_" for ch in ascii_name)[:32].strip("_") or "coleccion"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="miestudio_{slug}.zip"'},
    )
