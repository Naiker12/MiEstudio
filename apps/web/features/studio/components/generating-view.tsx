"use client";

import Link from "next/link";
import { AnimatePresence, motion } from "motion/react";
import { ArrowLeft, Loader2, Sparkles, WandSparkles } from "lucide-react";

import type { ProjectDetail } from "@/lib/api";
import { BlurReveal } from "@/components/motion/blur-reveal";
import { spring } from "@/components/motion/presets";
import { Typewriter } from "@/components/motion/typewriter";

interface PlannedSlide {
  id: string;
  position: number;
  label: string;
  url: string | null;
}

interface GeneratingViewProps {
  project: ProjectDetail;
  genProgress: number;
  streamStyle: { name: string; traits: string[]; palette: string[] } | null;
  plannedSlides: PlannedSlide[];
  activeReadyPreview?: PlannedSlide;
}

export function GeneratingView({
  project,
  genProgress,
  streamStyle,
  plannedSlides,
  activeReadyPreview,
}: GeneratingViewProps) {
  const readyCount = plannedSlides.filter((s) => s.url).length;

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <Link
            href="/studio"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink"
          >
            <ArrowLeft className="size-4" /> Volver a Estudio
          </Link>
          <div>
            <h1 className="text-xl font-bold text-ink">Editor de carrusel</h1>
            <p className="text-xs text-muted">Generando: {project.idea}</p>
          </div>
        </div>
        <span className="inline-flex items-center gap-2 rounded-full border border-pink-strong/50 bg-pink/35 px-4 py-1.5 text-sm font-medium text-ink">
          Generando carrusel con IA…{" "}
          <strong className="font-mono">{Math.round(genProgress * 100)}%</strong>
        </span>
      </header>

      <div className="grid gap-6 lg:grid-cols-[260px_1fr_290px]">
        <aside className="rounded-panel border border-border bg-card p-4">
          <div className="mb-3 flex items-center justify-between">
            <h2 className="text-base font-bold text-ink">Diapositivas</h2>
            <span className="text-xs text-muted">
              {readyCount} de {plannedSlides.length || 6} listas
            </span>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <AnimatePresence>
              {(plannedSlides.length > 0
                ? plannedSlides
                : Array.from({ length: 6 }).map((_, i) => ({
                    id: `skel-${i}`,
                    position: i,
                    label: `Diapositiva ${i + 1}`,
                    url: null,
                  }))
              ).map((s) => (
                <motion.div
                  key={s.id}
                  initial={{ opacity: 0, scale: 0.9 }}
                  animate={{ opacity: 1, scale: 1 }}
                  transition={spring}
                  className="space-y-1.5"
                >
                  <div className="aspect-[4/5] overflow-hidden rounded-xl border border-dashed border-border bg-surface">
                    {s.url ? (
                      <BlurReveal src={s.url} alt={s.label} />
                    ) : (
                      <div className="grid h-full w-full place-items-center text-muted">
                        <Loader2 className="size-4 animate-spin opacity-60" />
                      </div>
                    )}
                  </div>
                  <p className="truncate text-[11px] font-medium text-ink/80">{s.label}</p>
                </motion.div>
              ))}
            </AnimatePresence>
          </div>
        </aside>

        <div className="flex flex-col items-center justify-center rounded-panel bg-cream p-6">
          <div className="relative flex aspect-[4/5] w-full max-w-[410px] items-center justify-center overflow-hidden rounded-[2rem] shadow-2xl">
            {activeReadyPreview?.url ? (
              <BlurReveal src={activeReadyPreview.url} alt="Vista previa" />
            ) : (
              <>
                <motion.div
                  animate={{ scale: [1, 1.08, 1], opacity: [0.85, 1, 0.85] }}
                  transition={{ duration: 1.8, repeat: Infinity, ease: "easeInOut" }}
                  className="absolute inset-0 bg-[radial-gradient(circle_at_15%_80%,#dfe600_0%,transparent_45%),radial-gradient(circle_at_85%_20%,#f2c1ea_0%,transparent_50%),linear-gradient(135deg,#ad99d5_0%,#8f7abf_100%)] blur-xl"
                />
                <div className="relative z-10 flex flex-col items-center gap-2 text-center text-cream">
                  <Sparkles className="size-8 animate-pulse" />
                  <p className="text-lg font-semibold">
                    Generando diapositiva {Math.min(readyCount + 1, 6)}…
                  </p>
                </div>
              </>
            )}
          </div>
        </div>

        <aside className="flex flex-col rounded-panel bg-ink p-6 text-cream">
          <h2 className="text-xl font-bold">Estilo</h2>
          <div className="mt-4 flex items-center gap-3 rounded-2xl border border-cream/15 bg-cream/5 p-3.5">
            <span className="grid size-10 place-items-center rounded-xl bg-lime text-ink">
              <WandSparkles className="size-5" />
            </span>
            <span className="text-base font-semibold">
              <Typewriter text={streamStyle?.name ?? project.styleName} speed={30} />
            </span>
          </div>

          <p className="mt-6 text-xs font-medium text-cream/65">Fichas apareciendo</p>
          <div className="mt-2.5 flex flex-wrap gap-2">
            {(streamStyle?.traits ?? []).map((trait, idx) => (
              <motion.span
                key={trait}
                initial={{ opacity: 0, scale: 0.75 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ ...spring, delay: idx * 0.06 }}
                className="rounded-full border border-cream/20 bg-cream/10 px-3 py-1 text-xs"
              >
                {trait}
              </motion.span>
            ))}
          </div>

          <p className="mt-6 text-xs font-medium text-cream/65">Paleta de colores</p>
          <div className="mt-2.5 flex flex-wrap gap-2.5">
            {(streamStyle?.palette ?? []).map((hex, idx) => (
              <motion.span
                key={hex}
                initial={{ opacity: 0, scale: 0.4 }}
                animate={{ opacity: 1, scale: 1 }}
                transition={{ ...spring, delay: idx * 0.06 }}
                className="size-9 rounded-full border border-cream/25"
                style={{ backgroundColor: hex }}
              />
            ))}
          </div>

          <div className="mt-auto space-y-2 pt-8">
            <div className="flex justify-between text-xs text-cream/75">
              <span>Renderizando HTML → PNG…</span>
              <span className="font-mono">{Math.round(genProgress * 100)}%</span>
            </div>
            <div className="h-1.5 overflow-hidden rounded-full bg-cream/15">
              <motion.div
                className="h-full rounded-full bg-lime"
                animate={{ width: `${Math.max(6, Math.round(genProgress * 100))}%` }}
              />
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}
