from __future__ import annotations

from pipelines.ingest import process_asset
from workers.celery_app import celery_app


@celery_app.task(name="ingest.media.process_asset", bind=True, max_retries=3)
def process_asset_task(self, asset_id: str) -> None:
    process_asset(asset_id)
