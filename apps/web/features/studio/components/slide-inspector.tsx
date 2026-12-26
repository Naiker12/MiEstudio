"use client";

import { useState, type MouseEvent } from "react";
import { Crosshair, ImagePlus, Loader2, Sparkles, Undo2 } from "lucide-react";

import {
  mediaUrl,
  type ImageCapabilities,
  type ProjectDetail,
  type ProjectFormat,
  type SlideItem,
} from "@/lib/api";
import {
  Combobox,
  ComboboxContent,
  ComboboxEmpty,
  ComboboxInput,
  ComboboxItem,
  ComboboxList,
} from "@/components/ui/combobox";

const STYLES = ["Collage de recortes", "Editorial limpio", "Bloques pop"];
const QUICK_PALETTE = ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#f7f2ea", "#2b2723"];
const SLIDE_TYPES = [
  { key: "standard", label: "Estándar" },
  { key: "checklist", label: "Checklist" },
  { key: "quote", label: "Cita" },
  { key: "comparison", label: "Comparación" },
  { key: "before_after", label: "Antes/Después" },
] as const;

interface SlideInspectorProps {
  project: ProjectDetail;
  activeSlide?: SlideItem;
  draftHeadline: string;
  isPatching: boolean;
  isGeneratingImage?: boolean;
  isExtractingStyle?: boolean;
  imageCapabilities?: ImageCapabilities;
  onUndo: () => void;
  onProjectUpdate: (body: { format?: ProjectFormat; styleName?: string }) => void;
  onPaletteClick: (hex: string) => void;
  onDraftHeadlineChange: (value: string) => void;
  onSaveHeadline: () => void;
  onSlideTypeChange: (
    slideType: "standard" | "checklist" | "quote" | "comparison" | "before_after",
    label: string,
  ) => void;
  onSelectVariant: (index: number) => void;
  onFocalPointClick: (e: MouseEvent<HTMLButtonElement>) => void;
  onGenerateImage?: (prompt: string, providerId: string | null) => void;
  onReferenceImage?: (file: File) => void;
}

