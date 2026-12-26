from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import selectinload

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import (
    Asset,
    Attachment,
    DuplicateGroup,
    DuplicateItem,
    Project,
    Scene,
    Slide,
    utcnow,
)


def _safe_unlink(candidate: Path | None, data_dir: Path) -> bool:
    if not candidate:
        return False
    try:
        resolved_root = data_dir.resolve()
        resolved = candidate.resolve()
        if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
            return False
        resolved.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def trash_asset(asset_id: str) -> Asset | None:
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one_or_none()
            if not asset:
                return None
            if asset.trashed_at is None:
                asset.trashed_at = utcnow()
                asset.updated_at = utcnow()
                session.commit()
                session.refresh(asset)
            return asset


def restore_asset(asset_id: str) -> Asset | None:
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one_or_none()
            if not asset:
                return None
            asset.trashed_at = None
            asset.updated_at = utcnow()
            session.commit()
            session.refresh(asset)
            return asset


def trash_project(project_id: str) -> Project | None:
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project).where(Project.id == project_id)
            ).scalar_one_or_none()
            if not project:
                return None
            if project.trashed_at is None:
                project.trashed_at = utcnow()
                project.updated_at = utcnow()
                session.commit()
                session.refresh(project)
            return project


def restore_project(project_id: str) -> Project | None:
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project).where(Project.id == project_id)
            ).scalar_one_or_none()
            if not project:
                return None
            project.trashed_at = None
            project.updated_at = utcnow()
            session.commit()
            session.refresh(project)
            return project


def permanently_delete_asset(asset_id: str) -> dict[str, Any]:
    """Borra un clip de forma definitiva: vectores, FTS, filas y archivos no compartidos."""
    data_dir = get_settings().data_dir
    thumbs_dir = data_dir / "thumbs"

    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(
                select(Asset).where(Asset.id == asset_id).options(selectinload(Asset.scenes))
            ).scalar_one_or_none()
            if not asset:
                return {"deleted": False, "filesRemoved": 0}

            sha256 = asset.sha256
            scene_ids = [s.id for s in asset.scenes]
            candidate_paths: list[Path] = []
            for raw in (asset.path, asset.thumb_path, asset.proxy_path):
                if raw:
                    candidate_paths.append(Path(raw))
            for sc in asset.scenes:
                if sc.thumb_path:
                    candidate_paths.append(Path(sc.thumb_path))
                try:
                    for fname in json.loads(sc.frame_paths or "[]"):
                        candidate_paths.append(thumbs_dir / str(fname))
                except json.JSONDecodeError:
                    pass

            for sid in scene_ids:
                session.execute(text("DELETE FROM scene_vectors WHERE scene_id = :sid"), {"sid": sid})
                session.execute(text("DELETE FROM scene_fts WHERE rowid = :rid"), {"rid": sid})

            session.delete(asset)
            session.flush()

            # Limpiar grupos de duplicados que queden con menos de 2 clips
            groups = session.execute(
                select(DuplicateGroup).options(selectinload(DuplicateGroup.items))
            ).scalars().all()
            for grp in groups:
                if len(grp.items) < 2:
                    session.delete(grp)

            shared_count = int(
                session.execute(
                    select(func.count(Asset.id)).where(Asset.sha256 == sha256)
                ).scalar_one()
                or 0
            )
            session.commit()

    files_removed = 0
    if shared_count == 0:
        seen_resolved: set[str] = set()
        for path in candidate_paths:
            key = str(path)
            if key in seen_resolved:
                continue
            seen_resolved.add(key)
            if _safe_unlink(path, data_dir):
                files_removed += 1

    return {
        "deleted": True,
        "filesRemoved": files_removed,
        "keptSharedFiles": shared_count > 0,
    }


def permanently_delete_project(project_id: str) -> dict[str, Any]:
    """Borra un carrusel de forma definitiva junto con sus renders y adjuntos propios."""
    data_dir = get_settings().data_dir
    with db_write_lock:
        with SessionLocal() as session:
            project = session.execute(
                select(Project)
                .where(Project.id == project_id)
                .options(selectinload(Project.slides).selectinload(Slide.versions))
            ).scalar_one_or_none()
            if not project:
                return {"deleted": False, "filesRemoved": 0}

            attachments = (
                session.execute(select(Attachment).where(Attachment.project_id == project_id))
                .scalars()
                .all()
            )
            candidate_paths: list[Path] = []
            for slide in project.slides:
                if slide.render_path:
                    candidate_paths.append(Path(slide.render_path))
                for ver in slide.versions:
                    if ver.render_path:
                        candidate_paths.append(Path(ver.render_path))
            for att in attachments:
                if att.path:
                    candidate_paths.append(Path(att.path))

            session.delete(project)
            session.commit()

    files_removed = 0
    seen: set[str] = set()
    for p in candidate_paths:
        key = str(p)
        if key in seen:
            continue
        seen.add(key)
        if _safe_unlink(p, data_dir):
            files_removed += 1
    return {"deleted": True, "filesRemoved": files_removed}


def list_trash_items() -> dict[str, Any]:
    with SessionLocal() as session:
        trashed_assets = (
            session.execute(
                select(Asset)
                .where(Asset.trashed_at.is_not(None))
                .order_by(Asset.trashed_at.desc())
            )
            .scalars()
            .all()
        )
        trashed_projects = (
            session.execute(
                select(Project)
                .where(Project.trashed_at.is_not(None))
                .options(selectinload(Project.slides))
                .order_by(Project.trashed_at.desc())
            )
            .scalars()
            .all()
        )
        return {
            "assets": [
                {
                    "id": a.id,
                    "title": a.title or Path(a.original_name).stem,
                    "originalName": a.original_name,
                    "size": a.size,
                    "duration": a.duration,
                    "thumbUrl": f"/media/thumbs/{Path(a.thumb_path).name}" if a.thumb_path else None,
                    "trashedAt": a.trashed_at.isoformat() if a.trashed_at else None,
                }
                for a in trashed_assets
            ],
            "projects": [
                {
                    "id": p.id,
                    "title": p.title,
                    "slidesCount": len(p.slides),
                    "trashedAt": p.trashed_at.isoformat() if p.trashed_at else None,
                }
                for p in trashed_projects
            ],
            "totalAssets": len(trashed_assets),
            "totalProjects": len(trashed_projects),
            "totalReclaimableBytes": sum(a.size for a in trashed_assets),
        }


def empty_trash() -> dict[str, Any]:
    with SessionLocal() as session:
        asset_ids = (
            session.execute(select(Asset.id).where(Asset.trashed_at.is_not(None)))
            .scalars()
            .all()
        )
        project_ids = (
            session.execute(select(Project.id).where(Project.trashed_at.is_not(None)))
            .scalars()
            .all()
        )

    files_removed = 0
    for aid in asset_ids:
        res = permanently_delete_asset(aid)
        files_removed += int(res.get("filesRemoved", 0))
    for pid in project_ids:
        res = permanently_delete_project(pid)
        files_removed += int(res.get("filesRemoved", 0))

    return {
        "ok": True,
        "deletedAssets": len(asset_ids),
        "deletedProjects": len(project_ids),
        "filesRemoved": files_removed,
        "message": (
            f"Papelera vaciada: {len(asset_ids)} clips y {len(project_ids)} carruseles eliminados definitivamente."
        ),
    }
