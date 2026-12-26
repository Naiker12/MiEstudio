from __future__ import annotations

import base64
import html
from pathlib import Path
from typing import Any


def _image_to_data_uri(image_path: Path | None) -> str | None:
    if not image_path or not image_path.is_file():
        return None
    suffix = image_path.suffix.lower()
    mime = "image/jpeg" if suffix in (".jpg", ".jpeg") else ("image/png" if suffix == ".png" else "image/webp")
    encoded = base64.b64encode(image_path.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _dimensions(fmt: str) -> tuple[int, int]:
    return (1080, 1080) if fmt == "1:1" else (1080, 1350)


def _contrast_ink(hex_color: str) -> str:
    raw = hex_color.lstrip("#")
    if len(raw) != 6:
        return "#2b2723"
    r, g, b = int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16)
    luminance = (0.299 * r + 0.587 * g + 0.114 * b) / 255.0
    return "#2b2723" if luminance > 0.54 else "#f7f2ea"


def render_slide_html(
    content: dict[str, Any],
    *,
    fmt: str = "4:5",
    position: int = 0,
    total: int = 6,
    style_name: str = "Collage de recortes",
    brand_name: str = "MiEstudio",
    brand_handle: str = "@miestudio",
    media_file: Path | None = None,
) -> tuple[str, int, int]:
    """Construye HTML seguro (todo texto escapado) para renderizar a PNG con Playwright."""
    width, height = _dimensions(fmt)

    role = str(content.get("role") or "content")
    headline = html.escape(str(content.get("headline") or "").strip())
    body = html.escape(str(content.get("body") or "").strip())
    layout = str(content.get("layout") or "collage")
    bg_color = html.escape(str(content.get("bg_color") or "#f2c1ea"))
    accent_color = html.escape(str(content.get("accent_color") or "#ad99d5"))
    lime_color = html.escape(str(content.get("highlight_color") or "#dfe600"))
    text_color = html.escape(str(content.get("text_color") or _contrast_ink(bg_color)))
    show_stickers = bool(content.get("show_stickers", True))
    show_tape = bool(content.get("show_tape", True))
    safe_brand = html.escape(brand_name)
    safe_handle = html.escape(brand_handle or "@miestudio")
    safe_style = html.escape(style_name)

    data_uri = _image_to_data_uri(media_file)
    is_cover = role == "cover"
    is_cta = role == "cta"
    is_square = fmt == "1:1"
    is_editorial = "editorial" in style_name.lower()
    is_pop = "pop" in style_name.lower()

    headline_size = 76 if is_cover else (66 if is_cta else 58)
    if is_square:
        headline_size -= 10
    if len(str(content.get("headline") or "")) > 38:
        headline_size -= 10

    align = "center" if (is_cover or is_cta or layout == "centered") else "left"
    step_label = f"{position + 1:02d} / {total:02d}"

    photo_block = ""
    if data_uri:
        photo_height = 510 if (is_cover and not is_square) else (360 if is_square else 430)
        tape_html = ""
        if show_tape and not is_editorial:
            tape_html = f"""
            <div class="tape tape-top"></div>
            <div class="tape tape-bottom"></div>
            """
        photo_block = f"""
        <div class="photo-wrap" style="height:{photo_height}px;">
          {tape_html}
          <img src="{data_uri}" class="photo" alt="" />
        </div>
        """
    else:
        badge_num = f"{position + 1:02d}"
        photo_block = f"""
        <div class="graphic-card">
          <div class="graphic-pill" style="background:{lime_color};color:#2b2723;">{badge_num}</div>
          <div class="graphic-bars">
            <div class="bar bar-1" style="background:{accent_color};"></div>
            <div class="bar bar-2" style="background:{lime_color};"></div>
            <div class="bar bar-3" style="background:#2b2723;"></div>
          </div>
          <div class="graphic-meta">{safe_style}</div>
        </div>
        """

    stickers_html = ""
    if show_stickers and not is_editorial:
        stickers_html = f"""
        <svg class="star-sticker" width="110" height="110" viewBox="0 0 110 110" fill="none">
          <path d="M55 6L68 35L99 28L80 54L103 77L71 75L64 106L48 79L17 91L31 61L5 41L37 39L55 6Z"
                fill="{accent_color}" stroke="#f7f2ea" stroke-width="5" stroke-linejoin="round"/>
        </svg>
        <div class="smiley-sticker" style="background:{lime_color};">
          <span class="eye left"></span>
          <span class="eye right"></span>
          <span class="smile"></span>
        </div>
        """

    torn_corner_html = ""
    if not is_editorial:
        torn_corner_html = f"""
        <div class="corner-patch corner-tr" style="background:{accent_color};"></div>
        <div class="corner-patch corner-bl" style="background:{lime_color if is_pop else '#f7f2ea'};"></div>
        """

    paper_border = "border: 14px solid #fbf8f3;" if is_editorial else ""
    heading_font = (
        "'Segoe UI', system-ui, sans-serif"
        if is_editorial
        else "'Cascadia Mono', 'Consolas', 'Courier New', monospace"
    )

    body_html = f'<p class="body">{body}</p>' if body else ""
    kicker_html = (
        f'<span class="kicker" style="background:{lime_color};color:#2b2723;">{safe_brand}</span>'
        if is_cover
        else f'<span class="kicker-mono">{step_label} · {safe_brand}</span>'
    )

    html_doc = f"""<!doctype html>
<html lang="es">
<head>
  <meta charset="utf-8" />
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    html, body {{
      width: {width}px;
      height: {height}px;
      overflow: hidden;
      background: {bg_color};
      color: {text_color};
      font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    }}
    .canvas {{
      position: relative;
      width: 100%;
      height: 100%;
      padding: {"68px" if not is_square else "54px"};
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      text-align: {align};
      background:
        radial-gradient(circle at 12% 14%, rgba(255,255,255,0.28), transparent 42%),
        radial-gradient(circle at 88% 82%, rgba(255,255,255,0.22), transparent 45%),
        {bg_color};
      {paper_border}
    }}
    .corner-patch {{
      position: absolute;
      width: 240px;
      height: 180px;
      opacity: 0.72;
      pointer-events: none;
    }}
    .corner-tr {{
      top: -60px;
      right: -60px;
      transform: rotate(28deg);
      border-radius: 36px;
    }}
    .corner-bl {{
      bottom: -75px;
      left: -65px;
      transform: rotate(-22deg);
      border-radius: 40px;
    }}
    .header {{
      position: relative;
      z-index: 4;
      display: flex;
      align-items: center;
      justify-content: space-between;
    }}
    .kicker {{
      display: inline-block;
      padding: 10px 22px;
      border-radius: 999px;
      font-size: 24px;
      font-weight: 700;
      letter-spacing: 0.02em;
    }}
    .kicker-mono {{
      font-family: 'Cascadia Mono', 'Consolas', monospace;
      font-size: 24px;
      font-weight: 700;
      opacity: 0.85;
    }}
    .handle {{
      font-family: 'Cascadia Mono', 'Consolas', monospace;
      font-size: 22px;
      opacity: 0.72;
    }}
    .hero {{
      position: relative;
      z-index: 4;
      margin-top: {"28px" if is_square else "40px"};
    }}
    .headline {{
      font-family: {heading_font};
      font-size: {headline_size}px;
      line-height: 1.08;
      font-weight: 800;
      letter-spacing: -0.02em;
      text-transform: {"uppercase" if is_cover else "none"};
      word-break: break-word;
    }}
    .body {{
      margin-top: 24px;
      font-size: {"30px" if not is_square else "26px"};
      line-height: 1.42;
      font-weight: 500;
      opacity: 0.88;
      max-width: 900px;
      {"margin-left:auto;margin-right:auto;" if align == "center" else ""}
    }}
    .photo-wrap {{
      position: relative;
      z-index: 4;
      margin-top: {"28px" if is_square else "40px"};
      width: 100%;
      padding: 14px;
      border-radius: 30px;
      background: #fbf8f3;
      box-shadow: 0 22px 46px rgba(43, 39, 35, 0.16);
      transform: rotate({"-1.2deg" if (position % 2 == 0 and not is_editorial) else ("1.2deg" if not is_editorial else "0deg")});
    }}
    .photo {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      border-radius: 20px;
      display: block;
    }}
    .tape {{
      position: absolute;
      width: 170px;
      height: 44px;
      background: rgba(231, 147, 204, 0.62);
      border-radius: 6px;
      z-index: 6;
      box-shadow: 0 2px 6px rgba(0,0,0,0.08);
    }}
    .tape-top {{ top: -18px; left: 42px; transform: rotate(-6deg); }}
    .tape-bottom {{ bottom: -16px; right: 44px; transform: rotate(7deg); background: rgba(247, 242, 234, 0.78); }}
    .graphic-card {{
      position: relative;
      z-index: 4;
      margin-top: 36px;
      padding: 46px;
      border-radius: 32px;
      background: #fbf8f3;
      border: 3px solid rgba(43, 39, 35, 0.1);
      box-shadow: 0 20px 44px rgba(43, 39, 35, 0.12);
      display: flex;
      flex-direction: column;
      gap: 26px;
      text-align: left;
    }}
    .graphic-pill {{
      align-self: flex-start;
      padding: 10px 26px;
      border-radius: 999px;
      font-family: 'Cascadia Mono', 'Consolas', monospace;
      font-size: 30px;
      font-weight: 700;
    }}
    .graphic-bars {{
      display: flex;
      align-items: flex-end;
      gap: 24px;
      height: 190px;
    }}
    .bar {{
      flex: 1;
      border-radius: 20px;
    }}
    .bar-1 {{ height: 60%; }}
    .bar-2 {{ height: 100%; }}
    .bar-3 {{ height: 78%; }}
    .graphic-meta {{
      font-size: 24px;
      font-weight: 600;
      color: #7a746e;
    }}
    .star-sticker {{
      position: absolute;
      top: 120px;
      right: 54px;
      z-index: 3;
      transform: rotate(12deg);
    }}
    .smiley-sticker {{
      position: absolute;
      bottom: 86px;
      right: 52px;
      z-index: 6;
      width: 112px;
      height: 112px;
      border-radius: 999px;
      border: 6px solid #f7f2ea;
      box-shadow: 0 12px 26px rgba(43,39,35,0.16);
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .smiley-sticker .eye {{
      position: absolute;
      top: 34px;
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: #2b2723;
    }}
    .smiley-sticker .eye.left {{ left: 28px; }}
    .smiley-sticker .eye.right {{ right: 28px; }}
    .smiley-sticker .smile {{
      position: absolute;
      bottom: 24px;
      width: 48px;
      height: 24px;
      border: 6px solid #2b2723;
      border-top: none;
      border-radius: 0 0 40px 40px;
    }}
    .footer {{
      position: relative;
      z-index: 4;
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding-top: 24px;
      font-size: 22px;
      font-weight: 600;
      opacity: 0.8;
    }}
    .dots {{
      display: flex;
      gap: 10px;
    }}
    .dot {{
      width: 14px;
      height: 14px;
      border-radius: 999px;
      background: currentColor;
      opacity: 0.28;
    }}
    .dot.active {{
      width: 34px;
      opacity: 1;
    }}
  </style>
</head>
<body>
  <main class="canvas">
    {torn_corner_html}
    {stickers_html}
    <header class="header">
      {kicker_html}
      <span class="handle">{safe_handle}</span>
    </header>
    <section class="hero">
      <h1 class="headline">{headline}</h1>
      {body_html}
      {photo_block}
    </section>
    <footer class="footer">
      <span>{step_label}</span>
      <div class="dots">
        {"".join(f'<span class="dot{" active" if i == position else ""}"></span>' for i in range(total))}
      </div>
    </footer>
  </main>
</body>
</html>"""
    return html_doc, width, height
