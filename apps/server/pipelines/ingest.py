from __future__ import annotations

import json
import re
import time
from pathlib import Path
from typing import Callable, TypeVar

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import Asset, Job, ProcessingStepRecord, Scene, SceneTag, Tag, utcnow
from pipelines.events import emit_event
from pipelines.search_index import index_asset_search
from providers.base import ClipDescription
from providers.llm import call_structured_json
from pipelines.media import (
    VideoMetadata,
    compute_phash,
    detect_scenes,
    extract_scene_frames,
    extract_thumbnail,
    generate_proxy_480p,
    probe_video,
)

T = TypeVar("T")
STEP_MODEL_VERSION = "stage1-v1"
MAX_RETRIES = 3


def _retry(fn: Callable[[], T], retries: int = MAX_RETRIES) -> T:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001
            last_exc = exc
            if attempt < retries - 1:
                time.sleep(0.6 * (2**attempt))
    assert last_exc is not None
    raise last_exc


def _humanize_title(filename: str) -> str:
    stem = Path(filename).stem
    cleaned = re.sub(r"[_\-.]+", " ", stem).strip()
    cleaned = re.sub(r"\s+", " ", cleaned)
    if not cleaned:
        return "Clip sin título"
    return cleaned[:1].upper() + cleaned[1:]


def _build_stage1_tags(meta: VideoMetadata, original_name: str, scene_count: int) -> list[tuple[str, str]]:
    tags: list[tuple[str, str]] = []
    if meta.width and meta.height:
        ratio = meta.width / meta.height
        if ratio < 0.85:
            tags.append(("shot", "Vertical 9:16"))
        elif ratio > 1.2:
            tags.append(("shot", "Horizontal 16:9"))
        else:
            tags.append(("shot", "Cuadrado 1:1"))
        if max(meta.width, meta.height) >= 1920:
            tags.append(("look", "HD"))

    if meta.duration < 10:
        tags.append(("look", "Corto"))
    elif meta.duration <= 60:
        tags.append(("look", "Reel"))
    else:
        tags.append(("look", "Largo"))

    ext = Path(original_name).suffix.lstrip(".").upper()
    if ext:
        tags.append(("custom", ext))
    if meta.has_audio:
        tags.append(("custom", "Con audio"))
    if scene_count > 1:
        tags.append(("shot", f"{scene_count} escenas"))
    return tags


def _get_step_cache(sha256: str, step: str) -> dict | None:
    with SessionLocal() as session:
        rec = session.execute(
            select(ProcessingStepRecord).where(
                ProcessingStepRecord.sha256 == sha256,
                ProcessingStepRecord.step == step,
                ProcessingStepRecord.model_version == STEP_MODEL_VERSION,
            )
        ).scalar_one_or_none()
        if not rec:
            return None
        try:
            return json.loads(rec.result_json)
        except json.JSONDecodeError:
            return None


def _save_step_cache(sha256: str, step: str, result: dict) -> None:
    encoded = json.dumps(result, ensure_ascii=False)
    with db_write_lock:
        with SessionLocal() as session:
            stmt = (
                sqlite_insert(ProcessingStepRecord)
                .values(
                    sha256=sha256,
                    step=step,
                    model_version=STEP_MODEL_VERSION,
                    result_json=encoded,
                )
                .on_conflict_do_update(
                    index_elements=["sha256", "step", "model_version"],
                    set_={"result_json": encoded},
                )
            )
            session.execute(stmt)
            session.commit()


def _upsert_tag(session, category: str, name: str) -> Tag:
    session.execute(
        sqlite_insert(Tag)
        .values(category=category, name=name)
        .on_conflict_do_nothing(index_elements=["category", "name"])
    )
    session.flush()
    return session.execute(
        select(Tag).where(Tag.category == category, Tag.name == name)
    ).scalar_one()


def _update_asset(asset_id: str, **fields) -> None:
    with db_write_lock:
        with SessionLocal() as session:
            asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one()
            for key, value in fields.items():
                setattr(asset, key, value)
            asset.updated_at = utcnow()
            session.commit()


def _recompute_job_progress(job_id: str) -> tuple[int, int, int, str]:
    with db_write_lock:
        with SessionLocal() as session:
            job = session.execute(select(Job).where(Job.id == job_id)).scalar_one()
            assets = session.execute(select(Asset).where(Asset.job_id == job_id)).scalars().all()
            total = len(assets)
            done = sum(1 for a in assets if a.status == "done")
            failed = sum(1 for a in assets if a.status == "error")
            avg_progress = sum(a.progress for a in assets) / total if total else 0.0

            job.total_items = total
            job.done_items = done
            job.failed_items = failed
            job.progress = round(avg_progress, 4)

            if total > 0 and (done + failed) >= total:
                job.status = "done" if failed == 0 else ("partial" if done > 0 else "error")
            else:
                job.status = "running"
            job.updated_at = utcnow()
            status = job.status
            session.commit()
            return done, failed, total, status


