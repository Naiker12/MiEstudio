from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

import imagehash
from PIL import Image


class MediaError(RuntimeError):
    """Error controlado durante inspección o transcodificación de medios."""


@dataclass(frozen=True)
class VideoMetadata:
    duration: float
    width: int
    height: int
    codec: str
    format_name: str
    has_audio: bool


def _require_tool(name: str) -> str:
    resolved = shutil.which(name)
    if not resolved:
        raise MediaError(f"No se encontró '{name}' en PATH.")
    return resolved


def probe_video(file_path: Path) -> VideoMetadata:
    """Inspecciona un archivo con ffprobe usando lista de argumentos (sin shell)."""
    ffprobe = _require_tool("ffprobe")
    cmd = [
        ffprobe,
        "-v",
        "error",
        "-print_format",
        "json",
        "-show_format",
        "-show_streams",
        str(file_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False)
    if proc.returncode != 0:
        raise MediaError(
            f"El archivo no es un video válido: {(proc.stderr or '').strip()[:240]}"
        )
    try:
        info = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise MediaError("Respuesta inválida de ffprobe.") from exc

    streams = info.get("streams") or []
    video_stream = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not video_stream:
        raise MediaError("El archivo no contiene pista de video.")

    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    fmt = info.get("format") or {}
    duration_raw = video_stream.get("duration") or fmt.get("duration") or 0
    try:
        duration = max(0.0, float(duration_raw))
    except (TypeError, ValueError):
        duration = 0.0

    width = int(video_stream.get("width") or 0)
    height = int(video_stream.get("height") or 0)

    # Ajustar dimensiones por rotación (videos de celular)
    rotation = 0
    side_data = video_stream.get("side_data_list") or []
    for item in side_data:
        if "rotation" in item:
            try:
                rotation = abs(int(item["rotation"]))
            except (TypeError, ValueError):
                rotation = 0
    tags = video_stream.get("tags") or {}
    if not rotation and "rotate" in tags:
        try:
            rotation = abs(int(tags["rotate"]))
        except (TypeError, ValueError):
            rotation = 0
    if rotation in (90, 270) and width and height:
        width, height = height, width

    return VideoMetadata(
        duration=round(duration, 2),
        width=width,
        height=height,
        codec=str(video_stream.get("codec_name") or "unknown"),
        format_name=str(fmt.get("format_name") or "unknown"),
        has_audio=has_audio,
    )


def extract_thumbnail(video_path: Path, output_path: Path, at_second: float = 0.5) -> Path:
    """Extrae una miniatura JPEG representativa (sin shell)."""
    ffmpeg = _require_tool("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-ss",
        f"{max(0.0, at_second):.2f}",
        "-i",
        str(video_path),
        "-frames:v",
        "1",
        "-vf",
        "scale=640:-2",
        "-q:v",
        "3",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, check=False)
    if proc.returncode != 0 or not output_path.exists():
        # Reintento en t=0 si el video es muy corto
        fallback_cmd = [
            ffmpeg,
            "-y",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-vf",
            "scale=640:-2",
            "-q:v",
            "3",
            str(output_path),
        ]
        proc2 = subprocess.run(
            fallback_cmd, capture_output=True, text=True, timeout=60, check=False
        )
        if proc2.returncode != 0 or not output_path.exists():
            raise MediaError(
                f"No se pudo generar miniatura: {(proc2.stderr or '').strip()[:240]}"
            )
    return output_path


def generate_proxy_480p(video_path: Path, output_path: Path) -> Path:
    """Genera una copia ligera 480p H.264/AAC con faststart para previsualización fluida."""
    ffmpeg = _require_tool("ffmpeg")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        ffmpeg,
        "-y",
        "-i",
        str(video_path),
        "-vf",
        "scale='if(gt(iw,ih),-2,480)':'if(gt(iw,ih),480,-2)'",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "28",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        "-c:a",
        "aac",
        "-b:a",
        "96k",
        "-ac",
        "2",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300, check=False)
    if proc.returncode != 0 or not output_path.exists():
        raise MediaError(
            f"No se pudo generar copia 480p: {(proc.stderr or '').strip()[:240]}"
        )
    return output_path


def detect_scenes(video_path: Path, duration: float) -> list[tuple[float, float]]:
    """Corta escenas usando PySceneDetect; para clips cortos o sin cortes devuelve el clip completo."""
    safe_duration = max(0.1, duration)
    if safe_duration < 2.0:
        return [(0.0, safe_duration)]
    try:
        from scenedetect import ContentDetector, detect

        raw_scenes = detect(str(video_path), ContentDetector(threshold=27.0))
        if raw_scenes:
            result: list[tuple[float, float]] = []
            for start_tc, end_tc in raw_scenes:
                s = round(start_tc.get_seconds(), 2)
                e = round(end_tc.get_seconds(), 2)
                if e - s >= 0.4:
                    result.append((s, e))
            if result:
                return result
    except Exception:
        # Si un codec raro falla en OpenCV, degradamos a una única escena del clip
        pass
    return [(0.0, safe_duration)]


def extract_scene_frames(
    video_path: Path,
    thumbs_dir: Path,
    prefix: str,
    start_s: float,
    end_s: float,
    count: int = 3,
) -> list[Path]:
    """Extrae hasta `count` fotogramas equidistantes de una escena."""
    span = max(0.0, end_s - start_s)
    if count <= 1 or span < 0.2:
        timestamps = [start_s + span / 2]
    else:
        step = span / (count + 1)
        timestamps = [round(start_s + step * (i + 1), 2) for i in range(count)]

    frames: list[Path] = []
    for idx, ts in enumerate(timestamps, start=1):
        out = thumbs_dir / f"{prefix}_f{idx}.jpg"
        try:
            extract_thumbnail(video_path, out, at_second=ts)
            frames.append(out)
        except MediaError:
            continue
    return frames


def compute_phash(image_path: Path) -> str:
    """Calcula la huella perceptual (pHash) para detección de duplicados."""
    with Image.open(image_path) as img:
        return str(imagehash.phash(img))
