"use client";

import PptxGenJS from "pptxgenjs";

import { mediaUrl, type ProjectDetail, type SlideItem } from "@/lib/api";

function hexNoHash(color: string | undefined, fallback: string): string {
  const clean = (color || fallback).replace(/^#/, "").trim();
  return /^[0-9a-fA-F]{6}$/.test(clean) ? clean.toUpperCase() : fallback.replace(/^#/, "");
}

function contrastInk(hex: string): string {
  const clean = hex.replace(/^#/, "");
  if (clean.length !== 6) return "2B2723";
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.54 ? "2B2723" : "F7F2EA";
}

async function fetchImageAsDataUri(url: string): Promise<string | null> {
  try {
    const res = await fetch(url);
    if (!res.ok) return null;
    const blob = await res.blob();
    return await new Promise<string>((resolve, reject) => {
      const reader = new FileReader();
      reader.onloadend = () => resolve(String(reader.result));
      reader.onerror = () => reject(new Error("read error"));
      reader.readAsDataURL(blob);
    });
  } catch {
    return null;
  }
}

/**
 * Exporta PPTX editable en Canva / PowerPoint (Sección 14):
 * cajas de texto, formas e imágenes separadas. Sin gráficos, SmartArt ni WordArt.
 */
export async function exportProjectToEditablePptx(
  project: ProjectDetail,
  selectedSlides?: SlideItem[],
): Promise<string> {
  const slides = selectedSlides && selectedSlides.length > 0 ? selectedSlides : project.slides;
  const pptx = new PptxGenJS();

  const isSquare = project.format === "1:1";
  const isStory = project.format === "9:16";
  const W = isStory ? 6.75 : 8.0;
  const H = isStory ? 12.0 : isSquare ? 8.0 : 10.0;
  pptx.defineLayout({ name: "MIESTUDIO", width: W, height: H });
  pptx.layout = "MIESTUDIO";
  pptx.author = "MiEstudio";
  pptx.title = project.title;

  const brandName = project.brandKit?.name ?? "MiEstudio";
  const brandHandle = project.brandKit?.handle ?? "@miestudio";
  const total = slides.length;

  for (let i = 0; i < slides.length; i += 1) {
    const s = slides[i];
    const c = s.content;
    const bg = hexNoHash(c.bg_color, "F2C1EA");
    const accent = hexNoHash(c.accent_color, "AD99D5");
    const lime = hexNoHash(c.highlight_color, "DFE600");
    const ink = hexNoHash(c.text_color, contrastInk(bg));
    const isCover = s.role === "cover";
    const isCta = s.role === "cta";
    const align: "center" | "left" =
      isCover || isCta || c.layout === "centered" ? "center" : "left";

    const slide = pptx.addSlide();
    slide.background = { color: bg };

    // Formas decorativas separadas (editables en Canva)
    slide.addShape(pptx.ShapeType.roundRect, {
      x: W - 1.35,
      y: -0.45,
      w: 1.9,
      h: 1.4,
      fill: { color: accent, transparency: 25 },
      line: { type: "none" },
      rectRadius: 0.3,
      rotate: 25,
    });
    slide.addShape(pptx.ShapeType.roundRect, {
      x: -0.55,
      y: H - 0.95,
      w: 1.95,
      h: 1.35,
      fill: { color: "F7F2EA", transparency: 20 },
      line: { type: "none" },
      rectRadius: 0.3,
      rotate: -18,
    });

    // Encabezado editable
    if (isCover) {
      slide.addShape(pptx.ShapeType.roundRect, {
        x: 0.58,
        y: 0.48,
        w: 1.95,
        h: 0.44,
        fill: { color: lime },
        line: { type: "none" },
        rectRadius: 0.22,
      });
      slide.addText(brandName, {
        x: 0.58,
        y: 0.48,
        w: 1.95,
        h: 0.44,
        fontFace: "Outfit",
        fontSize: 13,
        bold: true,
        color: "2B2723",
        align: "center",
        valign: "middle",
      });
    } else {
      slide.addText(`${String(i + 1).padStart(2, "0")} / ${String(total).padStart(2, "0")} · ${brandName}`, {
        x: 0.58,
        y: 0.48,
        w: 4.2,
        h: 0.4,
        fontFace: "Space Mono",
        fontSize: 12,
        bold: true,
        color: ink,
      });
    }

    slide.addText(brandHandle, {
      x: W - 2.6,
      y: 0.48,
      w: 2.0,
      h: 0.4,
      fontFace: "Space Mono",
      fontSize: 11,
      color: ink,
      align: "right",
    });

    // Titular editable separado
    const headlineText = String(c.headline ?? s.label);
    const headlineH = isSquare ? 1.55 : 2.0;
    slide.addText(isCover ? headlineText.toUpperCase() : headlineText, {
      x: 0.58,
      y: isSquare ? 1.15 : 1.25,
      w: W - 1.16,
      h: headlineH,
      fontFace: "Space Mono",
      fontSize: isCover ? (isSquare ? 28 : 33) : isSquare ? 24 : 28,
      bold: true,
      color: ink,
      align,
      valign: "top",
    });

    // Cuerpo editable separado
    if (c.body) {
      slide.addText(String(c.body), {
        x: 0.62,
        y: isSquare ? 2.7 : 3.25,
        w: W - 1.24,
        h: 1.05,
        fontFace: "Outfit",
        fontSize: isSquare ? 15 : 17,
        color: ink,
        align,
        valign: "top",
      });
    }

    // Marco + imagen separada (editable en Canva)
    const imgY = isSquare ? 3.9 : isStory ? 5.15 : 4.5;
    const imgH = isSquare ? 2.95 : isStory ? 5.6 : 4.2;
    slide.addShape(pptx.ShapeType.roundRect, {
      x: 0.62,
      y: imgY,
      w: W - 1.24,
      h: imgH,
      fill: { color: "FBF8F3" },
      line: { color: "E3DCD3", width: 1.2 },
      rectRadius: 0.2,
    });

    const rawThumb = s.mediaThumbUrl ? mediaUrl(s.mediaThumbUrl) : null;
    const dataUri = rawThumb ? await fetchImageAsDataUri(rawThumb) : null;
    if (dataUri) {
      slide.addImage({
        data: dataUri,
        x: 0.78,
        y: imgY + 0.16,
        w: W - 1.56,
        h: imgH - 0.32,
        sizing: { type: "cover", w: W - 1.56, h: imgH - 0.32 },
      });
      // Cinta adhesiva editable
      if (c.show_tape !== false) {
        slide.addShape(pptx.ShapeType.rect, {
          x: 1.05,
          y: imgY - 0.14,
          w: 1.45,
          h: 0.32,
          fill: { color: "E793CC", transparency: 35 },
          line: { type: "none" },
          rotate: -6,
        });
      }
    } else {
      // Bloques gráficos editables (sin SmartArt)
      slide.addShape(pptx.ShapeType.roundRect, {
        x: 1.05,
        y: imgY + 0.42,
        w: 1.15,
        h: 0.48,
        fill: { color: lime },
        line: { type: "none" },
        rectRadius: 0.24,
      });
      slide.addText(String(i + 1).padStart(2, "0"), {
        x: 1.05,
        y: imgY + 0.42,
        w: 1.15,
        h: 0.48,
        fontFace: "Space Mono",
        fontSize: 16,
        bold: true,
        color: "2B2723",
        align: "center",
        valign: "middle",
      });
      slide.addShape(pptx.ShapeType.roundRect, {
        x: 1.05,
        y: imgY + 1.35,
        w: 1.6,
        h: imgH - 1.9,
        fill: { color: accent },
        line: { type: "none" },
        rectRadius: 0.14,
      });
      slide.addShape(pptx.ShapeType.roundRect, {
        x: 2.95,
        y: imgY + 1.05,
        w: 1.6,
        h: imgH - 1.6,
        fill: { color: lime },
        line: { type: "none" },
        rectRadius: 0.14,
      });
      slide.addShape(pptx.ShapeType.roundRect, {
        x: 4.85,
        y: imgY + 1.25,
        w: 1.6,
        h: imgH - 1.8,
        fill: { color: "2B2723" },
        line: { type: "none" },
        rectRadius: 0.14,
      });
    }

    // Pie de página editable + puntos de progreso
    slide.addText(`${String(i + 1).padStart(2, "0")} / ${String(total).padStart(2, "0")}`, {
      x: 0.62,
      y: H - 0.62,
      w: 1.8,
      h: 0.32,
      fontFace: "Space Mono",
      fontSize: 11,
      color: ink,
    });
    for (let d = 0; d < total; d += 1) {
      const active = d === i;
      slide.addShape(pptx.ShapeType.roundRect, {
        x: W - 0.62 - (total - d) * 0.24,
        y: H - 0.51,
        w: active ? 0.2 : 0.11,
        h: 0.11,
        fill: { color: ink, transparency: active ? 0 : 65 },
        line: { type: "none" },
        rectRadius: 0.06,
      });
    }
  }

  const slug = project.title
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "")
    .slice(0, 36) || "carrusel";

  const filename = `miestudio_${slug}_canva.pptx`;
  await pptx.writeFile({ fileName: filename });
  return filename;
}
