"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useDropzone } from "react-dropzone";
import { AnimatePresence, motion } from "motion/react";
import { toast } from "sonner";
import {
  AlertCircle,
  AudioWaveform,
  Check,
  CheckCircle2,
  Cloud,
  Film,
  Folder,
  HardDrive,
  Play,
  Smartphone,
  Upload,
  Video,
} from "lucide-react";

import {
  fetchImportJob,
  fetchRecentImports,
  formatBytes,
  mediaUrl,
  uploadVideos,
  type ImportAssetSummary,
} from "@/lib/api";
import { subscribeJobEvents, type JobEvent } from "@/lib/events";
import { spring } from "@/components/motion/presets";
import { ProgressRing } from "@/components/motion/progress-ring";
import { Typewriter } from "@/components/motion/typewriter";
import { FileDeckPreview } from "@/components/motion/file-deck";

interface TrackedClip {
  id: string;
  originalName: string;
  size: number;
  status: "queued" | "processing" | "done" | "error";
  step: string;
  label: string;
  progress: number;
  title: string;
  tags: string[];
  thumbUrl: string | null;
  error: string | null;
}

const STEP_LABELS: Record<string, string> = {
  saving: "Guardando archivo y huella",
  media: "Generando miniatura y 480p",
  scenes: "Cortando escenas y fotogramas",
  tagging: "Generando título y etiquetas",
  done: "Listo",
  error: "Error al procesar",
};

const FAN_VARIANTS = {
  left: {
    idle: { rotate: -12, x: 0, y: 0, scale: 1 },
    over: { rotate: -20, x: -16, y: -10, scale: 1.04 },
  },
  center: {
    idle: { rotate: 0, x: 0, y: 0, scale: 1 },
    over: { rotate: 0, x: 0, y: -14, scale: 1.07 },
  },
  right: {
    idle: { rotate: 12, x: 0, y: 0, scale: 1 },
    over: { rotate: 20, x: 16, y: -10, scale: 1.04 },
  },
} as const;

function toTrackedClip(a: ImportAssetSummary): TrackedClip {
  return {
    id: a.id,
    originalName: a.originalName,
    size: a.size,
    status: a.status,
    step: a.currentStep,
    label: STEP_LABELS[a.currentStep] ?? "Procesando...",
    progress: a.progress,
    title: a.title,
    tags: [],
    thumbUrl: mediaUrl(a.thumbUrl),
    error: a.errorMessage,
  };
}

