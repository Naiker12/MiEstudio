from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from db import SessionLocal, db_write_lock
from domain.models import SceneTag
from pipelines.events import emit_event
from pipelines.ingest.common import humanize_title, update_asset, upsert_tag
from pipelines.media import VideoMetadata
from prompts.loader import load_prompt
from providers.base import ClipDescription
from providers.llm import call_structured_json_with_meta


def build_stage1_tags(
    meta: VideoMetadata, original_name: str, scene_count: int
) -> list[tuple[str, str]]:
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


def _scene_vision_frames(sc_data: dict, thumbs_dir: Path, fallback_thumb: Path) -> list[Path]:
    frames: list[Path] = []
    best_name = sc_data.get("best_frame")
    if best_name:
        bpath = thumbs_dir / str(best_name)
        if bpath.is_file():
            frames.append(bpath)
    raw_names = json.loads(sc_data.get("frame_paths") or "[]")
    for fname in raw_names[:3]:
        fpath = thumbs_dir / str(fname)
        if fpath.is_file() and fpath not in frames:
            frames.append(fpath)
    if not frames:
        sc_thumb = sc_data.get("thumb_path")
        if sc_thumb and Path(str(sc_thumb)).is_file():
            frames.append(Path(str(sc_thumb)))
        elif fallback_thumb.is_file():
            frames.append(fallback_thumb)
    return frames[:3]


def run_tagging_and_analysis(
    *,
    asset_id: str,
    job_id: str,
    original_name: str,
    meta: VideoMetadata,
    prepared_scenes: list[dict],
    created_scene_ids: list[int],
    thumbs_dir: Path,
    thumb_path: Path,
) -> None:
    """Analiza TODAS las escenas (etiquetas por escena) y actualiza título/descripción del clip."""
    scene_count = len(prepared_scenes)
    title = humanize_title(original_name)
    description = (
        f"Video {meta.width}×{meta.height} · {meta.duration:.1f}s · "
        f"{scene_count} {'escena' if scene_count == 1 else 'escenas'}"
    )
    base_tags = build_stage1_tags(meta, original_name, scene_count)

    all_emitted_tags: list[str] = []
    per_scene_tags: dict[int, list[tuple[str, str]]] = {}
    if created_scene_ids:
        per_scene_tags[created_scene_ids[0]] = list(base_tags)

    best_quality_seen = -1.0
    best_ai_desc: ClipDescription | None = None
    vision_disabled = False
    prompt_text = load_prompt("describe_scene.v1.md")

    total_to_analyze = max(1, len(created_scene_ids))
    for idx, (sc_data, scene_id) in enumerate(zip(prepared_scenes, created_scene_ids)):
        step_progress = round(0.72 + (0.18 * (idx / total_to_analyze)), 3)
        update_asset(asset_id, current_step="tagging", progress=step_progress)
        emit_event(
            job_id,
            "asset.progress",
            {
                "assetId": asset_id,
                "step": "tagging",
                "label": (
                    f"Analizando escena {idx + 1} de {total_to_analyze}"
                    if total_to_analyze > 1
                    else "Generando título y etiquetas"
                ),
                "value": step_progress,
            },
        )
        if vision_disabled:
            continue

        scene_frames = _scene_vision_frames(sc_data, thumbs_dir, thumb_path)
        ai_desc, _ai_src, ai_error = call_structured_json_with_meta(
            "vision",
            system=prompt_text,
            user=f"Nombre de archivo original: {original_name}\nEscena {idx + 1} de {total_to_analyze}",
            schema=ClipDescription,
            frames=scene_frames,
            timeout=15.0,
        )
        if ai_desc:
            q_score = float(sc_data.get("quality_score") or 0.0)
            if best_ai_desc is None or q_score > best_quality_seen:
                best_quality_seen = q_score
                best_ai_desc = ai_desc
            scene_pairs = per_scene_tags.setdefault(scene_id, [])
            for cat_key, values in (
                ("activity", ai_desc.activity),
                ("subject", ai_desc.subject),
                ("place", ai_desc.place),
                ("look", ai_desc.look),
                ("shot", ai_desc.shot_type),
            ):
                for val in values[:4]:
                    clean_val = str(val).strip()
                    if clean_val and (cat_key, clean_val) not in scene_pairs:
                        scene_pairs.append((cat_key, clean_val))
        elif ai_error:
            emit_event(
                job_id,
                "ai.fallback",
                {
                    "assetId": asset_id,
                    "capability": "vision",
                    "reason": ai_error,
                    "message": f"No se pudo usar la IA visual ({ai_error}). Se usaron etiquetas básicas.",
                },
            )
            # Evitar reintentar un proveedor caído o bloqueado en cada escena del mismo video
            vision_disabled = True

    if best_ai_desc:
        if best_ai_desc.title.strip():
            title = best_ai_desc.title.strip()[:250]
        if best_ai_desc.description.strip():
            description = best_ai_desc.description.strip()[:1800]

    update_asset(asset_id, title=title, description=description)
    emit_event(job_id, "asset.title", {"assetId": asset_id, "text": title})

    with db_write_lock:
        with SessionLocal() as session:
            for scene_id, pairs in per_scene_tags.items():
                for category, tag_name in pairs:
                    tag = upsert_tag(session, category, tag_name)
                    session.execute(
                        sqlite_insert(SceneTag)
                        .values(
                            scene_id=scene_id,
                            tag_id=tag.id,
                            source="ai",
                            score=1.0,
                        )
                        .on_conflict_do_nothing(index_elements=["scene_id", "tag_id"])
                    )
                    if tag_name not in all_emitted_tags:
                        all_emitted_tags.append(tag_name)
            session.commit()

    for tag_name in all_emitted_tags:
        emit_event(job_id, "asset.tag", {"assetId": asset_id, "tag": tag_name})
