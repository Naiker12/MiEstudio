"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  DndContext,
  PointerSensor,
  closestCenter,
  useSensor,
  useSensors,
  type DragEndEvent,
} from "@dnd-kit/core";
import {
  SortableContext,
  arrayMove,
  useSortable,
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { CSS } from "@dnd-kit/utilities";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  ArrowLeft,
  Download,
  GripVertical,
  Loader2,
  Send,
  Sparkles,
  Undo2,
  WandSparkles,
} from "lucide-react";

import {
  editSlideByInstruction,
  exportProjectPngUrl,
  fetchProject,
  mediaUrl,
  patchProject,
  patchSlide,
  reorderSlides,
  undoSlide,
  type ProjectDetail,
  type SlideItem,
} from "@/lib/api";
import { subscribeJobEvents, type JobEvent } from "@/lib/events";
import { BlurReveal } from "@/components/motion/blur-reveal";
import { spring } from "@/components/motion/presets";
import { Typewriter } from "@/components/motion/typewriter";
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

export function CarouselEditor({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  // Estado de generación SSE (E2-E5)
  const [genProgress, setGenProgress] = useState(0);
  const [streamStyle, setStreamStyle] = useState<{
    name: string;
    traits: string[];
    palette: string[];
  } | null>(null);
  const [plannedSlides, setPlannedSlides] = useState<
    Array<{ id: string; position: number; label: string; url: string | null }>
  >([]);

  // Edición por texto / E8
  const [instruction, setInstruction] = useState("");
  const [isPatching, setIsPatching] = useState(false);
  const [updatedSlideId, setUpdatedSlideId] = useState<string | null>(null);
  const [draftHeadline, setDraftHeadline] = useState("");

  const eventSourceRef = useRef<EventSource | null>(null);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  // Cargar proyecto inicial y conectar SSE si está generando
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const data = await fetchProject(projectId);
        if (!active) return;
        setProject(data);
        setSelectedId(data.slides[0]?.id ?? null);
        setDraftHeadline(data.slides[0]?.content.headline ?? "");

        if (data.status === "generating" && data.jobId) {
          if (data.style?.name) {
            setStreamStyle({
              name: data.style.name,
              traits: data.style.traits ?? [],
              palette: data.style.palette ?? [],
            });
          }
          const es = subscribeJobEvents(data.jobId, 0, (evt: JobEvent) => {
            if (!active) return;
            if (evt.type === "carousel.style") {
              setStreamStyle({
                name: String(evt.name ?? "Collage de recortes"),
                traits: Array.isArray(evt.traits) ? (evt.traits as string[]) : [],
                palette: Array.isArray(evt.palette) ? (evt.palette as string[]) : [],
              });
            } else if (evt.type === "carousel.slide.planned") {
              setPlannedSlides((prev) => {
                const sid = String(evt.slideId ?? "");
                if (!sid || prev.some((p) => p.id === sid)) return prev;
                return [
                  ...prev,
                  {
                    id: sid,
                    position: Number(evt.position ?? prev.length),
                    label: String(evt.label ?? "Diapositiva"),
                    url: null,
                  },
                ];
              });
            } else if (evt.type === "carousel.slide.progress") {
              setGenProgress(Number(evt.value ?? 0));
            } else if (evt.type === "carousel.slide.ready") {
              const sid = String(evt.slideId ?? "");
              const url = evt.url ? mediaUrl(String(evt.url)) : null;
              setGenProgress(Number(evt.overallProgress ?? 0));
              setPlannedSlides((prev) =>
                prev.map((p) => (p.id === sid ? { ...p, url } : p)),
              );
              setSelectedId((cur) => cur ?? sid);
            } else if (evt.type === "job.done") {
              es.close();
              void fetchProject(projectId).then((fresh) => {
                if (!active) return;
                setProject(fresh);
                setSelectedId((cur) => cur ?? fresh.slides[0]?.id ?? null);
                setDraftHeadline(fresh.slides[0]?.content.headline ?? "");
              });
            }
          });
          eventSourceRef.current = es;
        }
      } catch {
        toast.error("No se pudo cargar el carrusel.");
      } finally {
        if (active) setLoading(false);
      }
    })();

    return () => {
      active = false;
      eventSourceRef.current?.close();
    };
  }, [projectId]);

  const slides = project?.slides ?? [];
  const activeSlide: SlideItem | undefined =
    slides.find((s) => s.id === selectedId) ?? slides[0];

  const selectSlide = (slide: SlideItem) => {
    setSelectedId(slide.id);
    setDraftHeadline(slide.content.headline ?? "");
  };

  const replaceSlideInState = (updated: SlideItem, markUpdated = false) => {
    setProject((prev) => {
      if (!prev) return prev;
      return {
        ...prev,
        slides: prev.slides.map((s) => (s.id === updated.id ? updated : s)),
      };
    });
    setDraftHeadline(updated.content.headline ?? "");
    if (markUpdated) {
      setUpdatedSlideId(updated.id);
      setTimeout(() => {
        setUpdatedSlideId((cur) => (cur === updated.id ? null : cur));
      }, 2800);
    }
  };

  const handleInstructionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeSlide || !instruction.trim()) return;
    setIsPatching(true);
    try {
      const res = await editSlideByInstruction(activeSlide.id, instruction.trim());
      replaceSlideInState(res.slide, true);
      setInstruction("");
      toast.success(res.message ?? "Diapositiva actualizada.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo editar.");
    } finally {
      setIsPatching(false);
    }
  };

  const handlePaletteClick = async (hex: string) => {
    if (!activeSlide) return;
    setIsPatching(true);
    try {
      const res = await patchSlide(activeSlide.id, { bgColor: hex });
      replaceSlideInState(res.slide, true);
    } catch {
      toast.error("No se pudo cambiar el color.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleSaveHeadline = async () => {
    if (!activeSlide || draftHeadline === (activeSlide.content.headline ?? "")) return;
    setIsPatching(true);
    try {
      const res = await patchSlide(activeSlide.id, { headline: draftHeadline });
      replaceSlideInState(res.slide, true);
    } catch {
      toast.error("No se pudo guardar el titular.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleUndo = async () => {
    if (!activeSlide) return;
    setIsPatching(true);
    try {
      const res = await undoSlide(activeSlide.id);
      replaceSlideInState(res.slide, true);
      toast.success(res.message ?? "Versión anterior restaurada.");
    } catch (err) {
      toast.info(err instanceof Error ? err.message : "No hay una versión anterior para esta diapositiva.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleProjectUpdate = async (body: { format?: "4:5" | "1:1"; styleName?: string }) => {
    if (!project) return;
    setIsPatching(true);
    try {
      const updated = await patchProject(project.id, body);
      setProject(updated);
      toast.success("Formato/estilo actualizado.");
    } catch {
      toast.error("No se pudo actualizar el carrusel.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleDragEnd = async (event: DragEndEvent) => {
    const { active, over } = event;
    if (!project || !over || active.id === over.id) return;
    const oldIndex = project.slides.findIndex((s) => s.id === active.id);
    const newIndex = project.slides.findIndex((s) => s.id === over.id);
    if (oldIndex < 0 || newIndex < 0) return;

    const reordered = arrayMove(project.slides, oldIndex, newIndex).map((s, idx) => ({
      ...s,
      position: idx,
    }));
    setProject({ ...project, slides: reordered });
    try {
      const fresh = await reorderSlides(
        project.id,
        reordered.map((s) => s.id),
      );
      setProject(fresh);
    } catch {
      toast.error("No se pudo guardar el nuevo orden.");
    }
  };

  if (loading) {
    return (
      <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" /> Cargando editor…
      </div>
    );
  }

  if (!project) {
    return (
      <div className="space-y-4 rounded-panel border border-pink-strong/60 bg-pink/30 p-8">
        <p className="font-semibold text-ink">No encontramos este carrusel.</p>
        <Link
          href="/studio"
          className="inline-flex items-center gap-2 rounded-full bg-ink px-4 py-2 text-sm text-cream"
        >
          <ArrowLeft className="size-4" /> Volver a Estudio
        </Link>
      </div>
    );
  }

  const isGenerating = project.status === "generating";
  const readyCount = plannedSlides.filter((s) => s.url).length;
  const activeReadyPreview = plannedSlides.find((s) => s.id === selectedId && s.url)
    ?? [...plannedSlides].reverse().find((s) => s.url);

  // --- VISTA GENERANDO (fiel a maqueta 5: E2, E3, E4, E5) ---
  if (isGenerating) {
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
          {/* E4: Lista llenándose una a una */}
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
                    <p className="truncate text-[11px] font-medium text-ink/80">
                      {s.label}
                    </p>
                  </motion.div>
                ))}
              </AnimatePresence>
            </div>
          </aside>

          {/* E2 + E5: Esqueleto lavanda difuso con halo lima y rosa */}
          <div className="flex flex-col items-center justify-center rounded-panel bg-cream p-6">
            <div className="relative flex aspect-[4/5] w-full max-w-[410px] items-center justify-center overflow-hidden rounded-[2rem] shadow-2xl">
              {activeReadyPreview?.url ? (
                <BlurReveal src={activeReadyPreview.url} alt="Vista previa" />
              ) : (
                <>
                  <motion.div
                    animate={{
                      scale: [1, 1.08, 1],
                      opacity: [0.85, 1, 0.85],
                    }}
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

          {/* E3: Panel oscuro "Estilo" */}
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

  // --- VISTA EDITOR LISTO (fiel a maqueta 4: E6, E7, E8) ---
  return (
    <div className="space-y-5">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <Link
            href="/studio"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-surface"
          >
            <ArrowLeft className="size-4" /> Volver a Estudio
          </Link>
          <div>
            <h1 className="text-xl font-bold text-ink">Editor de carrusel</h1>
            <p className="text-xs text-muted">{project.idea}</p>
          </div>
        </div>

        <div className="flex items-center gap-2.5">
          <a
            href={exportProjectPngUrl(project.id)}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2.5 text-sm font-medium text-ink hover:bg-surface"
          >
            <Download className="size-4" />
            PNG (ZIP)
          </a>
          <Link
            href={`/studio/${project.id}/publish`}
            className="inline-flex items-center gap-2 rounded-full bg-lime px-5 py-2.5 text-sm font-semibold text-ink transition-transform hover:scale-[1.02]"
          >
            Listo para exportar
          </Link>
        </div>
      </header>

      <div className="grid gap-6 lg:grid-cols-[240px_1fr_290px]">
        {/* E7: Lista sortable con dnd-kit */}
        <aside className="rounded-panel border border-border bg-card p-4">
          <h2 className="mb-3 text-base font-bold text-ink">Diapositivas</h2>
          <DndContext
            sensors={sensors}
            collisionDetection={closestCenter}
            onDragEnd={(e) => void handleDragEnd(e)}
          >
            <SortableContext
              items={slides.map((s) => s.id)}
              strategy={verticalListSortingStrategy}
            >
              <div className="space-y-2">
                {slides.map((slide, idx) => (
                  <SortableSlideRow
                    key={slide.id}
                    slide={slide}
                    index={idx}
                    active={activeSlide?.id === slide.id}
                    onSelect={() => selectSlide(slide)}
                  />
                ))}
              </div>
            </SortableContext>
          </DndContext>
        </aside>

        {/* Lienzo central + E6 tira + E8 caja de cambios */}
        <div className="flex flex-col items-center gap-4">
          {/* E9: Cambiar entre 4:5 y 1:1 transforma suavemente la vista */}
          <motion.div
            layout
            transition={{ duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
            className={`relative w-full overflow-hidden rounded-[1.75rem] border border-border bg-surface shadow-lg ${
              project.format === "1:1" ? "aspect-square max-w-[460px]" : "aspect-[4/5] max-w-[420px]"
            }`}
          >
            {activeSlide?.renderUrl ? (
              <BlurReveal
                src={mediaUrl(activeSlide.renderUrl) ?? ""}
                alt={activeSlide.label}
              />
            ) : null}

            {/* E8: Insignia "Actualizado" */}
            <AnimatePresence>
              {activeSlide && updatedSlideId === activeSlide.id && (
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

            {isPatching && (
              <div className="absolute inset-0 grid place-items-center bg-cream/45 backdrop-blur-sm">
                <Loader2 className="size-7 animate-spin text-ink" />
              </div>
            )}
          </motion.div>

          {/* E6: Tira de miniaturas */}
          <motion.div layout className="flex flex-wrap justify-center gap-2">
            {slides.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => selectSlide(s)}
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
                    className="h-16 w-14 object-cover"
                  />
                )}
              </button>
            ))}
          </motion.div>

          {/* Caja de cambios por texto (Sección 7.4) */}
          <form
            onSubmit={(e) => void handleInstructionSubmit(e)}
            className="flex w-full max-w-[540px] items-center gap-3 rounded-2xl border border-border bg-card px-4 py-2.5 shadow-sm focus-within:border-ink"
          >
            <div className="flex-1">
              <p className="text-[11px] font-medium text-muted">
                Pide un cambio en esta diapositiva
              </p>
              <input
                value={instruction}
                onChange={(e) => setInstruction(e.target.value)}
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

        {/* Inspector derecho */}
        <aside className="space-y-5 rounded-panel border border-border bg-card p-5">
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => void handleUndo()}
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
                if (next) void handleProjectUpdate({ styleName: next });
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
          </div>

          <div className="space-y-2">
            <span className="text-xs font-semibold text-ink">Paleta de colores</span>
            <div className="flex flex-wrap gap-2">
              {QUICK_PALETTE.map((hex) => (
                <button
                  key={hex}
                  type="button"
                  onClick={() => void handlePaletteClick(hex)}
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
              onChange={(e) => setDraftHeadline(e.target.value)}
              onBlur={() => void handleSaveHeadline()}
              rows={3}
              className="w-full rounded-xl border border-border bg-cream px-3 py-2 text-sm text-ink focus:border-ink focus:outline-none"
            />
          </div>

          <div className="space-y-2">
            <span className="text-xs font-semibold text-ink">Formato</span>
            <div className="grid grid-cols-2 gap-2">
              {(["4:5", "1:1"] as const).map((fmt) => (
                <button
                  key={fmt}
                  type="button"
                  onClick={() => void handleProjectUpdate({ format: fmt })}
                  className={`rounded-xl border px-3 py-2 text-xs font-medium transition-colors ${
                    project.format === fmt
                      ? "border-ink bg-cream text-ink"
                      : "border-border bg-card text-muted hover:text-ink"
                  }`}
                >
                  {fmt === "4:5" ? "4:5 (Vertical)" : "1:1 (Cuadrado)"}
                </button>
              ))}
            </div>
          </div>
        </aside>
      </div>
    </div>
  );
}

function SortableSlideRow({
  slide,
  index,
  active,
  onSelect,
}: {
  slide: SlideItem;
  index: number;
  active: boolean;
  onSelect: () => void;
}) {
  const { attributes, listeners, setNodeRef, transform, transition, isDragging } =
    useSortable({ id: slide.id });

  return (
    <div
      ref={setNodeRef}
      style={{
        transform: CSS.Transform.toString(transform),
        transition,
      }}
      onClick={onSelect}
      className={`flex cursor-pointer items-center gap-2.5 rounded-2xl border p-2 transition-colors ${
        active ? "border-ink bg-cream" : "border-transparent hover:bg-surface/70"
      } ${isDragging ? "z-20 scale-[1.03] shadow-lg" : ""}`}
    >
      <button
        type="button"
        {...attributes}
        {...listeners}
        onClick={(e) => e.stopPropagation()}
        aria-label="Arrastrar para reordenar"
        className="text-muted hover:text-ink"
      >
        <GripVertical className="size-4" />
      </button>
      <div className="h-12 w-10 shrink-0 overflow-hidden rounded-lg bg-surface">
        {slide.renderUrl && (
          <img
            src={mediaUrl(slide.renderUrl) ?? undefined}
            alt=""
            className="h-full w-full object-cover"
          />
        )}
      </div>
      <span className="truncate text-sm font-medium text-ink">
        {index + 1}. {slide.label}
      </span>
    </div>
  );
}
