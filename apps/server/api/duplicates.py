from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import Asset, DuplicateGroup, DuplicateItem, Scene, utcnow

router = APIRouter(prefix="/duplicates", tags=["duplicates"])


def _hamming_hex(a: str | None, b: str | None) -> int | None:
    if not a or not b:
        return None
    try:
        return bin(int(a, 16) ^ int(b, 16)).count("1")
    except ValueError:
        return None


def _best_quality_key(asset: Asset) -> tuple[int, int, str]:
    return (
        (asset.width or 0) * (asset.height or 0),
        asset.size or 0,
        asset.id,
    )


def _scan_and_sync_groups() -> None:
    """Detecta duplicados exactos (SHA-256) y muy parecidos (pHash <= 6) sin borrar archivos."""
    with db_write_lock:
        with SessionLocal() as session:
            assets = (
                session.execute(
                    select(Asset)
                    .where(Asset.trashed_at.is_(None))
                    .options(selectinload(Asset.scenes))
                    .order_by(Asset.created_at.asc())
                )
                .scalars()
                .all()
            )

            # 1) Exactos por SHA-256
            by_sha: dict[str, list[Asset]] = defaultdict(list)
            for a in assets:
                if a.sha256:
                    by_sha[a.sha256].append(a)

            grouped_asset_ids: set[str] = set()
            clusters: list[tuple[str, str, list[Asset]]] = []
            for sha, group_assets in by_sha.items():
                if len(group_assets) >= 2:
                    clusters.append((f"sha:{sha}", "sha256", group_assets))
                    grouped_asset_ids.update(a.id for a in group_assets)

            # 2) Casi idénticos por pHash (distancia <= 6) entre los no agrupados
            remaining = [a for a in assets if a.id not in grouped_asset_ids and a.scenes and a.scenes[0].phash]
            visited: set[str] = set()
            for i, a in enumerate(remaining):
                if a.id in visited:
                    continue
                cluster = [a]
                visited.add(a.id)
                ph_a = a.scenes[0].phash
                for b in remaining[i + 1 :]:
                    if b.id in visited:
                        continue
                    dist = _hamming_hex(ph_a, b.scenes[0].phash)
                    if dist is not None and dist <= 6:
                        cluster.append(b)
                        visited.add(b.id)
                if len(cluster) >= 2:
                    ids_sig = "_".join(sorted(x.id[:8] for x in cluster))
                    clusters.append((f"phash:{ids_sig}", "phash", cluster))

            active_sigs = {sig for sig, _reason, _items in clusters}

            # Re-sincronizar grupos abiertos
            existing_groups = session.execute(select(DuplicateGroup)).scalars().all()
            existing_by_sig = {g.signature: g for g in existing_groups}
            for old in existing_groups:
                if old.status == "open" and old.signature not in active_sigs:
                    session.delete(old)

            for sig, reason, cluster_assets in clusters:
                best = max(cluster_assets, key=_best_quality_key)
                if sig in existing_by_sig:
                    group = existing_by_sig[sig]
                    if group.status == "resolved":
                        continue
                else:
                    label = best.title or Path(best.original_name).stem
                    group = DuplicateGroup(
                        signature=sig,
                        reason=reason,
                        label=label,
                        status="open",
                    )
                    session.add(group)
                    session.flush()

                for asset in cluster_assets:
                    is_rec = asset.id == best.id
                    session.execute(
                        sqlite_insert(DuplicateItem)
                        .values(
                            group_id=group.id,
                            asset_id=asset.id,
                            decision="keep" if is_rec else "trash",
                            is_recommended=is_rec,
                        )
                        .on_conflict_do_nothing(index_elements=["group_id", "asset_id"])
                    )
            session.commit()


def _serialize_duplicates_state() -> dict[str, Any]:
    with SessionLocal() as session:
        groups = (
            session.execute(
                select(DuplicateGroup)
                .where(DuplicateGroup.status == "open")
                .options(selectinload(DuplicateGroup.items).selectinload(DuplicateItem.asset))
                .order_by(DuplicateGroup.created_at.desc())
            )
            .scalars()
            .all()
        )
        out_groups: list[dict[str, Any]] = []
        total_reclaimable = 0

        for g in groups:
            valid_items = [it for it in g.items if it.asset and it.asset.trashed_at is None]
            if len(valid_items) < 2:
                continue
            total_size = sum(it.asset.size or 0 for it in valid_items)
            reclaimable = sum(
                it.asset.size or 0 for it in valid_items if not it.is_recommended
            )
            total_reclaimable += reclaimable
            valid_items.sort(key=lambda it: (0 if it.is_recommended else 1, it.asset.id))
            out_groups.append(
                {
                    "id": g.id,
                    "reason": g.reason,
                    "label": g.label,
                    "count": len(valid_items),
                    "totalSize": total_size,
                    "reclaimableSize": reclaimable,
                    "items": [
                        {
                            "assetId": it.asset.id,
                            "originalName": it.asset.original_name,
                            "title": it.asset.title or Path(it.asset.original_name).stem,
                            "duration": it.asset.duration,
                            "width": it.asset.width,
                            "height": it.asset.height,
                            "size": it.asset.size,
                            "thumbUrl": (
                                f"/media/thumbs/{Path(it.asset.thumb_path).name}"
                                if it.asset.thumb_path
                                else None
                            ),
                            "isRecommended": it.is_recommended,
                            "decision": it.decision,
                        }
                        for it in valid_items
                    ],
                }
            )

        trashed = (
            session.execute(
                select(Asset)
                .where(Asset.trashed_at.is_not(None))
                .order_by(Asset.trashed_at.desc())
                .limit(50)
            )
            .scalars()
            .all()
        )
        trashed_list = [
            {
                "id": a.id,
                "title": a.title or Path(a.original_name).stem,
                "originalName": a.original_name,
                "size": a.size,
                "duration": a.duration,
                "thumbUrl": f"/media/thumbs/{Path(a.thumb_path).name}" if a.thumb_path else None,
                "trashedAt": a.trashed_at.isoformat() if a.trashed_at else None,
            }
            for a in trashed
        ]

        return {
            "groups": out_groups,
            "openCount": len(out_groups),
            "totalReclaimableBytes": total_reclaimable,
            "trashedItems": trashed_list,
        }


