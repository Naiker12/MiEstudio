from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import SessionLocal
from domain.models import Asset, Scene, SceneTag
from providers.text import strip_accents


def _format_ts(seconds: float, *, vtt: bool = False) -> str:
    ms_total = max(0, int(round(seconds * 1000)))
    hrs, rem = divmod(ms_total, 3_600_000)
    mins, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    sep = "." if vtt else ","
    return f"{hrs:02d}:{mins:02d}:{secs:02d}{sep}{ms:03d}"


def build_subtitles(scenes: list[Scene], fmt: str = "srt") -> str:
    """Genera subtítulos SRT o VTT desde las transcripciones guardadas en `scenes`."""
    is_vtt = fmt == "vtt"
    ordered = sorted(scenes, key=lambda s: (s.start_s, s.scene_index))
    cues: list[str] = []
    idx = 1
    for sc in ordered:
        text = " ".join((sc.transcript or "").split()).strip()
        if not text:
            continue
        start = max(0.0, float(sc.start_s or 0.0))
        end = max(start + 1.0, float(sc.end_s or (start + 2.0)))
        header = f"{_format_ts(start, vtt=is_vtt)} --> {_format_ts(end, vtt=is_vtt)}"
        if is_vtt:
            cues.append(f"{header}\n{text}")
        else:
            cues.append(f"{idx}\n{header}\n{text}")
        idx += 1

    if is_vtt:
        return "WEBVTT\n\n" + ("\n\n".join(cues) + "\n" if cues else "")
    return "\n\n".join(cues) + ("\n" if cues else "")


def trim_short_clip(
    source_path: Path,
    start_s: float,
    end_s: float,
    output_path: Path,
) -> Path:
    """Recorta un clip corto MP4 usando FFmpeg (sin shell)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(0.2, float(end_s) - float(start_s))
    cmd = [
        "ffmpeg",
        "-y",
        "-ss",
        f"{max(0.0, float(start_s)):.3f}",
        "-i",
        str(source_path),
        "-t",
        f"{duration:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0 or not output_path.is_file():
        raise RuntimeError(
            f"FFmpeg no pudo recortar el clip ({(proc.stderr or '')[:180]})."
        )
    return output_path


def _tokenize(text: str) -> set[str]:
    norm = strip_accents(text.lower())
    return {tok for tok in re.findall(r"[a-z0-9]{2,}", norm) if tok not in {"de", "la", "el", "en", "un", "una", "por", "para", "con", "que", "los", "las", "del"}}


def split_script_lines(script: str) -> list[str]:
    raw_lines = [ln.strip() for ln in re.split(r"[\n]+|(?<=[.!?])\s+", script) if ln.strip()]
    return [ln for ln in raw_lines if len(ln) >= 3][:24]


def match_broll_script(script: str) -> list[dict[str, Any]]:
    """Sugiere el mejor clip y escena de la biblioteca activa para cada frase del guion."""
    lines = split_script_lines(script)
    if not lines:
        return []

    with SessionLocal() as session:
        assets = (
            session.execute(
                select(Asset)
                .where(Asset.trashed_at.is_(None))
                .options(
                    selectinload(Asset.scenes)
                    .selectinload(Scene.scene_tags)
                    .selectinload(SceneTag.tag)
                )
                .order_by(Asset.created_at.desc())
            )
            .scalars()
            .all()
        )

    candidates: list[dict[str, Any]] = []
    for asset in assets:
        base_tokens = _tokenize(f"{asset.title} {asset.description}")
        thumb_fallback = f"/media/thumbs/{Path(asset.thumb_path).name}" if asset.thumb_path else None
        if asset.scenes:
            for sc in asset.scenes:
                tag_words = " ".join(st.tag.name for st in sc.scene_tags if st.tag)
                sc_tokens = base_tokens | _tokenize(f"{sc.transcript} {tag_words}")
                thumb = f"/media/thumbs/{Path(sc.thumb_path).name}" if sc.thumb_path else thumb_fallback
                candidates.append(
                    {
                        "assetId": asset.id,
                        "title": asset.title,
                        "sceneId": sc.id,
                        "startS": float(sc.start_s or 0.0),
                        "endS": float(sc.end_s or min(asset.duration or 3.0, (sc.start_s or 0.0) + 3.0)),
                        "thumbUrl": thumb,
                        "tokens": sc_tokens,
                        "hasProxy": bool(asset.proxy_path or asset.path),
                    }
                )
        else:
            candidates.append(
                {
                    "assetId": asset.id,
                    "title": asset.title,
                    "sceneId": None,
                    "startS": 0.0,
                    "endS": min(float(asset.duration or 3.0), 4.0),
                    "thumbUrl": thumb_fallback,
                    "tokens": base_tokens,
                    "hasProxy": bool(asset.proxy_path or asset.path),
                }
            )

    results: list[dict[str, Any]] = []
    for idx, line in enumerate(lines):
        q_tokens = _tokenize(line)
        best: dict[str, Any] | None = None
        best_score = -1
        for cand in candidates:
            overlap = len(q_tokens & cand["tokens"])
            if overlap > best_score:
                best_score = overlap
                best = cand
        if best is None and candidates:
            best = candidates[idx % len(candidates)]
            best_score = 0

        results.append(
            {
                "index": idx,
                "line": line,
                "score": max(0, best_score),
                "match": (
                    {
                        "assetId": best["assetId"],
                        "title": best["title"],
                        "sceneId": best["sceneId"],
                        "startS": round(best["startS"], 2),
                        "endS": round(max(best["startS"] + 1.0, best["endS"]), 2),
                        "thumbUrl": best["thumbUrl"],
                    }
                    if best
                    else None
                ),
            }
        )
    return results


def render_broll_mp4(segments: list[dict[str, Any]], output_path: Path) -> Path:
    """Une múltiples segmentos de clips activos en un solo MP4 (sin shell)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="miestudio_broll_") as tmp_dir:
        tmp = Path(tmp_dir)
        part_files: list[Path] = []
        for idx, seg in enumerate(segments):
            src = Path(str(seg["sourcePath"]))
            if not src.is_file():
                continue
            start = max(0.0, float(seg.get("startS") or 0.0))
            end = max(start + 0.5, float(seg.get("endS") or (start + 3.0)))
            part = tmp / f"part_{idx:03d}.mp4"
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start:.3f}",
                "-i",
                str(src),
                "-t",
                f"{min(20.0, end - start):.3f}",
                "-vf",
                "scale=720:1280:force_original_aspect_ratio=increase,crop=720:1280,setsar=1",
                "-r",
                "30",
                "-an",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "23",
                "-pix_fmt",
                "yuv420p",
                str(part),
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False)
            if proc.returncode == 0 and part.is_file():
                part_files.append(part)

        if not part_files:
            raise RuntimeError("Ninguno de los segmentos seleccionados tenía un video válido.")

        concat_list = tmp / "concat.txt"
        concat_list.write_text(
            "\n".join(f"file '{p.as_posix()}'" for p in part_files) + "\n",
            encoding="utf-8",
        )
        cmd_concat = [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list),
            "-c:v",
            "copy",
            "-movflags",
            "+faststart",
            str(output_path),
        ]
        proc = subprocess.run(cmd_concat, capture_output=True, text=True, timeout=120, check=False)
        if proc.returncode != 0 or not output_path.is_file():
            raise RuntimeError(
                f"No se pudo unir el video B-roll ({(proc.stderr or '')[:180]})."
            )
    return output_path
