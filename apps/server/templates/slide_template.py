from __future__ import annotations

import base64
import html
import re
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
    if fmt == "1:1":
        return (1080, 1080)
    if fmt == "9:16":
        return (1080, 1920)
    return (1080, 1350)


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
    try:
        focus_x = max(0.0, min(1.0, float(content.get("focus_x", 0.5))))
    except (TypeError, ValueError):
        focus_x = 0.5
    try:
        focus_y = max(0.0, min(1.0, float(content.get("focus_y", 0.5))))
    except (TypeError, ValueError):
        focus_y = 0.5
    object_pos = f"{focus_x * 100:.1f}% {focus_y * 100:.1f}%"
    safe_brand = html.escape(brand_name)
    safe_handle = html.escape(brand_handle or "@miestudio")
    safe_style = html.escape(style_name)

    data_uri = _image_to_data_uri(media_file)
    is_cover = role == "cover"
    is_cta = role == "cta"
    is_square = fmt == "1:1"
    is_story = fmt == "9:16"
    is_editorial = "editorial" in style_name.lower()
    is_pop = "pop" in style_name.lower()

    headline_size = 76 if is_cover else (66 if is_cta else 58)
    if is_square:
        headline_size -= 10
    elif is_story:
        headline_size += 8
    if len(str(content.get("headline") or "")) > 38:
        headline_size -= 10

    align = "center" if (is_cover or is_cta or layout == "centered") else "left"
    step_label = f"{position + 1:02d} / {total:02d}"

    photo_block = ""
    if data_uri:
        photo_height = (
            860
            if (is_story and is_cover)
            else (720 if is_story else (510 if (is_cover and not is_square) else (360 if is_square else 430)))
        )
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
    slide_type = str(content.get("slide_type") or "standard").strip().lower()
    raw_body_text = str(content.get("body") or "").strip()

    if slide_type == "checklist":
        raw_items = [
            ln.strip().lstrip("-•*✓✔ ").strip()
            for ln in re.split(r"[\n;]+", raw_body_text)
            if ln.strip()
        ]
        if not raw_items and raw_body_text:
            raw_items = [raw_body_text]
        items_html = "".join(
            f'<div class="check-row"><span class="check-dot" style="background:{lime_color};">✓</span><span>{html.escape(it)}</span></div>'
            for it in raw_items[:6]
        )
        body_html = f'<div class="checklist-box">{items_html}</div>'
    elif slide_type == "quote":
        quote_source = html.escape(raw_body_text) if raw_body_text else safe_brand
        body_html = f"""
        <div class="quote-box">
          <span class="quote-mark" style="color:{accent_color};">“</span>
          <p class="quote-author">— {quote_source}</p>
        </div>
        """
    elif slide_type in ("comparison", "before_after"):
        parts = [p.strip() for p in re.split(r"\s*\|\s*|\s+vs\.?\s+|\s*→\s*|\n+", raw_body_text) if p.strip()]
        left_text = html.escape(parts[0] if parts else "Opción A")
        right_text = html.escape(parts[1] if len(parts) > 1 else "Opción B")
        left_label = "Antes" if slide_type == "before_after" else "Opción A"
        right_label = "Después" if slide_type == "before_after" else "Opción B"
        body_html = f"""
        <div class="compare-grid">
          <div class="compare-card compare-left">
            <span class="compare-pill">{left_label}</span>
            <p>{left_text}</p>
          </div>
          <div class="compare-card compare-right" style="background:{lime_color};color:#2b2723;">
            <span class="compare-pill compare-pill-dark">{right_label}</span>
            <p>{right_text}</p>
          </div>
        </div>
        """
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
      padding: {"88px 72px" if is_story else ("68px" if not is_square else "54px")};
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
    .checklist-box {{
      margin-top: 26px;
      display: flex;
      flex-direction: column;
      gap: 14px;
      text-align: left;
    }}
    .check-row {{
      display: flex;
      align-items: center;
      gap: 16px;
      padding: 16px 20px;
      border-radius: 20px;
      background: rgba(251, 248, 243, 0.9);
      color: #2b2723;
      font-size: 26px;
      font-weight: 600;
      box-shadow: 0 8px 18px rgba(43, 39, 35, 0.08);
    }}
    .check-dot {{
      display: inline-grid;
      place-items: center;
      width: 38px;
      height: 38px;
      flex-shrink: 0;
      border-radius: 999px;
      color: #2b2723;
      font-size: 22px;
      font-weight: 800;
    }}
    .quote-box {{
      margin-top: 18px;
      padding: 20px 28px;
      border-left: 8px solid rgba(43, 39, 35, 0.2);
      text-align: left;
    }}
    .quote-mark {{
      display: block;
      font-size: 96px;
      line-height: 0.6;
      font-weight: 800;
    }}
    .quote-author {{
      margin-top: 10px;
      font-size: 28px;
      font-weight: 600;
      opacity: 0.85;
    }}
    .compare-grid {{
      margin-top: 26px;
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 20px;
      text-align: left;
    }}
    .compare-card {{
      padding: 24px;
      border-radius: 26px;
      font-size: 26px;
      line-height: 1.35;
      font-weight: 600;
      box-shadow: 0 10px 24px rgba(43, 39, 35, 0.1);
    }}
    .compare-left {{
      background: rgba(251, 248, 243, 0.92);
      color: #2b2723;
    }}
    .compare-pill {{
      display: inline-block;
      margin-bottom: 12px;
      padding: 6px 14px;
      border-radius: 999px;
      background: #ebe6e6;
      color: #2b2723;
      font-size: 18px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }}
    .compare-pill-dark {{
      background: #2b2723;
      color: #f7f2ea;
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
      object-position: {object_pos};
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