export function SlideInspector({
  project,
  activeSlide,
  draftHeadline,
  isPatching,
  isGeneratingImage = false,
  isExtractingStyle = false,
  imageCapabilities,
  onUndo,
  onProjectUpdate,
  onPaletteClick,
  onDraftHeadlineChange,
  onSaveHeadline,
  onSlideTypeChange,
  onSelectVariant,
  onFocalPointClick,
  onGenerateImage,
  onReferenceImage,
}: SlideInspectorProps) {
  const [promptDrafts, setPromptDrafts] = useState<Record<string, string>>({});
  const [selectedImageProvider, setSelectedImageProvider] = useState<string>("");

  const slideKey = activeSlide?.id ?? "";
  const imagePrompt =
    slideKey && slideKey in promptDrafts
      ? promptDrafts[slideKey]
      : (activeSlide?.content.visual_query ?? activeSlide?.content.headline ?? "");

  const activeImgProvider =
    imageCapabilities?.providers.find((p) => p.id === selectedImageProvider) ??
    imageCapabilities?.providers.find((p) => p.id === imageCapabilities.primaryProvider) ??
    null;
  return (
    <aside className="space-y-5 rounded-panel border border-border bg-card p-5">
      <div className="flex gap-2">
        <button
          type="button"
          onClick={onUndo}
          disabled={isPatching || !activeSlide || activeSlide.versionNum < 2}
          className="inline-flex flex-1 items-center justify-center gap-2 rounded-full bg-ink px-4 py-2.5 text-sm font-medium text-cream disabled:opacity-40"
        >
          <Undo2 className="size-4" />
          Deshacer
        </button>
      </div>

      <div className="space-y-1.5">
        <span className="text-xs font-semibold text-ink">Estilo</span>
        <Combobox
          items={STYLES}
          value={project.styleName}
          onValueChange={(next: string | null) => {
            if (next) onProjectUpdate({ styleName: next });
          }}
        >
          <ComboboxInput
            placeholder="Elige un estilo"
            wrapperClassName="bg-cream"
            className="h-9 text-sm"
          />
          <ComboboxContent>
            <ComboboxEmpty>Sin estilos.</ComboboxEmpty>
            <ComboboxList>
              {(st: string) => (
                <ComboboxItem key={st} value={st}>
                  {st}
                </ComboboxItem>
              )}
            </ComboboxList>
          </ComboboxContent>
        </Combobox>
        {onReferenceImage && (
          <label className="mt-1.5 inline-flex w-full cursor-pointer items-center justify-center gap-1.5 rounded-full border border-dashed border-ink/25 bg-cream px-3 py-1.5 text-xs font-medium text-ink transition-colors hover:bg-lavender/25">
            {isExtractingStyle ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <ImagePlus className="size-3.5" />
            )}
            {isExtractingStyle ? "Extrayendo estilo…" : "Copiar estilo desde imagen"}
            <input
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              disabled={isExtractingStyle}
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) onReferenceImage(file);
                e.target.value = "";
              }}
            />
          </label>
        )}
      </div>

      <div className="space-y-2">
        <span className="text-xs font-semibold text-ink">Paleta de colores</span>
        <div className="flex flex-wrap gap-2">
          {QUICK_PALETTE.map((hex) => (
            <button
              key={hex}
              type="button"
              onClick={() => onPaletteClick(hex)}
              aria-label={`Color ${hex}`}
              className={`size-9 rounded-full border-2 transition-transform hover:scale-110 ${
                activeSlide?.content.bg_color?.toLowerCase() === hex
                  ? "border-ink"
                  : "border-black/10"
              }`}
              style={{ backgroundColor: hex }}
            />
          ))}
        </div>
      </div>

      <div className="space-y-1.5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-semibold text-ink">Titular</span>
          <span className="font-mono text-[11px] text-muted">
            v{activeSlide?.versionNum ?? 1}
          </span>
        </div>
        <textarea
          value={draftHeadline}
          onChange={(e) => onDraftHeadlineChange(e.target.value)}
          onBlur={onSaveHeadline}
          rows={3}
          className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm text-ink focus:border-ink focus:outline-none"
        />
      </div>

      <div className="space-y-2">
        <span className="text-xs font-semibold text-ink">Formato</span>
        <div className="grid grid-cols-3 gap-1.5">
          {(["4:5", "1:1", "9:16"] as const).map((fmt) => (
            <button
              key={fmt}
              type="button"
              onClick={() => onProjectUpdate({ format: fmt })}
              className={`rounded-xl border px-2 py-2 text-[11px] font-medium transition-colors ${
                project.format === fmt
                  ? "border-ink bg-lime-soft text-ink"
                  : "border-border bg-card text-muted hover:text-ink"
              }`}
            >
              {fmt === "4:5" ? "4:5" : fmt === "1:1" ? "1:1" : "9:16"}
            </button>
          ))}
        </div>
      </div>

      {activeSlide && onGenerateImage && (
        <div className="space-y-2 rounded-2xl border border-lavender/50 bg-lavender/15 p-3">
          <div className="flex items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
              <Sparkles className="size-3.5" /> Imagen con IA
            </span>
            {activeImgProvider && (
              <span className="rounded-full bg-cream px-2 py-0.5 text-[10px] font-medium text-ink">
                {activeImgProvider.kind === "local" ? "Local" : "Nube"}
              </span>
            )}
          </div>
          <textarea
            value={imagePrompt}
            onChange={(e) => {
              const val = e.target.value;
              if (slideKey) {
                setPromptDrafts((prev) => ({ ...prev, [slideKey]: val }));
              }
            }}
            rows={2}
            placeholder="Describe la escena que quieres crear…"
            className="w-full rounded-xl border border-border bg-cream px-2.5 py-1.5 text-xs text-ink focus:border-ink focus:outline-none"
          />
          {imageCapabilities && imageCapabilities.providers.length > 0 && (
            <Combobox
              items={imageCapabilities.providers}
              value={
                imageCapabilities.providers.find((p) => p.id === selectedImageProvider) ??
                imageCapabilities.providers.find((p) => p.id === imageCapabilities.primaryProvider) ??
                null
              }
              onValueChange={(next) => setSelectedImageProvider(next ? next.id : "")}
              itemToStringLabel={(p) => p.name}
              itemToStringValue={(p) => p.name}
              isItemEqualToValue={(a, b) => a.id === b.id}
            >
              <ComboboxInput
                aria-label="Motor de imagen"
                placeholder="Motor de imagen"
                wrapperClassName="bg-cream"
                className="h-8 text-xs"
              />
              <ComboboxContent>
                <ComboboxEmpty>Sin motores.</ComboboxEmpty>
                <ComboboxList>
                  {(p) => (
                    <ComboboxItem key={p.id} value={p}>
                      <span className="flex w-full items-center justify-between gap-2 text-xs">
                        <span>{p.name}</span>
                        <span className="text-[10px] text-muted">
                          {p.ready ? "Listo" : "Sin clave"}
                        </span>
                      </span>
                    </ComboboxItem>
                  )}
                </ComboboxList>
              </ComboboxContent>
            </Combobox>
          )}
          {activeImgProvider && (
            <p className="text-[10px] leading-snug text-muted">{activeImgProvider.costHint}</p>
          )}
          <button
            type="button"
            disabled={isGeneratingImage || isPatching || !imagePrompt.trim()}
            onClick={() =>
              onGenerateImage(imagePrompt.trim(), selectedImageProvider || null)
            }
            className="inline-flex w-full items-center justify-center gap-1.5 rounded-full bg-ink px-3 py-2 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
          >
            {isGeneratingImage ? (
              <Loader2 className="size-3.5 animate-spin" />
            ) : (
              <Sparkles className="size-3.5" />
            )}
            {isGeneratingImage ? "Generando…" : "Generar imagen"}
          </button>
        </div>
      )}

      {activeSlide && (
        <div className="space-y-2">
          <span className="text-xs font-semibold text-ink">Diseño de diapositiva</span>
          <div className="flex flex-wrap gap-1.5">
            {SLIDE_TYPES.map((opt) => {
              const active = (activeSlide.content.slide_type ?? "standard") === opt.key;
              return (
                <button
                  key={opt.key}
                  type="button"
                  disabled={isPatching}
                  onClick={() => onSlideTypeChange(opt.key, opt.label)}
                  className={`rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors disabled:opacity-60 ${
                    active
                      ? "bg-ink text-cream"
                      : "border border-border bg-cream text-ink/80 hover:bg-surface"
                  }`}
                >
                  {opt.label}
                </button>
              );
            })}
          </div>
        </div>
      )}

      {activeSlide?.variants && activeSlide.variants.length > 0 && (
        <div className="space-y-2">
          <span className="text-xs font-semibold text-ink">3 portadas para elegir</span>
          <div className="space-y-1.5">
            {activeSlide.variants.slice(0, 3).map((variant, idx) => {
              const isActive =
                (activeSlide.content.headline ?? "").trim().toLowerCase() ===
                variant.headline.trim().toLowerCase();
              return (
                <button
                  key={`${variant.angle}-${idx}`}
                  type="button"
                  disabled={isPatching}
                  onClick={() => onSelectVariant(idx)}
                  className={`w-full rounded-xl border p-2.5 text-left transition-colors disabled:opacity-60 ${
                    isActive
                      ? "border-ink bg-lime-soft/70"
                      : "border-border bg-cream hover:border-ink/40"
                  }`}
                >
                  <span className="block text-[10px] font-bold tracking-wide text-muted uppercase">
                    {variant.angle || `Opción ${idx + 1}`}
                  </span>
                  <span className="mt-0.5 block text-xs font-semibold leading-snug text-ink">
                    {variant.headline}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {activeSlide?.mediaThumbUrl && (
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
              <Crosshair className="size-3.5" /> Punto de enfoque
            </span>
            <span className="font-mono text-[10px] text-muted">
              {Math.round((activeSlide.content.focus_x ?? 0.5) * 100)}% ·{" "}
              {Math.round((activeSlide.content.focus_y ?? 0.5) * 100)}%
            </span>
          </div>
          <button
            type="button"
            disabled={isPatching}
            onClick={onFocalPointClick}
            title="Haz clic sobre la cara o el producto que no quieres recortar"
            className="relative block h-32 w-full cursor-crosshair overflow-hidden rounded-xl border border-border bg-surface disabled:opacity-60"
          >
            <img
              src={mediaUrl(activeSlide.mediaThumbUrl) ?? undefined}
              alt="Seleccionar punto de enfoque"
              className="h-full w-full object-cover"
            />
            <span
              aria-hidden
              className="pointer-events-none absolute size-5 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-cream bg-lime shadow-md ring-2 ring-ink"
              style={{
                left: `${(activeSlide.content.focus_x ?? 0.5) * 100}%`,
                top: `${(activeSlide.content.focus_y ?? 0.5) * 100}%`,
              }}
            />
          </button>
          <p className="text-[11px] text-muted">
            Haz clic en la parte importante de la foto para evitar que se recorte.
          </p>
        </div>
      )}

      {(activeSlide?.content.source_label || activeSlide?.content.source_excerpt) && (
        <div className="space-y-1 rounded-xl border border-lavender/50 bg-lavender/20 p-3">
          <p className="text-[10px] font-bold tracking-wide text-ink uppercase">
            {activeSlide.content.source_label ?? "Fuente"}
          </p>
          {activeSlide.content.source_excerpt && (
            <p className="line-clamp-4 text-[11px] leading-relaxed text-ink/80">
              “{activeSlide.content.source_excerpt}”
            </p>
          )}
        </div>
      )}
    </aside>
  );
}
