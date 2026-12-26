from __future__ import annotations

from pathlib import Path

from sqlalchemy import select

from config import get_settings
from db import SessionLocal
from domain.models import Asset
from pipelines.events import emit_event
from pipelines.ingest.analyze_step import run_tagging_and_analysis
from pipelines.ingest.common import recompute_job_progress, update_asset
from pipelines.ingest.media_step import run_probe_and_media
from pipelines.ingest.scenes_step import run_scene_extraction
from pipelines.ingest.transcribe_step import run_transcription
from pipelines.search_index import index_asset_search


def process_asset(asset_id: str) -> None:
    """Pipeline idempotente para un video. Un fallo no detiene a los demás."""
    settings = get_settings()
    thumbs_dir = settings.data_dir / "thumbs"
    proxies_dir = settings.data_dir / "proxies"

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
        meta, thumb_name, thumb_path, proxy_name, _proxy_path = run_probe_and_media(
            asset_id=asset_id,
            job_id=job_id,
            video_path=video_path,
            sha256=sha256,
            thumbs_dir=thumbs_dir,
            proxies_dir=proxies_dir,
        )
        prepared_scenes, created_scene_ids = run_scene_extraction(
            asset_id=asset_id,
            job_id=job_id,
            video_path=video_path,
            sha256=sha256,
            duration=meta.duration,
            thumbs_dir=thumbs_dir,
            thumb_name=thumb_name,
            thumb_path=thumb_path,
        )
        run_transcription(
            asset_id=asset_id,
            job_id=job_id,
            video_path=video_path,
            sha256=sha256,
            meta=meta,
            prepared_scenes=prepared_scenes,
            created_scene_ids=created_scene_ids,
        )
        run_tagging_and_analysis(
            asset_id=asset_id,
            job_id=job_id,
            original_name=original_name,
            meta=meta,
            prepared_scenes=prepared_scenes,
            created_scene_ids=created_scene_ids,
            thumbs_dir=thumbs_dir,
            thumb_path=thumb_path,
        )

        update_asset(asset_id, current_step="indexing", progress=0.94)
        emit_event(
            job_id,
            "asset.progress",
            {
                "assetId": asset_id,
                "step": "indexing",
                "label": "Indexando texto y búsqueda",
                "value": 0.94,
            },
        )
        index_asset_search(asset_id)

        update_asset(asset_id, status="done", current_step="done", progress=1.0, error_message=None)
        done, failed, total, job_status = recompute_job_progress(job_id)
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
                "scenesCount": len(prepared_scenes),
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
        update_asset(asset_id, status="error", current_step="error", error_message=message)
        done, failed, total, job_status = recompute_job_progress(job_id)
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