def process_asset(asset_id: str) -> None:
    """Pipeline idempotente de Etapa 1 para un video. Un fallo no detiene a los demás."""
    settings = get_settings()

    with SessionLocal() as session:
        asset = session.execute(select(Asset).where(Asset.id == asset_id)).scalar_one_or_none()
        if not asset:
            return
        job_id = asset.job_id
        video_path = Path(asset.path)
        sha256 = asset.sha256
        original_name = asset.original_name

    if not job_id:
        return

    try:
        # Paso 2a: Inspección real con ffprobe + validación
        _update_asset(asset_id, status="processing", current_step="media", progress=0.15)
        emit_event(
            job_id,
            "asset.progress",
            {
                "assetId": asset_id,
                "step": "media",
                "label": "Inspeccionando video",
                "value": 0.15,
            },
        )
        meta = _retry(lambda: probe_video(video_path))
        _update_asset(
            asset_id,
            duration=meta.duration,
            width=meta.width,
            height=meta.height,
        )

        # Paso 2b: Miniatura y copia ligera 480p (idempotente por sha256)
        media_cache = _get_step_cache(sha256, "media")
        thumb_name = f"{sha256[:16]}.jpg"
        proxy_name = f"{sha256[:16]}_480p.mp4"
        thumb_path = settings.data_dir / "thumbs" / thumb_name
        proxy_path = settings.data_dir / "proxies" / proxy_name

        if media_cache and thumb_path.exists() and proxy_path.exists():
            pass
        else:
            emit_event(
                job_id,
                "asset.progress",
                {
                    "assetId": asset_id,
                    "step": "media",
                    "label": "Generando miniatura y 480p",
                    "value": 0.3,
                },
            )
            _retry(
                lambda: extract_thumbnail(
                    video_path, thumb_path, at_second=min(0.8, max(0.0, meta.duration * 0.15))
                )
            )
            _update_asset(asset_id, thumb_path=str(thumb_path), progress=0.4)
            emit_event(
                job_id,
                "asset.thumb",
                {
                    "assetId": asset_id,
                    "thumbUrl": f"/media/thumbs/{thumb_name}",
                },
            )
            _retry(lambda: generate_proxy_480p(video_path, proxy_path))
            _save_step_cache(
                sha256,
                "media",
                {"thumb": thumb_name, "proxy": proxy_name},
            )

        _update_asset(
            asset_id,
            thumb_path=str(thumb_path),
            proxy_path=str(proxy_path),
            current_step="scenes",
            progress=0.58,
        )
        emit_event(
            job_id,
            "asset.thumb",
            {"assetId": asset_id, "thumbUrl": f"/media/thumbs/{thumb_name}"},
        )
        emit_event(
            job_id,
            "asset.progress",
            {
                "assetId": asset_id,
                "step": "scenes",
                "label": "Cortando escenas y fotogramas",
                "value": 0.58,
            },
        )

        # Paso 3: Detectar escenas y extraer hasta 3 fotogramas por escena (tope razonable)
        scenes_ranges = _retry(lambda: detect_scenes(video_path, meta.duration))
        # Evita cientos de miniaturas en videos muy largos durante Etapa 1
        scenes_ranges = scenes_ranges[:24]
        created_scene_ids: list[int] = []

        # Extraer fotogramas fuera del lock SQLite; persistir escenas dentro del lock
        prepared_scenes: list[dict] = []
        for idx, (start_s, end_s) in enumerate(scenes_ranges):
            prefix = f"{sha256[:12]}_s{idx + 1:02d}"
            frames = extract_scene_frames(
                video_path,
                settings.data_dir / "thumbs",
                prefix=prefix,
                start_s=start_s,
                end_s=end_s,
                count=3,
            )
            first_frame = frames[0] if frames else thumb_path
            phash_val = compute_phash(first_frame) if first_frame.exists() else None
            prepared_scenes.append(
                {
                    "scene_index": idx,
                    "start_s": start_s,
                    "end_s": end_s,
                    "thumb_path": str(first_frame),
                    "frame_paths": json.dumps([f.name for f in frames]),
                    "phash": phash_val,
                }
            )

        with db_write_lock:
            with SessionLocal() as session:
                old_scenes = (
                    session.execute(select(Scene).where(Scene.asset_id == asset_id))
                    .scalars()
                    .all()
                )
                for old in old_scenes:
                    session.delete(old)
                session.flush()

                for sc_data in prepared_scenes:
                    scene = Scene(asset_id=asset_id, **sc_data)
                    session.add(scene)
                    session.flush()
                    created_scene_ids.append(scene.id)
                session.commit()

        # Paso 5: Título y etiquetas (usa proveedor de visión si está configurado y permitido por privacidad)
        _update_asset(asset_id, current_step="tagging", progress=0.8)
        emit_event(
            job_id,
            "asset.progress",
            {
                "assetId": asset_id,
                "step": "tagging",
                "label": "Generando título y etiquetas",
                "value": 0.8,
            },
        )
        title = _humanize_title(original_name)
        description = (
            f"Video {meta.width}×{meta.height} · {meta.duration:.1f}s · "
            f"{len(scenes_ranges)} {'escena' if len(scenes_ranges) == 1 else 'escenas'}"
        )
        tag_pairs = _build_stage1_tags(meta, original_name, len(scenes_ranges))

        vision_frames: list[Path] = []
        if prepared_scenes:
            first_frame_names = json.loads(prepared_scenes[0]["frame_paths"] or "[]")
            for fname in first_frame_names[:3]:
                fpath = settings.data_dir / "thumbs" / fname
                if fpath.is_file():
                    vision_frames.append(fpath)
        if not vision_frames and thumb_path.is_file():
            vision_frames = [thumb_path]

        ai_desc, _ai_src = call_structured_json(
            "vision",
            system=(
                "Describe brevemente en español los fotogramas de este video para "
                "una biblioteca de creadores. Incluye título corto, descripción concisa "
                "y listas cortas de etiquetas en español."
            ),
            user=f"Nombre de archivo original: {original_name}",
            schema=ClipDescription,
            frames=vision_frames,
            timeout=15.0,
        )
        if ai_desc:
            if ai_desc.title.strip():
                title = ai_desc.title.strip()[:250]
            if ai_desc.description.strip():
                description = ai_desc.description.strip()[:1800]
            for cat_key, values in (
                ("activity", ai_desc.activity),
                ("subject", ai_desc.subject),
                ("place", ai_desc.place),
                ("look", ai_desc.look),
                ("shot", ai_desc.shot_type),
            ):
                for val in values[:4]:
                    clean_val = str(val).strip()
                    if clean_val and (cat_key, clean_val) not in tag_pairs:
                        tag_pairs.append((cat_key, clean_val))

        _update_asset(asset_id, title=title, description=description)
        emit_event(job_id, "asset.title", {"assetId": asset_id, "text": title})
        with db_write_lock:
            with SessionLocal() as session:
                target_scene_id = created_scene_ids[0] if created_scene_ids else None
                for category, tag_name in tag_pairs:
                    tag = _upsert_tag(session, category, tag_name)
                    if target_scene_id is not None:
                        session.execute(
                            sqlite_insert(SceneTag)
                            .values(
                                scene_id=target_scene_id,
                                tag_id=tag.id,
                                source="ai",
                                score=1.0,
                            )
                            .on_conflict_do_nothing(index_elements=["scene_id", "tag_id"])
                        )
                session.commit()

        for _, tag_name in tag_pairs:
            emit_event(job_id, "asset.tag", {"assetId": asset_id, "tag": tag_name})

        # Sincronizar índice FTS5 (y vectores si SigLIP 2 está habilitado)
        index_asset_search(asset_id)

        # Paso 6: Finalizado
        _update_asset(asset_id, status="done", current_step="done", progress=1.0, error_message=None)
        done, failed, total, job_status = _recompute_job_progress(job_id)
        emit_event(
            job_id,
            "asset.done",
            {
                "assetId": asset_id,
                "done": done,
                "failed": failed,
                "total": total,
                "thumbUrl": f"/media/thumbs/{thumb_name}",
                "proxyUrl": f"/media/proxies/{proxy_name}",
                "duration": meta.duration,
                "width": meta.width,
                "height": meta.height,
                "scenesCount": len(scenes_ranges),
            },
        )
        if job_status in ("done", "partial", "error"):
            emit_event(
                job_id,
                "job.done",
                {"status": job_status, "done": done, "failed": failed, "total": total},
            )

    except Exception as exc:  # noqa: BLE001
        message = str(exc)[:300]
        _update_asset(
            asset_id,
            status="error",
            current_step="error",
            error_message=message,
        )
        done, failed, total, job_status = _recompute_job_progress(job_id)
        emit_event(
            job_id,
            "asset.error",
            {
                "assetId": asset_id,
                "error": message,
                "done": done,
                "failed": failed,
                "total": total,
            },
        )
        if job_status in ("done", "partial", "error"):
            emit_event(
                job_id,
                "job.done",
                {"status": job_status, "done": done, "failed": failed, "total": total},
            )
