from __future__ import annotations

import logging
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import Scene
from pipelines.events import emit_event
from pipelines.ingest.common import get_step_cache, save_step_cache, update_asset
from pipelines.media import VideoMetadata
from pipelines.sources import transcribe_audio_bytes
from providers.llm import candidate_providers_for

logger = logging.getLogger("miestudio.transcribe")


def _extract_wav_16k(video_path: Path, wav_path: Path) -> bool:
    ffmpeg_path = shutil.which("ffmpeg")
    if not ffmpeg_path or not video_path.is_file():
        return False
    proc = subprocess.run(
        [
            ffmpeg_path,
            "-y",
            "-i",
            str(video_path),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "wav",
            str(wav_path),
        ],
        capture_output=True,
        timeout=60,
        check=False,
    )
    return proc.returncode == 0 and wav_path.is_file() and wav_path.stat().st_size > 44


def _transcribe_local_whisper(
    wav_path: Path, model_ref: str
) -> list[dict[str, Any]]:
    from faster_whisper import WhisperModel  # type: ignore[import-not-found]

    model_name = model_ref.replace("faster-whisper-", "").strip() or "small"
    model = WhisperModel(model_name, compute_type="int8")
    segments, _info = model.transcribe(str(wav_path), language="es")
    out: list[dict[str, Any]] = []
    for seg in segments:
        txt = str(seg.text or "").strip()
        if txt:
            out.append(
                {
                    "start": float(seg.start),
                    "end": float(seg.end),
                    "text": txt,
                }
            )
    return out


def _assign_segments_to_scenes(
    prepared_scenes: list[dict],
    segments: list[dict[str, Any]],
) -> dict[int, str]:
    by_idx: dict[int, list[str]] = {}
    if not prepared_scenes or not segments:
        return {}
    for seg in segments:
        seg_mid = (float(seg["start"]) + float(seg["end"])) / 2.0
        target_idx = 0
        for sc in prepared_scenes:
            if float(sc["start_s"]) <= seg_mid <= max(float(sc["end_s"]), float(sc["start_s"])):
                target_idx = int(sc["scene_index"])
                break
        by_idx.setdefault(target_idx, []).append(str(seg["text"]).strip())
    return {k: " ".join(v).strip() for k, v in by_idx.items() if v}


def run_transcription(
    *,
    asset_id: str,
    job_id: str,
    video_path: Path,
    sha256: str,
    meta: VideoMetadata,
    prepared_scenes: list[dict],
    created_scene_ids: list[int],
    force: bool = False,
) -> int:
    """Transcribe el audio del video (local faster-whisper o nube si privacidad lo permite).

    Guarda los fragmentos en `scenes.transcript` y devuelve cuántas escenas recibieron texto.
    """
    if not meta.has_audio or not created_scene_ids:
        return 0

    update_asset(asset_id, current_step="transcribe", progress=0.68)
    emit_event(
        job_id,
        "asset.progress",
        {
            "assetId": asset_id,
            "step": "transcribe",
            "label": "Transcribiendo audio",
            "value": 0.68,
        },
    )

    cached = None if force else get_step_cache(sha256, "transcribe")
    transcripts_by_idx: dict[int, str] = {}
    if cached and isinstance(cached.get("by_scene_index"), dict):
        transcripts_by_idx = {
            int(k): str(v) for k, v in cached["by_scene_index"].items() if str(v).strip()
        }
    else:
        allowed_candidates = candidate_providers_for("transcribe", allow_frames=True)
        all_candidates = candidate_providers_for("transcribe", allow_frames=False)
        if not allowed_candidates:
            if all_candidates:
                emit_event(
                    job_id,
                    "ai.fallback",
                    {
                        "assetId": asset_id,
                        "capability": "transcribe",
                        "reason": "El envío de audio a la nube está desactivado por privacidad.",
                        "message": "El audio se mantuvo en tu equipo por privacidad (sin transcripción en la nube).",
                    },
                )
            return 0

        tmp_wav = Path(tempfile.gettempdir()) / f"miestudio_{sha256[:12]}_{asset_id[:8]}.wav"
        try:
            if not _extract_wav_16k(video_path, tmp_wav):
                return 0

            segments: list[dict[str, Any]] = []
            for pid, mid in allowed_candidates:
                if pid == "local":
                    try:
                        segments = _transcribe_local_whisper(tmp_wav, mid)
                        break
                    except ImportError:
                        logger.info("faster-whisper no instalado; se omite transcripción local.")
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Fallo faster-whisper en %s: %s", asset_id, str(exc)[:180])
                else:
                    try:
                        audio_bytes = tmp_wav.read_bytes()
                        text, _engine = transcribe_audio_bytes(
                            audio_bytes, tmp_wav.name, mime_type="audio/wav"
                        )
                        if text:
                            segments = [
                                {
                                    "start": 0.0,
                                    "end": max(0.0, meta.duration),
                                    "text": text,
                                }
                            ]
                            break
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Fallo transcripción %s/%s: %s", pid, mid, str(exc)[:180])

            transcripts_by_idx = _assign_segments_to_scenes(prepared_scenes, segments)
            if transcripts_by_idx:
                save_step_cache(
                    sha256,
                    "transcribe",
                    {"by_scene_index": {str(k): v for k, v in transcripts_by_idx.items()}},
                )
        finally:
            tmp_wav.unlink(missing_ok=True)

    if not transcripts_by_idx:
        return 0

    updated_count = 0
    with db_write_lock:
        with SessionLocal() as session:
            for sc_data, scene_id in zip(prepared_scenes, created_scene_ids):
                idx = int(sc_data["scene_index"])
                txt = transcripts_by_idx.get(idx, "").strip()
                if not txt:
                    continue
                scene = session.execute(select(Scene).where(Scene.id == scene_id)).scalar_one_or_none()
                if scene:
                    scene.transcript = txt
                    sc_data["transcript"] = txt
                    updated_count += 1
            session.commit()
    return updated_count
