"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  AlertTriangle,
  ArrowLeft,
  Bookmark,
  Check,
  ChevronLeft,
  ChevronRight,
  Cloud,
  Copy,
  Download,
  Film,
  Heart,
  Loader2,
  MessageCircle,
  Palette,
  Pause,
  Play,
  Send,
  Sun,
} from "lucide-react";

import {
  exportProjectMp4Url,
  fetchIntegrationsStatus,
  fetchProject,
  markProjectPublished,
  mediaUrl,
  patchProject,
} from "@/lib/api";
import { spring } from "@/components/motion/presets";
import { ExportModal } from "./export-modal";
import { exportProjectToEditablePptx } from "./export-pptx";

export function PublishView({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [slideIdx, setSlideIdx] = useState(0);
  const [autoPlay, setAutoPlay] = useState(false);
  const [exportOpen, setExportOpen] = useState(false);
  const [editingCaption, setEditingCaption] = useState(false);
  const [draftCaption, setDraftCaption] = useState("");
  const [openingCanva, setOpeningCanva] = useState(false);

  const { data: project, isLoading } = useQuery({
    queryKey: ["project", projectId],
    queryFn: () => fetchProject(projectId),
  });

  const { data: integrations } = useQuery({
    queryKey: ["integrations-status"],
    queryFn: fetchIntegrationsStatus,
    staleTime: 30_000,
  });

  const captionMutation = useMutation({
    mutationFn: (caption: string) => patchProject(projectId, { caption }),
    onSuccess: (updated) => {
      queryClient.setQueryData(["project", projectId], updated);
      setEditingCaption(false);
      toast.success("Texto de la publicación guardado.");
    },
  });

  const publishMutation = useMutation({
    mutationFn: (published: boolean) => markProjectPublished(projectId, published),
    onSuccess: (updated) => {
      queryClient.setQueryData(["project", projectId], updated);
      toast.success(updated.message ?? "Estado de publicación actualizado.");
    },
    onError: (err) => {
      toast.error(err instanceof Error ? err.message : "No se pudo actualizar.");
    },
  });

  const total = project?.slides.length ?? 0;

  // E10: Auto-avance 1 s por diapositiva cuando está activo
  useEffect(() => {
    if (!autoPlay || total <= 1) return;
    const id = setInterval(() => {
      setSlideIdx((prev) => (prev + 1) % total);
    }, 1000);
    return () => clearInterval(id);
  }, [autoPlay, total]);

  if (isLoading || !project) {
    return (
      <div className="flex items-center gap-2 rounded-panel border border-border bg-card p-8 text-sm text-muted">
        <Loader2 className="size-4 animate-spin" /> Cargando vista de publicación…
      </div>
    );
  }

  const currentSlide = project.slides[slideIdx] ?? project.slides[0];
  const brand = project.brandKit;

  const handleCopyCaption = async () => {
    try {
      await navigator.clipboard.writeText(project.caption || "");
      toast.success("Texto copiado al portapapeles.");
    } catch {
      toast.error("No se pudo copiar automáticamente.");
    }
  };

  const canvaConnected = Boolean(integrations?.canva.connected);

  // E12: Descarga PPTX editable para Canva con pasos claros (sin API externa obligatoria)
  const handleOpenCanva = async () => {
    setOpeningCanva(true);
    try {
      const filename = await exportProjectToEditablePptx(project);
      await new Promise((resolve) => setTimeout(resolve, 650));
      toast.success(
        `Descargado ${filename}. En Canva pulsa Crear → Importar archivo para editar textos y fotos.`,
      );
    } catch {
      toast.error("No se pudo generar el PPTX para Canva.");
    } finally {
      setOpeningCanva(false);
    }
  };

  return (
    <div className="space-y-6">
      {/* E12 overlay */}
      <AnimatePresence>
        {openingCanva && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 grid place-items-center bg-cream/85 backdrop-blur-md"
          >
            <motion.div
              initial={{ scale: 0.85, opacity: 0 }}
              animate={{ scale: 1.05, opacity: 1 }}
              exit={{ scale: 1.2, opacity: 0 }}
              transition={{ duration: 0.45 }}
              className="flex flex-col items-center gap-4 rounded-panel bg-lime px-10 py-8 text-center shadow-2xl"
            >
              <Palette className="size-10 text-ink" />
              <p className="text-xl font-bold text-ink">
                {canvaConnected ? "Preparando envío a Canva…" : "Preparando archivo para Canva…"}
              </p>
              <p className="text-sm text-ink/75">
                Generando PPTX con textos, formas e imágenes editables
              </p>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* Cabecera */}
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-4">
          <Link
            href={`/studio/${project.id}`}
            className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-4 py-2 text-sm font-medium text-ink hover:bg-surface"
          >
            <ArrowLeft className="size-4" />
            Volver al editor
          </Link>
          <div>
            <h1 className="text-xl font-bold text-ink">Publicar carrusel</h1>
            <p className="text-xs text-muted">{project.idea}</p>
          </div>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-3.5 py-1.5 text-xs font-medium text-ink/80">
          <Check className="size-3.5" /> Guardado en local
        </span>
      </header>

      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        {/* E10: Vista tipo teléfono sobre fondo lavanda/rosa */}
        <section className="relative flex min-h-[560px] flex-col items-center justify-center overflow-hidden rounded-panel bg-[radial-gradient(circle_at_25%_85%,#f2c1ea_0%,transparent_55%),radial-gradient(circle_at_80%_20%,#ad99d5_0%,transparent_55%),#ebe6e6] p-6 sm:p-8">
          <article className="w-full max-w-[390px] overflow-hidden rounded-3xl border border-border bg-cream shadow-2xl">
            {/* Barra de perfil */}
            <div className="flex items-center justify-between px-4 py-3">
              <div className="flex items-center gap-2.5">
                <span className="grid size-9 place-items-center rounded-full bg-amber-100 text-amber-600">
                  {brand?.iconName === "cloud" ? (
                    <Cloud className="size-4 text-indigo-500" />
                  ) : (
                    <Sun className="size-4" />
                  )}
                </span>
                <div>
                  <p className="text-sm font-bold leading-tight text-ink">
                    {brand?.name ?? "MiEstudio"}
                  </p>
                  <p className="text-[11px] text-muted">
                    {brand?.handle ?? "@miestudio"}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setAutoPlay((v) => !v)}
                className="inline-flex items-center gap-1 rounded-full bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-border"
                title="Reproducir carrusel automáticamente"
              >
                {autoPlay ? <Pause className="size-3" /> : <Play className="size-3" />}
                {autoPlay ? "Pausar" : "Reproducir"}
              </button>
            </div>

            {/* Diapositiva actual con transición */}
            <div
              className={`relative mx-auto w-full overflow-hidden bg-surface ${
                project.format === "1:1"
                  ? "aspect-square"
                  : project.format === "9:16"
                    ? "aspect-[9/16] max-h-[540px] w-auto"
                    : "aspect-[4/5]"
              }`}
            >
              <AnimatePresence mode="wait">
                {currentSlide?.renderUrl && (
                  <motion.img
                    key={currentSlide.id}
                    src={mediaUrl(currentSlide.renderUrl) ?? undefined}
                    alt={currentSlide.label}
                    initial={{ opacity: 0.4, x: 18 }}
                    animate={{ opacity: 1, x: 0 }}
                    exit={{ opacity: 0.4, x: -18 }}
                    transition={{ duration: 0.28 }}
                    className="h-full w-full object-cover"
                  />
                )}
              </AnimatePresence>

              {total > 1 && (
                <>
                  <button
                    type="button"
                    onClick={() => setSlideIdx((i) => (i - 1 + total) % total)}
                    aria-label="Anterior"
                    className="absolute left-2 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-full bg-cream/85 text-ink shadow"
                  >
                    <ChevronLeft className="size-4" />
                  </button>
                  <button
                    type="button"
                    onClick={() => setSlideIdx((i) => (i + 1) % total)}
                    aria-label="Siguiente"
                    className="absolute right-2 top-1/2 grid size-8 -translate-y-1/2 place-items-center rounded-full bg-cream/85 text-ink shadow"
                  >
                    <ChevronRight className="size-4" />
                  </button>
                </>
              )}
            </div>

            {/* Controles IG + puntos */}
            <div className="space-y-2 px-4 py-3">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3 text-ink">
                  <Heart className="size-5" />
                  <MessageCircle className="size-5" />
                  <Send className="size-5" />
                </div>
                <div className="flex items-center gap-1.5">
                  {project.slides.map((s, idx) => (
                    <button
                      key={s.id}
                      type="button"
                      onClick={() => setSlideIdx(idx)}
                      aria-label={`Ir a diapositiva ${idx + 1}`}
                      className={`h-1.5 rounded-full transition-all ${
                        idx === slideIdx ? "w-4 bg-ink" : "w-1.5 bg-ink/25"
                      }`}
                    />
                  ))}
                </div>
                <Bookmark className="size-5 text-ink" />
              </div>
              <p className="text-center font-mono text-[11px] text-muted">
                {slideIdx + 1} / {total}
              </p>
              <p className="line-clamp-2 text-xs text-ink">
                <strong className="mr-1">{brand?.name ?? "MiEstudio"}</strong>
                {project.caption}
              </p>
            </div>
          </article>
        </section>

        {/* Panel derecho */}
        <aside className="flex flex-col gap-5 rounded-panel border border-border bg-card p-5">
          <div className="space-y-2.5">
            <button
              type="button"
              onClick={() => void handleOpenCanva()}
              className="flex w-full items-center justify-center gap-2 rounded-full bg-lime px-5 py-3 text-sm font-semibold text-ink transition-transform hover:scale-[1.01]"
            >
              <Palette className="size-4" />
              {canvaConnected ? "Descargar / Enviar a Canva" : "Descargar para Canva"}
            </button>
            <p className="px-2 text-[11px] leading-snug text-muted">
              {canvaConnected
                ? "Tu cuenta de Canva está conectada. El archivo conserva textos y fotos editables."
                : "Descarga un archivo editable. En Canva pulsa Crear → Subir / Importar archivo."}
            </p>
            <button
              type="button"
              onClick={() => setExportOpen(true)}
              className="flex w-full items-center justify-center gap-2 rounded-full bg-ink px-5 py-3 text-sm font-medium text-cream transition-opacity hover:opacity-90"
            >
              <Download className="size-4" />
              Descargar todo
            </button>
            <a
              href={exportProjectMp4Url(project.id, 2.5)}
              className="flex w-full items-center justify-center gap-2 rounded-full border border-ink/20 bg-cream px-5 py-2.5 text-sm font-semibold text-ink transition-colors hover:bg-surface"
            >
              <Film className="size-4" />
              Exportar Reel (MP4 9:16)
            </a>
            <button
              type="button"
              disabled={publishMutation.isPending}
              onClick={() => publishMutation.mutate(!project.publishedAt)}
              className={`flex w-full items-center justify-center gap-2 rounded-full px-5 py-2.5 text-xs font-semibold transition-colors disabled:opacity-60 ${
                project.publishedAt
                  ? "bg-lime-soft text-ink"
                  : "border border-border bg-card text-ink/80 hover:bg-surface"
              }`}
            >
              <Check className="size-3.5" />
              {project.publishedAt
                ? "Publicado (pulsa para desmarcar)"
                : "Marcar como publicado"}
            </button>
          </div>

          <div className="rounded-2xl border border-border bg-cream p-3.5 text-xs text-ink/80">
            <p className="font-bold text-ink">Publicar asistido (móvil)</p>
            <ol className="mt-1.5 list-decimal space-y-1 pl-4 text-[11px]">
              <li>Descarga PNG/PDF o exporta el Reel MP4 9:16.</li>
              <li>Copia el texto de publicación aquí abajo.</li>
              <li>Pásalo a tu celular y súbelo a Instagram o TikTok.</li>
              <li>Márcalo como publicado para llevar control.</li>
            </ol>
          </div>

          {/* E11: Revisión de diseño ampliada (contraste, desbordamiento, calidad y signos) */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-ink">Revisión antes de exportar</h2>
              {(project.warnings?.length ?? 0) > 0 && (
                <span className="rounded-full bg-pink/60 px-2 py-0.5 text-[11px] font-semibold text-ink">
                  {project.warnings?.length} avisos
                </span>
              )}
            </div>
            <ul className="space-y-2.5 rounded-2xl bg-lime-soft p-4">
              {(project.checks ?? []).map((chk, idx) => (
                <motion.li
                  key={chk.key}
                  initial={{ opacity: 0, x: -8 }}
                  animate={{ opacity: 1, x: 0 }}
                  transition={{ ...spring, delay: idx * 0.14 }}
                  className="flex items-center gap-2.5 text-sm font-medium text-ink"
                >
                  <span
                    className={`grid size-5 shrink-0 place-items-center rounded-full ${
                      chk.ok ? "bg-lime text-ink" : "bg-pink text-ink"
                    }`}
                  >
                    {chk.ok ? (
                      <Check className="size-3" strokeWidth={3} />
                    ) : (
                      <AlertTriangle className="size-3" strokeWidth={2.6} />
                    )}
                  </span>
                  {chk.label}
                </motion.li>
              ))}
            </ul>
            {project.warnings && project.warnings.length > 0 && (
              <ul className="space-y-1.5 rounded-2xl border border-pink-strong/40 bg-pink/20 p-3 text-xs text-ink">
                {project.warnings.slice(0, 6).map((w, idx) => (
                  <li key={`${w.code}-${w.slideId ?? "all"}-${idx}`} className="flex items-start gap-2">
                    <AlertTriangle className="mt-0.5 size-3.5 shrink-0 text-ink/80" />
                    <span>{w.message}</span>
                  </li>
                ))}
                {project.warnings.length > 6 && (
                  <li className="text-[11px] text-ink/70">
                    y {project.warnings.length - 6} avisos más.
                  </li>
                )}
              </ul>
            )}
          </div>

          {/* Texto de la publicación */}
          <div className="space-y-2.5">
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-bold text-ink">Texto de la publicación</h2>
              <button
                type="button"
                onClick={() => void handleCopyCaption()}
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-cream px-2.5 py-1 text-xs font-medium text-ink hover:bg-surface"
              >
                <Copy className="size-3" /> Copiar
              </button>
            </div>

            {editingCaption ? (
              <div className="space-y-2">
                <textarea
                  value={draftCaption}
                  onChange={(e) => setDraftCaption(e.target.value)}
                  rows={5}
                  className="w-full rounded-2xl border border-border bg-cream p-3 text-sm text-ink focus:border-ink focus:outline-none"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setEditingCaption(false)}
                    className="rounded-full border border-border px-3 py-1.5 text-xs font-medium text-ink"
                  >
                    Cancelar
                  </button>
                  <button
                    type="button"
                    onClick={() => captionMutation.mutate(draftCaption)}
                    className="rounded-full bg-lime px-4 py-1.5 text-xs font-semibold text-ink"
                  >
                    Guardar
                  </button>
                </div>
              </div>
            ) : (
              <>
                <div className="whitespace-pre-wrap rounded-2xl border border-border bg-cream p-3.5 text-sm leading-relaxed text-ink/90">
                  {project.caption}
                </div>
                <div className="grid grid-cols-2 gap-2">
                  <button
                    type="button"
                    onClick={() => void handleCopyCaption()}
                    className="rounded-full border border-border bg-card py-2 text-xs font-medium text-ink hover:bg-surface"
                  >
                    Copiar texto
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setDraftCaption(project.caption);
                      setEditingCaption(true);
                    }}
                    className="rounded-full border border-border bg-card py-2 text-xs font-medium text-ink hover:bg-surface"
                  >
                    Editar texto
                  </button>
                </div>
              </>
            )}
          </div>
        </aside>
      </div>

      <ExportModal
        open={exportOpen}
        onClose={() => setExportOpen(false)}
        project={project}
      />
    </div>
  );
}
