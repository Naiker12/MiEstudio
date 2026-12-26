"use client";

import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { AlertCircle, AudioWaveform, Check, Film } from "lucide-react";

import { spring } from "@/components/motion/presets";
import { ProgressRing } from "@/components/motion/progress-ring";
import { Typewriter } from "@/components/motion/typewriter";
import type { TrackedClip } from "../types";

interface AnalysisPanelProps {
  hasSession: boolean;
  clips: TrackedClip[];
  doneCount: number;
  errorCount: number;
  totalCount: number;
  finishedAll: boolean;
}

export function AnalysisPanel({
  hasSession,
  clips,
  doneCount,
  errorCount,
  totalCount,
  finishedAll,
}: AnalysisPanelProps) {
  return (
    <motion.aside
      layout
      transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
      className="flex min-h-[430px] flex-col rounded-panel border border-border bg-card p-6 sm:p-7"
    >
      {!hasSession ? (
        <div className="flex flex-1 flex-col items-center justify-center text-center">
          <div className="grid size-24 place-items-center rounded-full border-2 border-dashed border-pink-strong/70 bg-pink/15 text-ink/70">
            <AudioWaveform className="size-8" />
          </div>
          <h3 className="mt-5 text-base font-semibold text-ink">
            Aquí verás el análisis de tus clips
          </h3>
          <p className="mt-2 max-w-xs text-sm text-muted">
            Una vez que subas uno o varios videos, verás el progreso en vivo, su miniatura automática, el título y las etiquetas.
          </p>
        </div>
      ) : (
        <div className="flex flex-1 flex-col">
          <div className="flex items-center gap-4">
            <ProgressRing done={doneCount} total={totalCount} />
            <div>
              <h2 className="text-xl font-bold tracking-tight text-ink">
                {finishedAll
                  ? errorCount > 0
                    ? "Análisis completado con avisos"
                    : "Tus clips están listos"
                  : "Viendo y etiquetando tus clips"}
              </h2>
              <p className="text-sm text-muted">
                {finishedAll
                  ? `${doneCount} de ${totalCount} procesados correctamente.`
                  : "Analizando escenas, miniaturas y etiquetas en vivo…"}
              </p>
            </div>
          </div>

          <div className="mt-6 grid flex-1 gap-3 sm:grid-cols-2">
            <AnimatePresence initial={false}>
              {clips.map((clip, idx) => (
                <motion.div
                  key={clip.id}
                  layout
                  initial={{ opacity: 0, y: 16, scale: 0.94 }}
                  animate={{ opacity: 1, y: 0, scale: 1 }}
                  transition={{ ...spring, delay: Math.min(idx * 0.04, 0.25) }}
                  className="flex items-center gap-3.5 rounded-card border border-border bg-cream/70 p-3"
                >
                  <div className="relative h-16 w-24 shrink-0 overflow-hidden rounded-xl bg-surface">
                    {clip.thumbUrl ? (
                      <motion.img
                        key={clip.thumbUrl}
                        src={clip.thumbUrl}
                        alt={clip.title || clip.originalName}
                        initial={{ opacity: 0, scale: 1.08 }}
                        animate={{ opacity: 1, scale: 1 }}
                        transition={{ duration: 0.35 }}
                        className="h-full w-full object-cover"
                      />
                    ) : (
                      <div className="flex h-full w-full items-center justify-center text-muted">
                        <Film className="size-5 animate-pulse" />
                      </div>
                    )}
                  </div>

                  <div className="min-w-0 flex-1">
                    <div className="flex items-start justify-between gap-2">
                      <p className="truncate text-sm font-semibold text-ink">
                        {clip.title ? (
                          <Typewriter text={clip.title} speed={25} />
                        ) : (
                          clip.originalName
                        )}
                      </p>
                      {clip.status === "done" && (
                        <motion.span
                          initial={{ scale: 0 }}
                          animate={{ scale: 1 }}
                          transition={spring}
                          className="grid size-6 shrink-0 place-items-center rounded-full bg-lime text-ink"
                          aria-label="Completado"
                        >
                          <Check className="size-3.5" strokeWidth={2.8} />
                        </motion.span>
                      )}
                      {clip.status === "error" && (
                        <AlertCircle className="size-5 shrink-0 text-destructive" />
                      )}
                    </div>

                    {clip.status === "done" ? (
                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {clip.tags.map((tag, tagIdx) => (
                          <motion.span
                            key={tag}
                            initial={{ opacity: 0, scale: 0.7 }}
                            animate={{ opacity: 1, scale: 1 }}
                            transition={{ ...spring, delay: tagIdx * 0.06 }}
                            className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium text-ink ${
                              tagIdx % 2 === 0 ? "bg-lavender/50" : "bg-pink/65"
                            }`}
                          >
                            {tag}
                          </motion.span>
                        ))}
                      </div>
                    ) : clip.status === "error" ? (
                      <p className="mt-1 line-clamp-2 text-xs text-destructive">
                        {clip.error ?? "No se pudo procesar este archivo."}
                      </p>
                    ) : (
                      <div className="mt-2 space-y-1.5">
                        <div className="flex items-center justify-between gap-2 text-xs text-muted">
                          <span className="truncate">{clip.label}</span>
                          <span className="shrink-0 font-mono text-[11px] text-ink/70">
                            {Math.round(clip.progress * 100)}%
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-surface">
                          <motion.div
                            className="h-full rounded-full bg-lime"
                            initial={{ width: 0 }}
                            animate={{
                              width: `${Math.max(4, Math.round(clip.progress * 100))}%`,
                            }}
                            transition={{ duration: 0.25 }}
                          />
                        </div>
                      </div>
                    )}
                  </div>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-end gap-4 border-t border-border pt-4">
            <p className="text-xs text-muted">
              {finishedAll
                ? `${doneCount}/${totalCount} listos para revisar`
                : `Disponible cuando termine el análisis (${doneCount}/${totalCount} listos)`}
            </p>
            {finishedAll ? (
              <Link
                href="/library"
                className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream opacity-100 transition-opacity duration-250 hover:opacity-90"
              >
                Revisar clips
              </Link>
            ) : (
              <span
                aria-disabled="true"
                className="inline-flex cursor-not-allowed items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream opacity-35 transition-opacity duration-250"
              >
                Revisar clips
              </span>
            )}
          </div>
        </div>
      )}
    </motion.aside>
  );
}