class ResolveDuplicateRequest(BaseModel):
    keepAssetIds: list[str] = Field(default_factory=list)
    discardAssetIds: list[str] = Field(default_factory=list)


@router.get("")
def list_duplicates() -> dict[str, Any]:
    _scan_and_sync_groups()
    return _serialize_duplicates_state()


@router.post("/scan")
def rescan_duplicates() -> dict[str, Any]:
    _scan_and_sync_groups()
    return _serialize_duplicates_state()


@router.post("/{group_id}/resolve")
def resolve_duplicate_group(group_id: str, body: ResolveDuplicateRequest) -> dict[str, Any]:
    freed_bytes = 0
    trashed_ids: list[str] = []
    with db_write_lock:
        with SessionLocal() as session:
            group = session.execute(
                select(DuplicateGroup)
                .where(DuplicateGroup.id == group_id)
                .options(selectinload(DuplicateGroup.items).selectinload(DuplicateItem.asset))
            ).scalar_one_or_none()
            if not group:
                raise HTTPException(status_code=404, detail="Grupo no encontrado.")

            keep_set = set(body.keepAssetIds)
            discard_set = set(body.discardAssetIds)

            for it in group.items:
                if it.asset_id in discard_set and it.asset_id not in keep_set:
                    it.decision = "trash"
                    if it.asset and it.asset.trashed_at is None:
                        it.asset.trashed_at = utcnow()
                        freed_bytes += it.asset.size or 0
                        trashed_ids.append(it.asset_id)
                else:
                    it.decision = "keep"

            group.status = "resolved"
            group.updated_at = utcnow()
            session.commit()

    return {
        "groupId": group_id,
        "freedBytes": freed_bytes,
        "trashedAssetIds": trashed_ids,
        "message": f"{len(trashed_ids)} {'clip movido' if len(trashed_ids) == 1 else 'clips movidos'} a la papelera segura.",
    }


@router.post("/{group_id}/keep-all")
def keep_all_in_group(group_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            group = session.execute(
                select(DuplicateGroup)
                .where(DuplicateGroup.id == group_id)
                .options(selectinload(DuplicateGroup.items))
            ).scalar_one_or_none()
            if not group:
                raise HTTPException(status_code=404, detail="Grupo no encontrado.")
            for it in group.items:
                it.decision = "keep"
            group.status = "resolved"
            group.updated_at = utcnow()
            session.commit()
    return {"groupId": group_id, "status": "resolved", "message": "Se conservaron todas las tomas."}


@router.post("/{group_id}/undo")
def undo_duplicate_group(group_id: str) -> dict[str, Any]:
    restored = 0
    with db_write_lock:
        with SessionLocal() as session:
            group = session.execute(
                select(DuplicateGroup)
                .where(DuplicateGroup.id == group_id)
                .options(selectinload(DuplicateGroup.items).selectinload(DuplicateItem.asset))
            ).scalar_one_or_none()
            if not group:
                raise HTTPException(status_code=404, detail="Grupo no encontrado.")
            for it in group.items:
                if it.asset and it.asset.trashed_at is not None:
                    it.asset.trashed_at = None
                    restored += 1
            group.status = "open"
            group.updated_at = utcnow()
            session.commit()
    return {
        "groupId": group_id,
        "restored": restored,
        "message": f"{restored} {'clip restaurado' if restored == 1 else 'clips restaurados'} en tu biblioteca.",
    }


@router.post("/restore/{asset_id}")
def restore_trashed_asset(asset_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one_or_none()
            if not asset:
                raise HTTPException(status_code=404, detail="Clip no encontrado.")
            asset.trashed_at = None
            asset.updated_at = utcnow()
            session.commit()
    return {"restored": True, "assetId": asset_id, "message": "Clip restaurado en tu biblioteca."}
