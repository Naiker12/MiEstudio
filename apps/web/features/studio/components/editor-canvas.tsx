"use client";

import { useState, type FormEvent } from "react";
import { AnimatePresence, motion } from "motion/react";
import { Check, Loader2, Pencil, Send, X } from "lucide-react";

import { mediaUrl, type ProjectFormat, type SlideItem } from "@/lib/api";
import { BlurReveal } from "@/components/motion/blur-reveal";

interface EditorCanvasProps {
  format: ProjectFormat;
  slides: SlideItem[];
  activeSlide?: SlideItem;
  updatedSlideId: string | null;
  isPatching: boolean;
  isGeneratingImage?: boolean;
  instruction: string;
  onSelectSlide: (slide: SlideItem) => void;
  onInstructionChange: (value: string) => void;
  onInstructionSubmit: (e: FormEvent) => void;
  onSaveInlineText?: (headline: string, body: string) => void;
}

export function EditorCanvas({
  format,
  slides,
  activeSlide,
  updatedSlideId,
  isPatching,
  isGeneratingImage = false,
  instruction,
  onSelectSlide,
  onInstructionChange,
  onInstructionSubmit,
  onSaveInlineText,
}: EditorCanvasProps) {
  const [editingSlideId, setEditingSlideId] = useState<string | null>(null);
  const [inlineHeadline, setInlineHeadline] = useState("");
  const [inlineBody, setInlineBody] = useState("");

  const editingInline = Boolean(activeSlide && editingSlideId === activeSlide.id);

  const openInlineEdit = () => {
    if (!activeSlide) return;
    setInlineHeadline(activeSlide.content.headline ?? "");
    setInlineBody(activeSlide.content.body ?? "");
    setEditingSlideId(activeSlide.id);
  };

  const closeInlineEdit = () => {
    setEditingSlideId(null);
  };

  const aspectClass =
    format === "1:1"
      ? "aspect-square max-w-[460px]"
      : format === "9:16"
        ? "aspect-[9/16] max-w-[300px]"
        : "aspect-[4/5] max-w-[420px]";

  const submitInline = () => {
    if (!onSaveInlineText || !activeSlide) return;
    onSaveInlineText(inlineHeadline, inlineBody);
    closeInlineEdit();
  };

  return (
    <div className="flex flex-col items-center gap-4">
      <motion.div
        layout
        transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
        onDoubleClick={() => {
          if (activeSlide && onSaveInlineText && !isPatching && !isGeneratingImage) {
            openInlineEdit();
          }
        }}
        className={`group relative w-full overflow-hidden rounded-[1.75rem] border border-border bg-surface shadow-lg ${aspectClass}`}
      >
        {activeSlide?.renderUrl ? (
          <BlurReveal
            src={mediaUrl(activeSlide.renderUrl) ?? ""}
            alt={activeSlide.label}
          />
        ) : null}

        {activeSlide && onSaveInlineText && !editingInline && !isGeneratingImage && (
          <button
            type="button"
            onClick={openInlineEdit}
            className="absolute left-3 top-3 inline-flex items-center gap-1.5 rounded-full bg-cream/90 px-3 py-1.5 text-xs font-semibold text-ink shadow opacity-90 transition-opacity hover:bg-lime group-hover:opacity-100"
          >
            <Pencil className="size-3" /> Editar texto
          </button>
        )}

        <AnimatePresence>
          {editingInline && activeSlide && (
            <motion.div
              initial={{ opacity: 0, scale: 0.98 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0, scale: 0.98 }}
              className="absolute inset-0 z-20 flex flex-col justify-between p-5 backdrop-blur-md"
              style={{
                backgroundColor: `${activeSlide.content.bg_color ?? "#f2c1ea"}eb`,
                color: activeSlide.content.text_color ?? "#2b2723",
              }}
            >
              <div className="flex items-center justify-between">
                <span className="rounded-full bg-cream/90 px-2.5 py-1 text-[11px] font-semibold text-ink">
                  Edición directa
                </span>
                <button
                  type="button"
                  onClick={closeInlineEdit}
                  aria-label="Cancelar edición"
                  className="grid size-7 place-items-center rounded-full bg-cream/90 text-ink"
                >
                  <X className="size-3.5" />
                </button>
              </div>

              <div className="space-y-3">
                <div className="space-y-1">
                  <label className="text-[10px] font-bold tracking-wide text-ink/75 uppercase">
                    Titular
                  </label>
                  <textarea
                    value={inlineHeadline}
                    onChange={(e) => setInlineHeadline(e.target.value)}
                    rows={3}
                    autoFocus
                    className="w-full resize-none rounded-2xl border border-ink/25 bg-cream/90 p-3 font-mono text-base font-bold leading-tight text-ink focus:border-ink focus:outline-none"
                  />
                </div>
                <div className="space-y-1">
                  <label className="text-[10px] font-bold tracking-wide text-ink/75 uppercase">
                    Cuerpo
                  </label>
                  <textarea
                    value={inlineBody}
                    onChange={(e) => setInlineBody(e.target.value)}
                    rows={4}
                    className="w-full resize-none rounded-2xl border border-ink/25 bg-cream/90 p-3 text-sm leading-relaxed text-ink focus:border-ink focus:outline-none"
                  />
                </div>
              </div>

              <div className="flex justify-end gap-2">
                <button
                  type="button"
                  onClick={closeInlineEdit}
                  className="rounded-full border border-ink/20 bg-cream/90 px-4 py-1.5 text-xs font-semibold text-ink"
                >
                  Cancelar
                </button>
                <button
                  type="button"
                  disabled={isPatching}
                  onClick={submitInline}
                  className="inline-flex items-center gap-1.5 rounded-full bg-ink px-4 py-1.5 text-xs font-semibold text-cream hover:opacity-90 disabled:opacity-50"
                >
                  <Check className="size-3.5" /> Guardar
                </button>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <AnimatePresence>
          {activeSlide && updatedSlideId === activeSlide.id && !editingInline && (
            <motion.span
              initial={{ opacity: 0, y: -8, scale: 0.9 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: -8 }}
              className="absolute right-3 top-3 rounded-full bg-lime px-3 py-1 text-xs font-semibold text-ink shadow"
            >
              Actualizado
            </motion.span>
          )}
        </AnimatePresence>

        {/* E2: Esqueleto lavanda difuso con halo lima y rosa al generar imagen */}
        {isGeneratingImage && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            className="absolute inset-0 z-10 flex flex-col items-center justify-center gap-3 overflow-hidden bg-lavender/75 backdrop-blur-md"
          >
            <motion.div
              animate={{
                scale: [1, 1.12, 1],
                opacity: [0.55, 0.85, 0.55],
              }}
              transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
              className="pointer-events-none absolute -inset-6 bg-[radial-gradient(circle_at_25%_25%,#dfe600_0%,transparent_48%),radial-gradient(circle_at_80%_75%,#f2c1ea_0%,transparent_52%)] blur-2xl"
            />
            <Loader2 className="relative z-10 size-7 animate-spin text-ink" />
            <p className="relative z-10 rounded-full bg-cream/85 px-3.5 py-1 text-xs font-semibold text-ink shadow-sm">
              Generando imagen…
            </p>
          </motion.div>
        )}

        {isPatching && !isGeneratingImage && (
          <div className="absolute inset-0 z-10 grid place-items-center bg-cream/45 backdrop-blur-sm">
            <Loader2 className="size-7 animate-spin text-ink" />
          </div>
        )}
      </motion.div>

      <motion.div layout className="flex flex-wrap justify-center gap-2">
        {slides.map((s) => (
          <button
            key={s.id}
            type="button"
            onClick={() => onSelectSlide(s)}
            className={`overflow-hidden rounded-xl border-2 transition-all ${
              activeSlide?.id === s.id
                ? "scale-105 border-ink shadow"
                : "border-transparent opacity-75 hover:opacity-100"
            }`}
          >
            {s.renderUrl && (
              <img
                src={mediaUrl(s.renderUrl) ?? undefined}
                alt={s.label}
                className={`${format === "9:16" ? "h-20 w-12" : "h-16 w-14"} object-cover`}
              />
            )}
          </button>
        ))}
      </motion.div>

      <form
        onSubmit={onInstructionSubmit}
        className="flex w-full max-w-[540px] items-center gap-3 rounded-2xl border border-border bg-card px-4 py-2.5 shadow-sm focus-within:border-ink"
      >
        <div className="flex-1">
          <p className="text-[11px] font-medium text-muted">
            Pide un cambio en esta diapositiva
          </p>
          <input
            value={instruction}
            onChange={(e) => onInstructionChange(e.target.value)}
            placeholder="haz el rosa más suave"
            className="w-full bg-transparent text-sm text-ink placeholder:text-muted/80 focus:outline-none"
          />
        </div>
        <button
          type="submit"
          disabled={isPatching || !instruction.trim()}
          aria-label="Aplicar cambio"
          className="grid size-10 shrink-0 place-items-center rounded-xl bg-ink text-cream transition-transform hover:scale-105 disabled:opacity-40"
        >
          <Send className="size-4" />
        </button>
      </form>
    </div>
  );
}
