from __future__ import annotations

from pathlib import Path

from pipelines.events import emit_event
from pipelines.ingest.common import get_step_cache, retry, save_step_cache, update_asset
from pipelines.media import VideoMetadata, extract_thumbnail, generate_proxy_480p, probe_video


def run_probe_and_media(
    *,
    asset_id: str,
    job_id: str,
    video_path: Path,
    sha256: str,
    thumbs_dir: Path,
    proxies_dir: Path,
) -> tuple[VideoMetadata, str, Path, str, Path]:
    """Inspecciona el video con ffprobe y genera miniatura + proxy 480p de forma idempotente."""
    update_asset(asset_id, status="processing", current_step="media", progress=0.15)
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
    meta = retry(lambda: probe_video(video_path))
    update_asset(asset_id, duration=meta.duration, width=meta.width, height=meta.height)

    media_cache = get_step_cache(sha256, "media")
    thumb_name = f"{sha256[:16]}.jpg"
    proxy_name = f"{sha256[:16]}_480p.mp4"
    thumb_path = thumbs_dir / thumb_name
    proxy_path = proxies_dir / proxy_name

    if not (media_cache and thumb_path.exists() and proxy_path.exists()):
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
        retry(
            lambda: extract_thumbnail(
                video_path, thumb_path, at_second=min(0.8, max(0.0, meta.duration * 0.15))
            )
        )
        update_asset(asset_id, thumb_path=str(thumb_path), progress=0.4)
        emit_event(
            job_id,
            "asset.thumb",
            {"assetId": asset_id, "thumbUrl": f"/media/thumbs/{thumb_name}"},
        )
        retry(lambda: generate_proxy_480p(video_path, proxy_path))
        save_step_cache(sha256, "media", {"thumb": thumb_name, "proxy": proxy_name})

    update_asset(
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
    return meta, thumb_name, thumb_path, proxy_name, proxy_path
