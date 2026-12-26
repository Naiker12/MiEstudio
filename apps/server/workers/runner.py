from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor

from pipelines.ingest import process_asset

# Cola local acotada para no saturar disco/CPU cuando se ejecuta sin worker Celery separado.
_media_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="miestudio-media")


def enqueue_asset_processing(asset_id: str) -> None:
    use_celery = os.getenv("MIESTUDIO_USE_CELERY", "0") == "1"
    if use_celery:
        from workers.tasks import process_asset_task

        process_asset_task.apply_async(args=[asset_id], queue="media")
        return
    _media_executor.submit(process_asset, asset_id)