export function ImportWorkspace() {
  const [jobId, setJobId] = useState<string | null>(null);
  const [clips, setClips] = useState<TrackedClip[]>([]);
  const [isUploading, setIsUploading] = useState(false);
  const [cursorPos, setCursorPos] = useState<{ x: number; y: number } | null>(null);
  const [dragCount, setDragCount] = useState(1);

  const lastSeqRef = useRef(0);
  const eventSourceRef = useRef<EventSource | null>(null);
  const folderInputRef = useRef<HTMLInputElement | null>(null);

  const applyEvent = useCallback((evt: JobEvent) => {
    lastSeqRef.current = Math.max(lastSeqRef.current, evt.seq);
    const assetId = evt.assetId;
    if (!assetId) return;

    setClips((prev) =>
      prev.map((clip) => {
        if (clip.id !== assetId) return clip;
        switch (evt.type) {
          case "asset.queued":
            return {
              ...clip,
              status: "queued",
              step: "saving",
              label: STEP_LABELS.saving,
              progress: Math.max(clip.progress, evt.value ?? 0.05),
            };
          case "asset.progress":
            return {
              ...clip,
              status: "processing",
              step: evt.step ?? clip.step,
              label: evt.label ?? STEP_LABELS[evt.step ?? ""] ?? clip.label,
              progress: Math.max(clip.progress, evt.value ?? clip.progress),
            };
          case "asset.thumb":
            return {
              ...clip,
              thumbUrl: mediaUrl(evt.thumbUrl) ?? clip.thumbUrl,
            };
          case "asset.title":
            return {
              ...clip,
              title: evt.text ?? clip.title,
            };
          case "asset.tag":
            if (!evt.tag || clip.tags.includes(evt.tag)) return clip;
            return {
              ...clip,
              tags: [...clip.tags, evt.tag],
            };
          case "asset.done":
            return {
              ...clip,
              status: "done",
              step: "done",
              label: "Listo",
              progress: 1,
              thumbUrl: mediaUrl(evt.thumbUrl) ?? clip.thumbUrl,
            };
          case "asset.error":
            return {
              ...clip,
              status: "error",
              step: "error",
              label: "Error",
              error: evt.error ?? "No se pudo procesar este video.",
            };
          default:
            return clip;
        }
      }),
    );
  }, []);

  const connectStream = useCallback(
    (targetJobId: string, startSeq = 0) => {
      if (eventSourceRef.current) {
        eventSourceRef.current.close();
        eventSourceRef.current = null;
      }
      lastSeqRef.current = startSeq;
      const source = subscribeJobEvents(
        targetJobId,
        startSeq,
        (evt) => {
          applyEvent(evt);
          if (evt.type === "job.done") {
            source.close();
            if (eventSourceRef.current === source) {
              eventSourceRef.current = null;
            }
          }
        },
        () => {
          // EventSource reconecta automáticamente con last_event_id si la API reinicia
        },
      );
      eventSourceRef.current = source;
    },
    [applyEvent],
  );

  // Cerrar SSE al desmontar
  useEffect(() => {
    return () => {
      eventSourceRef.current?.close();
    };
  }, []);

  // Rehidratar importación en curso si el usuario recarga la página
  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const recent = await fetchRecentImports();
        const latest = recent.items[0];
        if (!latest || !active) return;
        if (latest.status === "running" || latest.status === "pending") {
          const detail = await fetchImportJob(latest.jobId);
          if (!active) return;
          setJobId(detail.jobId);
          setClips(detail.assets.map(toTrackedClip));
          connectStream(detail.jobId, 0);
        }
      } catch {
        // Silencioso si la API aún no está encendida
      }
    })();
    return () => {
      active = false;
    };
  }, [connectStream]);

  const handleFiles = useCallback(
    async (incoming: File[]) => {
      const videoFiles = incoming.filter(
        (f) =>
          f.type.startsWith("video/") ||
          /\.(mp4|mov|m4v|webm|mkv|avi)$/i.test(f.name),
      );
      if (videoFiles.length === 0) {
        toast.error("Selecciona al menos un archivo de video válido (MP4, MOV, WEBM, MKV).");
        return;
      }

      setIsUploading(true);
      try {
        const response = await uploadVideos(videoFiles);
        setJobId(response.jobId);
        setClips(response.assets.map(toTrackedClip));
        connectStream(response.jobId, 0);
        toast.success(
          response.message ??
            (response.total === 1
              ? "1 video subido. Iniciando análisis…"
              : `${response.total} videos subidos. Iniciando análisis…`),
        );
      } catch (err) {
        const msg = err instanceof Error ? err.message : "Error al subir videos.";
        toast.error(msg);
      } finally {
        setIsUploading(false);
      }
    },
    [connectStream],
  );

  const { getRootProps, getInputProps, isDragActive, open } = useDropzone({
    onDrop: (accepted) => {
      setCursorPos(null);
      void handleFiles(accepted);
    },
    onDragEnter: (event) => {
      const count = event.dataTransfer?.items?.length || 1;
      setDragCount(count);
    },
    onDragOver: (event) => {
      setCursorPos({ x: event.clientX, y: event.clientY });
    },
    onDragLeave: () => {
      setCursorPos(null);
    },
    accept: {
      "video/*": [".mp4", ".mov", ".m4v", ".webm", ".mkv", ".avi"],
    },
    noClick: false,
    multiple: true,
  });

  const hasSession = jobId !== null || clips.length > 0;
  const totalCount = clips.length;
  const doneCount = clips.filter((c) => c.status === "done").length;
  const errorCount = clips.filter((c) => c.status === "error").length;
  const finishedAll = totalCount > 0 && doneCount + errorCount === totalCount;
  const totalBytes = useMemo(
    () => clips.reduce((acc, c) => acc + c.size, 0),
    [clips],
  );

  const leadFileLabel =
    clips.length === 1
      ? clips[0].originalName
      : `${clips.length} archivos de video`;

  return (
    <div className="space-y-6">
      {/* B1: mazo de tarjetas en abanico siguiendo el cursor durante el arrastre */}
      <AnimatePresence>
        {isDragActive && cursorPos && (
          <FileDeckPreview count={dragCount} x={cursorPos.x} y={cursorPos.y} />
        )}
      </AnimatePresence>

      <header>
        <h1 className="text-3xl font-bold tracking-tight text-ink">Importar videos</h1>
        <p className="mt-1 text-sm text-muted">
          Sube tus grabaciones para generar miniaturas, copias 480p, escenas y etiquetas editables.
        </p>
      </header>

      <div
        className={`grid gap-6 ${
          hasSession
            ? "lg:grid-cols-[290px_1fr]"
            : "lg:grid-cols-[1.65fr_1fr]"
        }`}
      >
        {/* B3: Zona rosa que se encoge a la izquierda al empezar el análisis */}
        <motion.div layout transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }} className="space-y-4">
          <div
            {...getRootProps()}
            className={`relative flex cursor-pointer flex-col items-center justify-center rounded-panel border-2 border-dashed p-7 text-center transition-colors duration-200 ${
              isDragActive
                ? "border-ink bg-pink-strong/75"
                : "border-pink-strong bg-pink hover:bg-pink/90"
            } ${hasSession ? "min-h-[380px]" : "min-h-[430px]"}`}
          >
            <input {...getInputProps()} />

            {/* B2: Tres tarjetas en abanico que se abren al arrastrar encima */}
            <div className={`relative mb-6 flex items-center justify-center ${hasSession ? "h-32 w-52 scale-[0.82]" : "h-44 w-72"}`}>
              <motion.div
                variants={FAN_VARIANTS.left}
                animate={isDragActive ? "over" : "idle"}
                transition={{ duration: 0.2 }}
                className="absolute left-3 h-36 w-28 rounded-2xl border border-pink-strong/50 bg-pink-strong/65 p-3 shadow-sm"
              >
                <div className="flex h-14 items-center justify-center rounded-xl border border-ink/20 bg-pink/60">
                  <Video className="size-6 text-ink" />
                </div>
                <div className="mt-2.5 h-3 w-full rounded bg-cream/70" />
                <div className="mt-1.5 h-3 w-2/3 rounded bg-cream/60" />
              </motion.div>

              <motion.div
                variants={FAN_VARIANTS.center}
                animate={isDragActive ? "over" : "idle"}
                transition={{ duration: 0.2 }}
                className="relative z-10 h-40 w-32 rounded-2xl border border-border bg-cream p-3 shadow-md"
              >
                <div className="flex h-16 items-center justify-center rounded-xl bg-surface">
                  <Play className="size-6 text-ink" />
                </div>
                <div className="mt-3 h-2.5 w-full rounded-full bg-surface" />
                <div className="mt-1.5 h-2.5 w-4/5 rounded-full bg-surface" />
                <div className="mt-2.5 h-4 w-12 rounded-full bg-surface" />
              </motion.div>

              <motion.div
                variants={FAN_VARIANTS.right}
                animate={isDragActive ? "over" : "idle"}
                transition={{ duration: 0.2 }}
                className="absolute right-3 h-36 w-28 rounded-2xl border border-ink/10 bg-lime p-3 shadow-sm"
              >
                <div className="flex h-14 items-center justify-center rounded-xl bg-lime-soft">
                  <Upload className="size-6 text-ink" />
                </div>
                <div className="mt-2.5 h-3 w-full rounded bg-ink/15" />
                <div className="mt-1.5 h-3 w-3/4 rounded bg-ink/10" />
              </motion.div>
            </div>

            {hasSession ? (
              <>
                <p className="max-w-[230px] break-words text-sm font-bold text-ink">
                  {leadFileLabel}
                </p>
                <p className="mt-0.5 text-xs font-medium text-ink/70">
                  {formatBytes(totalBytes)}
                </p>
                <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-cream/80 px-2.5 py-0.5 text-xs font-medium text-ink">
                  <CheckCircle2 className="size-3.5 text-emerald-700" />
                  Archivo subido
                </span>
                <p className="mt-3 text-xs text-ink/70">Arrastra más videos aquí</p>
              </>
            ) : (
              <>
                <h2 className="text-xl font-bold text-ink">
                  {isDragActive ? "Suéltalos aquí" : "Arrastra tus videos aquí"}
                </h2>
                <p className="mt-1.5 max-w-xs text-sm text-ink/75">
                  o haz clic para explorar tus archivos (MP4, MOV, WEBM, hasta 2 GB)
                </p>
              </>
            )}

            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                open();
              }}
              disabled={isUploading}
              className="mt-5 rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-cream transition-transform hover:scale-[1.02] disabled:opacity-60"
            >
              {isUploading ? "Subiendo…" : "Seleccionar archivos"}
            </button>
          </div>

          <div className="space-y-2">
            <p className="text-xs font-medium text-muted">O importa desde:</p>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => folderInputRef.current?.click()}
                className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3.5 py-2 text-xs font-medium text-ink hover:bg-surface"
              >
                <Folder className="size-3.5" />
                {hasSession ? "Carpeta" : "Carpeta de mi computador"}
              </button>
              <input
                ref={folderInputRef}
                type="file"
                multiple
                accept="video/*"
                className="hidden"
                {...({ webkitdirectory: "", directory: "" } as Record<string, string>)}
                onChange={(e) => {
                  const files = Array.from(e.target.files ?? []);
                  if (files.length) void handleFiles(files);
                  e.target.value = "";
                }}
              />
              {[
                { label: "Google Drive", icon: HardDrive },
                { label: "Dropbox", icon: Cloud },
                { label: "Celular", icon: Smartphone },
              ].map(({ label, icon: Icon }) => (
                <button
                  key={label}
                  type="button"
                  onClick={() =>
                    toast.info(`${label} estará disponible en una etapa posterior.`)
                  }
                  className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3.5 py-2 text-xs font-medium text-ink/75 hover:bg-surface"
                >
                  <Icon className="size-3.5" />
                  {hasSession ? null : label}
                </button>
              ))}
            </div>
          </div>
        </motion.div>

        {/* Panel derecho de análisis real */}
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
              {/* Encabezado con anillo B5 */}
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

              {/* Lista de clips con animaciones B4, B6 y B7 */}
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
                      {/* B4: miniatura real */}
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
                          {/* B7: check verde lima al completar */}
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
                                  tagIdx % 2 === 0
                                    ? "bg-lavender/50"
                                    : "bg-pink/65"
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
                                animate={{ width: `${Math.max(4, Math.round(clip.progress * 100))}%` }}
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

              {/* B8: botón "Revisar clips" pasa de pálido a sólido al terminar */}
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
      </div>
    </div>
  );
}
