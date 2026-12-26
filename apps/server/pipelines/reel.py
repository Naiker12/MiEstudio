from __future__ import annotations

import shutil
import subprocess
from pathlib import Path


class ReelRenderError(RuntimeError):
    """Error controlado al generar un video MP4 animado a partir de un carrusel."""


def render_carousel_reel_mp4(
    slide_images: list[Path],
    output_path: Path,
    *,
    seconds_per_slide: float = 2.5,
    transition_s: float = 0.4,
    width: int = 1080,
    height: int = 1920,
    fps: int = 30,
) -> Path:
    """Genera un Reel vertical 9:16 (H.264/yuv420p) con fondo difuminado y transiciones suaves.

    Siempre ejecuta FFmpeg con lista de argumentos (shell=False).
    """
    valid_images = [p for p in slide_images if p.is_file()]
    if not valid_images:
        raise ReelRenderError("No hay diapositivas renderizadas para exportar como Reel.")

    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise ReelRenderError("No se encontró 'ffmpeg' en PATH para generar el MP4.")

    dur = max(1.5, min(6.0, float(seconds_per_slide)))
    fade = max(0.0, min(0.8, float(transition_s), dur * 0.35))
    output_path.parent.mkdir(parents=True, exist_ok=True)

    cmd: list[str] = [ffmpeg, "-y"]
    for img in valid_images:
        cmd.extend(["-loop", "1", "-t", f"{dur:.2f}", "-i", str(img)])

    filter_parts: list[str] = []
    for idx in range(len(valid_images)):
        filter_parts.append(
            f"[{idx}:v]scale={width}:{height}:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},boxblur=25:5[bg{idx}];"
            f"[{idx}:v]scale={width - 60}:{height - 240}:force_original_aspect_ratio=decrease[fg{idx}];"
            f"[bg{idx}][fg{idx}]overlay=(W-w)/2:(H-h)/2,"
            f"fps={fps},setsar=1,format=yuv420p[v{idx}]"
        )

    if len(valid_images) == 1:
        filter_complex = ";".join(filter_parts)
        map_label = "[v0]"
    elif fade > 0.05:
        prev_label = "[v0]"
        offset = dur - fade
        for idx in range(1, len(valid_images)):
            out_label = f"[xf{idx}]"
            filter_parts.append(
                f"{prev_label}[v{idx}]xfade=transition=fade:duration={fade:.2f}:offset={offset:.2f}{out_label}"
            )
            prev_label = out_label
            offset += dur - fade
        filter_complex = ";".join(filter_parts)
        map_label = prev_label
    else:
        concat_inputs = "".join(f"[v{idx}]" for idx in range(len(valid_images)))
        filter_parts.append(f"{concat_inputs}concat=n={len(valid_images)}:v=1:a=0[outv]")
        filter_complex = ";".join(filter_parts)
        map_label = "[outv]"

    full_cmd = [
        *cmd,
        "-filter_complex",
        filter_complex,
        "-map",
        map_label,
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(output_path),
    ]
    proc = subprocess.run(full_cmd, capture_output=True, text=True, timeout=180, check=False)
    if proc.returncode != 0 or not output_path.is_file():
        # Reintento simple por concat si xfade no está disponible en una build antigua
        if len(valid_images) > 1 and fade > 0.05:
            return render_carousel_reel_mp4(
                valid_images,
                output_path,
                seconds_per_slide=dur,
                transition_s=0.0,
                width=width,
                height=height,
                fps=fps,
            )
        raise ReelRenderError(
            f"FFmpeg no pudo exportar el Reel: {(proc.stderr or '').strip()[:260]}"
        )
    return output_path
