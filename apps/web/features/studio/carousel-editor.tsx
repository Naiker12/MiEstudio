"use client";

import { useCallback, useEffect, useRef, useState } from "react";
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
  verticalListSortingStrategy,
} from "@dnd-kit/sortable";
import { toast } from "sonner";
import { AlertCircle, AlertTriangle, ArrowLeft, Download, Loader2, RotateCcw } from "lucide-react";

import {
  editSlideByInstruction,
  exportProjectPngUrl,
  extractStyleFromImage,
  fetchImageCapabilities,
  fetchProject,
  generateSlideImage,
  mediaUrl,
  patchProject,
  patchSlide,
  reorderSlides,
  retryProject,
  selectCoverVariant,
  undoSlide,
  type ImageCapabilities,
  type ProjectDetail,
  type ProjectFormat,
  type SlideItem,
} from "@/lib/api";
import { subscribeJobEvents, type JobEvent } from "@/lib/events";
import { GeneratingView } from "./components/generating-view";
import { SortableSlideRow } from "./components/sortable-slide-row";
import { EditorCanvas } from "./components/editor-canvas";
import { SlideInspector } from "./components/slide-inspector";

export function CarouselEditor({ projectId }: { projectId: string }) {
  const [project, setProject] = useState<ProjectDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<string | null>(null);

  const [genProgress, setGenProgress] = useState(0);
  const [streamStyle, setStreamStyle] = useState<{
    name: string;
    traits: string[];
    palette: string[];
  } | null>(null);
  const [plannedSlides, setPlannedSlides] = useState<
    Array<{ id: string; position: number; label: string; url: string | null }>
  >([]);

  const [instruction, setInstruction] = useState("");
  const [isPatching, setIsPatching] = useState(false);
  const [isGeneratingImage, setIsGeneratingImage] = useState(false);
  const [isExtractingStyle, setIsExtractingStyle] = useState(false);
  const [imageCapabilities, setImageCapabilities] = useState<ImageCapabilities | undefined>();
  const [isRetrying, setIsRetrying] = useState(false);
  const [updatedSlideId, setUpdatedSlideId] = useState<string | null>(null);
  const [draftHeadline, setDraftHeadline] = useState("");
  const [fallbackNotice, setFallbackNotice] = useState<string | null>(null);

  const eventSourceRef = useRef<EventSource | null>(null);
  const activeRef = useRef(true);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 6 } }));

  const connectStream = useCallback(
    (jobId: string) => {
      eventSourceRef.current?.close();
      const es = subscribeJobEvents(jobId, 0, (evt: JobEvent) => {
        if (!activeRef.current) return;
        if (evt.type === "carousel.style") {
          setStreamStyle({
            name: String(evt.name ?? "Collage de recortes"),
            traits: Array.isArray(evt.traits) ? (evt.traits as string[]) : [],
            palette: Array.isArray(evt.palette) ? (evt.palette as string[]) : [],
          });
        } else if (evt.type === "ai.fallback") {
          const msg = String(evt.message ?? "No se pudo usar la IA. Este guion es de ejemplo.");
          setFallbackNotice(msg);
          toast.warning(msg);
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
          setPlannedSlides((prev) => prev.map((p) => (p.id === sid ? { ...p, url } : p)));
          setSelectedId((cur) => cur ?? sid);
        } else if (evt.type === "job.done") {
          es.close();
          void fetchProject(projectId).then((fresh) => {
            if (!activeRef.current) return;
            setProject(fresh);
            setFallbackNotice((cur) => cur ?? fresh.aiFallbackMessage ?? null);
            setSelectedId((cur) => cur ?? fresh.slides[0]?.id ?? null);
            setDraftHeadline(fresh.slides[0]?.content.headline ?? "");
          });
        }
      });
      eventSourceRef.current = es;
    },
    [projectId],
  );

  useEffect(() => {
    activeRef.current = true;
    (async () => {
      try {
        const data = await fetchProject(projectId);
        if (!activeRef.current) return;
        setProject(data);
        setFallbackNotice(data.aiFallbackMessage ?? null);
        setSelectedId(data.slides[0]?.id ?? null);
        setDraftHeadline(data.slides[0]?.content.headline ?? "");
        void fetchImageCapabilities()
          .then((caps) => {
            if (activeRef.current) setImageCapabilities(caps);
          })
          .catch(() => undefined);

        if (data.status === "generating" && data.jobId) {
          if (data.style?.name) {
            setStreamStyle({
              name: data.style.name,
              traits: data.style.traits ?? [],
              palette: data.style.palette ?? [],
            });
          }
          connectStream(data.jobId);
        }
      } catch {
        toast.error("No se pudo cargar el carrusel.");
      } finally {
        if (activeRef.current) setLoading(false);
      }
    })();

    return () => {
      activeRef.current = false;
      eventSourceRef.current?.close();
    };
  }, [projectId, connectStream]);

  const slides = project?.slides ?? [];
  const activeSlide: SlideItem | undefined =
    slides.find((s) => s.id === selectedId) ?? slides[0];

  const selectSlide = (slide: SlideItem) => {
    setSelectedId(slide.id);
    setDraftHeadline(slide.content.headline ?? "");
  };

  const replaceSlideInState = (updated: SlideItem, markUpdated = false) => {
    setProject((prev) =>
      prev ? { ...prev, slides: prev.slides.map((s) => (s.id === updated.id ? updated : s)) } : prev,
    );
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
      if (res.warning) toast.warning(res.warning);
      else toast.success(res.message ?? "Diapositiva actualizada.");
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

  const handleSlideTypeChange = async (
    slideType: "standard" | "checklist" | "quote" | "comparison" | "before_after",
    label: string,
  ) => {
    if (!activeSlide) return;
    setIsPatching(true);
    try {
      const res = await patchSlide(activeSlide.id, { slideType });
      replaceSlideInState(res.slide, true);
      toast.success(`Diseño cambiado a ${label}.`);
    } catch {
      toast.error("No se pudo cambiar el diseño.");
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
      toast.info(
        err instanceof Error ? err.message : "No hay una versión anterior para esta diapositiva.",
      );
    } finally {
      setIsPatching(false);
    }
  };

  const handleSelectVariant = async (index: number) => {
    if (!activeSlide) return;
    setIsPatching(true);
    try {
      const res = await selectCoverVariant(activeSlide.id, index);
      replaceSlideInState(res.slide, true);
      toast.success(res.message ?? "Portada actualizada.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo cambiar la portada.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleFocalPointClick = async (e: React.MouseEvent<HTMLButtonElement>) => {
    if (!activeSlide) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const fx = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    const fy = Math.max(0, Math.min(1, (e.clientY - rect.top) / rect.height));
    setIsPatching(true);
    try {
      const res = await patchSlide(activeSlide.id, {
        focusX: Number(fx.toFixed(3)),
        focusY: Number(fy.toFixed(3)),
        syncToScene: true,
      });
      replaceSlideInState(res.slide, true);
      toast.success("Punto de enfoque aplicado.");
    } catch {
      toast.error("No se pudo guardar el punto de enfoque.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleProjectUpdate = async (body: { format?: ProjectFormat; styleName?: string }) => {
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

  const handleSaveInlineText = async (headline: string, bodyText: string) => {
    if (!activeSlide) return;
    setIsPatching(true);
    try {
      const res = await patchSlide(activeSlide.id, {
        headline,
        body: bodyText,
      });
      replaceSlideInState(res.slide, true);
      toast.success(res.message ?? "Texto guardado.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo guardar el texto.");
    } finally {
      setIsPatching(false);
    }
  };

  const handleGenerateImage = async (prompt: string, providerId: string | null) => {
    if (!activeSlide) return;
    setIsGeneratingImage(true);
    try {
      const res = await generateSlideImage(activeSlide.id, { prompt, providerId });
      replaceSlideInState(res.slide, true);
      toast.success(res.message ?? "Imagen generada y aplicada.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo generar la imagen.");
    } finally {
      setIsGeneratingImage(false);
    }
  };

  const handleReferenceImage = async (file: File) => {
    if (!project) return;
    setIsExtractingStyle(true);
    try {
      const res = await extractStyleFromImage({ file, projectId: project.id });
      const fresh = await fetchProject(project.id);
      setProject(fresh);
      if (res.warning) toast.warning(res.warning);
      else toast.success(res.message ?? "Estilo aplicado desde la imagen.");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo extraer el estilo.");
    } finally {
      setIsExtractingStyle(false);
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

  const handleRetry = async () => {
    if (!project) return;
    setIsRetrying(true);
    try {
      const res = await retryProject(project.id);
      setGenProgress(0);
      setPlannedSlides([]);
      setFallbackNotice(null);
      setProject((prev) =>
        prev
          ? { ...prev, status: "generating", jobId: res.jobId, errorMessage: null, aiFallbackMessage: null }
          : prev,
      );
      connectStream(res.jobId);
      toast.success(res.message ?? "Reintentando la generación del carrusel…");
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "No se pudo reintentar.");
    } finally {
      setIsRetrying(false);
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

  if (project.status === "error") {
    return (
      <div className="space-y-4 rounded-panel border border-pink-strong/60 bg-pink/30 p-8">
        <div className="flex items-start gap-3">
          <AlertCircle className="mt-0.5 size-5 shrink-0 text-ink" />
          <div className="space-y-1">
            <h1 className="text-lg font-bold text-ink">No se pudo terminar este carrusel</h1>
            <p className="text-sm text-ink/80">
              {project.errorMessage ??
                "La generación se interrumpió antes de completarse. Puedes volver a intentarlo."}
            </p>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            onClick={() => void handleRetry()}
            disabled={isRetrying}
            className="inline-flex items-center gap-2 rounded-full bg-ink px-5 py-2.5 text-sm font-medium text-cream hover:opacity-90 disabled:opacity-50"
          >
            {isRetrying ? <Loader2 className="size-4 animate-spin" /> : <RotateCcw className="size-4" />}
            Reintentar
          </button>
          <Link
            href="/studio"
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2.5 text-sm font-medium text-ink hover:bg-surface"
          >
            <ArrowLeft className="size-4" /> Volver a Estudio
          </Link>
        </div>
      </div>
    );
  }

  if (project.status === "generating") {
    const activeReadyPreview =
      plannedSlides.find((s) => s.id === selectedId && s.url) ??
      [...plannedSlides].reverse().find((s) => s.url);
    return (
      <GeneratingView
        project={project}
        genProgress={genProgress}
        streamStyle={streamStyle}
        plannedSlides={plannedSlides}
        activeReadyPreview={activeReadyPreview}
      />
    );
  }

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
          {(project.warnings?.length ?? 0) > 0 && (
            <Link
              href={`/studio/${project.id}/publish`}
              className="inline-flex items-center gap-1.5 rounded-full border border-pink-strong/60 bg-pink/35 px-3 py-2 text-xs font-semibold text-ink hover:bg-pink/50"
            >
              <AlertTriangle className="size-3.5" />
              {project.warnings?.length} avisos
            </Link>
          )}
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

      {(fallbackNotice ?? project.aiFallbackMessage) && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-pink-strong/50 bg-pink/25 px-4 py-3 text-sm text-ink">
          <div className="flex items-center gap-2.5">
            <AlertCircle className="size-4 shrink-0 text-ink" />
            <span>{fallbackNotice ?? project.aiFallbackMessage}</span>
          </div>
          <Link
            href="/settings"
            className="shrink-0 rounded-full border border-ink/20 bg-cream px-3 py-1 text-xs font-medium text-ink hover:bg-surface"
          >
            Revisar Ajustes
          </Link>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[240px_1fr_290px]">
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

        <EditorCanvas
          format={project.format}
          slides={slides}
          activeSlide={activeSlide}
          updatedSlideId={updatedSlideId}
          isPatching={isPatching}
          isGeneratingImage={isGeneratingImage}
          instruction={instruction}
          onSelectSlide={selectSlide}
          onInstructionChange={setInstruction}
          onInstructionSubmit={(e) => void handleInstructionSubmit(e)}
          onSaveInlineText={(h, b) => void handleSaveInlineText(h, b)}
        />

        <SlideInspector
          project={project}
          activeSlide={activeSlide}
          draftHeadline={draftHeadline}
          isPatching={isPatching}
          isGeneratingImage={isGeneratingImage}
          isExtractingStyle={isExtractingStyle}
          imageCapabilities={imageCapabilities}
          onUndo={() => void handleUndo()}
          onProjectUpdate={(body) => void handleProjectUpdate(body)}
          onPaletteClick={(hex) => void handlePaletteClick(hex)}
          onDraftHeadlineChange={setDraftHeadline}
          onSaveHeadline={() => void handleSaveHeadline()}
          onSlideTypeChange={(st, lbl) => void handleSlideTypeChange(st, lbl)}
          onSelectVariant={(idx) => void handleSelectVariant(idx)}
          onFocalPointClick={(e) => void handleFocalPointClick(e)}
          onGenerateImage={(prompt, pid) => void handleGenerateImage(prompt, pid)}
          onReferenceImage={(file) => void handleReferenceImage(file)}
        />
      </div>
    </div>
  );
}
