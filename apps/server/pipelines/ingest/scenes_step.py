from __future__ import annotations

import json
import shutil
from pathlib import Path

from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import Scene
from pipelines.events import emit_event
from pipelines.ingest.common import retry
from pipelines.media import compute_phash, detect_scenes, extract_scene_frames, pick_best_frame


def run_scene_extraction(
    *,
    asset_id: str,
    job_id: str,
    video_path: Path,
    sha256: str,
    duration: float,
    thumbs_dir: Path,
    thumb_name: str,
    thumb_path: Path,
) -> tuple[list[dict], list[int]]:
    """Detecta escenas, puntúa fotogramas y persiste filas Scene."""
    scenes_ranges = retry(lambda: detect_scenes(video_path, duration))[:24]
    prepared_scenes: list[dict] = []
    overall_best_frame: Path | None = None
    overall_best_score = -1.0

    for idx, (start_s, end_s) in enumerate(scenes_ranges):
        prefix = f"{sha256[:12]}_s{idx + 1:02d}"
        frames = extract_scene_frames(
            video_path,
            thumbs_dir,
            prefix=prefix,
            start_s=start_s,
            end_s=end_s,
            count=3,
        )
        best_frame, quality_score, _frame_scores = pick_best_frame(frames)
        chosen_frame = best_frame if best_frame else thumb_path
        if best_frame and quality_score > overall_best_score:
            overall_best_score = quality_score
            overall_best_frame = best_frame
        phash_val = compute_phash(chosen_frame) if chosen_frame.exists() else None
        prepared_scenes.append(
            {
                "scene_index": idx,
                "start_s": start_s,
                "end_s": end_s,
                "thumb_path": str(chosen_frame),
                "frame_paths": json.dumps([f.name for f in frames]),
                "phash": phash_val,
                "quality_score": quality_score if best_frame else None,
                "best_frame": best_frame.name if best_frame else None,
                "focus_x": 0.5,
                "focus_y": 0.5,
            }
        )

    if overall_best_frame and overall_best_frame.is_file():
        try:
            shutil.copyfile(overall_best_frame, thumb_path)
            emit_event(
                job_id,
                "asset.thumb",
                {"assetId": asset_id, "thumbUrl": f"/media/thumbs/{thumb_name}"},
            )
        except OSError:
            pass

    created_scene_ids: list[int] = []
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

    return prepared_scenes, created_scene_ids
